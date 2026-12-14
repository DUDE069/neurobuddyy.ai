"""Audit all Q&A category JSON files for integrity, encoding, duplicates, and Indian-term coverage."""

from __future__ import annotations

import json
from pathlib import Path
import re
from typing import Any


QA_FILES = [
    "category1_questions.json",
    "category2_questions.json",
    "category3_questions.json",
    "category4_questions.json",
    "category5_questions.json",
]

MOJIBAKE_RE = re.compile(r"(?:Ã.|Â.|â€|ï¸|\ufffd)")

TOP_20_INTENTS = {
    "fever_hindi_bukhar": ["bukhar"],
    "fever_assamese_jor": ["jor", "jor lagise", "jor uthi"],
    "headache_hindi": ["sar dard", "sir dard", "sir mein dard"],
    "headache_assamese": ["mur bikhai", "mur bikh", "muror bikh"],
    "migraine_hinglish": ["migraine", "migren", "aadhe sir"],
    "dizziness_chakkar": ["chakkar", "sar ghum"],
    "stroke_lakwa": ["lakwa", "stroke"],
    "face_droop_tedha": ["muh tedha", "chehra", "face droop"],
    "seizure_mirgi": ["mirgi", "daura", "seizure"],
    "tremor_kaamp": ["haath kaamp", "kaamp raha", "tremor"],
    "tingling_jhunjhuni": ["jhunjhuni", "sunn", "tingling"],
    "fainting_behosh": ["behosh", "faint", "syncope"],
    "vomiting_ulti": ["ulti", "vomiting"],
    "bp_high": ["bp high", "high bp", "bp badh"],
    "sugar_low": ["sugar low", "low sugar", "sugar gir"],
    "chest_pain_seena": ["seene mein dard", "chest pain"],
    "breathlessness_saans": ["saans", "breathless"],
    "stiff_neck_gardan": ["stiff neck", "gardan"],
    "confusion_drowsy": ["confused", "drowsy", "behki"],
    "vision_loss_aankh": ["blurred vision", "aankh", "dhundla"],
}


def _natural_sort_key(path: Path) -> tuple[Any, ...]:
    parts = re.split(r"(\d+)", path.name.lower())
    return tuple(int(p) if p.isdigit() else p for p in parts)


def audit_datasets(repo_root: Path) -> dict[str, Any]:
    backend_dir = repo_root / "backend" / "data"
    api_dir = repo_root / "api" / "data"

    qa_paths = sorted(backend_dir.glob("category*_questions.json"), key=_natural_sort_key)
    qa_files = [p.name for p in qa_paths]

    total_entries = 0
    empty_fields: list[tuple[str, Any, str]] = []
    mojibake_hits: list[tuple[str, Any, str]] = []
    schema_errors: list[tuple[str, Any, list[str]]] = []
    duplicate_questions: list[tuple[str, str, str]] = []
    mirror_mismatches: list[str] = []

    seen_norm_q: dict[str, str] = {}
    all_questions_lower: list[str] = []
    all_ids: list[int] = []

    for fn in qa_files:
        b_path = backend_dir / fn
        a_path = api_dir / fn
        b_raw = b_path.read_text(encoding="utf-8")
        a_raw = a_path.read_text(encoding="utf-8")
        if b_raw != a_raw:
            mirror_mismatches.append(fn)

        data = json.loads(b_raw)
        rows = data.get("questions", [])
        for row in rows:
            total_entries += 1
            qid = row.get("id")
            if isinstance(qid, int):
                all_ids.append(qid)
            else:
                schema_errors.append((fn, qid, ["invalid_int_id"]))
            if set(row.keys()) != {"id", "question", "answer", "category"}:
                schema_errors.append((fn, qid, sorted(row.keys())))

            for field in ("question", "answer", "category"):
                val = row.get(field)
                if not isinstance(val, str) or not val.strip():
                    empty_fields.append((fn, qid, field))
                elif MOJIBAKE_RE.search(val):
                    mojibake_hits.append((fn, qid, field))

            norm_q = " ".join(str(row.get("question", "")).lower().strip().split())
            all_questions_lower.append(norm_q)
            if norm_q in seen_norm_q:
                duplicate_questions.append((fn, norm_q, seen_norm_q[norm_q]))
            else:
                seen_norm_q[norm_q] = fn

    intent_coverage: dict[str, int] = {}
    for intent, needles in TOP_20_INTENTS.items():
        cnt = sum(1 for q in all_questions_lower if any(n in q for n in needles))
        intent_coverage[intent] = cnt

    missing_intents = [k for k, v in intent_coverage.items() if v == 0]
    duplicate_id_count = len(all_ids) - len(set(all_ids))
    ids_sequential = bool(
        all_ids
        and len(all_ids) == total_entries
        and duplicate_id_count == 0
        and all_ids == list(range(1, total_entries + 1))
    )

    report = {
        "total_entries": total_entries,
        "category_files": qa_files,
        "mirror_mismatches": mirror_mismatches,
        "schema_errors": len(schema_errors),
        "empty_fields": len(empty_fields),
        "mojibake_hits": mojibake_hits,
        "duplicate_questions": duplicate_questions,
        "duplicate_id_count": duplicate_id_count,
        "min_id": min(all_ids, default=None),
        "max_id": max(all_ids, default=None),
        "ids_sequential": ids_sequential,
        "intent_coverage": intent_coverage,
        "missing_intents": missing_intents,
    }
    return report


def main() -> int:
    repo_root = Path(__file__).resolve().parent.parent
    report = audit_datasets(repo_root)
    print("=== QA DATASET QUALITY & GLOBAL ID AUDIT ===")
    print(f"Category files ({len(report['category_files'])}) : {', '.join(report['category_files'])}")
    print(f"Total entries audited : {report['total_entries']}")
    print(f"Mirror mismatches     : {report['mirror_mismatches']}")
    print(f"Schema errors         : {report['schema_errors']}")
    print(f"Empty fields          : {report['empty_fields']}")
    print(f"Mojibake hits         : {len(report['mojibake_hits'])} -> {report['mojibake_hits'][:5]}")
    print(f"Duplicate questions   : {len(report['duplicate_questions'])}")
    print(
        f"Global IDs            : min={report['min_id']} max={report['max_id']} "
        f"dup_ids={report['duplicate_id_count']} sequential_1_to_N={report['ids_sequential']}"
    )
    for d in report["duplicate_questions"][:10]:
        print(f"  - dup: {d}")
    print("Top-20 intent coverage:")
    for k, v in report["intent_coverage"].items():
        flag = " [MISSING]" if v == 0 else ""
        print(f"  - {k:<24}: {v}{flag}")
    print(f"Missing intents       : {report['missing_intents']}")
    ok = (
        not report["mirror_mismatches"]
        and report["schema_errors"] == 0
        and report["empty_fields"] == 0
        and len(report["mojibake_hits"]) == 0
        and len(report["duplicate_questions"]) == 0
        and report["duplicate_id_count"] == 0
        and report["ids_sequential"]
        and not report["missing_intents"]
    )
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
