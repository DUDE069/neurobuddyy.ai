"""
language_bridge.py - Safe, Low-RAM Multilingual Voice & Text Translation Bridge.

Fully complies with Hardware & System Safety Locks:
1. Zero GPU / Zero Integrated GPU: Forces providers=["CPUExecutionProvider"].
2. Zero Training / Fine-Tuning: Read-only INT8 inference & rule/fuzzy mapping only.
3. Zero Forbidden Packages: Never imports forbidden ML/training frameworks.
4. Strict CPU & Thermal Ceiling: intra_op_num_threads=2, inter_op_num_threads=1,
   GraphOptimizationLevel.ORT_ENABLE_BASIC.
"""

from __future__ import annotations

import os
import sys
import re
import json
import time
import unicodedata
import logging
from pathlib import Path
from functools import lru_cache
from typing import Dict, Any, List, Optional, Tuple

import numpy as np
import rapidfuzz
import emoji
import ftfy

logger = logging.getLogger("neurobuddyy.language_bridge")
if not logger.handlers:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter("[%(asctime)s] [%(levelname)s] [LanguageBridge] %(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)


class LanguageBridge:
    """
    Singleton translation bridge supporting Local CPU (IndicTrans2 INT8 ONNX),
    Bhashini Cloud API, Phonetic Fuzzy Lexicon, and Emoji Shielding.
    """
    _instance: Optional[LanguageBridge] = None
    _initialized: bool = False

    # Strong Assamese/Axomish markers (strictly classify as axomish -> 'as', never 'hi')
    STRONG_AXOMISH_MARKERS = {
        "mor", "muror", "bish", "hoise", "aru", "aaru", "bomi", "bhab",
        "lagise", "ase", "tumar", "nuhua", "mur", "moi", "bikh", "uthise",
        "korise", "nohoi", "kenekoi", "keneka", "hise", "bukur", "bukut", "apuni",
        "ashey", "asoo", "korisu", "korishe", "ghurise", "ghuroni"
    }

    # Assamese & Hindi stopword sets for Romanized Indic Classification
    ASSAMESE_STOPWORDS = {
        "moi", "tumi", "tumar", "apuni", "apunar", "mur", "mor", "muror", "tai", "tar", "teor", "amake", "amuk",
        "aru", "aaru", "jor", "jur", "jwor", "zwar", "jwar", "jwoor",
        "bikh", "bik", "bish", "bikhise", "bikhai", "bikhor",
        "uthise", "uthi", "uthisil", "uthisey",
        "ase", "ashey", "asoo", "asa", "asen", "asil",
        "korise", "korishe", "korisu", "kori", "kora", "korok", "korim",
        "nai", "nohoi", "nuhua", "nao", "kene", "kenekoi", "keneka", "kio", "kiyo", "ki",
        "lagise", "lage", "logise", "laga", "bhal", "gathit", "deha", "mon", "shorir",
        "petor", "pet", "matha", "gaa", "bukur", "bukut", "choku", "kan",
        "bomi", "bhab", "kah", "dingi", "dingir", "ghurise", "ghuroni",
        "mukh", "beka", "kotha", "kobo", "pora", "rokto", "tej",
        "dhorise", "porise", "khua", "pani", "khuwa", "xohay", "sohay",
        "hise", "hoise", "hobo", "hol", "hoisil"
    }

    HINDI_STOPWORDS = {
        "mera", "meri", "mere", "mujhe", "mujhko", "hum", "humko",
        "aap", "tum", "tu", "kya", "kyu", "kyun", "kaise", "kaisa", "kaisi",
        "hai", "hain", "hoon", "tha", "thi",
        "sir", "sar", "sirdard", "dard", "pet", "gala", "bukhar", "khasi", "ulti",
        "chakkar", "thakan", "kamzori", "dawa", "dawai", "ilaj", "seene", "chhati",
        "nahi", "nhi", "mat", "karo", "kare", "karna", "karu", "raha", "rahi", "rahe",
        "acha", "accha", "achha", "theek", "thik", "lag", "lak", "laga", "hota", "hoti",
        "bahut", "thoda", "man", "tabiyat", "kharab"
    }

    _NON_FUZZY_WORDS = HINDI_STOPWORDS | ASSAMESE_STOPWORDS | {
        "nai", "nohoi", "nuhua", "kya", "ki", "koru", "ase", "ho", "hai", "hain",
        "mera", "meri", "mere", "mujhe", "mor", "mur", "moi", "bhal", "laga",
        "acha", "accha", "achha", "theek", "thik", "nhi", "nahi", "lag", "lak",
        "raha", "rahi", "rahe", "hota", "hoti", "bahut", "thoda",
    }

    # Protected English technical / clinical words in code-mixed sentences
    PROTECTED_ENGLISH_WORDS = {
        "login", "account", "hospital", "doctor", "ambulance", "emergency", "medicine",
        "tablet", "capsule", "fever", "headache", "pain", "blood", "cancer", "scan",
        "mri", "ct", "ecg", "patient", "nurse", "clinic", "call", "help", "password",
        "user", "mobile", "phone", "email", "support", "online", "appointment"
    }

    def __new__(cls) -> LanguageBridge:
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self) -> None:
        if self._initialized:
            return
        self.reload_config()
        self._load_lexicon()
        self._onnx_sessions_loaded = False
        self._enc_session = None
        self._dec_session = None
        self._dec_past_session = None
        self._src_tokenizer = None
        self._tgt_tokenizer = None
        self._tokenizer_meta: Dict[str, Any] = {}
        self._decoder_start_id: int = 2
        self._eos_id: int = 2
        self._num_layers: int = 18
        self._model_local_dir: Optional[Path] = None
        self._call_count: int = 0
        self._cache_hits: int = 0
        self._initialized = True

    def reload_config(self) -> None:
        """Reload configuration from environment variables."""
        self.engine: str = os.getenv("TRANSLATOR_ENGINE", "local_cpu").strip().lower()
        self.model_id: str = os.getenv(
            "TRANSLATOR_MODEL_ID",
            "hari31416/indictrans2-indic-en-dist-200M-ONNX-int8"
        ).strip()
        
        # Bhashini Configuration (Option B)
        self.bhashini_user_id: str = os.getenv("BHASHINI_USER_ID", "").strip()
        self.bhashini_api_key: str = os.getenv("BHASHINI_API_KEY", "").strip()
        self.bhashini_pipeline_id: str = os.getenv("BHASHINI_PIPELINE_ID", "").strip()
        self.bhashini_inference_key: str = os.getenv("BHASHINI_INFERENCE_KEY", "").strip()
        
        # Max token limit per sentence chunk
        self.max_chunk_tokens: int = int(os.getenv("TRANSLATOR_MAX_CHUNK_TOKENS", "120"))
        
        logger.info(
            "Configuration: engine='%s', model_id='%s', bhashini_ready=%s",
            self.engine, self.model_id, bool(self.bhashini_api_key)
        )

    def _load_lexicon(self) -> None:
        """Load curated phonetic & symptom lexicon."""
        self._lexicon: Dict[str, Any] = {"phrases": {}, "words": {}, "symptom_translations": {}}
        possible_paths = [
            Path(__file__).parent / "data" / "phonetic_lexicon.json",
            Path(__file__).parent.parent / "backend" / "data" / "phonetic_lexicon.json",
            Path(__file__).parent.parent / "api" / "data" / "phonetic_lexicon.json",
            Path("backend/data/phonetic_lexicon.json"),
            Path("api/data/phonetic_lexicon.json"),
        ]
        for p in possible_paths:
            if p.exists():
                try:
                    with open(p, "r", encoding="utf-8") as f:
                        self._lexicon = json.load(f)
                    logger.info("Loaded phonetic lexicon from '%s' (%d phrases, %d words)",
                                str(p), len(self._lexicon.get("phrases", {})), len(self._lexicon.get("words", {})))
                    return
                except Exception as e:
                    logger.warning("Failed loading lexicon from '%s': %s", str(p), e)
        logger.warning("phonetic_lexicon.json not found in any expected paths; proceeding with empty fallback.")

    # =========================================================================
    # 1. EMOJI SHIELDING & MOJIBAKE HEALING
    # =========================================================================
    @staticmethod
    def heal_text(text: str) -> str:
        """
        Repairs corrupted UTF-8 mojibake (e.g. 'Ã¢Å¡ Ã¯Â¸Â' -> '⚠️') using ftfy
        and converts alias shortcodes (':warning:', ':smile:') to real Unicode emojis.
        """
        if not text:
            return ""
        text = ftfy.fix_text(text)
        text = emoji.emojize(text, language="alias")
        return text

    @staticmethod
    def shield_emojis_and_formatting(text: str) -> Tuple[str, Dict[str, str]]:
        """
        Extracts emojis, URLs, and code tokens, replacing each with [[TOKEN_n]].
        Ensures that translation models NEVER see, drop, or corrupt emojis.
        """
        if not text:
            return "", {}

        placeholders: Dict[str, str] = {}
        counter = 0

        # 1. Shield URLs
        url_pattern = re.compile(r"https?://\S+")
        def replace_url(m):
            nonlocal counter
            ph = f"[[URL_{counter}]]"
            counter += 1
            placeholders[ph] = m.group(0)
            return ph
        text = url_pattern.sub(replace_url, text)

        # 2. Shield Emojis (including ZWJ sequences and skin tones)
        emoji_list = emoji.emoji_list(text)
        for item in sorted(emoji_list, key=lambda x: x["match_start"], reverse=True):
            emj = item["emoji"]
            ph = f"[[EMJ_{counter}]]"
            counter += 1
            placeholders[ph] = emj
            text = text[:item["match_start"]] + ph + text[item["match_end"]:]

        return text, placeholders

    @staticmethod
    def unshield_emojis_and_formatting(text: str, placeholders: Dict[str, str]) -> str:
        """Restores exact original emojis, URLs, and formatting tokens."""
        if not placeholders or not text:
            return text
        for ph, orig in placeholders.items():
            # Match token even if model injected spaces like '[[ EMJ_0 ]]'
            token_body = ph[2:-2].strip()
            regex_ph = r"\[\[\s*" + re.escape(token_body) + r"\s*\]\]"
            text = re.sub(regex_ph, orig, text, flags=re.IGNORECASE)
            text = text.replace(ph, orig)
        return text

    # =========================================================================
    # 2. LANGUAGE & SCRIPT CLASSIFIER
    # =========================================================================
    @classmethod
    def detect_mode_and_script(cls, text: str, forced_lang: Optional[str] = None) -> Tuple[str, str]:
        """
        Identifies input mode and script:
        Returns (mode, script_code)
        Modes: 'eng_Latn', 'hin_Deva', 'asm_Beng', 'axomish' (Romanized Assamese), 'hinglish'
        """
        if not text or not text.strip():
            return "eng_Latn", "eng_Latn"

        norm_forced = (forced_lang or "").strip().lower().replace("-", "_")

        # Unicode script analysis
        beng_count = 0
        deva_count = 0
        latin_count = 0

        for ch in text:
            cp = ord(ch)
            if 0x0980 <= cp <= 0x09FF:
                beng_count += 1
            elif 0x0900 <= cp <= 0x097F:
                deva_count += 1
            elif ('A' <= ch <= 'Z') or ('a' <= ch <= 'z'):
                latin_count += 1

        # 1. Native Indic Unicode Scripts
        if beng_count > 0 and beng_count >= deva_count:
            return "asm_Beng", "asm_Beng"
        if deva_count > 0:
            return "hin_Deva", "hin_Deva"

        # 2. Latin / ASCII text: Check if user explicitly selected a language
        if norm_forced in ("as", "asm", "as_in", "asm_beng", "axomish", "assamese"):
            return "axomish", "asm_Beng"
        if norm_forced in ("hi", "hin", "hi_in", "hin_deva", "hinglish", "hindi"):
            return "hinglish", "hin_Deva"
        if norm_forced in ("en", "eng", "en_in", "en_us", "eng_latn", "english"):
            return "eng_Latn", "eng_Latn"

        # 3. Auto-Detection for Romanized Indic vs English
        lower_words = re.findall(r"\b[a-z]+\b", text.lower())
        if not lower_words:
            return "eng_Latn", "eng_Latn"

        strong_axomish_hits = sum(1 for w in lower_words if w in cls.STRONG_AXOMISH_MARKERS)
        axomish_hits = sum(1 for w in lower_words if w in cls.ASSAMESE_STOPWORDS)
        hinglish_hits = sum(1 for w in lower_words if w in cls.HINDI_STOPWORDS)

        if strong_axomish_hits >= 1 and (axomish_hits + strong_axomish_hits) > hinglish_hits:
            return "axomish", "asm_Beng"
        if axomish_hits > 0 and axomish_hits >= hinglish_hits:
            return "axomish", "asm_Beng"
        if hinglish_hits > 0:
            return "hinglish", "hin_Deva"

        return "eng_Latn", "eng_Latn"

    # =========================================================================
    # 3. PHONETIC FUZZY RESOLVER & ELONGATION COLLAPSE
    # =========================================================================
    @staticmethod
    def collapse_elongated_letters(text: str) -> str:
        """Collapses elongated letters: 'helloooo' -> 'hello', 'keneee' -> 'kene'."""
        if not text:
            return ""
        # Keep at most 2 repeats: 'jooor' -> 'joor'
        return re.sub(r"([a-zA-Z])\1{2,}", r"\1\1", text)

    _PLACEHOLDER_RE = re.compile(r"\[\[(?:EMJ|URL)_\d+\]\]")

    _NATIVE_SYMPTOM_PATTERNS: List[Tuple[str, str, str]] = [
        (r"মুখ\s*বেঁকা|চেহৰা\s*বেঁকা|চেহৰা\s*লটক|चेहरा\s*(?:टेढ़ा|लटक)", "Face drooping — possible stroke sign", "stroke_sign"),
        (r"কথা\s*ক['’]?বলৈ\s*অসুবিধা|কথা\s*স্পষ্ট\s*নহয়|बोलने\s*में\s*(?:दिक्कत|कठिनाई)", "Slurred speech or sudden difficulty speaking", "stroke_sign"),
        (r"খিঁচুনি|মৃগী|मिर्गी|दौरा|झटके", "Patient is having a seizure or fits", "seizure"),
        (r"অচেতন|জ্ঞান\s*হেৰু|बेहोश", "Person is unconscious or fainted", "loss_of_consciousness"),
        (r"বুকুৰ\s*বিষ|বুকুত\s*বিষ|सीने\s*में\s*दर्द|छाती\s*में\s*दर्द", "I have chest pain", "chest_pain"),
        (r"শ্বাস\s*(?:ল['’]?ব|লোৱাত)\s*(?:পৰা\s*নাই|অসুবিধা)|সা[ঁস]\s*নেওয়া|सांस\s*लेने\s*में\s*(?:दिक्कत|तकलीफ|कठिनाई)", "I am having difficulty breathing", "breathing_difficulty"),
        (r"মূৰৰ?\s*বিষ|মাথাৰ?\s*বিষ|सिर\s*दर्द|सिरदर्द|सर\s*दर्द", "I have a headache", "headache"),
        (r"জ্বৰ|জ্বর|बुखार", "I have a fever", "fever"),
        (r"মূৰ\s*ঘূৰ|মাথা\s*ঘোৰ|चक्कर", "I am feeling dizzy", "dizziness"),
        (r"বমি|उल्टी", "I am vomiting", "vomiting"),
        (r"পেটৰ?\s*বিষ|পেট\s*বিষ|पेट\s*(?:में\s*)?दर्द", "I have stomach pain", "abdominal_pain"),
        (r"কাহ|खांसी", "I have a cough", "cough"),
        (r"ডিঙিৰ?\s*বিষ|গলা\s*বিষ|गले\s*में\s*(?:दर्द|खराश)", "I have a sore throat", "sore_throat"),
        (r"ভাগৰুৱা|ভাগৰ|थकान", "I am feeling fatigue", "fatigue"),
        (r"দুৰ্বল|कमजोरी", "I am feeling weakness", "weakness"),
    ]

    def _resolve_native_lightweight(self, text: str) -> Tuple[Optional[str], Optional[str]]:
        for pat, eng, sym_key in self._NATIVE_SYMPTOM_PATTERNS:
            if re.search(pat, text, flags=re.IGNORECASE | re.UNICODE):
                return eng, sym_key
        return None, None

    def _resolve_single_clause(
        self,
        clause_clean: str,
        phrases: Dict[str, Any],
        words_dict: Dict[str, Any],
    ) -> Tuple[str, Optional[str], List[str]]:
        """
        Resolves a single normalized clause using:
        1. Exact phrase match
        2. Coverage-aware whole-clause fuzzy match (prevents partial phrase from dropping other symptoms)
        3. Greedy in-place phrase span substitution + word-by-word resolution
        """
        if not clause_clean:
            return "", None, []

        did_you_mean: List[str] = []

        # 1. Exact clause match
        if clause_clean in phrases:
            match_data = phrases[clause_clean]
            return match_data.get("en", clause_clean), match_data.get("key"), []

        clause_tokens = clause_clean.split()

        # 2. Coverage-aware fuzzy phrase match
        if phrases and clause_tokens:
            scored_candidates: List[Tuple[str, float, float]] = []
            for cand in phrases.keys():
                cand_tokens = cand.split()
                len_ratio = min(len(cand_tokens), len(clause_tokens)) / max(1, len(cand_tokens), len(clause_tokens))
                if len_ratio < 0.55:
                    continue
                t_sort = rapidfuzz.fuzz.token_sort_ratio(clause_clean, cand)
                t_set = rapidfuzz.fuzz.token_set_ratio(clause_clean, cand)
                combined = (0.65 * t_sort) + (0.35 * t_set * len_ratio)
                scored_candidates.append((cand, combined, t_sort))

            if scored_candidates:
                scored_candidates.sort(key=lambda item: item[1], reverse=True)
                best_match, best_combined, best_sort = scored_candidates[0]
                if best_combined >= 78.0 or best_sort >= 78.0:
                    match_data = phrases[best_match]
                    return match_data.get("en", clause_clean), match_data.get("key"), []
                elif best_combined >= 62.0:
                    did_you_mean = [cand for cand, sc, _ in scored_candidates[:3] if sc >= 58.0]
                    match_data = phrases[best_match]
                    return match_data.get("en", clause_clean), match_data.get("key"), did_you_mean

        # 3. Greedy in-place span substitution + word-by-word fallback
        resolved_parts: List[str] = []
        matched_keys: List[str] = []
        word_keys = list(words_dict.keys()) if words_dict else []
        i = 0
        n = len(clause_tokens)

        while i < n:
            span_matched = False
            max_w = min(6, n - i)
            for w in range(max_w, 1, -1):
                span = " ".join(clause_tokens[i:i + w])
                if span in phrases:
                    m_data = phrases[span]
                    resolved_parts.append(m_data.get("en", span))
                    if m_data.get("key"):
                        matched_keys.append(m_data["key"])
                    i += w
                    span_matched = True
                    break

                if phrases:
                    same_len_cands = [c for c in phrases.keys() if len(c.split()) == w]
                    if same_len_cands:
                        best_span, s_score, _ = rapidfuzz.process.extractOne(
                            span,
                            same_len_cands,
                            scorer=rapidfuzz.fuzz.token_sort_ratio,
                        )
                        if s_score >= 86.0:
                            m_data = phrases[best_span]
                            resolved_parts.append(m_data.get("en", span))
                            if m_data.get("key"):
                                matched_keys.append(m_data["key"])
                            i += w
                            span_matched = True
                            break

            if span_matched:
                continue

            token = clause_tokens[i]
            if token in self.PROTECTED_ENGLISH_WORDS:
                resolved_parts.append(token)
            elif token in words_dict:
                resolved_parts.append(words_dict[token].get("en", token))
            elif word_keys and len(token) >= 5 and token not in self._NON_FUZZY_WORDS:
                best_word, w_score, _ = rapidfuzz.process.extractOne(
                    token,
                    word_keys,
                    scorer=rapidfuzz.distance.Levenshtein.normalized_similarity,
                )
                if (w_score * 100.0) >= 85.0:
                    resolved_parts.append(words_dict[best_word].get("en", best_word))
                else:
                    resolved_parts.append(token)
            else:
                resolved_parts.append(token)
            i += 1

        reconstructed = " ".join(resolved_parts).strip()
        primary_key = matched_keys[0] if matched_keys else None
        return reconstructed, primary_key, did_you_mean

    def resolve_romanized_or_fuzzy_detailed(
        self,
        text: str,
        mode: str
    ) -> Tuple[str, Optional[str], List[str], List[str]]:
        """
        Multi-clause aware resolution of Romanized Assamese (Axomish) or Hinglish while
        preserving [[EMJ_n]] and [[URL_n]] placeholder tokens.
        Splits on conjunctions ('aru', 'aur', 'and', ',', ';') so multi-symptom sentences
        preserve ALL symptoms instead of being overwritten by a single phrase match.
        Returns: (resolved_english, primary_symptom_key, did_you_mean_chips, all_symptom_keys)
        """
        raw_tokens = text.split()
        leading_phs: List[str] = []
        trailing_phs: List[str] = []

        def _is_only_placeholders(tok: str) -> bool:
            return bool(tok) and self._PLACEHOLDER_RE.sub("", tok) == ""

        idx_start = 0
        while idx_start < len(raw_tokens) and _is_only_placeholders(raw_tokens[idx_start]):
            leading_phs.append(raw_tokens[idx_start])
            idx_start += 1
        idx_end = len(raw_tokens)
        while idx_end > idx_start and _is_only_placeholders(raw_tokens[idx_end - 1]):
            trailing_phs.insert(0, raw_tokens[idx_end - 1])
            idx_end -= 1
        extra_inline_phs: List[str] = []
        for tok in raw_tokens[idx_start:idx_end]:
            extra_inline_phs.extend(self._PLACEHOLDER_RE.findall(tok))

        def _reattach(resolved_phrase: str) -> str:
            parts: List[str] = []
            if leading_phs:
                parts.append(" ".join(leading_phs))
            parts.append(resolved_phrase)
            tail = extra_inline_phs + trailing_phs
            if tail:
                parts.append(" ".join(tail))
            return " ".join(p for p in parts if p).strip()

        text_no_ph = self._PLACEHOLDER_RE.sub(" ", text)
        collapsed = self.collapse_elongated_letters(text_no_ph.lower().strip())

        phrases = self._lexicon.get("phrases", {})
        words_dict = self._lexicon.get("words", {})

        raw_clauses = re.split(
            r"(?:[,;\n]+|\b(?:aru|aaru|aur|and|tatha|evam|kintu|lekin|but)\b)",
            collapsed,
            flags=re.IGNORECASE,
        )
        clean_clauses: List[str] = []
        for rc in raw_clauses:
            c = re.sub(r"[^\w\s]", " ", rc)
            c = re.sub(r"\s+", " ", c).strip()
            if c:
                clean_clauses.append(c)

        if not clean_clauses:
            return _reattach(""), None, [], []

        if len(clean_clauses) == 1:
            en_text, key, dym = self._resolve_single_clause(clean_clauses[0], phrases, words_dict)
            keys = [key] if key else []
            return _reattach(en_text), key, dym, keys

        resolved_clauses: List[str] = []
        all_keys: List[str] = []
        all_dym: List[str] = []

        for clause in clean_clauses:
            en_part, k_part, dym_part = self._resolve_single_clause(clause, phrases, words_dict)
            if en_part:
                resolved_clauses.append(en_part)
            if k_part and k_part not in all_keys:
                all_keys.append(k_part)
            for d in dym_part:
                if d not in all_dym:
                    all_dym.append(d)

        combined_english = " and ".join(resolved_clauses)
        primary_key = all_keys[0] if all_keys else None
        return _reattach(combined_english), primary_key, all_dym[:3], all_keys

    def resolve_romanized_or_fuzzy(
        self,
        text: str,
        mode: str
    ) -> Tuple[str, Optional[str], List[str]]:
        """
        Resolves Romanized Assamese (Axomish) or Hinglish into clean English
        using phonetic lexicon matching and fuzzy closest-match scoring while
        preserving [[EMJ_n]] and [[URL_n]] placeholder tokens.
        Returns: (resolved_english, symptom_key, did_you_mean_chips)
        """
        resolved_en, primary_key, dym, _ = self.resolve_romanized_or_fuzzy_detailed(text, mode)
        return resolved_en, primary_key, dym

    # =========================================================================
    # 4. PRE-TRANSLATION HYGIENE (NATIVE ASSAMESE & DEVANAGARI)
    # =========================================================================
    @staticmethod
    def clean_text_for_translation(text: str) -> str:
        """
        Pre-translation hygiene:
        - Normalize Unicode (NFC)
        - Convert Assamese / Bengali Dari (।) to period
        - Strip zero-width characters (ZWJ, ZWNJ, BOM)
        - Standardize colloquial Assamese idioms to standard forms
        """
        if not text:
            return ""

        text = unicodedata.normalize("NFC", text)

        for zwc in ("\u200b", "\u200c", "\u200d", "\ufeff", "\u00a0"):
            text = text.replace(zwc, " ")

        # Assamese colloquial / symptom mappings
        colloquial_map = {
            "ভাগৰুৱা": "ক্লান্ত",
            "ভাগৰ লাগিছে": "ক্লান্ত অনুভৱ কৰিছোঁ",
            "মূৰৰ বিষ": "মাথাৰ বিষ",
            "মূৰ বিষাইছে": "মাথাৰ বিষ হৈছে",
            "মূৰ বিষ": "মাথাৰ বিষ",
            "বিষাইছে": "বিষ হৈছে",
            "মূৰ ঘূৰণি": "মাথা ঘূৰোৱা",
            "পেটৰ কামোৰণি": "পেটৰ বিষ",
            "জ্বৰ উঠিছে": "জ্বৰ হৈছে",
            "জ্বৰ উঠি আছে": "জ্বৰ হৈছে",
        }
        for k, v in colloquial_map.items():
            text = text.replace(k, v)

        text = re.sub(r"[ \t]+", " ", text).strip()
        return text

    @staticmethod
    def transliterate_to_devanagari(text: str) -> str:
        """
        Transliterates Assamese/Bengali text to the shared Brahmic Devanagari space
        required by IndicTrans2 internal tokenizer vocabulary.
        Preserves English/Latin characters, digits, placeholders, and punctuation untouched.
        """
        text = text.replace("\u09CE", "\u0924\u094D")  # Khanda Ta (ৎ) -> त्
        text = text.replace("\u09F0", "\u0930")        # Assamese Ra (ৰ) -> र
        text = text.replace("\u09F1", "\u0935")        # Assamese Wa (ৱ) -> व
        text = text.replace("\u09DF", "\u092F")        # Yya (য়) -> य
        text = text.replace("\u09DC", "\u0921\u093C")  # Rra (ড়) -> ड़
        text = text.replace("\u09DD", "\u0922\u093C")  # Rrha (ঢ়) -> ढ़

        res: List[str] = []
        for ch in text:
            cp = ord(ch)
            if 0x0980 <= cp <= 0x09EF:
                offset = cp - 0x0980
                if offset <= 0x6F:
                    res.append(chr(0x0900 + offset))
                else:
                    res.append(ch)
            else:
                res.append(ch)
        return "".join(res)

    @staticmethod
    def chunk_sentences(text: str, max_chars: int = 350) -> List[str]:
        """Splits multi-sentence input cleanly at sentence boundaries."""
        text = text.strip()
        if not text:
            return []

        pattern = re.compile(r"([^।\.!\?\n]+[।\.!\?\n]*)", re.UNICODE)
        raw_parts = [p.strip() for p in pattern.findall(text) if p.strip()]

        if not raw_parts:
            return [text]

        chunks: List[str] = []
        current = ""

        for part in raw_parts:
            if not current:
                current = part
            elif len(current) + len(part) + 1 <= max_chars:
                current += " " + part
            else:
                chunks.append(current)
                current = part

        if current:
            chunks.append(current)

        return chunks

    @staticmethod
    def post_process_english(text: str) -> str:
        """Normalizes spacing, capitalization, and punctuation in English."""
        if not text:
            return ""

        text = text.strip()
        text = re.sub(r"\s+([,\.!?;:])", r"\1", text)
        text = re.sub(r"\b(\w+)\s+['’]\s*(\w+)\b", r"\1'\2", text)
        text = re.sub(r"\(\s+", "(", text)
        text = re.sub(r"\s+\)", ")", text)
        text = re.sub(r"\s{2,}", " ", text)

        sentences = re.split(r"([\.!\?]\s*)", text)
        capitalized = []
        for i in range(0, len(sentences), 2):
            s = sentences[i]
            if s:
                s = s[0].upper() + s[1:]
            capitalized.append(s)
            if i + 1 < len(sentences):
                capitalized.append(sentences[i + 1])

        return "".join(capitalized).strip()

    # =========================================================================
    # 5. ONNX CPU INFERENCE SESSION
    # =========================================================================
    def _can_load_onnx(self) -> bool:
        """Prevent loading ~400 MB ONNX models inside 512 MB Render containers."""
        if os.getenv("FORCE_LOCAL_ONNX", "").strip().lower() == "true":
            return True
        if os.getenv("DISABLE_LOCAL_ONNX", "").strip().lower() == "true":
            return False
        if os.getenv("RENDER", "").strip().lower() == "true" or os.getenv("RENDER_SERVICE_ID") or os.getenv("RENDER_INSTANCE_ID"):
            return False
        try:
            import psutil
            total_mb = psutil.virtual_memory().total / (1024 * 1024)
            if total_mb < 1024:
                return False
        except Exception:
            pass
        return True

    def _init_onnx_sessions(self) -> None:
        """Loads INT8 ONNX encoder and decoder models once on CPU."""
        if self._onnx_sessions_loaded:
            return

        import onnxruntime as ort
        from tokenizers import Tokenizer
        from huggingface_hub import snapshot_download

        t0 = time.time()
        logger.info("Initializing Safe INT8 ONNX CPU Session from '%s'...", self.model_id)

        self._model_local_dir = Path(snapshot_download(
            repo_id=self.model_id,
            allow_patterns=["*.onnx", "*.onnx.data", "*.json"]
        ))

        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 2
        opts.inter_op_num_threads = 1
        opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_BASIC
        opts.log_severity_level = 3

        providers = ["CPUExecutionProvider"]

        self._enc_session = ort.InferenceSession(
            str(self._model_local_dir / "encoder_model.onnx"),
            sess_options=opts,
            providers=providers
        )
        self._dec_session = ort.InferenceSession(
            str(self._model_local_dir / "decoder_model.onnx"),
            sess_options=opts,
            providers=providers
        )
        self._dec_past_session = ort.InferenceSession(
            str(self._model_local_dir / "decoder_with_past_model.onnx"),
            sess_options=opts,
            providers=providers
        )

        self._src_tokenizer = Tokenizer.from_file(str(self._model_local_dir / "tokenizer_src.json"))
        self._tgt_tokenizer = Tokenizer.from_file(str(self._model_local_dir / "tokenizer_tgt.json"))
        self._tokenizer_meta = json.loads(
            (self._model_local_dir / "tokenizer_meta.json").read_text(encoding="utf-8")
        )

        gen_cfg_path = self._model_local_dir / "generation_config.json"
        if gen_cfg_path.exists():
            gen_cfg = json.loads(gen_cfg_path.read_text(encoding="utf-8"))
            self._decoder_start_id = int(gen_cfg.get("decoder_start_token_id", 2))
            self._eos_id = int(gen_cfg.get("eos_token_id", 2))

        self._num_layers = (len(self._dec_session.get_outputs()) - 1) // 4
        self._onnx_sessions_loaded = True
        logger.info("Safe INT8 ONNX CPU sessions ready in %.2fs (num_layers=%d)", time.time() - t0, self._num_layers)

    def _past_feed(self, past_outputs: List[np.ndarray]) -> Dict[str, np.ndarray]:
        feed: Dict[str, np.ndarray] = {}
        for i in range(self._num_layers):
            base = i * 4
            feed[f"past_key_values.{i}.decoder.key"] = past_outputs[base]
            feed[f"past_key_values.{i}.decoder.value"] = past_outputs[base + 1]
            feed[f"past_key_values.{i}.encoder.key"] = past_outputs[base + 2]
            feed[f"past_key_values.{i}.encoder.value"] = past_outputs[base + 3]
        return feed

    def _infer_single_sentence_onnx(self, text: str, src_lang: str = "asm_Beng", max_tokens: int = 128) -> str:
        if not self._can_load_onnx():
            bhashini_out = self._translate_via_bhashini(text, src_lang=src_lang, tgt_lang="en")
            if bhashini_out:
                return bhashini_out
            logger.warning("Skipping local 200M ONNX load on low-memory/Render host to avoid 512MB OOM.")
            return text

        if not self._onnx_sessions_loaded:
            try:
                self._init_onnx_sessions()
            except (MemoryError, Exception) as exc:
                logger.warning("ONNX session load skipped/failed (%s); returning fallback text.", exc)
                return text

        prompt = f"{src_lang} eng_Latn {text}"
        encoded = self._src_tokenizer.encode(prompt)

        src_dict_size = self._tokenizer_meta.get("src_dict_size", 122706)
        unk_id = self._tokenizer_meta.get("unk_id", 3)

        input_ids = np.array(
            [[token_id if token_id < src_dict_size else unk_id for token_id in encoded.ids]],
            dtype=np.int64
        )
        attn_mask = np.array([encoded.attention_mask], dtype=np.int64)

        enc_out = self._enc_session.run(
            ["last_hidden_state"],
            {"input_ids": input_ids, "attention_mask": attn_mask}
        )[0]

        decoder_input_ids = np.array([[self._decoder_start_id]], dtype=np.int64)
        output_ids: List[int] = [self._decoder_start_id]
        past_outputs = None

        for step in range(max_tokens):
            if step == 0:
                dec_out = self._dec_session.run(
                    None,
                    {
                        "input_ids": decoder_input_ids,
                        "encoder_hidden_states": enc_out,
                        "encoder_attention_mask": attn_mask,
                    }
                )
            else:
                dec_out = self._dec_past_session.run(
                    None,
                    {
                        "input_ids": decoder_input_ids,
                        "encoder_attention_mask": attn_mask,
                        **self._past_feed(past_outputs),
                    }
                )

            logits = dec_out[0]
            past_outputs = list(dec_out[1:])
            next_id = int(np.argmax(logits[0, -1, :]))
            output_ids.append(next_id)

            if next_id == self._eos_id:
                break
            decoder_input_ids = np.array([[next_id]], dtype=np.int64)

        tgt_dict_size = self._tokenizer_meta.get("tgt_dict_size", 32296)
        safe_ids = [token_id if token_id < tgt_dict_size else unk_id for token_id in output_ids]
        raw_decoded = self._tgt_tokenizer.decode(safe_ids, skip_special_tokens=True)
        return raw_decoded

    # =========================================================================
    # 6. BHASHINI CLOUD ADAPTER (OPTION B)
    # =========================================================================
    def _translate_via_bhashini(self, text: str, src_lang: str = "as", tgt_lang: str = "en") -> Optional[str]:
        if not self.bhashini_api_key or not self.bhashini_user_id:
            return None

        import requests
        try:
            lang_map = {"asm_Beng": "as", "hin_Deva": "hi", "eng_Latn": "en", "as": "as", "hi": "hi", "en": "en"}
            b_src = lang_map.get(src_lang, src_lang)
            b_tgt = lang_map.get(tgt_lang, tgt_lang)

            url = "https://dhruva-api.bhashini.gov.in/services/inference/pipeline"
            headers = {
                "User-Agent": "NeuroBuddyy-TranslationBridge/2.0",
                "Content-Type": "application/json",
                "Authorization": self.bhashini_api_key,
            }
            payload = {
                "pipelineTasks": [
                    {
                        "taskType": "translation",
                        "config": {
                            "language": {
                                "sourceLanguage": b_src,
                                "targetLanguage": b_tgt
                            }
                        }
                    }
                ],
                "inputData": {
                    "input": [{"source": text}]
                }
            }

            resp = requests.post(url, json=payload, headers=headers, timeout=5.0)
            if resp.status_code == 200:
                data = resp.json()
                trans_list = data.get("pipelineResponse", [{}])[0].get("output", [])
                if trans_list and "target" in trans_list[0]:
                    return trans_list[0]["target"]
            logger.warning("Bhashini returned status %d: %s", resp.status_code, resp.text[:120])
        except Exception as e:
            logger.warning("Bhashini API call failed (%s); falling back to Local CPU.", str(e))
        return None

    def _translate_via_gemini(self, text: str, src_lang: str, tgt_lang: str) -> Optional[str]:
        try:
            try:
                from api.ai_fallback_adapter import ai_fallback_adapter
            except ImportError:
                from ai_fallback_adapter import ai_fallback_adapter
            return ai_fallback_adapter.translate_text(text, src_lang=src_lang, tgt_lang=tgt_lang)
        except Exception:
            return None

    @lru_cache(maxsize=512)
    def _cached_translate_chunk(self, chunk: str, src_lang: str) -> str:
        if self.engine in ("bhashini", "cloud") or (not self._onnx_sessions_loaded and not self._can_load_onnx()):
            bhashini_out = self._translate_via_bhashini(chunk, src_lang=src_lang, tgt_lang="en")
            if bhashini_out:
                return bhashini_out
            if not self._onnx_sessions_loaded and not self._can_load_onnx():
                gemini_out = self._translate_via_gemini(chunk, src_lang=src_lang, tgt_lang="en")
                if gemini_out:
                    return gemini_out
                native_en, _ = self._resolve_native_lightweight(chunk)
                if native_en:
                    return native_en
                logger.warning("Skipping local 200M ONNX load on low-memory/Render host; returning original chunk.")
                return chunk

        transliterated = self.transliterate_to_devanagari(chunk)
        out = self._infer_single_sentence_onnx(transliterated, src_lang=src_lang)
        return chunk if out == transliterated and not self._onnx_sessions_loaded else out

    # =========================================================================
    # 7. PUBLIC MULTILINGUAL INBOUND API: to_plain_english()
    # =========================================================================
    def to_plain_english(
        self,
        raw_text: str,
        selected_lang: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Universal Multi-Script Input -> Plain English Pipeline:
        1. Heal UTF-8 mojibake and extract/shield emojis.
        2. Detect input mode & script (Axomish, Hinglish, Assamese, Hindi, English).
        3. Fast-bypass pure English (0 ms overhead).
        4. Phonetic & Fuzzy closest-match resolution for Romanized Indic.
        5. Safe ONNX CPU / Bhashini translation for native scripts.
        6. Restore emojis and formatting.
        """
        t0 = time.perf_counter()
        self._call_count += 1

        raw_str = (raw_text or "").strip()
        if not raw_str:
            return {
                "ok": True,
                "original_text": "",
                "english_text": "",
                "detected_mode": "eng_Latn",
                "detected_lang": "eng_Latn",
                "bypassed": True,
                "latency_ms": 0.0,
                "symptom_key": None,
                "did_you_mean": [],
                "engine": self.engine,
            }

        # Step 1: Heal mojibake and shield emojis
        healed_text = self.heal_text(raw_str)
        shielded_text, placeholders = self.shield_emojis_and_formatting(healed_text)

        # Step 2: Language & Script Classification
        mode, script_code = self.detect_mode_and_script(shielded_text, forced_lang=selected_lang)

        # Step 3: Pure English Fast-Bypass
        if mode == "eng_Latn":
            lat_ms = (time.perf_counter() - t0) * 1000.0
            return {
                "ok": True,
                "original_text": raw_text,
                "english_text": healed_text,
                "detected_mode": "eng_Latn",
                "detected_lang": "eng_Latn",
                "bypassed": True,
                "latency_ms": round(lat_ms, 2),
                "symptom_key": None,
                "did_you_mean": [],
                "engine": self.engine,
            }

        symptom_key: Optional[str] = None
        symptom_keys: List[str] = []
        did_you_mean: List[str] = []

        # Step 4: Romanized Assamese (Axomish) / Hinglish Resolution
        if mode in ("axomish", "hinglish"):
            resolved_en, key, dym, all_keys = self.resolve_romanized_or_fuzzy_detailed(shielded_text, mode=mode)
            symptom_key = key
            symptom_keys = all_keys
            did_you_mean = dym

            # If resolved_en successfully matched a canonical phrase, unshield and return
            if symptom_key is not None:
                final_english = self.unshield_emojis_and_formatting(resolved_en, placeholders)
                lat_ms = (time.perf_counter() - t0) * 1000.0
                return {
                    "ok": True,
                    "original_text": raw_text,
                    "english_text": final_english,
                    "detected_mode": mode,
                    "detected_lang": script_code,
                    "bypassed": False,
                    "latency_ms": round(lat_ms, 2),
                    "symptom_key": symptom_key,
                    "symptom_keys": symptom_keys,
                    "did_you_mean": did_you_mean,
                    "engine": "phonetic_lexicon",
                }
            # Pure-ASCII text in Romanized mode should not be sent into Indic->En ONNX
            text_to_translate = resolved_en
            if not any(ord(ch) > 127 for ch in text_to_translate):
                final_english = self.unshield_emojis_and_formatting(text_to_translate, placeholders)
                lat_ms = (time.perf_counter() - t0) * 1000.0
                return {
                    "ok": True,
                    "original_text": raw_text,
                    "english_text": final_english or raw_str,
                    "detected_mode": mode,
                    "detected_lang": script_code,
                    "bypassed": False,
                    "latency_ms": round(lat_ms, 2),
                    "symptom_key": symptom_key,
                    "symptom_keys": symptom_keys,
                    "did_you_mean": did_you_mean,
                    "engine": "phonetic_lexicon",
                }
        else:
            text_to_translate = shielded_text

        # When local ONNX is disabled on low-RAM Render hosts, try lightweight native clinical match
        if mode in ("asm_Beng", "hin_Deva") and not self._onnx_sessions_loaded and not self._can_load_onnx():
            native_en, native_key = self._resolve_native_lightweight(text_to_translate)
            if native_en:
                phs = self._PLACEHOLDER_RE.findall(text_to_translate)
                combined_native = " ".join([native_en] + phs) if phs else native_en
                final_native = self.unshield_emojis_and_formatting(combined_native, placeholders)
                lat_ms = (time.perf_counter() - t0) * 1000.0
                return {
                    "ok": True,
                    "original_text": raw_text,
                    "english_text": final_native,
                    "detected_mode": mode,
                    "detected_lang": script_code,
                    "bypassed": False,
                    "latency_ms": round(lat_ms, 2),
                    "symptom_key": native_key,
                    "did_you_mean": did_you_mean,
                    "engine": "lightweight_native_lexicon",
                }

        # Step 5: Native Script Translation Pipeline (asm_Beng / hin_Deva)
        hygienic_text = self.clean_text_for_translation(text_to_translate)
        chunks = self.chunk_sentences(hygienic_text)
        translated_chunks: List[str] = []

        for chunk in chunks:
            if not chunk or not any(c.isalnum() for c in chunk):
                continue
            translated = self._cached_translate_chunk(chunk, src_lang=script_code)
            translated_chunks.append(translated)

        combined_raw = " ".join(translated_chunks)
        final_english = self.post_process_english(combined_raw)
        final_english = self.unshield_emojis_and_formatting(final_english, placeholders)
        lat_ms = (time.perf_counter() - t0) * 1000.0

        return {
            "ok": True,
            "original_text": raw_text,
            "english_text": final_english or raw_str,
            "detected_mode": mode,
            "detected_lang": script_code,
            "bypassed": False,
            "latency_ms": round(lat_ms, 2),
            "symptom_key": symptom_key,
            "symptom_keys": symptom_keys,
            "did_you_mean": did_you_mean,
            "engine": self.engine,
        }

    # Backward-compatible alias
    translate_to_english = to_plain_english

    # =========================================================================
    # 8. PUBLIC OUTBOUND TRANSLATION API: to_target_language()
    # =========================================================================
    def to_target_language(
        self,
        english_text: str,
        target_lang: str,
        symptom_key: Optional[str] = None,
        symptom_keys: Optional[List[str]] = None,
    ) -> str:
        """
        Translates backend English response into user's selected language
        (e.g., 'as' / 'asm_Beng' for Assamese, 'hi' / 'hin_Deva' for Hindi).
        Shields all emojis and formatting, restoring exact emojis afterward.
        """
        if not english_text:
            return ""

        norm_target = (target_lang or "").strip().lower().replace("-", "_")
        if norm_target in ("en", "eng", "en_in", "en_us", "eng_latn", "english", "auto", ""):
            return self.heal_text(english_text)

        lang_key = "as" if norm_target in ("as", "asm", "as_in", "asm_beng", "axomish", "assamese") else "hi"

        # 1. Curated authentic clinical translations from lexicon (multi-symptom aware)
        symptom_trans = self._lexicon.get("symptom_translations", {})
        if symptom_keys and len(symptom_keys) > 1:
            translated_blocks: List[str] = []
            seen_blocks = set()
            for sk in symptom_keys:
                if sk in symptom_trans and lang_key in symptom_trans[sk]:
                    block = symptom_trans[sk][lang_key]
                    if block not in seen_blocks:
                        seen_blocks.add(block)
                        translated_blocks.append(block)
            if translated_blocks:
                return "\n\n".join(translated_blocks)

        inferred_key = symptom_key
        if not inferred_key:
            lower_en = english_text.lower()
            if re.search(r"\b(hello|hi|hey|greeting|greetings|namaste)\b", lower_en) or "describe your health" in lower_en:
                inferred_key = "greeting"
            else:
                for k in symptom_trans:
                    if re.search(rf"\b{re.escape(k.replace('_', ' '))}\b", lower_en) or re.search(rf"\b{re.escape(k)}\b", lower_en):
                        inferred_key = k
                        break

        if inferred_key and inferred_key in symptom_trans:
            key_data = symptom_trans[inferred_key]
            if lang_key in key_data:
                return key_data[lang_key]

        # 2. Dynamic translation with emoji shielding
        healed = self.heal_text(english_text)
        shielded, placeholders = self.shield_emojis_and_formatting(healed)

        # Option B: Cloud Bhashini translation
        tgt_code = lang_key
        if self.bhashini_api_key:
            cloud_out = self._translate_via_bhashini(shielded, src_lang="en", tgt_lang=tgt_code)
            if cloud_out:
                return self.unshield_emojis_and_formatting(cloud_out, placeholders)

        # Option C: Lightweight Gemini cloud translation when ONNX disabled or key set
        gemini_out = self._translate_via_gemini(shielded, src_lang="en", tgt_lang=tgt_code)
        if gemini_out:
            return self.unshield_emojis_and_formatting(gemini_out, placeholders)

        # Fallback: Return healed text clearly preserved
        return self.unshield_emojis_and_formatting(shielded, placeholders)

    def get_active_translation_mode(self) -> str:
        try:
            from api.ai_fallback_adapter import ai_fallback_adapter
            gemini_ready = ai_fallback_adapter.is_active() and ai_fallback_adapter.provider == "gemini"
        except Exception:
            gemini_ready = False

        if self._onnx_sessions_loaded or self._can_load_onnx():
            return "local_onnx_cpu"
        if self.bhashini_api_key and self.bhashini_user_id:
            return "bhashini_cloud"
        if gemini_ready:
            return "gemini_cloud"
        return "lightweight_lexicon_render_safe"

    def get_status(self) -> Dict[str, Any]:
        """Telemetry and safety status."""
        import psutil
        process = psutil.Process()
        ram_mb = process.memory_info().rss / (1024 * 1024)
        onnx_allowed = self._can_load_onnx()
        active_mode = self.get_active_translation_mode()

        return {
            "active": True,
            "active_mode": active_mode,
            "onnx_allowed": onnx_allowed,
            "engine": self.engine if onnx_allowed else active_mode,
            "model_id": self.model_id,
            "sessions_loaded": self._onnx_sessions_loaded,
            "providers": ["CPUExecutionProvider"],
            "intra_op_num_threads": 2,
            "inter_op_num_threads": 1,
            "process_ram_mb": round(ram_mb, 2),
            "total_calls": self._call_count,
            "lexicon_phrases": len(self._lexicon.get("phrases", {})),
            "lexicon_words": len(self._lexicon.get("words", {})),
            "cache_info": self._cached_translate_chunk.cache_info()._asdict(),
        }


# Global Singleton instance
language_bridge = LanguageBridge()
