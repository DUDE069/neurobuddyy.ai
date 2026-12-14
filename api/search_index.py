"""
search_index.py - Startup Read-Only SQLite FTS5 Search & RAG Index for NeuroBuddyy.AI

Builds an ephemeral in-memory FTS5 (BM25) search index from the deduplicated
JSON knowledge base at startup (< 1 second, < 15 MB RAM, zero persistent SQLite
files on ephemeral hosts), pairs it with rapidfuzz reranking + strict FAQ
relevance gating, and provides follow-up context helpers.
"""

from __future__ import annotations

from collections.abc import Mapping
import re
import sqlite3
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

import rapidfuzz


# Functional stopwords stripped during FTS5 matching.
# Temporal/prognosis cues ('tomorrow', 'away', 'persist', 'worse', 'long', etc.)
# are intentionally retained so vague follow-ups do not falsely match unrelated FAQs.
_STOPWORDS = frozenset({
    "a", "an", "and", "are", "as", "at", "be", "by", "can", "could", "did", "do",
    "does", "for", "from", "had", "has", "have", "how", "i", "if", "in", "is",
    "it", "me", "my", "no", "not", "of", "on", "or", "our", "should", "that",
    "the", "this", "to", "was", "were", "what", "when", "where", "which", "who",
    "why", "will", "with", "would", "you", "your", "please", "tell", "explain",
    "still", "any", "some", "there", "doesn", "doesnt", "dont", "cant", "wont",
})

_FOLLOWUP_RE = re.compile(
    r"\b("
    r"it|this|that|they|them|the pain|the symptom|the symptoms|"
    r"doesn['’]?t go away|does not go away|not going away|still there|still hurts?|"
    r"by tomorrow|tomorrow|getting worse|worsens?|persists?|how long|what if|"
    r"should i worry|is it serious|what should i do|what can i do|what about|based on"
    r")\b",
    re.IGNORECASE,
)

_PERSONALIZED_RE = re.compile(
    r"\b("
    r"my (?:recent )?score|neuroscore|neuro score|my vitals|my readings?|"
    r"my heart rate|my bpm|my pulse|my temp(?:erature)?|based on my|"
    r"my history|my health data|my assessment|my results?"
    r")\b",
    re.IGNORECASE,
)


def normalize_target_lang(forced_lang: Optional[str], detected_mode: Optional[str] = None) -> str:
    """Normalizes UI/API language codes like 'as-IN' or 'asm_Beng' to 'as', 'hi', or 'en'."""
    norm = (forced_lang or "").strip().lower().replace("-", "_")
    if norm in ("as", "asm", "as_in", "asm_beng", "axomish", "assamese"):
        return "as"
    if norm in ("hi", "hin", "hi_in", "hin_deva", "hinglish", "hindi"):
        return "hi"
    if norm in ("en", "eng", "en_in", "en_us", "eng_latn", "english"):
        return "en"

    if detected_mode in ("axomish", "asm_Beng"):
        return "as"
    if detected_mode in ("hinglish", "hin_Deva"):
        return "hi"
    return "en"


def normalize_question(text: str) -> str:
    s = (text or "").lower().replace("\u2019", "'").replace("\u2018", "'")
    s = re.sub(r"\bdoesn'?t\b", "does not", s)
    s = re.sub(r"\bdon'?t\b", "do not", s)
    s = re.sub(r"\bcan'?t\b", "can not", s)
    s = re.sub(r"\bwon'?t\b", "will not", s)
    cleaned = re.sub(r"[^\w\s\u0900-\u097F\u0980-\u09FF]", " ", s)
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
                if not isinstance(item, Mapping):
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

    @staticmethod
    def _raw_content_tokens(raw_text: str) -> List[str]:
        norm = normalize_question(raw_text)
        return [t for t in norm.split() if len(t) >= 2 and t.isalnum() and t not in _STOPWORDS]

    def _correct_query_tokens(self, raw_text: str) -> List[str]:
        norm = normalize_question(raw_text)
        raw_tokens = [t for t in norm.split() if len(t) >= 2 and t.isalnum()]
        if not raw_tokens:
            return []

        content_tokens = [t for t in raw_tokens if t not in _STOPWORDS]
        if not content_tokens:
            return []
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
        active_symptom: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        norm_q = normalize_question(query_text)
        if not norm_q or self.total_indexed == 0:
            return []

        exact = self._exact_lookup.get(norm_q)
        raw_content = self._raw_content_tokens(norm_q)
        tokens = self._correct_query_tokens(norm_q)
        if not tokens and not exact:
            return []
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

        active_tokens: List[str] = []
        if active_symptom:
            active_tokens = [
                t for t in re.findall(r"[a-z0-9]+", active_symptom.lower())
                if len(t) >= 3 and t not in _STOPWORDS
            ]

        strict_faq_gate = min_score >= 68.0
        tok_set = set(tokens)
        scored_candidates: List[Tuple[float, Dict[str, Any]]] = []

        for rid, bm in pool_ids.items():
            rec = self._records.get(rid)
            if not rec or rec["clean_q"] in seen_questions:
                continue

            q_clean = rec["clean_q"]

            # When answering a follow-up with an active symptom, reject unrelated conditions
            if active_symptom:
                sym_lower = active_symptom.lower()
                has_sym = any(tok in q_clean for tok in active_tokens) or (
                    rapidfuzz.fuzz.partial_ratio(sym_lower, q_clean) >= 82.0
                )
                if not has_sym:
                    continue

            q_words = set(q_clean.split())
            q_content = [w for w in q_clean.split() if w not in _STOPWORDS and len(w) >= 2]

            if strict_faq_gate:
                if not q_content or not raw_content:
                    continue
                raw_overlap = sum(
                    1 for ut in raw_content
                    if any(ut == qt or (len(ut) >= 4 and len(qt) >= 4 and ut[:4] == qt[:4]) for qt in q_content)
                )
                if raw_overlap == 0:
                    continue
                q_cov = raw_overlap / max(1, len(q_content))
                u_cov = raw_overlap / max(1, len(raw_content))
                if len(raw_content) >= 2 and raw_overlap < 2 and not (q_cov >= 0.5 and u_cov >= 0.5):
                    continue
                if len(raw_content) == 1 and (u_cov < 1.0 or q_cov < 0.33):
                    continue

                t_sort = rapidfuzz.fuzz.token_sort_ratio(norm_q, q_clean)
                t_set = rapidfuzz.fuzz.token_set_ratio(norm_q, q_clean)
                combined = min(99.5, (0.50 * t_sort) + (0.50 * t_set * min(1.0, (q_cov + u_cov) / 1.35)))
            else:
                fuzzy_set = rapidfuzz.fuzz.token_set_ratio(norm_q, q_clean)
                fuzzy_corr = rapidfuzz.fuzz.token_set_ratio(corrected_norm, q_clean) if corrected_norm != norm_q else fuzzy_set
                best_fuzzy = max(fuzzy_set, fuzzy_corr)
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

    def find_best_answer(
        self,
        query_text: str,
        min_confidence: float = 68.0,
        active_symptom: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        results = self.search(
            query_text,
            limit=5,
            min_score=min_confidence,
            active_symptom=active_symptom,
        )
        return results[0] if results else None

    def suggest_questions(self, query_text: str, limit: int = 10, min_score: float = 25.0) -> List[str]:
        results = self.search(query_text, limit=limit, min_score=min_score)
        return [item["question"] for item in results]

    def get_rag_snippets(self, query_text: str, limit: int = 3, min_score: float = 35.0) -> List[Dict[str, str]]:
        results = self.search(query_text, limit=limit, min_score=min_score)
        return [{"question": r["question"], "answer": r["answer"]} for r in results]


def extract_active_symptom_from_history(
    history: Any,
    extract_symptom_fn: Callable[[str], Tuple[Optional[str], Optional[str]]],
    extract_keywords_fn: Optional[Callable[[str], List[str]]] = None,
) -> Tuple[Optional[str], Optional[str]]:
    """
    Scans recent user turns in `history` (most recent first) to find the active symptom.
    Returns (symptom_key, symptom_phrase).
    """
    if not isinstance(history, list) or not history:
        return None, None

    for item in reversed(history):
        if isinstance(item, dict):
            role = str(item.get("role") or item.get("sender") or "user").strip().lower()
            if role not in ("user", "patient", "human", ""):
                continue
            msg = str(item.get("text") or item.get("content") or "").strip()
        elif isinstance(item, str):
            msg = item.strip()
        else:
            continue

        if not msg:
            continue

        key, phrase = extract_symptom_fn(msg)
        if key:
            return key, phrase or key.replace("_", " ")

        if extract_keywords_fn is not None:
            kws = extract_keywords_fn(msg)
            for kw in kws:
                k2, p2 = extract_symptom_fn(kw)
                if k2:
                    return k2, p2 or kw
            if kws:
                return None, kws[0]

    return None, None


def is_vague_followup_query(text: str, current_symptom_key: Optional[str]) -> bool:
    """Returns True if `text` is a follow-up question referencing prior context without naming a new symptom."""
    if not text or current_symptom_key:
        return False
    return bool(_FOLLOWUP_RE.search(text)) and len(text.split()) <= 30


def is_personalized_query(text: str, neuroscore: Any = None, vitals: Any = None) -> bool:
    """Returns True if the user asks a personalized question about their NeuroScore, vitals, or history."""
    if not text:
        return False
    if _PERSONALIZED_RE.search(text):
        return True
    lower = text.lower()
    if neuroscore and re.search(r"\b(score|assessment|result|neuroscore)\b", lower):
        return True
    if vitals and re.search(r"\b(vitals?|bpm|pulse|heart rate|temp|temperature|humidity|reading)\b", lower):
        return True
    return False


def build_health_context_note(neuroscore: Any, vitals: Any) -> str:
    """Builds a concise, non-fabricated summary note of linked NeuroScore & live vitals."""
    lines: List[str] = []

    if isinstance(neuroscore, dict) and neuroscore:
        score = neuroscore.get("total_score") if neuroscore.get("total_score") is not None else neuroscore.get("score")
        category = neuroscore.get("category", "")
        if score is not None or category:
            score_str = f"{score}/100" if score is not None else "recorded"
            cat_str = f" ({category})" if category else ""
            lines.append(f"- **Linked NeuroScore:** {score_str}{cat_str}")
        flags = neuroscore.get("risk_flags") or []
        if flags:
            lines.append(f"- **NeuroScore Risk Notes:** {'; '.join(str(f) for f in flags[:2])}")

    if isinstance(vitals, dict) and vitals:
        parts: List[str] = []
        bpm = vitals.get("bpm")
        finger = vitals.get("finger", True)
        temp_c = vitals.get("tempC")
        humidity = vitals.get("humidity")
        if bpm is not None:
            parts.append(f"Pulse: {bpm} BPM" if finger else "Pulse: sensor off finger")
        if temp_c is not None:
            parts.append(f"Temp: {temp_c}°C")
        if humidity is not None:
            parts.append(f"Humidity: {humidity}%")
        if parts:
            lines.append(f"- **Linked Live Vitals:** {' | '.join(parts)}")

        alerts: List[str] = []
        if isinstance(temp_c, (int, float)) and temp_c >= 38.0:
            alerts.append(f"elevated temperature ({temp_c}°C)")
        if finger and isinstance(bpm, (int, float)) and bpm > 0:
            if bpm > 120:
                alerts.append(f"elevated pulse ({bpm} BPM)")
            elif bpm < 50:
                alerts.append(f"low pulse ({bpm} BPM)")
        if alerts:
            lines.append(f"- **Vitals Note:** Observed {', '.join(alerts)} — monitor closely or consult a doctor if symptomatic.")

    if not lines:
        return ""
    return "**Your Linked Health Context:**\n" + "\n".join(lines)


def build_targeted_followup_response(
    active_symptom_phrase: Optional[str],
    neuroscore: Any = None,
    vitals: Any = None,
) -> Tuple[str, str, str]:
    """
    Builds a targeted follow-up response referencing the active symptom instead of pasting
    an unrelated static FAQ entry. Returns (response_en, triage_level, label).
    """
    if active_symptom_phrase:
        base = (
            f"Regarding your **{active_symptom_phrase}**: if it does not improve by tomorrow, "
            f"steadily worsens, or lasts more than 48–72 hours, please consult a doctor for evaluation. "
            f"Seek immediate emergency care (**108**) if you develop sudden severe worsening, high fever, "
            f"stiff neck, confusion, vision changes, difficulty speaking, or one-sided weakness. "
            f"Could you share how severe your {active_symptom_phrase} is (1–10) and whether you have any other symptoms?"
        )
        return base, "moderate", "Consult a Doctor"

    base = (
        "Could you clarify which symptom you are referring to (for example, headache, fever, dizziness, or pain) "
        "and how long it has been present? Sharing the exact symptom will help me provide safe, relevant guidance."
    )
    if neuroscore or vitals:
        base = "I see your linked health metrics below. " + base
    return base, "unknown", "Follow-Up Needed"
