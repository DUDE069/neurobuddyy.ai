"""Hybrid MiniSearch (BM25 + Prefix) + SymSpell Edit-Distance + Hinglish/Assamese Q&A Ranker.

Backed by ``services.qa_store.QAStore`` so answer and category strings are stored
only once in deduplicated pools (zero duplicate answer strings in RAM) while
delivering sub-25 ms p95 suggestion latency across 5,500+ to 10,600+ clinical Q&As.
"""

from __future__ import annotations

from bisect import bisect_left
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
import math
import re
import sys
import time
from typing import Any

try:
    from rapidfuzz.distance import DamerauLevenshtein as _RF_DL
except Exception:  # pragma: no cover - optional C speedup
    _RF_DL = None

from services.qa_store import QAStore


STOPWORDS = frozenset({
    "a", "an", "and", "are", "as", "at", "be", "by", "can", "could", "did",
    "do", "does", "for", "from", "get", "had", "has", "have", "how", "i",
    "if", "in", "into", "is", "it", "its", "me", "my", "of", "on", "or",
    "our", "should", "so", "than", "that", "the", "their", "them", "then",
    "there", "these", "they", "this", "to", "us", "was", "we", "were",
    "what", "whats", "when", "where", "which", "who", "why", "will", "with",
    "would", "you", "your",
    # Common Hinglish / Assamese-Roman conversational function words (never fuzzy-corrected)
    "acha", "accha", "achha", "ase", "ashey", "aur", "aru", "baad", "bahut",
    "bhal", "bhai", "bhi", "bohut", "de", "du", "ek", "gaya", "gayi", "gaye",
    "hai", "hain", "ho", "hota", "hoti", "hu", "hume", "ja", "ka", "kab",
    "kaise", "kar", "kare", "karna", "karne", "karu", "ke", "ki", "ko",
    "koru", "kuch", "kya", "kyu", "lag", "laga", "lagise", "lak", "liye",
    "me", "mein", "mera", "meri", "mere", "moi", "mor", "mujhe", "mur",
    "nahi", "nai", "ne", "nhi", "nohoi", "nuhua", "or", "pa", "pad", "papa",
    "par", "pe", "phir", "raha", "rahe", "rahi", "rehta", "rha", "sa", "se",
    "theek", "thik", "thoda", "to", "tumi", "uski", "uthi", "wala", "wale",
    "wali", "ya",
})

# Multi-word phrases mapped to canonical clinical English tokens
PHRASE_SYNONYMS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("sar dard", ("headache",)),
    ("sir dard", ("headache",)),
    ("sir mein dard", ("headache",)),
    ("sar mein dard", ("headache",)),
    ("mathe mein dard", ("headache",)),
    ("mur bikhai", ("headache",)),
    ("mur bikh", ("headache",)),
    ("muror bikh", ("headache",)),
    ("muh tedha", ("face", "droop", "stroke")),
    ("chehra tedha", ("face", "droop", "stroke")),
    ("haath kaamp", ("hand", "shaking", "tremor")),
    ("haath kamp", ("hand", "shaking", "tremor")),
    ("seene mein dard", ("chest", "pain")),
    ("seena dard", ("chest", "pain")),
    ("chhati dard", ("chest", "pain")),
    ("saans phool", ("breathlessness", "breathing")),
    ("saans nahi", ("breathing", "difficulty")),
    ("dam ghut", ("breathlessness", "breathing")),
    ("bp high", ("high", "blood", "pressure", "hypertension")),
    ("high bp", ("high", "blood", "pressure", "hypertension")),
    ("bp badh", ("high", "blood", "pressure", "hypertension")),
    ("low bp", ("low", "blood", "pressure", "hypotension")),
    ("sugar low", ("low", "blood", "sugar", "hypoglycemia")),
    ("low sugar", ("low", "blood", "sugar", "hypoglycemia")),
    ("sugar gir", ("low", "blood", "sugar", "hypoglycemia")),
    ("matha ghurai", ("dizziness", "vertigo")),
    ("sar ghum", ("dizziness", "vertigo")),
    ("room ghum", ("vertigo", "spinning", "dizziness")),
    ("jor lagise", ("fever",)),
    ("jor uthi", ("fever",)),
    ("gardan akdan", ("stiff", "neck", "meningitis")),
    ("gardan mein dard", ("neck", "pain", "stiff")),
    ("pet dard", ("stomach", "abdominal", "pain")),
    ("jee machla", ("nausea", "vomiting")),
    ("pair sunn", ("numbness", "leg")),
    ("haath sunn", ("numbness", "hand")),
    ("mujhe acha nahi lag raha", ("unwell",)),
    ("mujhe acha nhi lak raha", ("unwell",)),
    ("mujhe acha nhi lag raha", ("unwell",)),
    ("acha nahi lag raha", ("unwell",)),
    ("acha nhi lak raha", ("unwell",)),
    ("tabiyat kharab", ("unwell",)),
    ("man theek nahi", ("unwell",)),
    ("man thik nahi", ("unwell",)),
    ("not feeling well", ("unwell",)),
    ("feeling unwell", ("unwell",)),
    ("mor bhal laga nai", ("unwell",)),
    ("gaa bhal laga nai", ("unwell",)),
    ("gaa bhal loga nai", ("unwell",)),
    ("bhal lagua nai", ("unwell",)),
    ("shorir bhal nai", ("unwell",)),
)

_PHRASE_DICT: dict[str, tuple[str, ...]] = dict(PHRASE_SYNONYMS)
_PHRASE_REGEX: re.Pattern[str] = re.compile(
    "|".join(re.escape(p) for p, _ in sorted(PHRASE_SYNONYMS, key=lambda kv: len(kv[0]), reverse=True))
)

# Bidirectional single-token clinical & Hinglish/Assamese-Roman equivalence
TOKEN_SYNONYMS: dict[str, tuple[str, ...]] = {
    "bukhar": ("fever",),
    "bukhaar": ("fever",),
    "jor": ("fever",),
    "jwor": ("fever",),
    "jur": ("fever",),
    "taap": ("fever",),
    "fever": ("bukhar", "jor"),
    "sirdard": ("headache",),
    "headache": ("sirdard",),
    "migrane": ("migraine",),
    "migren": ("migraine",),
    "chakkar": ("dizziness", "vertigo"),
    "chakkr": ("dizziness", "vertigo"),
    "dizziness": ("chakkar", "vertigo"),
    "vertigo": ("chakkar", "dizziness"),
    "lakwa": ("stroke", "paralysis"),
    "stroke": ("lakwa",),
    "mirgi": ("seizure", "epilepsy"),
    "daura": ("seizure", "epilepsy"),
    "daure": ("seizure", "epilepsy"),
    "fits": ("seizure",),
    "fit": ("seizure",),
    "seizure": ("mirgi", "epilepsy"),
    "epilepsy": ("mirgi", "seizure"),
    "jhunjhuni": ("tingling", "numbness"),
    "sunn": ("numbness", "tingling"),
    "sunnpan": ("numbness", "tingling"),
    "tingling": ("jhunjhuni", "numbness"),
    "numbness": ("sunn", "jhunjhuni"),
    "behosh": ("fainting", "unconscious", "syncope"),
    "behoshi": ("fainting", "unconscious", "syncope"),
    "fainting": ("behosh", "syncope"),
    "syncope": ("fainting", "behosh"),
    "ulti": ("vomiting", "nausea"),
    "vomting": ("vomiting",),
    "vomiting": ("ulti", "nausea"),
    "kaamp": ("shaking", "tremor"),
    "kaampna": ("shaking", "tremor"),
    "kamp": ("shaking", "tremor"),
    "kampti": ("shaking", "tremor"),
    "shaking": ("tremor", "kaamp"),
    "tremor": ("shaking", "kaamp"),
    "tedha": ("droop", "crooked", "stroke"),
    "droop": ("drooping", "tedha"),
    "drooping": ("droop", "tedha"),
    "aankh": ("eye", "vision"),
    "ankh": ("eye", "vision"),
    "dhundla": ("blurred", "vision"),
    "nazar": ("vision",),
    "seena": ("chest",),
    "seene": ("chest",),
    "chhati": ("chest",),
    "saans": ("breathing", "breathlessness"),
    "gardan": ("neck",),
    "haath": ("hand", "arm"),
    "pair": ("leg", "foot"),
    "muh": ("face", "mouth"),
    "chehra": ("face",),
    "khansi": ("cough",),
    "khasi": ("cough",),
    "thakan": ("fatigue", "weakness"),
    "kamzori": ("weakness",),
    "bp": ("blood", "pressure", "hypertension"),
    "sugar": ("blood", "sugar", "glucose", "diabetes"),
    "diabetes": ("sugar",),
    "pain": ("dard", "ache"),
    "dard": ("pain", "ache"),
    "bikhai": ("pain", "ache"),
    "bikh": ("pain", "ache"),
}

EMERGENCY_TERMS = frozenset({
    "108", "stroke", "lakwa", "seizure", "mirgi", "unconscious", "behosh",
    "chest", "thunderclap", "stiff", "meningitis", "fainting", "emergency",
    "droop", "drooping", "tedha", "paralysis", "bleeding",
})

GREETING_EXCLUSIONS = frozenset({
    "fever", "bukhar", "jor", "headache", "head", "pain", "dard", "seizure",
    "mirgi", "stroke", "lakwa", "bleed", "dizziness", "chakkar", "chest",
    "cough", "nausea", "vomit", "ulti", "emergency", "migraine", "sugar",
    "bp", "behosh", "tedha", "kaamp", "saans",
})


def clean_text(text: str) -> str:
    """Normalize text for matching: lowercase, strip punctuation (preserving Indic matras), collapse spaces."""
    cleaned = re.sub(r"[^\w\s\u0900-\u097F\u0980-\u09FF]", " ", (text or "").lower())
    return re.sub(r"\s+", " ", cleaned).strip()


def collapse_elongations(token: str) -> str:
    """Collapse 3+ repeated consecutive characters (e.g., 'joooor' -> 'joor')."""
    return re.sub(r"(.)\1{2,}", r"\1\1", token)


def damerau_levenshtein(a: str, b: str, max_dist: int = 2) -> int:
    """Fast bounded Damerau-Levenshtein distance with early cutoff."""
    la, lb = len(a), len(b)
    if abs(la - lb) > max_dist:
        return max_dist + 1
    if a == b:
        return 0
    if la == 0:
        return lb
    if lb == 0:
        return la

    if _RF_DL is not None:
        return int(_RF_DL.distance(a, b, score_cutoff=max_dist))

    prev2 = list(range(lb + 1))
    prev1 = list(range(lb + 1))
    curr = [0] * (lb + 1)

    for i in range(1, la + 1):
        curr[0] = i
        ca = a[i - 1]
        row_min = i
        for j in range(1, lb + 1):
            cb = b[j - 1]
            cost = 0 if ca == cb else 1
            val = min(
                prev1[j] + 1,
                curr[j - 1] + 1,
                prev1[j - 1] + cost,
            )
            if i > 1 and j > 1 and ca == b[j - 2] and a[i - 2] == cb:
                val = min(val, prev2[j - 2] + 1)
            curr[j] = val
            if val < row_min:
                row_min = val
        if row_min > max_dist:
            return max_dist + 1
        prev2, prev1, curr = prev1, curr, prev2

    return prev1[lb]


def _generate_deletes(word: str, max_dist: int) -> set[str]:
    """Generate SymSpell deletion variants up to max_dist edits."""
    deletes: set[str] = set()
    queue = [(word, 0)]
    seen = {word}
    while queue:
        w, d = queue.pop()
        if d >= max_dist or len(w) <= 2:
            continue
        for i in range(len(w)):
            sub = w[:i] + w[i + 1:]
            if sub not in seen:
                seen.add(sub)
                deletes.add(sub)
                if d + 1 < max_dist:
                    queue.append((sub, d + 1))
    return deletes


@dataclass(slots=True)
class IndexedDoc:
    """Compact pointer into QAStore pools (zero duplicated answer/category strings)."""

    doc_id: int
    store_idx: int
    clean: str
    content_tokens: frozenset[str]
    all_tokens: frozenset[str]
    doc_len: int
    is_emergency: bool


class QASearchEngine:
    """In-memory hybrid MiniSearch + SymSpell + Clinical Synonym search backed by QAStore."""

    def __init__(
        self,
        source: QAStore | Iterable[dict[str, Any]],
        greetings: list[dict[str, Any]] | None = None,
    ) -> None:
        self.greetings = greetings or []
        if isinstance(source, QAStore):
            self.store = source
        else:
            self.store = QAStore()
            self.store.load_from_records(source)

        self.docs: list[IndexedDoc] = []
        self.exact_map: dict[str, IndexedDoc] = {}
        self.inverted_index: dict[str, list[tuple[int, float]]] = {}
        self.df: dict[str, int] = defaultdict(int)
        self.idf: dict[str, float] = {}
        self.vocab_freq: dict[str, int] = defaultdict(int)
        self.sorted_vocab: list[str] = []
        self.symspell_deletes: dict[str, str | tuple[str, ...]] = {}
        self.avgdl: float = 1.0
        self._prefix_cache: dict[tuple[str, int], list[str]] = {}
        self._symspell_cache: dict[str, list[tuple[str, int]]] = {}
        self._suggestion_cache: dict[tuple[str, int], dict[str, Any]] = {}
        self._answer_cache: dict[tuple[str, float, str | None], dict[str, Any]] = {}
        self._greeting_exact: dict[str, str] = {}
        self._greeting_rules: list[tuple[str, re.Pattern[str], str]] = []
        self._greeting_prefilter: re.Pattern[str] | None = None
        self._doc_clean: tuple[str, ...] = ()
        self._doc_len: tuple[int, ...] = ()
        self._doc_emer: tuple[bool, ...] = ()
        self._doc_all_tokens: tuple[frozenset[str], ...] = ()

        self._compile_greetings()
        self._build_index()

    def _expand_tokens_for_doc(self, clean_q: str, tokens: list[str]) -> list[str]:
        expanded = [sys.intern(t) for t in tokens]
        for match in _PHRASE_REGEX.finditer(clean_q):
            reps = _PHRASE_DICT.get(match.group(0))
            if reps:
                expanded.extend(reps)
        for tok in tokens:
            t_norm = collapse_elongations(tok)
            if t_norm != tok:
                expanded.append(sys.intern(t_norm))
            syns = TOKEN_SYNONYMS.get(t_norm)
            if syns:
                expanded.extend(syns)
        return expanded

    def _build_index(self) -> None:
        seen_clean: set[str] = set()
        total_len = 0
        n_store = len(self.store)

        raw_postings: dict[str, list[int]] = defaultdict(list)
        temp_tfs: list[dict[str, int]] = []
        for store_idx in range(n_store):
            raw_q = str(self.store.questions[store_idx] or "").strip()
            raw_a = str(self.store.get_answer(store_idx) or "").strip()
            raw_c = str(self.store.get_category(store_idx) or "general").strip().lower() or "general"
            if not raw_q or not raw_a:
                continue

            norm_raw = " ".join(raw_q.lower().split())
            q_clean = clean_text(raw_q)
            if not norm_raw or not q_clean or norm_raw in seen_clean:
                continue
            seen_clean.add(norm_raw)

            raw_tokens = [sys.intern(t) for t in q_clean.split()]
            content_raw = [t for t in raw_tokens if t not in STOPWORDS] or raw_tokens
            expanded = self._expand_tokens_for_doc(q_clean, content_raw)

            tf: dict[str, int] = defaultdict(int)
            for tok in expanded:
                tf[sys.intern(tok)] += 1
            for tok in raw_tokens:
                self.vocab_freq[tok] += 1

            doc_id = len(self.docs)
            doc_len = max(1, len(raw_tokens))
            total_len += doc_len

            ans_lower = raw_a.lower()
            is_emer = bool(
                (set(expanded) & EMERGENCY_TERMS)
                or "108" in ans_lower
                or "stroke" in raw_c
                or "seizure" in raw_c
            )

            c_toks = frozenset(expanded)
            r_toks = frozenset(raw_tokens)
            a_toks = c_toks if r_toks.issubset(c_toks) else (r_toks | c_toks)

            doc = IndexedDoc(
                doc_id=doc_id,
                store_idx=store_idx,
                clean=q_clean,
                content_tokens=c_toks,
                all_tokens=a_toks,
                doc_len=doc_len,
                is_emergency=is_emer,
            )
            self.docs.append(doc)
            temp_tfs.append(dict(tf))
            self.exact_map[q_clean] = doc

            for tok in doc.all_tokens:
                raw_postings[tok].append(doc_id)
                self.df[tok] += 1

        n_docs = max(1, len(self.docs))
        self.avgdl = total_len / n_docs
        avgdl = self.avgdl
        k1 = 1.2
        b = 0.75

        for tok, freq in self.df.items():
            idf_val = math.log((n_docs - freq + 0.5) / (freq + 0.5) + 1.0)
            self.idf[tok] = idf_val
            plist = raw_postings[tok]
            scored_plist: list[tuple[int, float]] = []
            for doc_id in plist:
                doc = self.docs[doc_id]
                tf_val = temp_tfs[doc_id].get(tok, 1)
                bm25_val = idf_val * (tf_val * (k1 + 1.0)) / (tf_val + k1 * (1.0 - b + b * (doc.doc_len / avgdl)))
                scored_plist.append((doc_id, bm25_val))
            scored_plist.sort(key=lambda pair: pair[1], reverse=True)
            self.inverted_index[tok] = scored_plist

        del temp_tfs
        del raw_postings

        self._doc_clean = tuple(d.clean for d in self.docs)
        self._doc_len = tuple(d.doc_len for d in self.docs)
        self._doc_emer = tuple(d.is_emergency for d in self.docs)
        self._doc_all_tokens = tuple(d.all_tokens for d in self.docs)

        vocab_set = set(self.df.keys()) | set(TOKEN_SYNONYMS.keys())
        self.sorted_vocab = sorted(vocab_set)

        sym_tmp: dict[str, list[str] | str] = {}
        for word in vocab_set:
            if len(word) < 4 or word in STOPWORDS or not word.isascii():
                continue
            w_intern = sys.intern(word)
            existing = sym_tmp.get(w_intern)
            if existing is None:
                sym_tmp[w_intern] = w_intern
            elif isinstance(existing, str):
                if existing != w_intern:
                    sym_tmp[w_intern] = [existing, w_intern]
            elif w_intern not in existing:
                existing.append(w_intern)

            max_d = 1 if (len(word) < 5 or len(word) > 12 or self.df.get(word, 0) <= 1) else 2
            for d_word in _generate_deletes(word, max_d):
                cur = sym_tmp.get(d_word)
                if cur is None:
                    sym_tmp[d_word] = w_intern
                elif isinstance(cur, str):
                    if cur != w_intern:
                        sym_tmp[d_word] = [cur, w_intern]
                elif w_intern not in cur:
                    cur.append(w_intern)

        self.symspell_deletes = {
            k: (v if isinstance(v, str) else tuple(v))
            for k, v in sym_tmp.items()
        }
        del sym_tmp

    def _doc_question(self, doc: IndexedDoc) -> str:
        return self.store.questions[doc.store_idx]

    def _doc_answer(self, doc: IndexedDoc) -> str:
        return self.store.get_answer(doc.store_idx)

    def _doc_category(self, doc: IndexedDoc) -> str:
        return self.store.get_category(doc.store_idx) or "general"

    def _compile_greetings(self) -> None:
        if not self.greetings:
            return
        regex_parts: list[str] = []
        for g in self.greetings:
            resp = g.get("response") or ""
            for p in g.get("patterns", []):
                p_clean = clean_text(p)
                if not p_clean:
                    continue
                if p_clean not in self._greeting_exact:
                    self._greeting_exact[p_clean] = resp
                if len(p_clean) >= 2:
                    escaped = re.escape(p_clean)
                    regex_parts.append(escaped)
                    self._greeting_rules.append((p_clean, re.compile(r"\b" + escaped + r"\b"), resp))
        if regex_parts:
            # Longest-first alternation gives a fast single-pass reject filter
            regex_parts.sort(key=len, reverse=True)
            self._greeting_prefilter = re.compile(r"\b(?:" + "|".join(regex_parts) + r")\b")

    def check_greeting(self, user_input: str) -> str | None:
        if not self.greetings:
            return None
        clean = clean_text(user_input)
        if not clean:
            return None
        words = clean.split()
        if len(words) > 5 or (set(words) & GREETING_EXCLUSIONS):
            return None

        exact = self._greeting_exact.get(clean)
        if exact is not None:
            return exact

        if self._greeting_prefilter is None or not self._greeting_prefilter.search(clean):
            return None

        clean_len = len(clean)
        for p_clean, pat, resp in self._greeting_rules:
            if clean_len <= len(p_clean) + 12 and pat.search(clean):
                return resp
        return None

    def _prefix_matches(self, prefix: str, cap: int = 8) -> list[str]:
        if len(prefix) < 3 or prefix in STOPWORDS:
            return []
        cache_key = (prefix, cap)
        cached = self._prefix_cache.get(cache_key)
        if cached is not None:
            return cached
        idx = bisect_left(self.sorted_vocab, prefix)
        hits: list[str] = []
        is_short_3 = len(prefix) == 3
        while idx < len(self.sorted_vocab):
            w = self.sorted_vocab[idx]
            if not w.startswith(prefix):
                break
            if w != prefix:
                # Never allow a 3-letter prefix like "lak" to expand into a critical term like "lakwa"
                if is_short_3 and w in EMERGENCY_TERMS and prefix != "ted":
                    idx += 1
                    continue
                hits.append(w)
            idx += 1
        hits.sort(key=lambda w: self.df.get(w, 0), reverse=True)
        res = hits[:cap]
        if len(self._prefix_cache) < 2048:
            self._prefix_cache[cache_key] = res
        return res

    def _symspell_correct(self, token: str) -> list[tuple[str, int]]:
        """Return up to 2 best SymSpell corrections as (word, edit_distance)."""
        if len(token) < 4 or token in STOPWORDS:
            return []
        cached = self._symspell_cache.get(token)
        if cached is not None:
            return cached
        # Never allow edit-distance 2 on short tokens (< 5 characters)
        max_d = 1 if len(token) < 5 else 2
        candidates: set[str] = set()

        bucket = self.symspell_deletes.get(token)
        if bucket is not None:
            if isinstance(bucket, str):
                candidates.add(bucket)
            else:
                candidates.update(bucket)
        for d_word in _generate_deletes(token, max_d):
            dbucket = self.symspell_deletes.get(d_word)
            if dbucket is not None:
                if isinstance(dbucket, str):
                    candidates.add(dbucket)
                else:
                    candidates.update(dbucket)

        verified: list[tuple[int, int, str]] = []
        for cand in candidates:
            if cand == token or cand in STOPWORDS:
                continue
            if len(token) < 5 and len(cand) >= 6:
                continue
            dist = damerau_levenshtein(token, cand, max_dist=max_d)
            if dist <= max_d:
                if dist >= 2 and (len(token) < 5 or len(cand) < 5):
                    continue
                if cand in EMERGENCY_TERMS and len(token) < 5 and token[:2] != cand[:2]:
                    continue
                freq = self.df.get(cand, 1)
                verified.append((dist, -freq, cand))

        verified.sort()
        res = [(cand, dist) for dist, _, cand in verified[:2]]
        if len(self._symspell_cache) < 4096:
            self._symspell_cache[token] = res
        return res

    def _expand_query(self, clean_q: str) -> tuple[list[set[tuple[str, float, bool]]], list[str]]:
        """Build concept groups: each concept is a set of (token, weight, is_strong) tuples."""
        raw_tokens = clean_q.split()
        non_stop_tokens = [t for t in raw_tokens if t not in STOPWORDS]

        concepts: list[set[tuple[str, float, bool]]] = []
        matched_display_terms: list[str] = []

        for phrase, replacements in PHRASE_SYNONYMS:
            if phrase in clean_q:
                for rep in replacements:
                    group: set[tuple[str, float, bool]] = {(rep, 1.0, True)}
                    for syn in TOKEN_SYNONYMS.get(rep, ()):
                        group.add((syn, 0.9, True))
                    concepts.append(group)
                    matched_display_terms.append(rep)

        # If every token is a conversational stopword and no phrase matched, do NOT fuzzy-guess medical terms
        if not non_stop_tokens:
            return concepts, list(dict.fromkeys(matched_display_terms))

        for idx, tok in enumerate(non_stop_tokens):
            t_norm = collapse_elongations(tok)
            if t_norm in STOPWORDS:
                continue
            group: set[tuple[str, float, bool]] = set()
            is_last = idx == len(non_stop_tokens) - 1

            doc_freq = self.df.get(t_norm, 0)
            if doc_freq > 0:
                group.add((t_norm, 1.0, True))
                matched_display_terms.append(t_norm)
                for syn in TOKEN_SYNONYMS.get(t_norm, ()):
                    group.add((syn, 0.92, True))
                    matched_display_terms.append(syn)

            if (is_last or len(non_stop_tokens) <= 2) and len(t_norm) >= 3:
                for p_word in self._prefix_matches(t_norm, cap=6):
                    group.add((p_word, 0.85, False))
                    for syn in TOKEN_SYNONYMS.get(p_word, ()):
                        group.add((syn, 0.78, False))

            if doc_freq < 5 and len(t_norm) >= 4:
                for corr_word, dist in self._symspell_correct(t_norm):
                    weight = 0.84 if dist == 1 else 0.70
                    if doc_freq > 0 and dist > 1:
                        continue
                    group.add((corr_word, weight, False))
                    matched_display_terms.append(corr_word)
                    for syn in TOKEN_SYNONYMS.get(corr_word, ()):
                        group.add((syn, weight * 0.92, False))

            if group:
                concepts.append(group)

        return concepts, list(dict.fromkeys(matched_display_terms))

    def search(
        self,
        raw_query: str,
        limit: int = 6,
        deduplicate_near: bool = True,
        active_symptom: str | None = None,
    ) -> tuple[list[dict[str, Any]], float]:
        """Search indexed Q&As and return ranked diverse matches + latency_ms."""
        t0 = time.perf_counter()
        q_clean = clean_text(raw_query)
        if not q_clean or not self.docs:
            return [], round((time.perf_counter() - t0) * 1000, 2)

        concepts, _ = self._expand_query(q_clean)
        if not concepts:
            return [], round((time.perf_counter() - t0) * 1000, 2)

        active_tokens: list[str] = []
        if active_symptom:
            active_tokens = [
                t for t in re.findall(r"[a-z0-9]+", active_symptom.lower())
                if len(t) >= 3 and t not in STOPWORDS
            ]

        candidate_scores: dict[int, float] = {}
        candidate_masks: dict[int, int] = {}
        candidate_strong_masks: dict[int, int] = {}
        inv = self.inverted_index
        query_terms: set[str] = set()

        for c_idx, group in enumerate(concepts):
            c_bit = 1 << c_idx
            cap_postings = len(concepts) >= 2
            for tok, weight, is_strong in group:
                query_terms.add(tok)
                postings = inv.get(tok)
                if not postings:
                    continue
                if cap_postings and len(postings) > 400:
                    postings = postings[:400]
                if weight == 1.0:
                    for doc_id, bm25_val in postings:
                        candidate_scores[doc_id] = candidate_scores.get(doc_id, 0.0) + bm25_val
                        candidate_masks[doc_id] = candidate_masks.get(doc_id, 0) | c_bit
                        if is_strong:
                            candidate_strong_masks[doc_id] = candidate_strong_masks.get(doc_id, 0) | c_bit
                else:
                    for doc_id, bm25_val in postings:
                        candidate_scores[doc_id] = candidate_scores.get(doc_id, 0.0) + (bm25_val * weight)
                        candidate_masks[doc_id] = candidate_masks.get(doc_id, 0) | c_bit
                        if is_strong:
                            candidate_strong_masks[doc_id] = candidate_strong_masks.get(doc_id, 0) | c_bit

        if not candidate_scores:
            return [], round((time.perf_counter() - t0) * 1000, 2)

        num_concepts = len(concepts)
        cov_scale = 4.5 / num_concepts
        q_len_ge3 = len(q_clean) >= 3
        query_has_emer = bool(set(q_clean.split()) & EMERGENCY_TERMS)
        scored_rows: list[tuple[float, int]] = []
        docs = self.docs
        doc_clean_arr = self._doc_clean
        doc_len_arr = self._doc_len
        doc_emer_arr = self._doc_emer

        for doc_id, bm25_sum in candidate_scores.items():
            d_clean = doc_clean_arr[doc_id]
            if active_tokens and not any(tok in d_clean for tok in active_tokens):
                continue

            hits = candidate_masks[doc_id].bit_count()
            score = bm25_sum + (hits * cov_scale)

            if d_clean == q_clean:
                score += 50.0
            elif d_clean.startswith(q_clean):
                score += 6.0
            elif q_len_ge3 and q_clean in d_clean:
                score += 3.5

            if doc_emer_arr[doc_id]:
                score += 0.35 if query_has_emer else 0.12

            d_len = doc_len_arr[doc_id]
            score -= (20 if d_len > 20 else d_len) * 0.01

            scored_rows.append((score, doc_id))

        scored_rows.sort(key=lambda x: x[0], reverse=True)

        results: list[dict[str, Any]] = []
        selected_answers: set[str] = set()
        selected_token_sets: list[frozenset[str]] = []
        doc_all_tokens_arr = self._doc_all_tokens

        for score, doc_id in scored_rows:
            doc = docs[doc_id]
            answer_text = self._doc_answer(doc)
            if deduplicate_near:
                ans_key = answer_text[:180].lower()
                if ans_key in selected_answers:
                    continue
                too_similar = False
                for prev_tokens in selected_token_sets:
                    union_len = len(doc.content_tokens | prev_tokens)
                    if union_len > 0:
                        jaccard = len(doc.content_tokens & prev_tokens) / union_len
                        if jaccard >= 0.78:
                            too_similar = True
                            break
                if too_similar:
                    continue
                selected_answers.add(ans_key)
                selected_token_sets.append(doc.content_tokens)

            matched_terms = sorted(query_terms & doc_all_tokens_arr[doc_id])[:6]
            strong_hits = candidate_strong_masks.get(doc_id, 0).bit_count()
            results.append(
                {
                    "question": self._doc_question(doc),
                    "answer": answer_text,
                    "category": self._doc_category(doc),
                    "score": round(score, 3),
                    "matched_terms": matched_terms,
                    "strong_hits": strong_hits,
                    "is_emergency": doc.is_emergency,
                }
            )
            if len(results) >= limit:
                break

        latency_ms = round((time.perf_counter() - t0) * 1000, 2)
        return results, latency_ms

    def get_suggestions(self, raw_query: str, limit: int = 6) -> dict[str, Any]:
        """Return API-ready suggestion payload for /api/get-suggestions."""
        t0 = time.perf_counter()
        raw = (raw_query or "").strip()
        if not raw or self.check_greeting(raw):
            return {
                "query": raw,
                "suggestions": [],
                "matches": [],
                "latency_ms": round((time.perf_counter() - t0) * 1000, 2),
            }

        limit = max(1, min(int(limit), 10))
        cache_key = (raw.lower(), limit)
        cached = self._suggestion_cache.get(cache_key)
        if cached is not None:
            return {
                "query": raw,
                "suggestions": list(cached["suggestions"]),
                "matches": [dict(m) for m in cached["matches"]],
                "latency_ms": round((time.perf_counter() - t0) * 1000, 2),
            }

        matches, latency_ms = self.search(raw, limit=limit, deduplicate_near=True)
        payload = {
            "query": raw,
            "suggestions": [m["question"] for m in matches],
            "matches": [
                {
                    "question": m["question"],
                    "category": m["category"],
                    "score": m["score"],
                    "matched_terms": m["matched_terms"],
                }
                for m in matches
            ],
            "latency_ms": latency_ms,
        }
        if len(self._suggestion_cache) < 512:
            self._suggestion_cache[cache_key] = payload
        return payload

    def get_answer_match(
        self,
        raw_question: str,
        min_score: float = 6.5,
        active_symptom: str | None = None,
    ) -> dict[str, Any]:
        """Resolve exact or high-confidence Q&A answer, or top-5 suggestions."""
        raw = (raw_question or "").strip()
        q_clean = clean_text(raw)
        if not q_clean:
            return {"matched": False, "suggestions": []}

        exact_doc = self.exact_map.get(q_clean)
        if exact_doc is not None:
            return {
                "matched": True,
                "exact": True,
                "question": self._doc_question(exact_doc),
                "answer": self._doc_answer(exact_doc),
                "category": self._doc_category(exact_doc),
                "score": 100.0,
                "suggestions": [],
            }

        a_key = (q_clean, float(min_score), active_symptom)
        cached_ans = self._answer_cache.get(a_key)
        if cached_ans is not None:
            return dict(cached_ans)

        matches, _ = self.search(raw, limit=6, deduplicate_near=True, active_symptom=active_symptom)
        if not matches:
            res: dict[str, Any] = {"matched": False, "suggestions": [], "weak_emergency_blocked": False}
            if len(self._answer_cache) < 512:
                self._answer_cache[a_key] = res
            return res

        # Minimum Confidence Gate: never return a high-severity/emergency Q&A from weak fuzzy/prefix overlap alone
        filtered_matches = [
            m for m in matches
            if not (m.get("is_emergency") and m.get("strong_hits", 0) == 0)
        ]
        weak_emergency_blocked = len(filtered_matches) < len(matches)
        top = filtered_matches[0] if filtered_matches else None

        if top and top["score"] >= min_score:
            res = {
                "matched": True,
                "exact": False,
                "question": top["question"],
                "answer": top["answer"],
                "category": top["category"],
                "score": top["score"],
                "suggestions": [m["question"] for m in filtered_matches[1:4]],
            }
            if len(self._answer_cache) < 512:
                self._answer_cache[a_key] = res
            return res

        res = {
            "matched": False,
            "weak_emergency_blocked": weak_emergency_blocked,
            "suggestions": [m["question"] for m in filtered_matches[:5]],
        }
        if len(self._answer_cache) < 512:
            self._answer_cache[a_key] = res
        return res

    def get_rag_snippets(self, query_text: str, limit: int = 3, min_score: float = 4.0) -> list[dict[str, str]]:
        """Return compact RAG Q&A snippets for AI fallback context."""
        matches, _ = self.search(query_text, limit=limit, deduplicate_near=True)
        return [
            {"question": m["question"], "answer": m["answer"]}
            for m in matches
            if m["score"] >= min_score and not (m.get("is_emergency") and m.get("strong_hits", 0) == 0)
        ]
