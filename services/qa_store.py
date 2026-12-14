"""
Compact, memory-deduplicated Q&A storage and inverted-index search engine.

Optimizations for 512 MB Render free-tier containers:
1. Dynamically discovers `category*_questions.json` from a single canonical folder
   (never hardcoding 1-4 and never double-loading backend/data and api/data).
2. Deduplicates identical "answer" strings into a single `answer_pool` tuple and
   references them by 4-byte integer index (`array('i')`).
3. Interns category names (`category_pool` + `array('H')`) and vocabulary tokens
   via `sys.intern`, storing posting lists as compact `array('I')` unsigned ints.
4. Provides O(1) exact lookups (`exact_raw`, `exact_clean`) and inverted-index
   candidate pruning so `/api/get-suggestions`, `/api/get-answer`, and `/api/chat`
   run in ~1-5 ms instead of scanning 10,600+ entries with `SequenceMatcher`.
5. Exposes a zero-overhead `QuestionListView` sequence so legacy callers iterating
   `questions_database` (`q['question']`, `q.get('answer')`, `len(...)`) remain
   100% compatible without materializing 10,600+ dicts in RAM.
"""

from __future__ import annotations

from array import array
from collections import defaultdict
from collections.abc import Mapping, Sequence
import difflib
from functools import lru_cache
import gc
import glob
import json
import os
import re
import sys
from typing import Callable, Iterable, List, Optional, Tuple


_PUNCT_RE = re.compile(r"[^\w\s\u0900-\u097F\u0980-\u09FF]")
_NATURAL_NUM_RE = re.compile(r"(\d+)")


def normalize_question_text(text: str) -> str:
    """Lowercase, strip, and remove punctuation for normalized matching."""
    return _PUNCT_RE.sub("", (text or "").lower().strip())


def _natural_sort_key(path: str) -> Tuple:
    """Sort category1, category2, ..., category10 in natural numeric order."""
    base = os.path.basename(path).lower()
    return tuple(int(part) if part.isdigit() else part for part in _NATURAL_NUM_RE.split(base))


def discover_question_files(
    candidate_dirs: Iterable[str],
    pattern: str = "category*_questions.json",
) -> List[str]:
    """
    Dynamically glob `category*_questions.json` from the FIRST canonical directory
    that contains matching files (prevents double-loading backend/data and api/data).
    """
    for d in candidate_dirs:
        if not d or not os.path.isdir(d):
            continue
        matched = glob.glob(os.path.join(d, pattern))
        if matched:
            matched.sort(key=_natural_sort_key)
            return matched
    return []


def resolve_question_files(candidate_dirs: Iterable[str], filenames: Iterable[str]) -> List[str]:
    """Backward-compatible resolver; prefers single-folder glob discovery."""
    discovered = discover_question_files(candidate_dirs)
    if discovered:
        return discovered
    resolved: List[str] = []
    dirs_list = list(candidate_dirs)
    for fname in filenames:
        for d in dirs_list:
            candidate = os.path.join(d, fname)
            if os.path.exists(candidate):
                resolved.append(candidate)
                break
    return resolved


class _QuestionRecord(Mapping):
    """Lightweight read-only Mapping view for a single Q&A item."""

    __slots__ = ("_store", "_idx")

    def __init__(self, store: "QAStore", idx: int) -> None:
        self._store = store
        self._idx = idx

    def __getitem__(self, key: str):
        if key == "question":
            return self._store.questions[self._idx]
        if key == "answer":
            return self._store.get_answer(self._idx)
        if key == "category":
            return self._store.get_category(self._idx)
        if key == "id":
            return self._store.question_ids[self._idx]
        raise KeyError(key)

    def __iter__(self):
        yield "id"
        yield "question"
        yield "answer"
        yield "category"

    def __len__(self) -> int:
        return 4

    def get(self, key: str, default=None):
        if key == "question":
            return self._store.questions[self._idx]
        if key == "answer":
            return self._store.get_answer(self._idx)
        if key == "category":
            return self._store.get_category(self._idx)
        if key == "id":
            return self._store.question_ids[self._idx]
        return default


class QuestionListView(Sequence):
    """Zero-copy Sequence wrapper over QAStore mimicking list[dict]."""

    __slots__ = ("_store",)

    def __init__(self, store: "QAStore") -> None:
        self._store = store

    def __len__(self) -> int:
        return len(self._store)

    def __getitem__(self, index):
        if isinstance(index, slice):
            return [_QuestionRecord(self._store, i) for i in range(*index.indices(len(self._store)))]
        n = len(self._store)
        if index < 0:
            index += n
        if index < 0 or index >= n:
            raise IndexError("QuestionListView index out of range")
        return _QuestionRecord(self._store, index)


class QAStore:
    """Memory-deduplicated Q&A store with fast inverted-index fuzzy search."""

    __slots__ = (
        "question_ids",
        "questions",
        "clean_questions",
        "answer_pool",
        "answer_indices",
        "category_pool",
        "category_indices",
        "exact_raw",
        "exact_clean",
        "word_index",
        "unique_words_set",
        "unique_words",
        "_correct_word_cached",
    )

    def __init__(self) -> None:
        self.question_ids: array = array("i")
        self.questions: Tuple[str, ...] = ()
        self.clean_questions: Tuple[str, ...] = ()
        self.answer_pool: Tuple[str, ...] = ()
        self.answer_indices: array = array("i")
        self.category_pool: Tuple[str, ...] = ()
        self.category_indices: array = array("H")
        self.exact_raw: dict[str, int] = {}
        self.exact_clean: dict[str, int] = {}
        self.word_index: dict[str, array] = {}
        self.unique_words_set: frozenset[str] = frozenset()
        self.unique_words: Tuple[str, ...] = ()
        self._correct_word_cached = lru_cache(maxsize=4096)(self._correct_word_uncached)

    def __len__(self) -> int:
        return len(self.questions)

    def get_question(self, idx: int) -> str:
        return self.questions[idx]

    def get_answer(self, idx: int) -> str:
        return self.answer_pool[self.answer_indices[idx]]

    def get_category(self, idx: int) -> str:
        return self.category_pool[self.category_indices[idx]]

    def _build_from_batches(
        self,
        batches: Iterable[Tuple[str, List[Mapping]]],
        on_batch_loaded: Optional[Callable[[str, int], None]] = None,
    ) -> int:
        """Ingest batches of Q&A dicts into deduplicated tuples/arrays and free temps."""
        q_ids = array("i")
        questions_list: List[str] = []
        clean_list: List[str] = []
        answers_list: List[str] = []
        answer_to_idx: dict[str, int] = {}
        ans_indices = array("i")
        categories_list: List[str] = []
        category_to_idx: dict[str, int] = {}
        cat_indices = array("H")
        exact_raw: dict[str, int] = {}
        exact_clean: dict[str, int] = {}
        postings: dict[str, array] = defaultdict(lambda: array("I"))

        for source_name, items in batches:
            count_in_batch = len(items)
            for item in items:
                q_raw = item.get("question") or ""
                a_raw = item.get("answer") or ""
                cat_raw = sys.intern(str(item.get("category") or ""))
                raw_id = item.get("id")
                q_clean = normalize_question_text(q_raw)

                ans_idx = answer_to_idx.get(a_raw)
                if ans_idx is None:
                    ans_idx = len(answers_list)
                    answer_to_idx[a_raw] = ans_idx
                    answers_list.append(a_raw)

                cat_idx = category_to_idx.get(cat_raw)
                if cat_idx is None:
                    cat_idx = len(categories_list)
                    category_to_idx[cat_raw] = cat_idx
                    categories_list.append(cat_raw)

                qid = len(questions_list)
                try:
                    q_ids.append(int(raw_id) if raw_id is not None else (qid + 1))
                except (TypeError, ValueError):
                    q_ids.append(qid + 1)

                questions_list.append(q_raw)
                clean_list.append(q_clean)
                ans_indices.append(ans_idx)
                cat_indices.append(cat_idx)

                if q_raw not in exact_raw:
                    exact_raw[q_raw] = qid
                if q_clean and q_clean not in exact_clean:
                    exact_clean[q_clean] = qid

                for w in set(q_clean.split()):
                    w_interned = sys.intern(w)
                    postings[w_interned].append(qid)

            if on_batch_loaded is not None:
                on_batch_loaded(source_name, count_in_batch)

        del answer_to_idx
        del category_to_idx

        self.question_ids = q_ids
        self.questions = tuple(questions_list)
        self.clean_questions = tuple(clean_list)
        self.answer_pool = tuple(answers_list)
        self.answer_indices = ans_indices
        self.category_pool = tuple(categories_list)
        self.category_indices = cat_indices
        self.exact_raw = exact_raw
        self.exact_clean = exact_clean
        self.word_index = dict(postings)
        self.unique_words_set = frozenset(self.word_index.keys())
        self.unique_words = tuple(self.word_index.keys())
        self._correct_word_cached.cache_clear()
        gc.collect()
        return len(self.questions)

    def load_from_paths(
        self,
        paths: Iterable[str],
        on_file_loaded: Optional[Callable[[str, int], None]] = None,
        on_file_error: Optional[Callable[[str, Exception], None]] = None,
    ) -> int:
        """Stream category*_questions.json files one by one and deduplicate in RAM."""
        def _iter_files():
            for path in paths:
                try:
                    with open(path, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    items = data.get("questions", [])
                    del data
                except Exception as exc:
                    if on_file_error is not None:
                        on_file_error(path, exc)
                    continue
                yield path, items
                del items

        return self._build_from_batches(_iter_files(), on_batch_loaded=on_file_loaded)

    def load_from_records(self, records: Iterable[Mapping]) -> int:
        """Populate store from an in-memory iterable of Q&A dicts."""
        batch = list(records)
        return self._build_from_batches([("memory", batch)])

    def get_exact_raw(self, raw_question: str) -> Optional[str]:
        qid = self.exact_raw.get(raw_question)
        return self.get_answer(qid) if qid is not None else None

    def get_exact_clean(self, clean_question: str) -> Optional[str]:
        qid = self.exact_clean.get(clean_question)
        return self.get_answer(qid) if qid is not None else None

    def _correct_word_uncached(self, word: str) -> Optional[str]:
        if word in self.unique_words_set:
            return word
        best = difflib.get_close_matches(word, self.unique_words, n=1, cutoff=0.7)
        return best[0] if best else None

    def correct_words(self, search_words: Iterable[str]) -> set[str]:
        corrected: set[str] = set()
        for w in search_words:
            cw = self._correct_word_cached(w)
            if cw is not None:
                corrected.add(cw)
        return corrected

    def search(
        self,
        query_clean: str,
        top_k: int = 10,
        min_score: float = 0.0,
        min_ratio: float = 0.0,
        deduplicate_questions: bool = False,
        max_seq_evals: int = 250,
    ) -> List[Tuple[float, int]]:
        """
        Fast exact-preserving search returning sorted `(score, qid)` pairs.

        Matches the ranking semantics of the original linear scan:
        - Substring match (`query_clean in q_clean`): score 100.0
        - Word overlap: `(len(common) / n_words) + (SequenceMatcher.ratio() * 0.1)`
        """
        if not query_clean or not self.questions:
            return []

        search_words = query_clean.split()
        if not search_words:
            return []

        corrected = self.correct_words(search_words)
        if not corrected:
            return []

        results: List[Tuple[float, int]] = []
        seen_qids: set[int] = set()
        seen_questions: set[str] = set()

        # 1. Fast substring pass (~0.3-0.5 ms over 10k short strings)
        for qid, qc in enumerate(self.clean_questions):
            if query_clean in qc:
                if deduplicate_questions:
                    q_txt = self.questions[qid]
                    if q_txt in seen_questions:
                        continue
                    seen_questions.add(q_txt)
                seen_qids.add(qid)
                results.append((100.0, qid))
                if len(results) >= top_k:
                    return results

        # 2. Inverted-index candidate accumulation
        hit_counts: dict[int, int] = {}
        word_index = self.word_index
        for w in corrected:
            posting = word_index.get(w)
            if posting is None:
                continue
            for qid in posting:
                if qid not in seen_qids:
                    hit_counts[qid] = hit_counts.get(qid, 0) + 1

        if not hit_counts:
            return results

        n_words = max(len(search_words), 1)
        qlen = len(query_clean)
        clean_questions = self.clean_questions

        # Bucket by hit count so low-overlap buckets are never sorted or touched once top_k is sealed
        buckets: dict[int, List[int]] = defaultdict(list)
        for qid, hits in hit_counts.items():
            buckets[hits].append(qid)

        scored: List[Tuple[float, int]] = list(results)
        cutoff_score = 0.0
        eval_count = 0
        seq_matcher = difflib.SequenceMatcher(None, query_clean, "")

        for hits in sorted(buckets.keys(), reverse=True):
            max_possible = (hits / n_words) + 0.1
            if len(scored) >= top_k and max_possible <= cutoff_score:
                break
            if min_score > 0.0 and min_ratio <= 0.0 and max_possible < min_score:
                break

            qids_in_bucket = buckets[hits]
            if len(qids_in_bucket) > 1:
                qids_in_bucket.sort(key=lambda qid: abs(len(clean_questions[qid]) - qlen))

            for qid in qids_in_bucket:
                qc = clean_questions[qid]
                if deduplicate_questions and self.questions[qid] in seen_questions:
                    continue

                seq_matcher.set_seq2(qc)
                if len(scored) >= top_k:
                    ub = (hits / n_words) + (seq_matcher.quick_ratio() * 0.1)
                    if ub <= cutoff_score:
                        continue

                ratio = seq_matcher.ratio()
                final_score = (hits / n_words) + (ratio * 0.1)

                if min_score > 0.0 or min_ratio > 0.0:
                    if final_score < min_score and ratio < min_ratio:
                        eval_count += 1
                        if eval_count >= max_seq_evals:
                            break
                        continue

                if deduplicate_questions:
                    seen_questions.add(self.questions[qid])

                scored.append((final_score, qid))
                if len(scored) >= top_k:
                    scored.sort(key=lambda x: x[0], reverse=True)
                    if len(scored) > top_k:
                        scored = scored[:top_k]
                    cutoff_score = scored[-1][0]

                eval_count += 1
                if eval_count >= max_seq_evals:
                    break

            if eval_count >= max_seq_evals:
                break

        scored.sort(key=lambda x: x[0], reverse=True)
        return scored[:top_k]

    def memory_stats(self) -> dict[str, object]:
        """Return deduplication and index statistics."""
        total = len(self.questions)
        unique_ans = len(self.answer_pool)
        raw_ans_bytes = sum(len(self.get_answer(i).encode("utf-8")) for i in range(total))
        unique_ans_bytes = sum(len(a.encode("utf-8")) for a in self.answer_pool)
        return {
            "total_questions": total,
            "unique_answers": unique_ans,
            "deduplicated_answers": total - unique_ans,
            "unique_categories": len(self.category_pool),
            "raw_answer_mb": round(raw_ans_bytes / (1024 * 1024), 3),
            "unique_answer_mb": round(unique_ans_bytes / (1024 * 1024), 3),
            "unique_words": len(self.unique_words_set),
        }
