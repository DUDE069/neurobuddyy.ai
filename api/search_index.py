"""
search_index.py - Startup Read-Only SQLite FTS5 Search & RAG Index for NeuroBuddyy.AI

Builds an ephemeral in-memory FTS5 (BM25) search index from the deduplicated
JSON knowledge base at startup (< 1 second, < 15 MB RAM, zero persistent SQLite
files on ephemeral hosts) and pairs it with rapidfuzz reranking on top candidates.
"""

from __future__ import annotations

import re
import sqlite3
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

import rapidfuzz


_STOPWORDS = frozenset({
    "a", "an", "and", "are", "as", "at", "be", "by", "can", "could", "do",
    "does", "for", "from", "how", "i", "if", "in", "is", "it", "me", "my",
    "of", "on", "or", "our", "should", "that", "the", "this", "to", "what",
    "when", "where", "which", "who", "why", "will", "with", "would", "you",
    "your",
})


def normalize_question(text: str) -> str:
    cleaned = re.sub(r"[^\w\s]", " ", (text or "").lower())
    return re.sub(r"\s+", " ", cleaned).strip()


class MedicalKnowledgeIndex:
    """Thread-safe in-memory SQLite FTS5 + rapidfuzz reranker."""

    def __init__(self, questions: Optional[List[Dict[str, Any]]] = None) -> None:
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(":memory:", check_same_thread=False)
        self._conn.execute(
            "CREATE VIRTUAL TABLE qa_fts USING fts5("
            "question, answer, clean_q, tokenize='porter unicode61')"
        )
        self._records: Dict[int, Dict[str, Any]] = {}
        self._exact_lookup: Dict[str, Dict[str, Any]] = {}
        self.unique_words_set: set = set()
        self.unique_words: List[str] = []
        self.total_indexed: int = 0
        self.build_seconds: float = 0.0

        if questions:
            self.rebuild(questions)

    def close(self) -> None:
        with self._lock:
            try:
                self._conn.close()
            except Exception:
                pass

    def rebuild(self, questions: List[Dict[str, Any]]) -> None:
        t0 = time.perf_counter()
        with self._lock:
            self._conn.execute("DELETE FROM qa_fts")
            self._records.clear()
            self._exact_lookup.clear()
            vocab: set = set()

            rows_to_insert: List[Tuple[int, str, str, str]] = []
            seen_norm: set = set()
            doc_id = 1

            for item in questions or []:
                if not isinstance(item, dict):
                    continue
                q_text = str(item.get("question") or "").strip()
                a_text = str(item.get("answer") or "").strip()
                if not q_text or not a_text:
                    continue
                norm_q = normalize_question(q_text)
                if not norm_q or norm_q in seen_norm:
                    continue
                seen_norm.add(norm_q)

                words = [w for w in norm_q.split() if w]
                vocab.update(words)

                record = {
                    "id": doc_id,
                    "question": q_text,
                    "answer": a_text,
                    "clean_q": norm_q,
                }
                self._records[doc_id] = record
                self._exact_lookup[norm_q] = record
                rows_to_insert.append((doc_id, q_text, a_text, norm_q))
                doc_id += 1

            self._conn.executemany(
                "INSERT INTO qa_fts(rowid, question, answer, clean_q) VALUES (?, ?, ?, ?)",
                rows_to_insert,
            )
            self._conn.commit()
            self.unique_words_set = vocab
            self.unique_words = sorted(vocab)
            self.total_indexed = len(self._records)
            self.build_seconds = round(time.perf_counter() - t0, 4)

    def _correct_query_tokens(self, raw_text: str) -> List[str]:
        norm = normalize_question(raw_text)
        raw_tokens = [t for t in norm.split() if len(t) >= 2 and t.isalnum()]
        if not raw_tokens:
            return []

        content_tokens = [t for t in raw_tokens if t not in _STOPWORDS] or raw_tokens
        corrected: List[str] = []
        seen: set = set()

        for tok in content_tokens[:12]:
            chosen = tok
            if tok not in self.unique_words_set and len(tok) >= 4 and self.unique_words:
                match = rapidfuzz.process.extractOne(
                    tok,
                    self.unique_words,
                    scorer=rapidfuzz.distance.Levenshtein.normalized_similarity,
                    score_cutoff=0.72,
                )
                if match:
                    chosen = match[0]
            if chosen not in seen:
                seen.add(chosen)
                corrected.append(chosen)

        return corrected

    @staticmethod
    def _build_fts_expr(tokens: List[str], operator: str = "OR") -> str:
        safe_terms = [f'"{re.sub(r"[^0-9a-zA-Z_]", "", tok)}"' for tok in tokens if tok]
        safe_terms = [t for t in safe_terms if t != '""']
        if not safe_terms:
            return ""
        return f" {operator} ".join(safe_terms)

    def _query_bm25_rowids(self, fts_expr: str, limit: int) -> List[Tuple[int, float]]:
        if not fts_expr:
            return []
        try:
            cur = self._conn.execute(
                "SELECT rowid, bm25(qa_fts, 4.0, 1.0, 2.0) AS rank "
                "FROM qa_fts WHERE qa_fts MATCH ? ORDER BY rank LIMIT ?",
                (fts_expr, limit),
            )
            return [(int(r[0]), float(r[1])) for r in cur.fetchall()]
        except sqlite3.Error:
            return []

    def search(
        self,
        query_text: str,
        limit: int = 10,
        min_score: float = 0.0,
    ) -> List[Dict[str, Any]]:
        norm_q = normalize_question(query_text)
        if not norm_q or self.total_indexed == 0:
            return []

        exact = self._exact_lookup.get(norm_q)
        tokens = self._correct_query_tokens(norm_q)
        corrected_norm = " ".join(tokens) if tokens else norm_q

        pool_ids: Dict[int, float] = {}
        with self._lock:
            candidate_cap = max(25, limit * 4)
            if 1 < len(tokens) <= 4:
                for rid, bm in self._query_bm25_rowids(self._build_fts_expr(tokens, "AND"), candidate_cap):
                    pool_ids[rid] = bm
            if tokens:
                for rid, bm in self._query_bm25_rowids(self._build_fts_expr(tokens, "OR"), candidate_cap):
                    if rid not in pool_ids:
                        pool_ids[rid] = bm

        ranked: List[Dict[str, Any]] = []
        seen_questions: set = set()

        if exact:
            seen_questions.add(exact["clean_q"])
            ranked.append({
                "question": exact["question"],
                "answer": exact["answer"],
                "score": 100.0,
                "match_type": "exact",
            })

        tok_set = set(tokens)
        scored_candidates: List[Tuple[float, Dict[str, Any]]] = []
        for rid, bm in pool_ids.items():
            rec = self._records.get(rid)
            if not rec or rec["clean_q"] in seen_questions:
                continue

            q_clean = rec["clean_q"]
            fuzzy_set = rapidfuzz.fuzz.token_set_ratio(norm_q, q_clean)
            fuzzy_corr = rapidfuzz.fuzz.token_set_ratio(corrected_norm, q_clean) if corrected_norm != norm_q else fuzzy_set
            best_fuzzy = max(fuzzy_set, fuzzy_corr)

            q_words = set(q_clean.split())
            overlap_ratio = (len(tok_set & q_words) / len(tok_set)) * 100.0 if tok_set else 0.0
            substring_bonus = 12.0 if (norm_q in q_clean or corrected_norm in q_clean) else 0.0
            bm25_boost = min(8.0, max(0.0, -bm)) * 0.6

            combined = min(99.5, (best_fuzzy * 0.55) + (overlap_ratio * 0.45) + substring_bonus + bm25_boost)
            if combined >= min_score:
                scored_candidates.append((combined, rec))

        scored_candidates.sort(key=lambda pair: pair[0], reverse=True)
        for combined, rec in scored_candidates:
            if rec["clean_q"] in seen_questions:
                continue
            seen_questions.add(rec["clean_q"])
            ranked.append({
                "question": rec["question"],
                "answer": rec["answer"],
                "score": round(combined, 2),
                "match_type": "fts5_bm25",
            })
            if len(ranked) >= limit:
                break

        return ranked[:limit]

    def find_best_answer(self, query_text: str, min_confidence: float = 68.0) -> Optional[Dict[str, Any]]:
        results = self.search(query_text, limit=5, min_score=min_confidence)
        return results[0] if results else None

    def suggest_questions(self, query_text: str, limit: int = 10, min_score: float = 25.0) -> List[str]:
        results = self.search(query_text, limit=limit, min_score=min_score)
        return [item["question"] for item in results]

    def get_rag_snippets(self, query_text: str, limit: int = 3, min_score: float = 35.0) -> List[Dict[str, str]]:
        results = self.search(query_text, limit=limit, min_score=min_score)
        return [{"question": r["question"], "answer": r["answer"]} for r in results]
