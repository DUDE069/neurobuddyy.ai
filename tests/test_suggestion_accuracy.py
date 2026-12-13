"""Autonomous accuracy, latency, and contract verification for hybrid Q&A search."""

from __future__ import annotations

import json
import math
from pathlib import Path
import sys
import time
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from services.qa_search import QASearchEngine


def _load_all_questions_and_greetings() -> tuple[list[dict], list[dict]]:
    data_dir = REPO_ROOT / "backend" / "data"
    questions: list[dict] = []
    for i in range(1, 6):
        payload = json.loads((data_dir / f"category{i}_questions.json").read_text(encoding="utf-8"))
        questions.extend(payload.get("questions", []))
    greetings = json.loads((data_dir / "greetings.json").read_text(encoding="utf-8")).get("greetings", [])
    return questions, greetings


# 45 diverse real-world queries -> expected keyword(s) in Top-3 suggestions
BENCHMARK_CASES: list[tuple[str, tuple[str, ...]]] = [
    # Clean English
    ("what is a migraine", ("migraine",)),
    ("what is the cerebrum", ("cerebrum",)),
    ("thunderclap headache", ("thunderclap", "sudden")),
    ("multiple sclerosis", ("multiple sclerosis",)),
    ("parkinson disease", ("parkinson",)),
    ("febrile seizure in child", ("febrile", "seizure")),
    ("transient ischemic attack", ("transient ischemic", "tia", "mini")),
    ("bells palsy facial weakness", ("bell", "facial")),
    ("heatstroke symptoms", ("heatstroke",)),
    ("sciatica leg pain", ("sciatica", "sciatic")),
    # Short prefixes & 2-word fragments
    ("bukh", ("bukhar", "fever")),
    ("migr", ("migraine",)),
    ("muh ted", ("muh tedha", "face", "droop")),
    ("chest", ("chest",)),
    ("seiz", ("seizure",)),
    ("verti", ("vertigo",)),
    ("bp high", ("bp", "blood pressure")),
    ("sugar low", ("sugar", "glucose", "hypoglycemia")),
    ("stiff neck", ("stiff neck", "neck")),
    ("blurred vision", ("blurred", "vision")),
    # Heavy typos
    ("fewer hedache", ("fever", "headache")),
    ("strok symtoms", ("stroke", "strok")),
    ("chakkr", ("chakkar", "dizziness", "vertigo")),
    ("migrane symptoms", ("migraine", "migrane")),
    ("epilepsi", ("epilepsy", "seizure")),
    ("numbnes in fingers", ("numbness", "numb", "finger")),
    ("vomting and fever", ("vomiting", "vomting", "fever")),
    ("dizines standing up", ("dizziness", "dizzy", "standing")),
    ("hed injuri", ("head", "injury")),
    ("tinitus ringing ears", ("tinnitus", "ringing", "ear")),
    # Hinglish
    ("muh tedha ho gaya", ("muh tedha", "tedha", "face", "droop")),
    ("haath kaamp raha hai", ("haath kaamp", "shaking", "tremor")),
    ("bukhar aur sir dard", ("bukhar", "fever", "headache", "sir dard")),
    ("sar dard", ("headache", "sar dard", "sir dard")),
    ("mirgi ka daura", ("mirgi", "seizure", "daura")),
    ("seene mein dard", ("seene", "chest")),
    ("saans phool rahi hai", ("saans", "breath")),
    ("behosh ho gaya", ("behosh", "faint", "blackout")),
    ("pair sunn ho raha", ("pair", "sunn", "numb", "leg")),
    ("ulti aa rahi", ("ulti", "vomit")),
    # Assamese-Roman
    ("jor lagise", ("jor", "fever")),
    ("mor jor uthi ase ki koru", ("jor", "fever")),
    ("mur bikhai", ("mur bikhai", "headache")),
    ("mor mur bikh korise", ("mur bikh", "headache")),
    ("matha ghurai ase", ("matha ghurai", "dizziness", "vertigo")),
]


class SuggestionAccuracyAndLatencyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        questions, greetings = _load_all_questions_and_greetings()
        cls.engine = QASearchEngine(questions, greetings)
        # Warm up once
        cls.engine.get_suggestions("migraine", limit=6)

    def test_top3_accuracy_and_p95_latency(self) -> None:
        self.assertGreaterEqual(len(BENCHMARK_CASES), 40)
        hits = 0
        failures: list[str] = []
        latencies_ms: list[float] = []

        for query, expected_terms in BENCHMARK_CASES:
            t0 = time.perf_counter()
            res = self.engine.get_suggestions(query, limit=6)
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            latencies_ms.append(elapsed_ms)

            top3 = res["suggestions"][:3]
            top3_joined = " | ".join(top3).lower()
            matched = any(term.lower() in top3_joined for term in expected_terms)
            if matched:
                hits += 1
            else:
                failures.append(f"query={query!r} expected={expected_terms} got_top3={top3}")

        latencies_sorted = sorted(latencies_ms)
        p95_idx = min(len(latencies_sorted) - 1, math.ceil(0.95 * len(latencies_sorted)) - 1)
        p95_ms = latencies_sorted[p95_idx]
        p50_ms = latencies_sorted[len(latencies_sorted) // 2]
        hit_rate = (hits / len(BENCHMARK_CASES)) * 100.0

        print(
            f"\n[Benchmark] queries={len(BENCHMARK_CASES)} | Top-3 hits={hits}/{len(BENCHMARK_CASES)} "
            f"({hit_rate:.1f}%) | p50={p50_ms:.2f}ms | p95={p95_ms:.2f}ms"
        )
        if failures:
            print("[Benchmark Misses]:", "\n  ".join(failures))

        self.assertGreaterEqual(hit_rate, 95.0, f"Top-3 hit rate {hit_rate:.1f}% < 95%: {failures}")
        self.assertLess(p95_ms, 25.0, f"p95 latency {p95_ms:.2f}ms >= 25ms")

    def test_top6_deduplication_and_contract(self) -> None:
        res = self.engine.get_suggestions("migraine", limit=6)
        self.assertIn("suggestions", res)
        self.assertIn("matches", res)
        self.assertIn("latency_ms", res)
        self.assertEqual(len(res["suggestions"]), 6)
        lowered = [s.lower().strip() for s in res["suggestions"]]
        self.assertEqual(len(lowered), len(set(lowered)))

    def test_greeting_returns_empty_suggestions(self) -> None:
        res = self.engine.get_suggestions("hello", limit=6)
        self.assertEqual(res["suggestions"], [])

    def test_conversational_hinglish_never_false_matches_stroke_or_tia(self) -> None:
        for query in (
            "Mujhe acha nhi lak raha hain",
            "mor bhal laga nai",
            "tabiyat kharab hai",
            "man theek nahi lag raha",
            "mujhe kuch nhi lag rha",
            "not feeling well",
        ):
            ans = self.engine.get_answer_match(query, min_score=8.0)
            combined = (
                str(ans.get("question", ""))
                + " "
                + str(ans.get("answer", ""))
                + " "
                + " ".join(ans.get("suggestions", []))
            ).lower()
            self.assertNotIn("transient ischemic", combined, f"False TIA match for {query!r}")
            self.assertNotIn("mini-stroke", combined, f"False mini-stroke match for {query!r}")
            self.assertNotIn("lakwa", combined, f"False lakwa match for {query!r}")

        # True stroke queries must still match stroke guidance
        for stroke_q in ("muh tedha ho gaya", "lakwa ke lakshan"):
            s_res = self.engine.get_suggestions(stroke_q, limit=6)
            joined = " | ".join(s_res["suggestions"][:3]).lower()
            self.assertTrue(
                any(k in joined for k in ("stroke", "lakwa", "tedha", "face", "transient ischemic")),
                f"Expected stroke match for {stroke_q!r}, got {s_res['suggestions'][:3]}",
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
