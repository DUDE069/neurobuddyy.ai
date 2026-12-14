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


def load_existing_categories(data_dir: Path, exclude_filename: str = OUTPUT_CATEGORY_FILE) -> tuple[list[str], list[dict[str, Any]]]:
    """Load all existing entries from category*_questions.json excluding target output_file."""
    existing: list[dict[str, Any]] = []
    loaded_files: list[str] = []
    for path in sorted(data_dir.glob("category*_questions.json"), key=_natural_sort_key):
        if path.name == exclude_filename:
            continue
        with path.open("r", encoding="utf-8") as fh:
            payload = json.load(fh)
        loaded_files.append(path.name)
        existing.extend(payload.get("questions", []))
    return loaded_files, existing


def validate_all_json_files(
    backend_data_dir: Path,
    api_data_dir: Path,
    output_filename: str = OUTPUT_CATEGORY_FILE,
) -> dict[str, Any]:
    """Re-parse every JSON file in backend/data and api/data with json.load() and verify sizes."""
    qa_files = {p.name for p in backend_data_dir.glob("category*_questions.json")} | {
        p.name for p in api_data_dir.glob("category*_questions.json")
    } | {output_filename}
    counts_by_dir: dict[str, dict[str, int]] = {"backend/data": {}, "api/data": {}}
    bytes_by_dir: dict[str, int] = {"backend/data": 0, "api/data": 0}

    for label, directory in (("backend/data", backend_data_dir), ("api/data", api_data_dir)):
        for json_file in sorted(directory.glob("*.json")):
            with json_file.open("r", encoding="utf-8") as fh:
                parsed = json.load(fh)
            if json_file.name in qa_files:
                questions = parsed.get("questions")
                if not isinstance(questions, list):
                    raise ValueError(f"{json_file} missing 'questions' list")
                counts_by_dir[label][json_file.name] = len(questions)
                bytes_by_dir[label] += json_file.stat().st_size

                if json_file.name == output_filename:
                    seen_ids: set[int] = set()
                    for item in questions:
                        if tuple(sorted(item.keys())) != tuple(sorted(REQUIRED_KEYS)):
                            raise ValueError(f"Unexpected keys in {json_file}: {list(item.keys())}")
                        if not isinstance(item["id"], int) or item["id"] in seen_ids:
                            raise ValueError(f"Invalid or duplicate id in {json_file}: {item['id']}")
                        seen_ids.add(item["id"])
                        for str_key in ("question", "answer", "category"):
                            if not isinstance(item[str_key], str) or not item[str_key].strip():
                                raise ValueError(f"Empty {str_key} in {json_file} id={item['id']}")
                        if item["category"] != item["category"].lower():
                            raise ValueError(f"Non-lowercase category in {json_file} id={item['id']}")

    if counts_by_dir["backend/data"] != counts_by_dir["api/data"]:
        raise ValueError(
            f"Mismatch between backend/data and api/data: {counts_by_dir}"
        )

    return {
        "counts": counts_by_dir,
        "bytes": bytes_by_dir,
    }


def merge_datasets(
    repo_root: Path,
    input_dir: Path,
    output_filename: str = OUTPUT_CATEGORY_FILE,
) -> int:
    """Execute backup, sync, parse/normalize/deduplicate, save, and validate."""
    backend_data_dir = repo_root / "backend" / "data"
    api_data_dir = repo_root / "api" / "data"
    backups_root = repo_root / "backups"

    if not input_dir.exists():
        raise FileNotFoundError(f"Input directory not found: {input_dir}")

    # 1. Backup existing JSON files first
    backup_dir = backup_existing_json(backend_data_dir, api_data_dir, backups_root)

    # 2. Sync category4_questions.json from backend/data -> api/data
    cat4_count = sync_category4(backend_data_dir, api_data_dir)

    # 3. Load all existing categories (excluding target output_filename)
    loaded_files, existing_entries = load_existing_categories(backend_data_dir, exclude_filename=output_filename)
    seen_questions: set[str] = {
        q["question"].lower().strip()
        for q in existing_entries
        if isinstance(q.get("question"), str) and q["question"].strip()
    }
    max_existing_id = max(
        (q["id"] for q in existing_entries if isinstance(q.get("id"), int)),
        default=0,
    )
    next_id = max_existing_id + 1

    # 4. Parse and normalize all .json and .txt files in input_dir
    input_files = sorted(
        p for p in input_dir.iterdir()
        if p.is_file() and p.suffix.lower() in {".json", ".txt"}
    )
    if not input_files:
        raise FileNotFoundError(f"No .json or .txt files found in {input_dir}")

    per_file_stats: list[FileParseStats] = []
    new_entries: list[dict[str, Any]] = []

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
                norm_q = item["question"].lower().strip()
                if norm_q in seen_questions:
                    stats.duplicates_skipped += 1
                    continue
                seen_questions.add(norm_q)
                new_entries.append(
                    {
                        "id": next_id,
                        "question": item["question"],
                        "answer": item["answer"],
                        "category": item["category"],
                    }
                )
                next_id += 1
                stats.added += 1

        per_file_stats.append(stats)

    # 5. Save and mirror output category file
    output_payload = {"questions": new_entries}
    for target_dir in (backend_data_dir, api_data_dir):
        out_path = target_dir / output_filename
        with out_path.open("w", encoding="utf-8", newline="\n") as fh:
            json.dump(output_payload, fh, ensure_ascii=False, indent=2)
            fh.write("\n")

    # 6. Re-parse and validate every JSON file in backend/data and api/data
    validation = validate_all_json_files(backend_data_dir, api_data_dir, output_filename=output_filename)
    backend_counts = validation["counts"]["backend/data"]
    grand_total_per_copy = sum(backend_counts.values())
    unique_answers_count = len({
        str(r.get("answer", "")).strip()
        for fn in sorted(backend_counts.keys())
        for r in json.loads((backend_data_dir / fn).read_text(encoding="utf-8")).get("questions", [])
        if str(r.get("answer", "")).strip()
    })
    total_qa_bytes_single = validation["bytes"]["backend/data"]
    total_qa_bytes_both = sum(validation["bytes"].values())

    # 7. Print summary report
    print("=== NEUROBUDDYY.AI Q&A MERGE REPORT ===")
    print(f"Backup created at : {backup_dir}")
    print(f"Synced category4  : {cat4_count} entries mirrored to api/data/category4_questions.json")
    print(f"Existing cats ({len(loaded_files)}) : {', '.join(loaded_files)} -> {len(existing_entries)} entries (highest ID: {max_existing_id})")
    print()
    print("Per-file extraction summary:")
    total_extracted = 0
    total_dups = 0
    for s in per_file_stats:
        total_extracted += s.extracted
        total_dups += s.duplicates_skipped
        print(
            f"  - {s.filename:<34} | blocks={s.blocks_found:<3} | "
            f"extracted={s.extracted:<4} | duplicates_skipped={s.duplicates_skipped:<4} | "
            f"added={s.added:<4}"
        )
    print()
    print(f"Total extracted across input files : {total_extracted}")
    print(f"Total duplicates skipped           : {total_dups}")
    print(f"Total new entries in {output_filename:<12}: {len(new_entries)} (IDs {max_existing_id + 1}..{next_id - 1})")
    print(f"Grand total unique Q&As (1 folder) : {grand_total_per_copy}")
    print(f"Unique deduplicated answers        : {unique_answers_count}")
    for fn, cnt in sorted(backend_counts.items()):
        print(f"  * {fn}: {cnt}")
    print(
        f"Combined Q&A JSON size (1 folder)  : {total_qa_bytes_single / (1024 * 1024):.2f} MB "
        f"({total_qa_bytes_single:,} bytes)"
    )
    print(
        f"Combined Q&A JSON size (both dirs) : {total_qa_bytes_both / (1024 * 1024):.2f} MB "
        f"({total_qa_bytes_both:,} bytes)"
    )
    print("Validation                         : ALL JSON files in backend/data and api/data parsed cleanly.")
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
