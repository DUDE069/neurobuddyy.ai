"""
ai_fallback_adapter.py - Modular AI-Chatbot Fallback Architecture & Red-Flag Detector
Part of NeuroBuddyy Production AI Architecture.

Provides:
1. Typo-tolerant, contraction-normalized first-priority Emergency Red-Flag detection
   using RapidFuzz (English, Axomish, Assamese, Hindi).
2. Decoupled AI fallback adapter (Gemini / OpenAI / Custom HTTP) with automatic
   model fallback (gemini-3.5-flash-lite -> gemini-3.8-flash on 403/404) and safe
   non-sensitive status diagnostics.
"""

import logging
import os
import re
import unicodedata
from typing import Any, Dict, List, Optional, Tuple

import requests
from rapidfuzz import fuzz
from rapidfuzz.distance import Levenshtein

logger = logging.getLogger("neurobuddyy.ai_fallback")

DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
DEFAULT_GEMINI_FALLBACK_MODEL = "gemini-3.8-flash"

_CONTRACTION_PATTERNS: List[Tuple[re.Pattern, str]] = [
    (re.compile(r"\bcan['’`]?t\b", re.IGNORECASE), "can not"),
    (re.compile(r"\bcannot\b", re.IGNORECASE), "can not"),
    (re.compile(r"\bwon['’`]?t\b", re.IGNORECASE), "will not"),
    (re.compile(r"\bdon['’`]?t\b", re.IGNORECASE), "do not"),
    (re.compile(r"\bdidn['’`]?t\b", re.IGNORECASE), "did not"),
    (re.compile(r"\bisn['’`]?t\b", re.IGNORECASE), "is not"),
    (re.compile(r"\baren['’`]?t\b", re.IGNORECASE), "are not"),
    (re.compile(r"\bcouldn['’`]?t\b", re.IGNORECASE), "could not"),
    (re.compile(r"\bwouldn['’`]?t\b", re.IGNORECASE), "would not"),
    (re.compile(r"\bshouldn['’`]?t\b", re.IGNORECASE), "should not"),
    (re.compile(r"\bi['’`]?m\b", re.IGNORECASE), "i am"),
]

# Critical neurological & cardiac red-flag terms grouped by canonical symptom key.
_RED_FLAG_SPECS: List[Tuple[str, List[str], str]] = [
    (
        "stroke_sign",
        [
            "face drooping",
            "mouth drooping",
            "face twisted",
            "slurred speech",
            "can not speak",
            "unable to speak",
            "speech slurred",
            "one side weak",
            "one side weakness",
            "arm weakness",
            "sudden weakness",
            "sudden numbness",
            "sudden confusion",
            "মুখ বেঁকা",
            "কথা ক'ব পৰা নাই",
            "কথা ক ব পৰা নাই",
            "কথা স্পষ্ট নহয়",
            "হাত দুৰ্বল",
            "এক ফাল দুৰ্বল",
            "mukh beka",
            "kotha kobo pora nai",
            "चेहरा लटक",
            "मुंह टेढ़ा",
            "बोल नहीं पा",
            "जुबान लड़खड़ा",
        ],
        "CRITICAL: The symptoms you described (such as face drooping, slurred or inability to speak, or one-sided weakness) "
        "are classic warning signs of a STROKE. This is a medical emergency. "
        "Call 108 immediately. Do not drive. Note the exact time symptoms started.",
    ),
    (
        "chest_pain",
        [
            "chest pain",
            "chest pressure",
            "chest tightness",
            "heart attack",
            "crushing chest",
            "bukur bish",
            "bukur bikh",
            "bukut bish",
            "bukut bikh",
            "বুকুৰ বিষ",
            "বুকুত বিষ",
            "seene me dard",
            "chhati me dard",
            "सीने में दर्द",
            "छाती में दर्द",
        ],
        "CRITICAL: Chest pain can indicate a heart attack or other life-threatening condition. "
        "Have the person sit or lie down comfortably. "
        "If prescribed, give aspirin (325 mg) to chew. Call 108 immediately.",
    ),
    (
        "breathing_difficulty",
        [
            "can not breathe",
            "unable to breathe",
            "not breathing",
            "stopped breathing",
            "difficulty breathing",
            "shortness of breath",
            "শ্বাস ল'ব পৰা নাই",
            "শ্বাস ল ব পৰা নাই",
            "উশাহ ল'ব পৰা নাই",
            "sah lobo pora nai",
            "saas lene me dikkat",
            "सांस नहीं आ",
            "सांस लेने में तकलीफ",
        ],
        "CRITICAL: Severe difficulty breathing requires immediate emergency attention. "
        "Sit the person upright to ease breathing and loosen tight clothing. "
        "Call 108 immediately.",
    ),
    (
        "seizure",
        [
            "seizure",
            "seizures",
            "convulsion",
            "convulsions",
            "shaking uncontrollably",
            "jhatkhe aana",
            "মিৰ্গী",
            "মৃগী",
            "জিকাৰি উঠা",
            "दौरा पड़",
            "मिर्गी",
        ],
        "CRITICAL: Seizure detected. Place the person on their side to prevent choking. "
        "Clear the area of hard objects and do NOT put anything in their mouth. "
        "Time the seizure and call 108 immediately.",
    ),
    (
        "loss_of_consciousness",
        [
            "unconscious",
            "unresponsive",
            "passed out",
            "not responding",
            "loss of consciousness",
            "অচেতন",
            "জ্ঞান হেৰুৱা",
            "বেহুঁচ",
            "बेहोश",
            "अचेत",
        ],
        "CRITICAL: The patient is unconscious or unresponsive. Check breathing immediately. "
        "If not breathing, begin CPR if trained. Call 108 immediately and stay on the line.",
    ),
    (
        "thunderclap_headache",
        [
            "worst headache",
            "thunderclap headache",
            "sudden severe headache",
        ],
        "CRITICAL: A sudden, extremely severe headache (thunderclap headache) can indicate "
        "a brain bleed or aneurysm. This requires IMMEDIATE emergency care. "
        "Call 108 right now. Do not take pain relievers and wait.",
    ),
    (
        "ear_bleeding",
        [
            "blood from ear",
            "ear bleeding",
            "bleeding from ear",
        ],
        "CRITICAL: Bleeding from the ear after a head injury can indicate a skull fracture "
        "or serious brain trauma. Keep the patient still, do NOT insert anything in the ear, "
        "and call 108 immediately.",
    ),
    (
        "head_trauma_bleed",
        [
            "bleeding from head",
            "head is bleeding",
        ],
        "CRITICAL: Bleeding from the head indicates trauma that may involve internal injury. "
        "Apply gentle pressure with a clean cloth. Keep the patient calm and still. Call 108 immediately.",
    ),
]


def _normalize_for_red_flags(text: str) -> Tuple[str, str, List[str]]:
    """
    Normalizes Unicode, apostrophes, contractions, and punctuation for red-flag detection.
    Returns (unicode_normalized, ascii_normalized, ascii_tokens).
    """
    if not text:
        return "", "", []

    norm = unicodedata.normalize("NFC", text)
    norm = norm.replace("\u2019", "'").replace("\u2018", "'").replace("`", "'")
    norm = norm.lower().strip()

    for pattern, repl in _CONTRACTION_PATTERNS:
        norm = pattern.sub(repl, norm)

    # Collapse whitespace cleanly while keeping Indic script intact
    unicode_clean = re.sub(r"\s+", " ", norm).strip()
    ascii_clean = re.sub(r"[^a-z0-9\s]", " ", unicode_clean)
    ascii_clean = re.sub(r"\s+", " ", ascii_clean).strip()
    ascii_tokens = ascii_clean.split() if ascii_clean else []
    return unicode_clean, ascii_clean, ascii_tokens


def _tokens_match_with_edit_distance(term_tokens: List[str], text_tokens: List[str]) -> bool:
    """
    Checks that every token in `term_tokens` aligns with a token in `text_tokens`
    within Levenshtein distance <= 1 (exact match required for short tokens <= 3 chars)
    and within a tight local window.
    """
    if not term_tokens or not text_tokens:
        return False

    matched_positions: List[int] = []
    for t_tok in term_tokens:
        max_dist = 0 if len(t_tok) <= 3 else 1
        found_idx: Optional[int] = None
        for idx, q_tok in enumerate(text_tokens):
            if abs(len(t_tok) - len(q_tok)) > max_dist:
                continue
            if Levenshtein.distance(t_tok, q_tok) <= max_dist:
                found_idx = idx
                break
        if found_idx is None:
            return False
        matched_positions.append(found_idx)

    if len(matched_positions) == 1:
        return True
    # Ensure matched words appear near each other (prevents unrelated cross-sentence hits)
    span = max(matched_positions) - min(matched_positions)
    return span <= len(term_tokens) + 3


def detect_red_flags(text: str) -> Optional[Dict[str, Any]]:
    """
    Typo-tolerant, first-priority Emergency Red-Flag detector.
    Normalizes contractions/punctuation and applies RapidFuzz partial_ratio (>= 82)
    plus token-level edit distance (<= 1) across English, Axomish, Assamese, and Hindi terms.
    Returns structured emergency info if a red flag is detected, else None.
    """
    if not text or not text.strip():
        return None

    unicode_norm, ascii_norm, ascii_tokens = _normalize_for_red_flags(text)
    unicode_no_punct = re.sub(r"['\",.!?;:()\[\]{}\-]+", " ", unicode_norm)
    unicode_no_punct = re.sub(r"\s+", " ", unicode_no_punct).strip()

    matched_entries: List[Tuple[str, str, str, float]] = []

    for symptom_key, terms, advice_en in _RED_FLAG_SPECS:
        for term in terms:
            is_ascii = all(ord(ch) < 128 for ch in term)
            if not is_ascii:
                term_norm = unicodedata.normalize("NFC", term).replace("\u2019", "'").replace("\u2018", "'").lower().strip()
                term_no_punct = re.sub(r"['\",.!?;:()\[\]{}\-]+", " ", term_norm)
                term_no_punct = re.sub(r"\s+", " ", term_no_punct).strip()
                if term_norm in unicode_norm or term_no_punct in unicode_no_punct:
                    matched_entries.append((symptom_key, term, advice_en, 100.0))
                    break
                if len(term_no_punct) >= 6 and fuzz.partial_ratio(term_no_punct, unicode_no_punct) >= 88.0:
                    matched_entries.append((symptom_key, term, advice_en, 90.0))
                    break
                continue

            if not ascii_norm:
                continue

            term_clean = re.sub(r"[^a-z0-9\s]", " ", term.lower()).strip()
            term_clean = re.sub(r"\s+", " ", term_clean)
            term_tokens = term_clean.split()

            # 1. Exact phrase match with word boundaries
            if re.search(rf"\b{re.escape(term_clean)}\b", ascii_norm):
                matched_entries.append((symptom_key, term, advice_en, 100.0))
                break

            # 2. Fuzzy match (RapidFuzz partial_ratio >= 82 AND token-level edit distance <= 1)
            if len(term_clean) >= 6:
                p_score = fuzz.partial_ratio(term_clean, ascii_norm)
                t_score = fuzz.token_set_ratio(term_clean, ascii_norm) if len(term_tokens) >= 2 else p_score
                if (p_score >= 82.0 or t_score >= 88.0) and _tokens_match_with_edit_distance(term_tokens, ascii_tokens):
                    matched_entries.append((symptom_key, term, advice_en, max(p_score, t_score)))
                    break

    if not matched_entries:
        return None

    primary_key, primary_term, primary_advice, best_score = matched_entries[0]
    return {
        "is_emergency": True,
        "severity": "EMERGENCY",
        "triage_level": "critical",
        "label": "Critical / Emergency",
        "symptom_key": primary_key,
        "matched_term": primary_term,
        "matched_terms": [entry[1] for entry in matched_entries],
        "confidence": round(best_score, 2),
        "response": primary_advice,
        "source": "red_flag_detector",
    }


class AIFallbackAdapter:
    """
    Decoupled adapter interface for upstream generative AI providers (Gemini, OpenAI, Custom HTTP).
    Operates in standby/scaffold mode until valid credentials are supplied.
    """

    def __init__(self):
        self.last_ai_error_code: Optional[Any] = None
        self.reload_config()

    def reload_config(self):
        """Read configuration from environment variables."""
        env_provider = os.getenv("AI_PROVIDER", "").strip().lower()
        raw_ai_key = os.getenv("AI_API_KEY", "").strip()
        raw_gemini_key = os.getenv("GEMINI_API_KEY", "").strip()

        if env_provider in ("disabled", "false", "off"):
            self.provider = env_provider
            self.api_key = raw_ai_key
        elif (not env_provider or env_provider == "none") and raw_gemini_key and raw_gemini_key not in ("YOUR_API_KEY_HERE", "placeholder"):
            self.provider = "gemini"
            self.api_key = raw_gemini_key
        else:
            self.provider = env_provider or "none"
            self.api_key = raw_ai_key or raw_gemini_key

        self.endpoint_url = os.getenv("AI_ENDPOINT_URL", "").strip()
        self.model_name = (os.getenv("AI_MODEL_NAME", "") or DEFAULT_GEMINI_MODEL).strip()
        self.fallback_model_name = (os.getenv("AI_FALLBACK_MODEL_NAME", "") or DEFAULT_GEMINI_FALLBACK_MODEL).strip()
        self.system_prompt = os.getenv(
            "AI_SYSTEM_PROMPT",
            "You are NeuroBuddyy, an empathetic, evidence-based neurological health information assistant. "
            "Provide helpful, concise, and medically grounded health guidance with safety disclaimers. "
            "When referencing patient NeuroScore or live vitals provided in context, only cite the exact values provided."
        ).strip()
        try:
            self.timeout_seconds = float(os.getenv("AI_TIMEOUT_SECONDS", "10.0"))
        except (ValueError, TypeError):
            self.timeout_seconds = 10.0

    def is_active(self) -> bool:
        """
        Determines whether the live AI adapter is active.
        Returns False if provider is 'none'/disabled, or api_key is missing/placeholder.
        """
        if not self.provider or self.provider in ("none", "disabled", "false", "off"):
            return False
        if not self.api_key or self.api_key in ("YOUR_API_KEY_HERE", "placeholder"):
            return False
        return True

    def get_status(self) -> Dict[str, Any]:
        """Returns non-sensitive configuration status for telemetry/audit (never leaks API keys)."""
        active = self.is_active()
        return {
            "active": active,
            "ai_provider_configured": active,
            "provider": self.provider,
            "ai_model": self.model_name,
            "model_name": self.model_name,
            "fallback_model": self.fallback_model_name,
            "has_endpoint": bool(self.endpoint_url),
            "has_key": bool(self.api_key and self.api_key not in ("YOUR_API_KEY_HERE", "placeholder")),
            "last_ai_error_code": self.last_ai_error_code,
            "timeout_seconds": self.timeout_seconds,
        }

    @staticmethod
    def _format_context_block(context: Optional[Dict[str, Any]]) -> str:
        """Formats optional conversation history, NeuroScore, and vitals for the LLM prompt."""
        if not context or not isinstance(context, dict):
            return ""

        sections: List[str] = []

        active_symptom = context.get("active_symptom")
        if active_symptom:
            sections.append(f"Active symptom context: {active_symptom}")

        neuroscore = context.get("neuroscore")
        if isinstance(neuroscore, dict) and neuroscore:
            score_val = neuroscore.get("score") if neuroscore.get("score") is not None else neuroscore.get("total_score")
            cat = neuroscore.get("category", "")
            flags = neuroscore.get("risk_flags") or []
            parts = []
            if score_val is not None:
                parts.append(f"score={score_val}/100")
            if cat:
                parts.append(f"category={cat}")
            if flags:
                parts.append(f"risk_flags={'; '.join(str(f) for f in flags[:3])}")
            if parts:
                sections.append("Patient NeuroScore: " + ", ".join(parts))

        vitals = context.get("vitals")
        if isinstance(vitals, dict) and vitals:
            v_parts = []
            if vitals.get("bpm") is not None:
                v_parts.append(f"pulse={vitals.get('bpm')} BPM (finger={bool(vitals.get('finger', True))})")
            if vitals.get("tempC") is not None:
                v_parts.append(f"temp={vitals.get('tempC')} C")
            if vitals.get("humidity") is not None:
                v_parts.append(f"humidity={vitals.get('humidity')}%")
            if v_parts:
                sections.append("Patient Live Vitals: " + ", ".join(v_parts))

        history = context.get("history")
        if isinstance(history, list) and history:
            hist_lines: List[str] = []
            for turn in history[-6:]:
                if isinstance(turn, dict):
                    role = str(turn.get("role") or turn.get("sender") or "user").upper()
                    msg = str(turn.get("text") or turn.get("content") or "").strip()
                    if msg:
                        hist_lines.append(f"- {role}: {msg[:300]}")
                elif isinstance(turn, str) and turn.strip():
                    hist_lines.append(f"- {turn.strip()[:300]}")
            if hist_lines:
                sections.append("Recent Conversation History:\n" + "\n".join(hist_lines))

        return "\n".join(sections)

    def route_query(self, user_query: str, context: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        Routes an open-ended/unmatched/personalized user query through the AI fallback layer.
        Normalizes the response format so downstream callers receive a uniform schema.
        """
        query_clean = (user_query or "").strip()
        if not query_clean:
            return {
                "ok": False,
                "error": "Empty query received by fallback adapter",
                "source": "ai_fallback",
            }

        # 1. Inactive standby mode
        if not self.is_active():
            logger.info("[AIFallback] Adapter in STANDBY mode (provider='%s', key_set=%s)", self.provider, bool(self.api_key))
            return {
                "ok": True,
                "active": False,
                "source": "ai_fallback_scaffold",
                "is_emergency": False,
                "triage_level": "unknown",
                "label": "AI Fallback (Standby)",
                "response": (
                    "I couldn't locate an exact match in our verified neurological knowledge base. "
                    "The modular AI Fallback Layer is currently in ready-to-plug standby mode and "
                    "will automatically provide comprehensive AI responses once an API key is connected."
                ),
                "suggestions": [
                    "What are the symptoms of migraine?",
                    "What is a tension headache?",
                    "When should I see a neurologist?",
                    "What causes sudden dizziness?",
                ],
                "provider": self.provider or "unconfigured",
                "model": self.model_name,
            }

        # 2. Active dispatch mode
        logger.info("[AIFallback] Actively dispatching query to provider '%s' (model='%s')", self.provider, self.model_name)
        try:
            return self._dispatch_to_provider(query_clean, context)
        except requests.Timeout:
            self.last_ai_error_code = "timeout"
            logger.warning("[AIFallback] Request to %s timed out after %.1fs", self.provider, self.timeout_seconds)
            return {
                "ok": False,
                "active": True,
                "source": "ai_fallback_timeout",
                "is_emergency": False,
                "triage_level": "unknown",
                "label": "AI Assistant (Timeout)",
                "response": "The AI assistant took too long to respond. Please try again or select from the suggested questions below.",
                "suggestions": [
                    "What are common migraine triggers?",
                    "Emergency symptoms for neurological care",
                ],
            }
        except requests.HTTPError as exc:
            status_code = exc.response.status_code if getattr(exc, "response", None) is not None else "http_error"
            self.last_ai_error_code = status_code
            logger.error("[AIFallback] HTTP error %s from provider %s", status_code, self.provider)
            return {
                "ok": False,
                "active": True,
                "source": "ai_fallback_error",
                "error_code": status_code,
                "is_emergency": False,
                "triage_level": "unknown",
                "label": "AI Assistant (Error)",
                "response": "We encountered an issue reaching the AI health service. Please consult a physician or retry shortly.",
                "suggestions": [],
            }
        except Exception as exc:
            self.last_ai_error_code = type(exc).__name__
            logger.error("[AIFallback] Error dispatching to %s (%s)", self.provider, type(exc).__name__)
            return {
                "ok": False,
                "active": True,
                "source": "ai_fallback_error",
                "is_emergency": False,
                "triage_level": "unknown",
                "label": "AI Assistant (Error)",
                "response": "We encountered an issue reaching the AI health service. Please consult a physician or retry shortly.",
                "suggestions": [],
            }

    def _dispatch_to_provider(self, query: str, context: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Provider-specific dispatching implementation with Gemini automatic fallback."""
        context_block = self._format_context_block(context)
        prompt_body = f"{self.system_prompt}\n\n"
        if context_block:
            prompt_body += f"Patient Context:\n{context_block}\n\n"
        prompt_body += f"Patient Query: {query}"

        if self.provider == "gemini":
            models_to_try = [self.model_name]
            if not self.endpoint_url and self.fallback_model_name and self.fallback_model_name != self.model_name:
                models_to_try.append(self.fallback_model_name)

            last_resp: Optional[requests.Response] = None
            for idx, model_candidate in enumerate(models_to_try):
                endpoint = self.endpoint_url or (
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model_candidate}:generateContent"
                )
                headers = {
                    "Content-Type": "application/json",
                    "x-goog-api-key": self.api_key,
                }
                payload = {
                    "contents": [
                        {
                            "parts": [
                                {"text": prompt_body}
                            ]
                        }
                    ]
                }
                resp = requests.post(endpoint, json=payload, headers=headers, timeout=self.timeout_seconds)
                last_resp = resp
                if resp.status_code in (403, 404) and idx + 1 < len(models_to_try):
                    self.last_ai_error_code = resp.status_code
                    logger.warning(
                        "[AIFallback] Gemini model '%s' returned HTTP %d; falling back to '%s'",
                        model_candidate, resp.status_code, models_to_try[idx + 1]
                    )
                    continue

                resp.raise_for_status()
                self.last_ai_error_code = None
                data = resp.json()
                candidates = data.get("candidates", [])
                reply_text = ""
                if candidates:
                    parts = candidates[0].get("content", {}).get("parts", [])
                    if parts:
                        reply_text = parts[0].get("text", "")
                return self._normalize_response(
                    reply_text or "No response generated by AI provider.",
                    model_used=model_candidate,
                )

            if last_resp is not None:
                last_resp.raise_for_status()
            return self._normalize_response("No response generated by AI provider.")

        elif self.provider in ("openai", "custom"):
            endpoint = self.endpoint_url or "https://api.openai.com/v1/chat/completions"
            headers = {
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            }
            user_content = f"{context_block}\n\n{query}" if context_block else query
            payload = {
                "model": self.model_name,
                "messages": [
                    {"role": "system", "content": self.system_prompt},
                    {"role": "user", "content": user_content},
                ],
                "temperature": 0.4,
            }
            resp = requests.post(endpoint, json=payload, headers=headers, timeout=self.timeout_seconds)
            resp.raise_for_status()
            self.last_ai_error_code = None
            data = resp.json()
            reply_text = data["choices"][0]["message"]["content"]
            return self._normalize_response(reply_text, model_used=self.model_name)

        else:
            return {
                "ok": False,
                "error": f"Unsupported AI_PROVIDER: {self.provider}",
                "source": "ai_fallback",
            }

    def _normalize_response(self, text: str, model_used: Optional[str] = None) -> Dict[str, Any]:
        """Normalizes output string to the unified response schema."""
        return {
            "ok": True,
            "active": True,
            "source": "ai_fallback",
            "is_emergency": False,
            "triage_level": "mild",
            "label": "AI Health Assistant",
            "response": text.strip(),
            "provider": self.provider,
            "model": model_used or self.model_name,
        }


# Global singleton instance
ai_fallback_adapter = AIFallbackAdapter()
