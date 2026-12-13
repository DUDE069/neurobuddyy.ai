"""Build the compact deduplicated offline Q&A pack & SHA-256 metadata manifest.

Scans ``backend/data/`` for all ``category*_questions.json`` files plus
``greetings.json``, deduplicates answer strings into a shared ``answers``
table, encodes questions as ``[question_text, answer_index, category]``,
computes a deterministic SHA-256 ``version`` digest, and writes minified JSON to
``frontend/offline_qa_pack.json`` plus ``frontend/offline_pack_meta.json``.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DATA_DIR = REPO_ROOT / "backend" / "data"
DEFAULT_OUTPUT_PATH = REPO_ROOT / "frontend" / "offline_qa_pack.json"
DEFAULT_META_PATH = REPO_ROOT / "frontend" / "offline_pack_meta.json"


@dataclass(frozen=True)
class PackStats:
    """Summary metrics emitted after generating the offline pack."""

    output_path: Path
    meta_path: Path
    version: str
    category_files: list[str]
    total_questions: int
    unique_answers: int
    greeting_groups: int
    raw_bytes: int
    gzip_bytes: int
    meta_bytes: int

    @property
    def raw_mb(self) -> float:
        return self.raw_bytes / (1024 * 1024)

    @property
    def gzip_kb(self) -> float:
        return self.gzip_bytes / 1024


def _natural_sort_key(path: Path) -> tuple[Any, ...]:
    """Sort category files numerically (category1, category2, ..., category10)."""
    parts = re.split(r"(\d+)", path.name.lower())
    return tuple(int(p) if p.isdigit() else p for p in parts)


def _load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def _extract_question_records(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, dict) and isinstance(payload.get("questions"), list):
        return [item for item in payload["questions"] if isinstance(item, dict)]
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    return []


def _extract_greetings(greetings_path: Path) -> list[list[Any]]:
    if not greetings_path.exists():
        return []
    payload = _load_json(greetings_path)
    raw_groups = payload.get("greetings", []) if isinstance(payload, dict) else []
    compact_groups: list[list[Any]] = []
    for group in raw_groups:
        if not isinstance(group, dict):
            continue
        raw_patterns = group.get("patterns") or []
        patterns = [str(p).strip().lower() for p in raw_patterns if str(p).strip()]
        response = str(group.get("response") or "").strip()
        if patterns and response:
            compact_groups.append([patterns, response])
    return compact_groups


def _compute_sha256_version(
    answers: list[str],
    questions: list[list[Any]],
    greetings: list[list[Any]],
) -> str:
    """Compute deterministic SHA-256 hex digest of canonical pack content."""
    canonical = json.dumps(
        {"answers": answers, "questions": questions, "greetings": greetings},
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def build_offline_pack(
    data_dir: Path = DEFAULT_DATA_DIR,
    output_path: Path = DEFAULT_OUTPUT_PATH,
    meta_path: Path | None = None,
    version: str | None = None,
) -> PackStats:
    """Scan ``data_dir`` and write minified offline pack JSON + metadata manifest."""
    if not data_dir.is_dir():
        raise FileNotFoundError(f"Data directory not found: {data_dir}")

    category_paths = sorted(
        data_dir.glob("category*_questions.json"),
        key=_natural_sort_key,
    )
    if not category_paths:
        raise FileNotFoundError(
            f"No category*_questions.json files found in {data_dir}"
        )

    answers: list[str] = []
    answer_index_map: dict[str, int] = {}
    questions: list[list[Any]] = []

    for cat_path in category_paths:
        payload = _load_json(cat_path)
        for record in _extract_question_records(payload):
            question_text = str(record.get("question") or "").strip()
            answer_text = str(record.get("answer") or "").strip()
            category_text = str(record.get("category") or "").strip()
            if not question_text or not answer_text:
                continue

            ans_idx = answer_index_map.get(answer_text)
            if ans_idx is None:
                ans_idx = len(answers)
                answer_index_map[answer_text] = ans_idx
                answers.append(answer_text)

            questions.append([question_text, ans_idx, category_text])

    greetings = _extract_greetings(data_dir / "greetings.json")
    pack_version = version or _compute_sha256_version(answers, questions, greetings)

    pack = {
        "version": pack_version,
        "answers": answers,
        "questions": questions,
        "greetings": greetings,
    }

    minified_json = json.dumps(pack, ensure_ascii=False, separators=(",", ":"))
    raw_bytes = minified_json.encode("utf-8")
    gzip_bytes = gzip.compress(raw_bytes, compresslevel=9)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(raw_bytes)

    resolved_meta_path = meta_path or (output_path.parent / "offline_pack_meta.json")
    meta_payload = {
        "version": pack_version,
        "count": len(questions),
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    meta_bytes = json.dumps(
        meta_payload, ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")
    resolved_meta_path.parent.mkdir(parents=True, exist_ok=True)
    resolved_meta_path.write_bytes(meta_bytes)

    return PackStats(
        output_path=output_path,
        meta_path=resolved_meta_path,
        version=pack_version,
        category_files=[p.name for p in category_paths],
        total_questions=len(questions),
        unique_answers=len(answers),
        greeting_groups=len(greetings),
        raw_bytes=len(raw_bytes),
        gzip_bytes=len(gzip_bytes),
        meta_bytes=len(meta_bytes),
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Build minified offline Q&A pack and SHA-256 meta for NEUROBUDDYY.AI."
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=DEFAULT_DATA_DIR,
        help="Directory containing category*_questions.json and greetings.json.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT_PATH,
        help="Destination path for offline_qa_pack.json.",
    )
    parser.add_argument(
        "--meta-output",
        type=Path,
        default=DEFAULT_META_PATH,
        help="Destination path for offline_pack_meta.json.",
    )
    args = parser.parse_args()

    stats = build_offline_pack(
        data_dir=args.data_dir,
        output_path=args.output,
        meta_path=args.meta_output,
    )
    print(f"Built offline pack: {stats.output_path}")
    print(f"Built meta manifest: {stats.meta_path} ({stats.meta_bytes} bytes)")
    print(f"SHA-256 Version: {stats.version}")
    print(f"Category files ({len(stats.category_files)}): {', '.join(stats.category_files)}")
    print(f"Questions: {stats.total_questions} | Unique answers: {stats.unique_answers}")
    print(f"Greeting groups: {stats.greeting_groups}")
    print(f"Raw size: {stats.raw_bytes:,} bytes ({stats.raw_mb:.3f} MB)")
    print(f"Gzipped size: {stats.gzip_bytes:,} bytes ({stats.gzip_kb:.2f} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
