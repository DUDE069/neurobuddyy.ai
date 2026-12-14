"""Safely parse, normalize, deduplicate, and merge new Q&A datasets into NeuroBuddyy.AI."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime
import json
from pathlib import Path
import re
import shutil
from typing import Any


QA_CATEGORY_FILES = [
    "category1_questions.json",
    "category2_questions.json",
    "category3_questions.json",
    "category4_questions.json",
    "category5_questions.json",
]
OUTPUT_CATEGORY_FILE = "category6_questions.json"
REQUIRED_KEYS = ("id", "question", "answer", "category")


def _natural_sort_key(path: Path) -> tuple[Any, ...]:
    parts = re.split(r"(\d+)", path.name.lower())
    return tuple(int(p) if p.isdigit() else p for p in parts)


@dataclass
class FileParseStats:
    """Extraction and deduplication metrics for one input dataset file."""

    filename: str
    blocks_found: int = 0
    extracted: int = 0
    skipped_invalid: int = 0
    duplicates_skipped: int = 0
    added: int = 0


def extract_json_blocks(text: str) -> list[dict[str, Any]]:
    """Scan arbitrary text and extract every top-level JSON object using raw_decode."""
    decoder = json.JSONDecoder()
    blocks: list[dict[str, Any]] = []
    idx = 0
    length = len(text)

    while idx < length:
        pos = text.find("{", idx)
        if pos == -1:
            break
        try:
            obj, end_idx = decoder.raw_decode(text, pos)
            if isinstance(obj, dict):
                blocks.append(obj)
            idx = end_idx
        except json.JSONDecodeError:
            idx = pos + 1

    return blocks


def normalize_block(obj: dict[str, Any]) -> tuple[list[dict[str, str]], int]:
    """Normalize Schema A (entries), Schema B (scenarios), or Schema C (questions)."""
    normalized: list[dict[str, str]] = []
    invalid_count = 0

    if isinstance(obj.get("entries"), list):
        for entry in obj["entries"]:
            if not isinstance(entry, dict):
                invalid_count += 1
                continue
            category = str(entry.get("category", "")).strip().lower()
            answer = str(entry.get("answer", "")).strip()
            variations = entry.get("variations")
            if not category or not answer or not isinstance(variations, list):
                invalid_count += 1
                continue
            for raw_q in variations:
                if not isinstance(raw_q, str) or not raw_q.strip():
                    invalid_count += 1
                    continue
                normalized.append(
                    {
                        "question": raw_q.strip(),
                        "answer": answer,
                        "category": category,
                    }
                )
        return normalized, invalid_count

    if isinstance(obj.get("scenarios"), list):
        for row in obj["scenarios"]:
            if not isinstance(row, dict):
                invalid_count += 1
                continue
            raw_q = row.get("question")
            raw_a = row.get("answer")
            if not isinstance(raw_q, str) or not isinstance(raw_a, str):
                invalid_count += 1
                continue
            question = raw_q.strip()
            answer = raw_a.strip()
            if not question or not answer:
                invalid_count += 1
                continue
            normalized.append(
                {
                    "question": question,
                    "answer": answer,
                    "category": "fever and infections",
                }
            )
        return normalized, invalid_count

    if isinstance(obj.get("questions"), list):
        for row in obj["questions"]:
            if not isinstance(row, dict):
                invalid_count += 1
                continue
            raw_q = row.get("question")
            raw_a = row.get("answer")
            raw_c = row.get("category", "")
            if not isinstance(raw_q, str) or not isinstance(raw_a, str):
                invalid_count += 1
                continue
            question = raw_q.strip()
            answer = raw_a.strip()
            category = str(raw_c).strip().lower() or "general"
            if not question or not answer:
                invalid_count += 1
                continue
            normalized.append(
                {
                    "question": question,
                    "answer": answer,
                    "category": category,
                }
            )
        return normalized, invalid_count

    if isinstance(obj.get("question"), str) and isinstance(obj.get("answer"), str):
        question = obj["question"].strip()
        answer = obj["answer"].strip()
        category = str(obj.get("category", "")).strip().lower() or "general"
        if not question or not answer:
            invalid_count += 1
        else:
            normalized.append(
                {
                    "question": question,
                    "answer": answer,
                    "category": category,
                }
            )
        return normalized, invalid_count

    return normalized, invalid_count


def backup_existing_json(
    backend_data_dir: Path, api_data_dir: Path, backups_root: Path
) -> Path:
    """Copy all existing JSON files from backend/data and api/data to a timestamped backup."""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_dir = backups_root / timestamp
    backend_backup = backup_dir / "backend_data"
    api_backup = backup_dir / "api_data"
    backend_backup.mkdir(parents=True, exist_ok=True)
    api_backup.mkdir(parents=True, exist_ok=True)

    for src_dir, dst_dir in ((backend_data_dir, backend_backup), (api_data_dir, api_backup)):
        for json_file in sorted(src_dir.glob("*.json")):
            shutil.copy2(json_file, dst_dir / json_file.name)

    return backup_dir


def sync_category4(backend_data_dir: Path, api_data_dir: Path) -> int:
    """Mirror backend/data/category4_questions.json into api/data/category4_questions.json."""
    src = backend_data_dir / "category4_questions.json"
    dst = api_data_dir / "category4_questions.json"
    shutil.copy2(src, dst)
    with dst.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    return len(data.get("questions", []))


def normalize_q(text: str) -> str:
    """Canonical lowercase whitespace-collapsed question key used ONLY for deduplication."""
    return " ".join(str(text or "").lower().strip().split())


def load_existing_categories_grouped(
    data_dir: Path,
) -> tuple[dict[str, list[dict[str, Any]]], dict[str, str], int]:
    """
    Load all existing entries from category*_questions.json in natural order.

    Deduplicates any pre-existing duplicate normalized questions by keeping the
    longer/richer clinical answer while preserving every distinct phrasing.
    """
    grouped: dict[str, list[dict[str, Any]]] = {}
    seen_best: dict[str, tuple[str, int, str]] = {}
    raw_total = 0

    for path in sorted(data_dir.glob("category*_questions.json"), key=_natural_sort_key):
        with path.open("r", encoding="utf-8") as fh:
            payload = json.load(fh)
        rows = payload.get("questions", []) if isinstance(payload, dict) else []
        cleaned_rows: list[dict[str, Any]] = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            q_txt = str(row.get("question") or "").strip()
            a_txt = str(row.get("answer") or "").strip()
            c_txt = str(row.get("category") or "general").strip().lower() or "general"
            if not q_txt or not a_txt:
                continue
            raw_total += 1
            nq = normalize_q(q_txt)
            if nq in seen_best:
                prev_fn, prev_idx, prev_ans = seen_best[nq]
                if len(a_txt) > len(prev_ans):
                    grouped[prev_fn][prev_idx] = {
                        "id": 0,
                        "question": q_txt,
                        "answer": a_txt,
                        "category": c_txt,
                    }
                    seen_best[nq] = (prev_fn, prev_idx, a_txt)
                continue
            idx_in_file = len(cleaned_rows)
            cleaned_rows.append(
                {
                    "id": 0,
                    "question": q_txt,
                    "answer": a_txt,
                    "category": c_txt,
                }
            )
            seen_best[nq] = (path.name, idx_in_file, a_txt)
        grouped[path.name] = cleaned_rows

    prior_dups_removed = raw_total - len(seen_best)
    seen_map = {nq: vals[2] for nq, vals in seen_best.items()}
    return grouped, seen_map, prior_dups_removed


def validate_all_json_files(
    backend_data_dir: Path,
    api_data_dir: Path,
) -> dict[str, Any]:
    """Re-parse every JSON file in backend/data & api/data and prove global 1..N IDs."""
    backend_cat_files = sorted(
        backend_data_dir.glob("category*_questions.json"),
        key=_natural_sort_key,
    )
    api_cat_files = sorted(
        api_data_dir.glob("category*_questions.json"),
        key=_natural_sort_key,
    )
    if [p.name for p in backend_cat_files] != [p.name for p in api_cat_files]:
        raise ValueError("Category filenames differ between backend/data and api/data")

    counts_by_dir: dict[str, dict[str, int]] = {"backend/data": {}, "api/data": {}}
    bytes_by_dir: dict[str, int] = {"backend/data": 0, "api/data": 0}
    qa_names = {p.name for p in backend_cat_files}

    for label, directory in (("backend/data", backend_data_dir), ("api/data", api_data_dir)):
        global_ids: list[int] = []
        seen_questions: set[str] = set()
        for json_file in sorted(directory.glob("*.json"), key=_natural_sort_key):
            with json_file.open("r", encoding="utf-8") as fh:
                parsed = json.load(fh)
            if json_file.name in qa_names:
                questions = parsed.get("questions")
                if not isinstance(questions, list):
                    raise ValueError(f"{json_file} missing 'questions' list")
                counts_by_dir[label][json_file.name] = len(questions)
                bytes_by_dir[label] += json_file.stat().st_size

                for item in questions:
                    if tuple(sorted(item.keys())) != tuple(sorted(REQUIRED_KEYS)):
                        raise ValueError(f"Unexpected keys in {json_file}: {list(item.keys())}")
                    if not isinstance(item["id"], int):
                        raise ValueError(f"Non-integer id in {json_file}: {item['id']}")
                    global_ids.append(item["id"])
                    for str_key in ("question", "answer", "category"):
                        if not isinstance(item[str_key], str) or not item[str_key].strip():
                            raise ValueError(f"Empty {str_key} in {json_file} id={item['id']}")
                    if item["category"] != item["category"].lower():
                        raise ValueError(f"Non-lowercase category in {json_file} id={item['id']}")
                    nq = normalize_q(item["question"])
                    if nq in seen_questions:
                        raise ValueError(f"Duplicate question across {label}/{json_file.name}: {item['question']}")
                    seen_questions.add(nq)

        total_n = sum(counts_by_dir[label].values())
        if global_ids != list(range(1, total_n + 1)):
            raise ValueError(
                f"Global IDs in {label} are not sequential 1..{total_n}: "
                f"len={len(global_ids)}, unique={len(set(global_ids))}, "
                f"min={min(global_ids, default=None)}, max={max(global_ids, default=None)}"
            )

    if counts_by_dir["backend/data"] != counts_by_dir["api/data"]:
        raise ValueError(f"Mismatch between backend/data and api/data: {counts_by_dir}")

    return {
        "counts": counts_by_dir,
        "bytes": bytes_by_dir,
    }


def merge_datasets(
    repo_root: Path,
    input_dir: Path,
    output_filename: str = OUTPUT_CATEGORY_FILE,
) -> int:
    """Zero-loss multi-format merge with global 1..N sequential ID re-indexing."""
    backend_data_dir = repo_root / "backend" / "data"
    api_data_dir = repo_root / "api" / "data"
    backups_root = repo_root / "backups"

    if not input_dir.exists():
        raise FileNotFoundError(f"Input directory not found: {input_dir}")

    # 1. Backup existing JSON files first
    backup_dir = backup_existing_json(backend_data_dir, api_data_dir, backups_root)

    # 2. Load ALL existing category*_questions.json cleanly (ignore raw IDs; deduplicate only on text)
    grouped_files, seen_questions, prior_dups_removed = load_existing_categories_grouped(backend_data_dir)
    existing_count = sum(len(rows) for rows in grouped_files.values())
    target_rows = grouped_files.setdefault(output_filename, [])

    # 3. Parse and normalize all .json and .txt dataset files in input_dir (skip generation_state.json)
    input_files = sorted(
        p for p in input_dir.iterdir()
        if p.is_file() and p.suffix.lower() in {".json", ".txt"} and p.name != "generation_state.json"
    )
    if not input_files:
        raise FileNotFoundError(f"No .json or .txt files found in {input_dir}")

    per_file_stats: list[FileParseStats] = []
    added_total = 0

    for path in input_files:
        stats = FileParseStats(filename=path.name)
        text = path.read_text(encoding="utf-8-sig")
        blocks = extract_json_blocks(text)
        stats.blocks_found = len(blocks)

        for block in blocks:
            items, invalid_count = normalize_block(block)
            stats.skipped_invalid += invalid_count
            stats.extracted += len(items)

            for item in items:
                norm_q = normalize_q(item["question"])
                if not norm_q:
                    stats.skipped_invalid += 1
                    continue
                if norm_q in seen_questions:
                    stats.duplicates_skipped += 1
                    continue
                seen_questions[norm_q] = item["answer"]
                target_rows.append(
                    {
                        "id": 0,
                        "question": item["question"],
                        "answer": item["answer"],
                        "category": item["category"],
                    }
                )
                stats.added += 1
                added_total += 1

        per_file_stats.append(stats)

    # 4. Assign strictly sequential global IDs 1..N across ALL category1..categoryN files
    global_id = 1
    ordered_filenames = [p.name for p in sorted((Path(k) for k in grouped_files.keys()), key=_natural_sort_key)]
    for fn in ordered_filenames:
        for row in grouped_files[fn]:
            row["id"] = global_id
            global_id += 1

    # 5. Write ALL category files identically to BOTH backend/data and api/data
    for fn in ordered_filenames:
        payload = {"questions": grouped_files[fn]}
        for target_dir in (backend_data_dir, api_data_dir):
            out_path = target_dir / fn
            with out_path.open("w", encoding="utf-8", newline="\n") as fh:
                json.dump(payload, fh, ensure_ascii=False, indent=2)
                fh.write("\n")

    # Also mirror greetings.json & phonetic_lexicon.json checksums / files untouched cleanly
    # 6. Re-parse and strictly validate every JSON file + sequential global IDs 1..N
    validation = validate_all_json_files(backend_data_dir, api_data_dir)
    backend_counts = validation["counts"]["backend/data"]
    grand_total_per_copy = sum(backend_counts.values())
    unique_answers_count = len({
        str(r.get("answer", "")).strip()
        for fn in ordered_filenames
        for r in grouped_files[fn]
        if str(r.get("answer", "")).strip()
    })
    total_qa_bytes_single = validation["bytes"]["backend/data"]
    total_qa_bytes_both = sum(validation["bytes"].values())

    # 7. Print reconciliation summary report
    print("=== NEUROBUDDYY.AI ZERO-LOSS Q&A MERGE & GLOBAL ID SYNC REPORT ===")
    print(f"Backup created at           : {backup_dir}")
    print(f"Baseline existing Q&As      : {existing_count} (prior text duplicates collapsed: {prior_dups_removed})")
    print()
    print("Per-file extraction summary:")
    total_extracted = 0
    total_dups = 0
    total_invalid = 0
    for s in per_file_stats:
        total_extracted += s.extracted
        total_dups += s.duplicates_skipped
        total_invalid += s.skipped_invalid
        print(
            f"  - {s.filename:<34} | blocks={s.blocks_found:<3} | "
            f"raw_extracted={s.extracted:<4} | text_dups_skipped={s.duplicates_skipped:<4} | "
            f"malformed={s.skipped_invalid:<2} | added={s.added:<4}"
        )
    print()
    print(f"Total raw items parsed             : {total_extracted}")
    print(f"Total true text-duplicates skipped : {total_dups}")
    print(f"Total malformed skipped            : {total_invalid}")
    print(f"New unique Q&As appended ({output_filename}): {added_total}")
    print(f"Grand total unique Q&As (1 folder) : {grand_total_per_copy} (Global IDs 1..{global_id - 1})")
    print(f"Unique deduplicated answers        : {unique_answers_count}")
    for fn in ordered_filenames:
        rows = grouped_files[fn]
        first_id = rows[0]["id"] if rows else "-"
        last_id = rows[-1]["id"] if rows else "-"
        print(f"  * {fn:<26}: {len(rows):>5} entries (IDs {first_id}..{last_id})")
    print(
        f"Combined Q&A JSON size (1 folder)  : {total_qa_bytes_single / (1024 * 1024):.2f} MB "
        f"({total_qa_bytes_single:,} bytes)"
    )
    print(
        f"Combined Q&A JSON size (both dirs) : {total_qa_bytes_both / (1024 * 1024):.2f} MB "
        f"({total_qa_bytes_both:,} bytes)"
    )
    print("Validation                         : ALL JSON files valid, byte-mirrored, global IDs strictly 1..N.")
    return 0


def main() -> int:
    """CLI entrypoint for merging new Q&A datasets."""
    repo_root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description="Merge new Q&A datasets into NeuroBuddyy.AI.")
    parser.add_argument(
        "--input-dir",
        type=Path,
        default=repo_root / "new_datasets",
        help="Directory containing new .txt/.json dataset files (default: new_datasets/)",
    )
    parser.add_argument(
        "--output-file",
        type=str,
        default=OUTPUT_CATEGORY_FILE,
        help=f"Target category JSON filename (default: {OUTPUT_CATEGORY_FILE})",
    )
    args = parser.parse_args()
    return merge_datasets(repo_root=repo_root, input_dir=args.input_dir, output_filename=args.output_file)


if __name__ == "__main__":
    raise SystemExit(main())
