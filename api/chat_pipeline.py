"""
chat_pipeline.py - Shared lightweight FTS5 FAQ retrieval, follow-up context resolution,
and linked NeuroScore/Vitals formatting helpers for api/index.py and backend/app.py.
"""

import re
import sqlite3
import threading
from typing import Any, Callable, Dict, List, Optional, Tuple

from rapidfuzz import fuzz

# Functional stopwords stripped during FTS5 matching.
# Temporal/prognosis cues ('tomorrow', 'away', 'persist', 'worse', 'long', etc.)
# are intentionally retained so vague follow-ups do not falsely match unrelated FAQs.
_FAQ_STOPWORDS = frozenset([
    "what", "if", "it", "is", "are", "was", "were", "the", "a", "an", "to", "of",
    "in", "on", "for", "and", "or", "by", "from", "with", "my", "me", "i", "you",
    "your", "this", "that", "they", "them", "do", "does", "did", "not", "no",
    "will", "would", "can", "could", "should", "may", "might", "have", "has", "had",
    "how", "when", "why", "where", "who", "which", "any", "some", "there", "please",
    "tell", "explain", "get", "getting", "feel", "feeling", "still", "more", "about",
    "just", "very", "really", "doesnt", "doesn", "dont", "cant", "wont", "isnt", "arent",
])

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


class FAQSearchIndex:
    """
    Lightweight SQLite FTS5 index over FAQ questions (stores idx + question only,
    referencing the existing in-memory questions list to minimize RAM usage).
    """

    def __init__(self, questions: List[Dict[str, Any]]) -> None:
        self._questions = questions
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(":memory:", check_same_thread=False)
        self._conn.execute(
            "CREATE VIRTUAL TABLE faq_fts USING fts5(idx UNINDEXED, question, tokenize='porter unicode61')"
        )
        rows = [
            (i, str(q.get("question", "")))
            for i, q in enumerate(questions)
            if q.get("question")
        ]
        if rows:
            self._conn.executemany("INSERT INTO faq_fts(idx, question) VALUES (?, ?)", rows)
            self._conn.commit()

    @staticmethod
    def _clean_text(text: str) -> str:
        s = (text or "").lower().strip()
        s = s.replace("\u2019", "'").replace("\u2018", "'")
        s = re.sub(r"\bdoesn'?t\b", "does not", s)
        s = re.sub(r"\bdon'?t\b", "do not", s)
        s = re.sub(r"\bcan'?t\b", "can not", s)
        s = re.sub(r"\bwon'?t\b", "will not", s)
        s = re.sub(r"[^\w\s]", " ", s)
        return re.sub(r"\s+", " ", s).strip()

    @classmethod
    def _content_tokens(cls, clean_text: str) -> List[str]:
        return [
            tok for tok in clean_text.split()
            if tok not in _FAQ_STOPWORDS and len(tok) >= 2
        ]

    def search(
        self,
        query_text: str,
        active_symptom: Optional[str] = None,
        min_score: float = 70.0,
    ) -> Optional[Dict[str, Any]]:
        """
        Searches FAQ questions via FTS5 BM25 + RapidFuzz relevance scoring.
        Returns None if relevance falls below `min_score` (prevents unrelated FAQ matches).
        """
        clean_query = self._clean_text(query_text)
        if not clean_query:
            return None

        content_tokens = self._content_tokens(clean_query)
        if not content_tokens:
            return None

        fts_terms = [
            f'"{tok}"*' if len(tok) >= 4 else f'"{tok}"'
            for tok in content_tokens[:10]
            if tok.isalnum()
        ]
        if not fts_terms:
            return None

        fts_expr = " OR ".join(fts_terms)

        try:
            with self._lock:
                cur = self._conn.execute(
                    "SELECT idx, question FROM faq_fts WHERE faq_fts MATCH ? ORDER BY bm25(faq_fts) LIMIT 30",
                    (fts_expr,),
                )
                candidates = cur.fetchall()
        except sqlite3.OperationalError:
            candidates = []

        if not candidates:
            return None

        active_tokens: List[str] = []
        if active_symptom:
            active_tokens = [
                t for t in re.findall(r"[a-z0-9]+", active_symptom.lower())
                if len(t) >= 3 and t not in _FAQ_STOPWORDS
            ]

        best_hit: Optional[Dict[str, Any]] = None
        best_score = 0.0

        for idx, q_text in candidates:
            q_clean = self._clean_text(q_text)
            if not q_clean:
                continue

            if q_clean == clean_query:
                orig = self._questions[idx]
                return {
                    "question": orig.get("question", q_text),
                    "answer": orig.get("answer", ""),
                    "score": 100.0,
                }

            # If a follow-up active symptom is present, reject FAQs about unrelated conditions
            if active_symptom:
                sym_lower = active_symptom.lower()
                has_sym = any(tok in q_clean for tok in active_tokens) or (
                    fuzz.partial_ratio(sym_lower, q_clean) >= 82.0
                )
                if not has_sym:
                    continue

            q_content = self._content_tokens(q_clean)
            if not q_content:
                continue

            # Count exact or 4-char prefix stem overlap between query and question content tokens
            overlap_count = 0
            for ut in content_tokens:
                if any(
                    ut == qt or (len(ut) >= 4 and len(qt) >= 4 and (ut[:4] == qt[:4]))
                    for qt in q_content
                ):
                    overlap_count += 1

            if overlap_count == 0:
                continue

            q_cov = overlap_count / max(1, len(q_content))
            u_cov = overlap_count / max(1, len(content_tokens))

            t_sort = fuzz.token_sort_ratio(clean_query, q_clean)
            t_set = fuzz.token_set_ratio(clean_query, q_clean)
            relevance = (0.50 * t_sort) + (0.50 * t_set * min(1.0, (q_cov + u_cov) / 1.35))

            if len(content_tokens) >= 2:
                if overlap_count < 2 and not (q_cov >= 0.5 and u_cov >= 0.5):
                    continue
                if relevance < min_score:
                    continue
            else:
                if u_cov < 1.0 or q_cov < 0.33 or t_set < 85.0 or relevance < 60.0:
                    continue

            if relevance > best_score:
                best_score = relevance
                orig = self._questions[idx]
                best_hit = {
                    "question": orig.get("question", q_text),
                    "answer": orig.get("answer", ""),
                    "score": round(relevance, 2),
                }

        return best_hit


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
        score = neuroscore.get("score") if neuroscore.get("score") is not None else neuroscore.get("total_score")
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
