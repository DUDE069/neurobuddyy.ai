"""
Batch Hospital Coordinate Synchronization & Verification CLI (`scripts/sync_hospital_coords.py`).

Features:
- Processes only unverified rows (`is_verified = 0`) unless `--force` is specified.
- `--dry-run`: Evaluates live API responses & validation gates without writing to SQLite.
- `--limit=N`: Limits number of records processed (e.g., `--limit=5`).
- `--query="..."`: Tests/resolves one or more ad-hoc queries (e.g., "Civil Hospital near Agia, Goalpara, Assam").
- `--seed-existing`: Imports hospital names/districts/states from backend datastore with NULL coords (`is_verified=0`).
- `--refresh-place-ids`: Annual Place ID refresh using IDs-only lookups without altering verified coordinates.
- Exports failed, low-confidence, or conflicting (`needs_review`) rows to `needs_manual_review.csv`.
"""

import argparse
import csv
import json
import os
import sys
from typing import Any, Dict, List, Optional

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
_REPO_ROOT = os.path.dirname(_SCRIPT_DIR)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from dotenv import load_dotenv

load_dotenv(os.path.join(_REPO_ROOT, ".env"))

from services.hospital_store import (
    DEFAULT_BASELINE_PATH,
    HospitalStore,
    build_search_query,
    default_hospital_store,
)
from services.locationResolver import LocationResolver, is_within_bounding_box
from services.mapsUrl import build_google_maps_url

_DISTRICT_TOWN_HINTS: Dict[str, str] = {
    "Guwahati": "Guwahati",
    "Kamrup Metropolitan": "Guwahati",
    "Cachar": "Silchar",
    "Sonitpur": "Tezpur",
    "Darrang": "Mangaldoi",
    "Lakhimpur": "North Lakhimpur",
    "Bangalore Urban": "Bengaluru",
}

_MAJOR_NON_ASSAM_CENTERS: Dict[str, tuple[str, ...]] = {
    "Delhi": (
        "AIIMS Delhi - Neurosciences Centre",
        "Ram Manohar Lohia Hospital - Neurology",
        "Safdarjung Hospital - Neurology",
        "Lok Nayak Hospital - Neurology Unit",
    ),
    "Karnataka": (
        "NIMHANS - Neurosciences Centre",
    ),
    "Maharashtra": (
        "KEM Hospital - Neurology Department",
        "AIIMS Nagpur - Neurosciences",
    ),
    "West Bengal": (
        "AMRI Hospital - Neurosciences",
        "North Bengal Medical College - Neurology",
    ),
    "Tamil Nadu": (
        "Apollo Hospitals - Neurosciences",
    ),
}


def extract_baseline_hospitals() -> List[Dict[str, Any]]:
    """
    Build validated baseline seed records for Assam (all curated districts) + major Indian
    neurology centers directly from the canonical `hospitals_database`.
    """
    try:
        from backend.app import hospitals_database
    except Exception:
        from api.index import hospitals_database

    records: List[Dict[str, Any]] = []
    seen_queries: set[str] = set()

    for state, districts in hospitals_database.items():
        if not isinstance(districts, dict):
            continue
        allowed_names = _MAJOR_NON_ASSAM_CENTERS.get(state)
        if state != "Assam" and not allowed_names:
            continue

        for district, entries in districts.items():
            items = entries if isinstance(entries, list) else [entries]
            for entry in items:
                if not isinstance(entry, dict):
                    continue
                name = str(entry.get("hospital") or entry.get("name") or "").strip()
                if not name:
                    continue
                if state != "Assam" and allowed_names and name not in allowed_names:
                    continue

                coords = entry.get("coordinates") or {}
                lat = coords.get("lat") if coords.get("lat") is not None else entry.get("latitude")
                lng = coords.get("lng") if coords.get("lng") is not None else entry.get("longitude")
                ok_bbox, _ = is_within_bounding_box(lat, lng, state=state)
                if not ok_bbox:
                    continue

                town = _DISTRICT_TOWN_HINTS.get(district, district)
                search_query = build_search_query(name, town=town, district=district, state=state)
                norm_q = search_query.lower()
                if norm_q in seen_queries:
                    continue
                seen_queries.add(norm_q)

                formatted_parts = [p for p in (town if town != district else "", district, state, "India") if p]
                records.append({
                    "name": name,
                    "town": town,
                    "district": district,
                    "state": state,
                    "search_query": search_query,
                    "latitude": float(lat),
                    "longitude": float(lng),
                    "place_id": None,
                    "mappls_eloc": None,
                    "formatted_address": ", ".join(formatted_parts),
                    "google_maps_uri": None,
                    "coord_source": "manual_verified",
                    "confidence_score": 90,
                    "is_verified": True,
                    "needs_review": False,
                    "review_reason": None,
                })
    return records


def export_baseline_json(output_path: str = DEFAULT_BASELINE_PATH) -> int:
    """Validate and write baseline hospital records to `data/baseline_hospitals.json`."""
    records = extract_baseline_hospitals()
    parent = os.path.dirname(os.path.abspath(output_path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as fp:
        json.dump(records, fp, indent=2, ensure_ascii=False)
        fp.write("\n")
    return len(records)


def seed_baseline_hospitals(
    store: HospitalStore,
    only_if_empty: bool = False,
    dry_run: bool = False,
) -> int:
    """Seed verified Assam + major Indian neurology centers into SQLite when API keys are absent."""
    if only_if_empty and store.count_hospitals() > 0:
        return 0
    records = extract_baseline_hospitals()
    if dry_run:
        return len(records)
    seeded = 0
    for rec in records:
        res = store.save_resolved_hospital(rec, force=False)
        if res.get("saved"):
            seeded += 1
    return seeded


def seed_existing_hospitals(store: HospitalStore) -> int:
    """Import existing hospital names/districts/states without copying unverified manual coords."""
    try:
        from backend.app import hospitals_database
    except Exception:
        from api.index import hospitals_database

    seeded = 0
    for state, districts in hospitals_database.items():
        if not isinstance(districts, dict):
            continue
        for district, entries in districts.items():
            items = entries if isinstance(entries, list) else [entries]
            for entry in items:
                if not isinstance(entry, dict):
                    continue
                name = str(entry.get("hospital") or entry.get("name") or "").strip()
                if not name:
                    continue
                existing = store.get_by_search_query(build_search_query(name, district=district, state=state))
                if not existing:
                    store.seed_unverified_record(name=name, district=district, state=state)
                    seeded += 1
    return seeded


def export_manual_review_csv(rows: List[Dict[str, Any]], csv_path: str) -> int:
    """Write flagged/failed records to `needs_manual_review.csv` with clickable `api=1` links."""
    fieldnames = [
        "id",
        "name",
        "district",
        "state",
        "search_query",
        "latitude",
        "longitude",
        "place_id",
        "mappls_eloc",
        "coord_source",
        "confidence_score",
        "review_reason",
        "verification_map_url",
    ]
    with open(csv_path, "w", newline="", encoding="utf-8") as fp:
        writer = csv.DictWriter(fp, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({
                "id": row.get("id", ""),
                "name": row.get("name", ""),
                "district": row.get("district", ""),
                "state": row.get("state", ""),
                "search_query": row.get("search_query", ""),
                "latitude": row.get("latitude", ""),
                "longitude": row.get("longitude", ""),
                "place_id": row.get("place_id", ""),
                "mappls_eloc": row.get("mappls_eloc", ""),
                "coord_source": row.get("coord_source", ""),
                "confidence_score": row.get("confidence_score", 0),
                "review_reason": row.get("review_reason", ""),
                "verification_map_url": row.get("maps_url") or build_google_maps_url(row),
            })
    return len(rows)


def run_place_id_refresh(
    store: HospitalStore,
    resolver: LocationResolver,
    limit: Optional[int],
    dry_run: bool,
) -> int:
    """Refresh stored `place_id` values via IDs-only lookup without touching verified coordinates."""
    rows = store.list_verified_with_place_id(limit=limit)
    refreshed = 0
    print(f"[RefreshPlaceIDs] Checking {len(rows)} verified hospital(s) (dry_run={dry_run})...")
    for row in rows:
        old_id = str(row.get("place_id") or "")
        new_id = resolver.refresh_place_id(old_id)
        if not new_id:
            print(f"  - SKIP [{row.get('id')}] {row.get('name')}: lookup returned no ID")
            continue
        changed = new_id != old_id
        print(f"  - OK   [{row.get('id')}] {row.get('name')}: place_id={new_id} (changed={changed})")
        if not dry_run:
            store.refresh_place_id_only(int(row["id"]), new_id)
        refreshed += 1
    return refreshed


def run_sync(args: argparse.Namespace) -> int:
    store = HospitalStore(db_path=args.db_path) if args.db_path else default_hospital_store
    resolver = LocationResolver(store=store, delay_ms=args.delay_ms)

    if getattr(args, "export_baseline", False):
        exported = export_baseline_json()
        print(f"[Baseline] Exported {exported} verified baseline hospital(s) to {DEFAULT_BASELINE_PATH}")
        if not getattr(args, "seed_baseline", False) and not args.query:
            return 0

    if getattr(args, "seed_baseline", False):
        if not args.dry_run:
            export_baseline_json()
        seeded_base = seed_baseline_hospitals(store, only_if_empty=False, dry_run=args.dry_run)
        print(f"[Baseline] Seeded {seeded_base} verified baseline hospital(s) into {store.db_path} (dry_run={args.dry_run})")
        if not args.query:
            return 0

    if args.seed_existing and not args.dry_run:
        seeded = seed_existing_hospitals(store)
        print(f"[Seed] Inserted {seeded} new unverified hospital stub(s) into {store.db_path}")

    if args.refresh_place_ids:
        count = run_place_id_refresh(store, resolver, limit=args.limit, dry_run=args.dry_run)
        print(f"[Done] Refreshed {count} Place ID(s).")
        return 0

    targets: List[Dict[str, Any]] = []
    for q in args.query or []:
        parts = [p.strip() for p in q.split(",") if p.strip()]
        name_part = parts[0] if parts else q.strip()
        state_part = parts[-1] if len(parts) >= 2 and parts[-1].lower() != "india" else (parts[-2] if len(parts) >= 3 else "")
        district_part = parts[-2] if len(parts) >= 3 and parts[-1].lower() != "india" else (parts[-3] if len(parts) >= 4 else "")
        targets.append({
            "id": None,
            "name": name_part,
            "town": "",
            "district": district_part,
            "state": state_part,
            "search_query": build_search_query(q) if "india" not in q.lower() else q.strip(),
            "is_verified": False,
        })

    if not targets:
        targets = store.list_unverified(limit=args.limit)
        if not targets and not args.dry_run and not resolver._google_api_key() and not resolver._mappls_token():
            seeded_base = seed_baseline_hospitals(store, only_if_empty=True, dry_run=False)
            print(f"[BaselineFallback] API keys absent; verified baseline hospital count in {store.db_path}: {store.count_hospitals()} (newly seeded={seeded_base})")
            return 0
        if not targets and args.dry_run:
            # Also allow dry-run preview against existing hospital names without writing DB
            try:
                from backend.app import hospitals_database
            except Exception:
                from api.index import hospitals_database
            for state, districts in hospitals_database.items():
                for district, entries in (districts or {}).items():
                    items = entries if isinstance(entries, list) else [entries]
                    for entry in items:
                        name = str(entry.get("hospital") or "").strip()
                        if name:
                            targets.append({
                                "id": None,
                                "name": name,
                                "town": "",
                                "district": district,
                                "state": state,
                                "search_query": build_search_query(name, district=district, state=state),
                                "is_verified": False,
                            })
                        if args.limit and len(targets) >= args.limit:
                            break
                    if args.limit and len(targets) >= args.limit:
                        break
                if args.limit and len(targets) >= args.limit:
                    break
    elif args.limit and len(targets) > args.limit:
        targets = targets[: args.limit]

    print(f"[Sync] Processing {len(targets)} hospital(s) | dry_run={args.dry_run} | force={args.force}")
    review_rows: List[Dict[str, Any]] = []

    for idx, item in enumerate(targets, 1):
        resolved = resolver.resolve_and_validate(
            name=str(item.get("name") or ""),
            town=str(item.get("town") or ""),
            district=str(item.get("district") or ""),
            state=str(item.get("state") or ""),
            search_query=item.get("search_query"),
        )
        if item.get("id") is not None:
            resolved["id"] = item["id"]

        dist_str = f"{resolved['haversine_km']:.3f} km" if resolved.get("haversine_km") is not None else "N/A"
        print(
            f"\n[{idx}/{len(targets)}] Query: {resolved['search_query']}\n"
            f"   Name      : {resolved.get('name')}\n"
            f"   Coords    : ({resolved.get('latitude')}, {resolved.get('longitude')})\n"
            f"   Source    : {resolved.get('coord_source')} | Score: {resolved.get('confidence_score')} | "
            f"Haversine: {dist_str}\n"
            f"   Verified  : {resolved.get('is_verified')} | NeedsReview: {resolved.get('needs_review')}\n"
            f"   Place ID  : {resolved.get('place_id')} | Mappls eLoc: {resolved.get('mappls_eloc')}\n"
            f"   Maps URL  : {resolved.get('maps_url')}"
        )
        if resolved.get("review_reason"):
            print(f"   Reason    : {resolved['review_reason']}")

        if resolved.get("needs_review") or resolved.get("latitude") is None:
            review_rows.append(resolved)

        if not args.dry_run:
            save_res = store.save_resolved_hospital(resolved, force=args.force)
            if save_res.get("locked"):
                print(f"   [LOCKED]  : {save_res.get('reason')}")
            else:
                print(f"   [SAVED]   : id={save_res['record']['id']}")

    if review_rows:
        csv_path = os.path.join(_REPO_ROOT, args.review_csv)
        export_manual_review_csv(review_rows, csv_path)
        print(f"\n[Review CSV] Exported {len(review_rows)} flagged/failed record(s) to {csv_path}")

    return 0


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Resolve and verify hospital coordinates via Google Places + Mappls.")
    parser.add_argument("--dry-run", action="store_true", help="Print proposed matches and distance checks without writing to DB.")
    parser.add_argument("--limit", type=int, default=None, help="Maximum number of hospital records to process.")
    parser.add_argument("--force", action="store_true", help="Allow overwriting already-verified (`is_verified=1`) records.")
    parser.add_argument("--refresh-place-ids", action="store_true", help="Annual IDs-only Place ID refresh without changing coords.")
    parser.add_argument("--seed-existing", action="store_true", help="Seed unverified hospital stubs from backend database.")
    parser.add_argument("--seed-baseline", action="store_true", help="Seed verified Assam + major Indian neurology baseline hospitals without paid API keys.")
    parser.add_argument("--export-baseline", action="store_true", help="Export verified baseline hospitals JSON to data/baseline_hospitals.json.")
    parser.add_argument("--query", action="append", help="Ad-hoc hospital query to resolve (can be passed multiple times).")
    parser.add_argument("--delay-ms", type=int, default=250, help="Throttle delay between external API calls (default: 250 ms).")
    parser.add_argument("--db-path", type=str, default=None, help="Override SQLite DB path.")
    parser.add_argument("--review-csv", type=str, default="needs_manual_review.csv", help="Output CSV path for flagged rows.")
    return parser


if __name__ == "__main__":
    cli_args = build_arg_parser().parse_args()
    raise SystemExit(run_sync(cli_args))
