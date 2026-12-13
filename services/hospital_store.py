"""
SQLite-backed Hospital Location & Coordinate Verification Datastore.

Enforces:
- Schema with verification metadata (`is_verified`, `needs_review`, `coord_source`, etc.)
- Immutable lock rule: rows with `is_verified = 1` are never overwritten unless `force=True`
- DB-first normalized query cache with configurable TTL
"""

from contextlib import contextmanager
from datetime import datetime, timezone
import json
import os
import re
import sqlite3
import threading
import time
from typing import Any, Dict, Iterator, List, Optional


_SERVICES_DIR = os.path.dirname(os.path.abspath(__file__))
_REPO_ROOT = os.path.dirname(_SERVICES_DIR)
_SCHEMA_PATH = os.path.join(_SERVICES_DIR, "schema.sql")

DEFAULT_DB_PATH = os.getenv("HOSPITAL_DB_PATH") or os.path.join(_REPO_ROOT, "data", "hospital_locations.db")
DEFAULT_BASELINE_PATH = os.path.join(_REPO_ROOT, "data", "baseline_hospitals.json")
DEFAULT_CACHE_TTL_SECONDS = int(os.getenv("HOSPITAL_CACHE_TTL_SECONDS", "604800"))  # 7 days


def normalize_query(text: str) -> str:
    """Trim, lowercase, and collapse internal whitespace for deterministic caching."""
    return re.sub(r"\s+", " ", (text or "").strip()).lower()


def build_search_query(name: str, town: str = "", district: str = "", state: str = "") -> str:
    """Build normalized `<name>, <town>, <district>, <state>, India` search query."""
    parts = [p.strip() for p in (name, town, district, state) if p and p.strip()]
    joined = ", ".join(parts)
    if joined and "india" not in joined.lower():
        joined = f"{joined}, India"
    return re.sub(r"\s+", " ", joined).strip()


def _utc_iso_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _row_to_dict(row: Optional[sqlite3.Row]) -> Optional[Dict[str, Any]]:
    if row is None:
        return None
    d = dict(row)
    d["is_verified"] = bool(d.get("is_verified", 0))
    d["needs_review"] = bool(d.get("needs_review", 0))
    return d


class HospitalStore:
    """Thread-safe SQLite repository for hospital locations and geocoding cache."""

    def __init__(
        self,
        db_path: Optional[str] = None,
        seed_if_empty: bool = True,
        baseline_path: Optional[str] = None,
    ) -> None:
        self.db_path = db_path or DEFAULT_DB_PATH
        self.baseline_path = baseline_path or DEFAULT_BASELINE_PATH
        self._lock = threading.Lock()
        parent = os.path.dirname(os.path.abspath(self.db_path))
        if parent:
            os.makedirs(parent, exist_ok=True)
        self._init_schema()
        if seed_if_empty:
            self.seed_baseline_if_empty()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path, timeout=15.0)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with open(_SCHEMA_PATH, "r", encoding="utf-8") as fp:
            schema_sql = fp.read()
        with self._lock, self._connect() as conn:
            conn.executescript(schema_sql)

    def count_hospitals(self) -> int:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) AS cnt FROM hospitals").fetchone()
            return int(row["cnt"]) if row else 0

    def seed_baseline_if_empty(self) -> int:
        """
        Gracefully seed verified baseline coordinates from `data/baseline_hospitals.json`
        (generated via `scripts/sync_hospital_coords.py`) when the `hospitals` table has 0 rows.
        """
        if not self.baseline_path or not os.path.isfile(self.baseline_path):
            return 0
        try:
            with open(self.baseline_path, "r", encoding="utf-8") as fp:
                records = json.load(fp)
        except Exception:
            return 0
        if not isinstance(records, list) or not records:
            return 0

        now = _utc_iso_now()
        inserted = 0
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) AS cnt FROM hospitals").fetchone()
            if row and int(row["cnt"]) > 0:
                return 0
            for record in records:
                if not isinstance(record, dict):
                    continue
                name = str(record.get("name") or "").strip()
                lat = record.get("latitude")
                lng = record.get("longitude")
                if not name or lat is None or lng is None:
                    continue
                town = str(record.get("town") or "").strip()
                district = str(record.get("district") or "").strip()
                state = str(record.get("state") or "").strip()
                search_query = str(record.get("search_query") or "").strip() or build_search_query(
                    name, town=town, district=district, state=state
                )
                is_verified_int = 1 if record.get("is_verified", True) else 0
                needs_review_int = 1 if record.get("needs_review", False) else 0
                confidence = max(0, min(100, int(record.get("confidence_score") or 90)))
                coord_source = str(record.get("coord_source") or "manual_verified")
                cur = conn.execute(
                    """
                    INSERT OR IGNORE INTO hospitals (
                        name, town, district, state, search_query,
                        latitude, longitude, place_id, mappls_eloc,
                        formatted_address, google_maps_uri, coord_source,
                        confidence_score, is_verified, needs_review,
                        review_reason, last_verified_at, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        name,
                        town,
                        district,
                        state,
                        search_query,
                        float(lat),
                        float(lng),
                        record.get("place_id"),
                        record.get("mappls_eloc"),
                        record.get("formatted_address"),
                        record.get("google_maps_uri"),
                        coord_source,
                        confidence,
                        is_verified_int,
                        needs_review_int,
                        record.get("review_reason"),
                        record.get("last_verified_at") or (now if is_verified_int else None),
                        now,
                        now,
                    ),
                )
                if cur.rowcount and cur.rowcount > 0:
                    inserted += int(cur.rowcount)
        return inserted

    def get_by_id(self, hospital_id: int) -> Optional[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM hospitals WHERE id = ?", (hospital_id,)).fetchone()
            return _row_to_dict(row)

    def get_by_search_query(self, search_query: str) -> Optional[Dict[str, Any]]:
        norm = normalize_query(search_query)
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM hospitals WHERE LOWER(TRIM(search_query)) = ?",
                (norm,),
            ).fetchone()
            return _row_to_dict(row)

    def find_by_name_and_area(
        self,
        name: str,
        district: str = "",
        state: str = "",
    ) -> Optional[Dict[str, Any]]:
        norm_name = normalize_query(name)
        norm_dist = normalize_query(district)
        norm_state = normalize_query(state)
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM hospitals WHERE LOWER(name) = ? ORDER BY is_verified DESC, confidence_score DESC",
                (norm_name,),
            ).fetchall()
            for r in rows:
                rd = _row_to_dict(r)
                if not rd:
                    continue
                if norm_state and normalize_query(rd.get("state", "")) != norm_state:
                    continue
                if norm_dist and normalize_query(rd.get("district", "")) != norm_dist:
                    continue
                return rd
            if rows:
                return _row_to_dict(rows[0])
        return None

    def seed_unverified_record(
        self,
        name: str,
        town: str = "",
        district: str = "",
        state: str = "",
        search_query: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Insert a hospital name/location stub (with NULL coordinates) if not yet present."""
        query_str = search_query or build_search_query(name, town=town, district=district, state=state)
        existing = self.get_by_search_query(query_str)
        if existing:
            return existing

        now = _utc_iso_now()
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO hospitals (
                    name, town, district, state, search_query,
                    is_verified, needs_review, confidence_score,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, 0, 0, 0, ?, ?)
                """,
                (name.strip(), town.strip(), district.strip(), state.strip(), query_str, now, now),
            )
            new_id = cur.lastrowid
        return self.get_by_id(int(new_id))  # type: ignore[return-value]

    def save_resolved_hospital(
        self,
        record: Dict[str, Any],
        force: bool = False,
    ) -> Dict[str, Any]:
        """
        Insert or update a resolved hospital record.
        Immutable lock rule: never overwrites rows where `is_verified == True` unless `force=True`.
        """
        search_query = str(record.get("search_query") or "").strip()
        if not search_query:
            search_query = build_search_query(
                str(record.get("name") or ""),
                town=str(record.get("town") or ""),
                district=str(record.get("district") or ""),
                state=str(record.get("state") or ""),
            )

        existing = None
        if record.get("id") is not None:
            existing = self.get_by_id(int(record["id"]))
        if existing is None and search_query:
            existing = self.get_by_search_query(search_query)

        if existing is not None and existing["is_verified"] and not force:
            return {
                "saved": False,
                "locked": True,
                "reason": "Record is verified and locked (pass force=True to overwrite)",
                "record": existing,
            }

        now = _utc_iso_now()
        is_verified_int = 1 if record.get("is_verified") else 0
        needs_review_int = 1 if record.get("needs_review") else 0
        confidence = max(0, min(100, int(record.get("confidence_score") or 0)))

        with self._lock, self._connect() as conn:
            if existing is None:
                cur = conn.execute(
                    """
                    INSERT INTO hospitals (
                        name, town, district, state, search_query,
                        latitude, longitude, place_id, mappls_eloc,
                        formatted_address, google_maps_uri, coord_source,
                        confidence_score, is_verified, needs_review,
                        review_reason, last_verified_at, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        str(record.get("name") or "").strip(),
                        str(record.get("town") or "").strip(),
                        str(record.get("district") or "").strip(),
                        str(record.get("state") or "").strip(),
                        search_query,
                        record.get("latitude"),
                        record.get("longitude"),
                        record.get("place_id"),
                        record.get("mappls_eloc"),
                        record.get("formatted_address"),
                        record.get("google_maps_uri"),
                        record.get("coord_source"),
                        confidence,
                        is_verified_int,
                        needs_review_int,
                        record.get("review_reason"),
                        record.get("last_verified_at") or (now if is_verified_int else None),
                        now,
                        now,
                    ),
                )
                row_id = int(cur.lastrowid)
            else:
                row_id = int(existing["id"])
                conn.execute(
                    """
                    UPDATE hospitals
                    SET name = ?,
                        town = ?,
                        district = ?,
                        state = ?,
                        latitude = ?,
                        longitude = ?,
                        place_id = ?,
                        mappls_eloc = ?,
                        formatted_address = ?,
                        google_maps_uri = ?,
                        coord_source = ?,
                        confidence_score = ?,
                        is_verified = ?,
                        needs_review = ?,
                        review_reason = ?,
                        last_verified_at = ?,
                        updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        str(record.get("name") or existing["name"]).strip(),
                        str(record.get("town") if record.get("town") is not None else existing["town"]).strip(),
                        str(record.get("district") if record.get("district") is not None else existing["district"]).strip(),
                        str(record.get("state") if record.get("state") is not None else existing["state"]).strip(),
                        record.get("latitude"),
                        record.get("longitude"),
                        record.get("place_id"),
                        record.get("mappls_eloc"),
                        record.get("formatted_address"),
                        record.get("google_maps_uri"),
                        record.get("coord_source"),
                        confidence,
                        is_verified_int,
                        needs_review_int,
                        record.get("review_reason"),
                        record.get("last_verified_at") or (now if is_verified_int else existing.get("last_verified_at")),
                        now,
                        row_id,
                    ),
                )

        saved_record = self.get_by_id(row_id)
        return {"saved": True, "locked": False, "record": saved_record}

    def refresh_place_id_only(self, hospital_id: int, new_place_id: str) -> Optional[Dict[str, Any]]:
        """
        Annual Place ID refresh helper: updates ONLY `place_id` and `last_verified_at`
        without modifying verified coordinates or addresses.
        """
        now = _utc_iso_now()
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                UPDATE hospitals
                SET place_id = ?, last_verified_at = ?, updated_at = ?
                WHERE id = ?
                """,
                (new_place_id.strip(), now, now, hospital_id),
            )
        return self.get_by_id(hospital_id)

    def list_unverified(self, limit: Optional[int] = None) -> List[Dict[str, Any]]:
        sql = "SELECT * FROM hospitals WHERE is_verified = 0 ORDER BY id ASC"
        params: tuple[Any, ...] = ()
        if limit is not None and limit > 0:
            sql += " LIMIT ?"
            params = (int(limit),)
        with self._lock, self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
            return [_row_to_dict(r) for r in rows if r is not None]  # type: ignore[misc]

    def list_verified_with_place_id(self, limit: Optional[int] = None) -> List[Dict[str, Any]]:
        sql = "SELECT * FROM hospitals WHERE is_verified = 1 AND place_id IS NOT NULL AND place_id != '' ORDER BY id ASC"
        params: tuple[Any, ...] = ()
        if limit is not None and limit > 0:
            sql += " LIMIT ?"
            params = (int(limit),)
        with self._lock, self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
            return [_row_to_dict(r) for r in rows if r is not None]  # type: ignore[misc]

    def list_needs_review(self) -> List[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT * FROM hospitals WHERE needs_review = 1 ORDER BY id ASC").fetchall()
            return [_row_to_dict(r) for r in rows if r is not None]  # type: ignore[misc]

    def get_cached_query(
        self,
        query: str,
        ttl_seconds: Optional[int] = None,
    ) -> Optional[Dict[str, Any]]:
        norm = normalize_query(query)
        if not norm:
            return None
        ttl = DEFAULT_CACHE_TTL_SECONDS if ttl_seconds is None else ttl_seconds
        now_epoch = int(time.time())

        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT response_json, cached_at_epoch FROM query_cache WHERE normalized_query = ?",
                (norm,),
            ).fetchone()
            if row is None:
                return None
            if ttl > 0 and (now_epoch - int(row["cached_at_epoch"])) > ttl:
                return None
            try:
                return json.loads(row["response_json"])
            except Exception:
                return None

    def set_cached_query(
        self,
        query: str,
        response_data: Dict[str, Any],
        hospital_id: Optional[int] = None,
    ) -> None:
        norm = normalize_query(query)
        if not norm:
            return
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO query_cache (normalized_query, hospital_id, response_json, cached_at_epoch)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(normalized_query) DO UPDATE SET
                    hospital_id = excluded.hospital_id,
                    response_json = excluded.response_json,
                    cached_at_epoch = excluded.cached_at_epoch
                """,
                (norm, hospital_id, json.dumps(response_data), int(time.time())),
            )


default_hospital_store = HospitalStore()
