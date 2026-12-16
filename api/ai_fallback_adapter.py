"""
ai_fallback_adapter.py - Context-Aware AI & Synthesized Clinical Fallback Layer

Supports Google Gemini Free Tier (`gemini-2.5-flash-lite` with automatic fallback
to `gemini-2.5-flash` on HTTP 403/404 via `GEMINI_API_KEY` or `AI_API_KEY`),
OpenAI / Custom HTTP endpoints, typo-tolerant red-flag escalation across
English/Assamese/Axomish/Hindi/Hinglish, and helpful local synthesis from FTS5 RAG
snippets, NeuroScore trends, and ESP8266 vitals when no external LLM key is set.
"""

from __future__ import annotations

import logging
import os
import re
import unicodedata
from typing import Any, Dict, List, Optional, Tuple

import requests
from rapidfuzz import fuzz
from rapidfuzz.distance import Levenshtein

logger = logging.getLogger("neurobuddyy.ai_fallback")

DEFAULT_GEMINI_MODEL = "gemini-2.5-flash-lite"
DEFAULT_GEMINI_FALLBACK_MODEL = "gemini-2.5-flash"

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

# Critical neurological, cardiac, and crisis red-flag specs:
# (symptom_key, label, phrases, critical_advice_en)
_RED_FLAG_SPECS: List[Tuple[str, str, List[str], str]] = [
    (
        "stroke_sign",
        "Possible acute stroke sign (FAST warning)",
        [
            "face drooping",
            "facial drooping",
            "mouth drooping",
            "face twisted",
            "slurred speech",
            "can not speak",
            "unable to speak",
            "speech slurred",
            "one side weak",
            "one side weakness",
            "one sided weakness",
            "one sided paralysis",
            "arm weakness",
            "arm numbness",
            "sudden weakness",
            "sudden numbness",
            "sudden paralysis",
            "sudden confusion",
            "mukh beka",
            "kotha kobo pora nai",
            "hat dubol",
            "haath sunn",
            "chehra tedha",
            "chehra latak",
            "bolne me dikkat",
            "মুখ বেঁকা",
            "চেহৰা বেঁকা",
            "কথা ক'ব পৰা নাই",
            "কথা ক ব পৰা নাই",
            "কথা ক'বলৈ অসুবিধা",
            "কথা স্পষ্ট নহয়",
            "হাত দুৰ্বল",
            "এক ফাল দুৰ্বল",
            "চেहरा लटक",
            "चेहरा टेढ़ा",
            "बोलने में दिक्कत",
            "बोलने में कठिनाई",
            "बोल नहीं पा",
            "जुबान लड़खड़ा",
        ],
        "CRITICAL: The symptoms you described (such as face drooping, slurred or inability to speak, or one-sided weakness) "
        "are classic warning signs of a STROKE. This is a medical emergency. "
        "Call 108 immediately. Do not drive. Note the exact time symptoms started.",
    ),
    (
        "chest_pain",
        "Severe chest pain / cardiac red flag",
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
            "seene me dard",
            "chhati me dard",
            "বুকুৰ বিষ",
            "বুকুত বিষ",
            "सीने में दर्द",
            "छाती में दर्द",
        ],
        "CRITICAL: Chest pain can indicate a heart attack or other life-threatening condition. "
        "Have the person sit or lie down comfortably. "
        "If prescribed, give aspirin (325 mg) to chew. Call 108 immediately.",
    ),
    (
        "breathing_difficulty",
        "Severe breathing difficulty emergency",
        [
            "can not breathe",
            "unable to breathe",
            "not breathing",
            "stopped breathing",
            "difficulty breathing",
            "shortness of breath",
            "severe breathlessness",
            "sah lobo pora nai",
            "saas lene me dikkat",
            "শ্বাস ল'ব পৰা নাই",
            "শ্বাস ল ব পৰা নাই",
            "উশাহ ল'ব পৰা নাই",
            "सांस नहीं आ",
            "सांस लेने में तकलीफ",
            "सांस लेने में दिक्कत",
        ],
        "CRITICAL: Severe difficulty breathing requires immediate attention. "
        "Sit the person upright to ease breathing. Loosen tight clothing. "
        "Call 108 immediately if the condition does not improve within 1-2 minutes.",
    ),
    (
        "seizure",
        "Active seizure or convulsion warning",
        [
            "seizure",
            "seizures",
            "convulsion",
            "convulsions",
            "status epilepticus",
            "shaking uncontrollably",
            "khichuni",
            "mirgi",
            "jhatkhe aana",
            "jhatke",
            "খিঁচুনি",
            "মিৰ্গী",
            "মৃগী",
            "জিকাৰি উঠা",
            "मिर्गी",
            "दौरा",
        ],
        "CRITICAL: Seizure detected. Place the person on their side to prevent choking. "
        "Clear the area of hard objects. Do NOT put anything in their mouth. "
        "Time the seizure. If it lasts more than 5 minutes, call 108 immediately.",
    ),
    (
        "loss_of_consciousness",
        "Loss of consciousness / fainting emergency",
        [
            "unconscious",
            "unresponsive",
            "passed out",
            "passing out",
            "fainted",
            "not responding",
            "loss of consciousness",
            "behosh",
            "gyan herua",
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
        "Sudden severe ('thunderclap') headache red flag",
        [
            "worst headache",
            "thunderclap headache",
            "sudden severe headache",
            "bohut jor matha bikh",
            "bahut tez sir dard",
        ],
        "CRITICAL: A sudden, extremely severe headache (thunderclap headache) can indicate "
        "a brain bleed or aneurysm. This requires IMMEDIATE emergency care. "
        "Call 108 right now. Do not take pain relievers and wait.",
    ),
    (
        "ear_bleeding",
        "Bleeding from ear after trauma",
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
        "Bleeding from head trauma",
        [
            "bleeding from head",
            "head is bleeding",
        ],
        "CRITICAL: Bleeding from the head indicates trauma that may involve internal injury. "
        "Apply gentle pressure with a clean cloth. Keep the patient calm and still. Call 108 immediately.",
    ),
    (
        "mental_health_crisis",
        "Immediate mental health crisis",
        [
            "suicide",
            "suicidal",
            "kill myself",
            "end my life",
            "want to die",
            "self harm",
        ],
        "CRITICAL: If you are experiencing thoughts of self-harm or suicide, please reach out "
        "for immediate support. Call 108 / 112 or India's Tele-MANAS helpline (14416 / 1800-891-4416) right now.",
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
    span = max(matched_positions) - min(matched_positions)
    return span <= len(term_tokens) + 3


def detect_red_flags_detailed(text: str) -> Optional[Dict[str, Any]]:
    """
    Typo-tolerant, first-priority Emergency Red-Flag detector.
    Normalizes contractions/punctuation and applies RapidFuzz partial_ratio (>= 82)
    plus token-level edit distance (<= 1) across English, Axomish, Assamese, and Hindi terms.
    Returns structured emergency metadata if matched, else None.
    """
    if not text or not text.strip():
        return None

    unicode_norm, ascii_norm, ascii_tokens = _normalize_for_red_flags(text)
    unicode_no_punct = re.sub(r"['\",.!?;:()\[\]{}\-]+", " ", unicode_norm)
    unicode_no_punct = re.sub(r"\s+", " ", unicode_no_punct).strip()

    matched_entries: List[Tuple[str, str, str, str, float]] = []

    for symptom_key, desc_label, terms, advice_en in _RED_FLAG_SPECS:
        for term in terms:
            is_ascii = all(ord(ch) < 128 for ch in term)
            if not is_ascii:
                term_norm = unicodedata.normalize("NFC", term).replace("\u2019", "'").replace("\u2018", "'").lower().strip()
                term_no_punct = re.sub(r"['\",.!?;:()\[\]{}\-]+", " ", term_norm)
                term_no_punct = re.sub(r"\s+", " ", term_no_punct).strip()
                if term_norm in unicode_norm or term_no_punct in unicode_no_punct:
                    matched_entries.append((symptom_key, desc_label, term, advice_en, 100.0))
                    break
                if len(term_no_punct) >= 6 and fuzz.partial_ratio(term_no_punct, unicode_no_punct) >= 88.0:
                    matched_entries.append((symptom_key, desc_label, term, advice_en, 90.0))
                    break
                continue

            if not ascii_norm:
                continue

            term_clean = re.sub(r"[^a-z0-9\s]", " ", term.lower()).strip()
            term_clean = re.sub(r"\s+", " ", term_clean)
            term_tokens = term_clean.split()

            if re.search(rf"\b{re.escape(term_clean)}\b", ascii_norm):
                matched_entries.append((symptom_key, desc_label, term, advice_en, 100.0))
                break

            if len(term_clean) >= 6:
                p_score = fuzz.partial_ratio(term_clean, ascii_norm)
                t_score = fuzz.token_set_ratio(term_clean, ascii_norm) if len(term_tokens) >= 2 else p_score
                if (p_score >= 82.0 or t_score >= 88.0) and _tokens_match_with_edit_distance(term_tokens, ascii_tokens):
                    matched_entries.append((symptom_key, desc_label, term, advice_en, max(p_score, t_score)))
                    break

    if not matched_entries:
        return None

    primary_key, _, primary_term, primary_advice, best_score = matched_entries[0]
    return {
        "is_emergency": True,
        "severity": "EMERGENCY",
        "triage_level": "critical",
        "label": "Critical / Emergency",
        "symptom_key": primary_key,
        "matched_term": primary_term,
        "matched_terms": [entry[2] for entry in matched_entries],
        "descriptions": [entry[1] for entry in matched_entries],
        "confidence": round(best_score, 2),
        "response": primary_advice,
        "source": "red_flag_detector",
    }


def detect_red_flags(text: str) -> List[str]:
    """Return list of triggered clinical emergency red-flag descriptions."""
    hit = detect_red_flags_detailed(text)
    return list(hit.get("descriptions", [])) if hit else []


class AIFallbackAdapter:
    """
    Context-aware generative AI adapter (Gemini free tier / OpenAI / custom)
    with automatic Gemini 3.5 -> 3.8 model fallback on HTTP 403/404, non-diagnostic
    safety guardrails, and rich local FTS5 fallback synthesis.
    """

    DEFAULT_SYSTEM_PROMPT = (
        "You are NeuroBuddyy.AI, an offline-capable multilingual (English, Hindi, Assamese) "
        "health & mental well-being PWA built to make clinical guidance, symptom education, "
        "hospital location, and doctor connection accessible. You provide supportive, "
        "evidence-based guidance that is strictly educational and non-diagnostic. Never "
        "claim certainty or diagnose disease. When any linked vitals (HR, temperature), "
        "NeuroScore trends, or medical report terms are provided in context, weave them "
        "gently into actionable wellness advice. \n\n"
        "CRITICAL SAFETY DISCLAIMER: NeuroBuddyy.AI is not a substitute for professional "
        "medical advice, diagnosis, or treatment. Always seek the advice of a qualified "
        "healthcare provider with any questions you may have regarding a medical condition. "
        "In case of emergency, dial 112 / 108 immediately.\n\n"
        "USER LANGUAGE INSTRUCTION: Always reply in the user's selected language "
        "(en, hi, or as). Detect the user's language from their query and respond "
        " accordingly. Do not translate or mix languages unless the user explicitly "
        "requests it.\n\n"
        "KEY FEATURES to reference if relevant:\n"
        "• AI & Clinical Q&A Chat\n"
        "• Symptoms Gallery & OCR\n"
        "• Emergency SOS\n"
        "• Hospital Locator\n"
        "• Connect to Doctor\n"
        "• Personal Well-Being Support\n\n"
        "WEARABLE CLARIFICATION (if hardware questions): The optional NodeMCU ESP8266 "
        "wearable watch (with dedicated temperature/humidity sensor, pulse sensor, GPS "
        "module, and LCD display) acts solely as a supportive watch streaming real-time "
        "user data to the website — the website provides the guidance and fills the "
        "accessibility gap while the watch supports it.\n\n"
        "If red-flag symptoms (stroke FAST signs, seizure, chest pain, unconsciousness, "
        "severe breathing trouble) appear, urgently instruct the user to dial 108 / 112 "
        "immediately and seek emergency hospital care."
    )

    def __init__(self) -> None:
        self.last_ai_error_code: Optional[Any] = None
        self.reload_config()

    def reload_config(self) -> None:
        raw_provider = os.getenv("AI_PROVIDER", "").strip().lower()
        gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
        ai_key = os.getenv("AI_API_KEY", "").strip()

        if raw_provider in ("disabled", "off", "false"):
            self.provider = raw_provider
            self.api_key = ""
        elif raw_provider and raw_provider != "none":
            self.provider = raw_provider
            self.api_key = ai_key or (gemini_key if raw_provider == "gemini" else "")
        elif gemini_key:
            self.provider = "gemini"
            self.api_key = gemini_key
        else:
            self.provider = raw_provider or "none"
            self.api_key = ai_key

        self.endpoint_url = os.getenv("AI_ENDPOINT_URL", "").strip()
        self.model_name = (os.getenv("AI_MODEL_NAME", "") or DEFAULT_GEMINI_MODEL).strip()
        self.fallback_model_name = (os.getenv("AI_FALLBACK_MODEL_NAME", "") or DEFAULT_GEMINI_FALLBACK_MODEL).strip()
        self.system_prompt = os.getenv("AI_SYSTEM_PROMPT", self.DEFAULT_SYSTEM_PROMPT).strip()
        try:
            self.timeout_seconds = float(os.getenv("AI_TIMEOUT_SECONDS", "12.0"))
        except (ValueError, TypeError):
            self.timeout_seconds = 12.0

    def is_active(self) -> bool:
        if not self.provider or self.provider in ("none", "disabled", "false", "off"):
            return False
        if not self.api_key or self.api_key in ("YOUR_API_KEY_HERE", "placeholder"):
            return False
        return True

    def get_status(self) -> Dict[str, Any]:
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
    def _build_context_block(context: Optional[Dict[str, Any]]) -> str:
        if not context or not isinstance(context, dict):
            return ""
        sections: List[str] = []

        active_symptom = context.get("active_symptom")
        if active_symptom:
            sections.append(f"Active Symptom Context: {active_symptom}")

        ns = context.get("neuroscore")
        if isinstance(ns, dict):
            score_val = ns.get("total_score") if ns.get("total_score") is not None else ns.get("score")
            if score_val is not None:
                flags = ", ".join(str(x) for x in (ns.get("risk_flags") or [])[:3]) or "none"
                sections.append(
                    f"Latest NeuroScore Wellness Self-Check: {score_val}/100 "
                    f"({ns.get('category', 'N/A')}); Risk flags: {flags}."
                )

        vit = context.get("vitals")
        if isinstance(vit, dict) and (vit.get("bpm") is not None or vit.get("tempC") is not None):
            sections.append(
                f"Latest Connected Sensor Vitals: BPM={vit.get('bpm')}, "
                f"Temp={vit.get('tempC')}C, FingerOnSensor={vit.get('finger')}, "
                f"GPSFix={vit.get('gpsFix')}."
            )

        hist = context.get("history")
        if isinstance(hist, list) and hist:
            lines = []
            for turn in hist[-4:]:
                if isinstance(turn, dict):
                    role = str(turn.get("role", "user")).upper()
                    txt = str(turn.get("text", "")).strip()[:240]
                    if txt:
                        lines.append(f"  - {role}: {txt}")
            if lines:
                sections.append("Recent Conversation Turns:\n" + "\n".join(lines))

        snippets = context.get("rag_snippets")
        if isinstance(snippets, list) and snippets:
            lines = []
            for snip in snippets[:3]:
                if isinstance(snip, dict):
                    q = str(snip.get("question", "")).strip()
                    a = str(snip.get("answer", "")).strip()[:320]
                    if q and a:
                        lines.append(f"  - Q: {q}\n    A: {a}")
            if lines:
                sections.append("Verified Knowledge Base References:\n" + "\n".join(lines))

        lang = context.get("language")
        if lang and str(lang).lower() not in ("en", "eng", "auto"):
            sections.append(f"User Preferred Language Code: {lang}")

        return "\n\n".join(sections)

    @staticmethod
    def _extract_report_highlights(query_clean: str) -> Optional[str]:
        if "summarize & highlight key terms in this report text:" not in query_clean.lower():
            return None
        raw_body = query_clean.split(":", 1)[1].strip() if ":" in query_clean else query_clean
        raw_lines = [ln.strip() for ln in raw_body.splitlines() if ln.strip()]
        metric_lines = [
            ln for ln in raw_lines
            if re.search(r"(\d+(?:\.\d+)?\s*(?:mg/dl|g/dl|u/l|mmhg|bpm|mmol|%|f|c)|normal|high|low|abnormal|mri|ct|eeg|ecg|impression|diagnosis|finding)", ln, re.I)
        ][:6]
        neuro_terms = sorted(set(re.findall(
            r"\b(?:mri|ct scan|eeg|ecg|emg|hemorrhage|infarct|ischemia|migraine|seizure|neuropathy|vitamin b12|glucose|hba1c|cholesterol|tsh|platelet|hemoglobin|creatinine|sodium|potassium|bp)\b",
            raw_body,
            flags=re.IGNORECASE,
        )))
        parts = ["Here is a structured summary of the key items spotted in your uploaded report text:"]
        if neuro_terms:
            parts.append("Key Clinical Terms Detected: " + ", ".join(t.title() for t in neuro_terms[:8]) + ".")
        if metric_lines:
            parts.append("Highlighted Lines / Values:\n- " + "\n- ".join(metric_lines))
        else:
            parts.append(f"Preview excerpt reviewed ({len(raw_body)} characters). Ask about any specific test name or value (e.g., MRI impression, TSH, HbA1c) for plain-language context.")
        parts.append("Note: Always review official lab ranges and imaging impressions directly with your doctor.")
        return "\n\n".join(parts)

    def _synthesize_local_response(
        self,
        query: str,
        context: Optional[Dict[str, Any]] = None,
        red_flags: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        ctx = context or {}
        snippets = ctx.get("rag_snippets") if isinstance(ctx.get("rag_snippets"), list) else []
        suggestions = [str(s.get("question")) for s in snippets if isinstance(s, dict) and s.get("question")][:4]

        if red_flags:
            flag_str = "; ".join(red_flags[:2])
            return {
                "ok": True,
                "active": self.is_active(),
                "source": "red_flag_escalation",
                "is_emergency": True,
                "triage_level": "critical",
                "label": "Critical / Emergency",
                "response": (
                    f"CRITICAL EMERGENCY WARNING ({flag_str}): Please call 108 or 112 immediately "
                    "and go to the nearest emergency hospital. Do not drive yourself. If sudden "
                    "facial droop, arm weakness, or slurred speech occurred (FAST stroke check), "
                    "note the exact time symptoms started for emergency clinicians."
                ),
                "suggestions": suggestions or [
                    "What are the emergency signs of a stroke?",
                    "How to recognize seizure warning signs?",
                ],
                "provider": self.provider,
                "model": self.model_name,
            }

        report_summary = self._extract_report_highlights(query)
        parts: List[str] = []

        vit = ctx.get("vitals") if isinstance(ctx.get("vitals"), dict) else {}
        if vit.get("bpm") or vit.get("tempC"):
            bpm_val = vit.get("bpm")
            temp_val = vit.get("tempC")
            vitals_note = f"Linked sensor context: Heart Rate {bpm_val or 'N/A'} BPM, Temp {temp_val or 'N/A'}°C."
            try:
                if (bpm_val and float(bpm_val) > 130) or (temp_val and float(temp_val) >= 38.5):
                    vitals_note += " Current readings appear elevated—monitor closely and seek prompt medical evaluation if symptomatic."
            except (TypeError, ValueError):
                pass
            parts.append(vitals_note)

        ns = ctx.get("neuroscore") if isinstance(ctx.get("neuroscore"), dict) else {}
        ns_val = ns.get("total_score") if ns.get("total_score") is not None else ns.get("score")
        if ns_val is not None:
            parts.append(
                f"Recent NeuroScore Wellness check: {ns_val}/100 ({ns.get('category', 'Wellness Self-Check')})."
            )

        if report_summary:
            parts.append(report_summary)
            if snippets:
                parts.append(f"Related Knowledge Entry ({snippets[0]['question']}):\n{snippets[0]['answer']}")
            return {
                "ok": True,
                "active": self.is_active(),
                "source": "fts5_report_synthesizer",
                "is_emergency": False,
                "triage_level": "moderate",
                "label": "Report Highlights",
                "response": "\n\n".join(parts),
                "suggestions": suggestions,
                "provider": self.provider,
                "model": self.model_name,
            }

        if snippets:
            top = snippets[0]
            parts.append(f"{top['answer']}")
            if len(snippets) > 1:
                parts.append(f"Related guidance ({snippets[1]['question']}): {snippets[1]['answer']}")
            parts.append("Note: This educational summary comes from NeuroBuddyy's curated library and does not replace a physician consultation.")
            return {
                "ok": True,
                "active": self.is_active(),
                "source": "fts5_rag_synthesizer",
                "is_emergency": False,
                "triage_level": "none",
                "label": "Knowledge Summary",
                "response": "\n\n".join(parts),
                "suggestions": suggestions,
                "provider": self.provider,
                "model": self.model_name,
            }

        active_symptom = ctx.get("active_symptom")
        if active_symptom:
            parts.append(
                f"Regarding your **{active_symptom}**: if it does not improve by tomorrow, "
                "worsens, or lasts more than 48-72 hours, please consult a doctor. "
                "Seek immediate emergency care (**108**) if severe sudden worsening, high fever, "
                "stiff neck, confusion, vision changes, or weakness develops."
            )
        else:
            parts.append(
                "I couldn't find an exact topic match in our local Q&A library for that phrasing. "
                "Could you share your main symptom (e.g., headache, fever, dizziness, numbness, sleep pattern), "
                "how long it has lasted, and any warning signs? If symptoms are sudden or severe, dial 108 / 112 right away."
            )
        return {
            "ok": True,
            "active": self.is_active(),
            "source": "contextual_triage_synthesizer",
            "is_emergency": False,
            "triage_level": "unknown",
            "label": "Wellness Guidance",
            "response": "\n\n".join(parts),
            "suggestions": [
                "Fever",
                "Headache",
                "Dizziness",
                "Weakness",
            ],
            "provider": self.provider,
            "model": self.model_name,
        }

    def route_query(self, user_query: str, context: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        self.reload_config()
        query_clean = (user_query or "").strip()
        if not query_clean:
            return {
                "ok": False,
                "error": "Empty query received by fallback adapter",
                "source": "ai_fallback",
            }

        red_flags = detect_red_flags(query_clean)
        if red_flags and not self.is_active():
            return self._synthesize_local_response(query_clean, context=context, red_flags=red_flags)

        if not self.is_active():
            return self._synthesize_local_response(query_clean, context=context, red_flags=red_flags)

        logger.info("[AIFallback] Dispatching query to '%s' (model='%s')", self.provider, self.model_name)
        try:
            result = self._dispatch_to_provider(query_clean, context=context)
            if red_flags:
                result["is_emergency"] = True
                result["triage_level"] = "critical"
                result["label"] = "Critical / Emergency"
                if "108" not in result.get("response", ""):
                    result["response"] = (
                        f"URGENT WARNING ({'; '.join(red_flags[:2])}) — Dial 108 / 112 immediately!\n\n"
                        + result.get("response", "")
                    )
            snippets = (context or {}).get("rag_snippets") or []
            if "suggestions" not in result:
                result["suggestions"] = [str(s.get("question")) for s in snippets if isinstance(s, dict) and s.get("question")][:4]
            return result
        except requests.Timeout:
            self.last_ai_error_code = "timeout"
            logger.warning("[AIFallback] Provider %s timed out; falling back to local synthesis.", self.provider)
            return self._synthesize_local_response(query_clean, context=context, red_flags=red_flags)
        except requests.HTTPError as exc:
            status_code = exc.response.status_code if getattr(exc, "response", None) is not None else "http_error"
            self.last_ai_error_code = status_code
            logger.warning("[AIFallback] Provider %s HTTP %s; falling back to local synthesis.", self.provider, status_code)
            return self._synthesize_local_response(query_clean, context=context, red_flags=red_flags)
        except Exception as exc:
            self.last_ai_error_code = type(exc).__name__
            logger.warning("[AIFallback] Provider %s failed (%s); falling back to local synthesis.", self.provider, type(exc).__name__)
            return self._synthesize_local_response(query_clean, context=context, red_flags=red_flags)

    def translate_text(self, text: str, src_lang: str, tgt_lang: str) -> Optional[str]:
        """Lightweight single-turn Gemini translation helper for Render hosts without local ONNX."""
        self.reload_config()
        if not self.is_active() or self.provider != "gemini" or not text.strip():
            return None
        models_to_try = [self.model_name]
        if not self.endpoint_url and self.fallback_model_name and self.fallback_model_name != self.model_name:
            models_to_try.append(self.fallback_model_name)

        prompt = (
            f"Translate the following medical/patient text cleanly from {src_lang} to {tgt_lang}. "
            "Preserve placeholders like [[EMJ_0]] and [[URL_0]] verbatim. Output ONLY the translation.\n\n"
            + text.strip()
        )
        try:
            for idx, model_candidate in enumerate(models_to_try):
                endpoint = (
                    self.endpoint_url
                    or f"https://generativelanguage.googleapis.com/v1beta/models/{model_candidate}:generateContent"
                )
                resp = requests.post(
                    endpoint,
                    json={"contents": [{"parts": [{"text": prompt}]}]},
                    headers={"Content-Type": "application/json", "x-goog-api-key": self.api_key},
                    timeout=min(self.timeout_seconds, 8.0),
                )
                if resp.status_code in (403, 404) and idx + 1 < len(models_to_try):
                    self.last_ai_error_code = resp.status_code
                    continue
                if resp.status_code >= 400:
                    self.last_ai_error_code = resp.status_code
                resp.raise_for_status()
                self.last_ai_error_code = None
                data = resp.json()
                cands = data.get("candidates") or []
                if cands:
                    parts = cands[0].get("content", {}).get("parts") or []
                    if parts and parts[0].get("text"):
                        return str(parts[0]["text"]).strip()
        except requests.Timeout:
            self.last_ai_error_code = "timeout"
            logger.warning("[AIFallback] Gemini translation timed out")
        except requests.HTTPError as exc:
            self.last_ai_error_code = exc.response.status_code if getattr(exc, "response", None) is not None else "http_error"
            logger.warning("[AIFallback] Gemini translation HTTP error (%s)", self.last_ai_error_code)
        except Exception as exc:
            self.last_ai_error_code = type(exc).__name__
            logger.warning("[AIFallback] Gemini translation failed (%s)", type(exc).__name__)
        return None

    def _dispatch_to_provider(self, query: str, context: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        endpoint = self.endpoint_url
        ctx_block = self._build_context_block(context)
        combined_user_msg = f"{ctx_block}\n\nPatient Query: {query}".strip() if ctx_block else f"Patient Query: {query}"

        if self.provider == "gemini":
            models_to_try = [self.model_name]
            if not endpoint and self.fallback_model_name and self.fallback_model_name != self.model_name:
                models_to_try.append(self.fallback_model_name)

            last_resp: Optional[requests.Response] = None
            for idx, model_candidate in enumerate(models_to_try):
                target_url = (
                    endpoint
                    or f"https://generativelanguage.googleapis.com/v1beta/models/{model_candidate}:generateContent"
                )
                headers = {
                    "Content-Type": "application/json",
                    "x-goog-api-key": self.api_key,
                }
                payload = {
                    "systemInstruction": {"parts": [{"text": self.system_prompt}]},
                    "contents": [{"role": "user", "parts": [{"text": combined_user_msg}]}],
                    "generationConfig": {"temperature": 0.35, "maxOutputTokens": 650},
                }
                resp = requests.post(target_url, json=payload, headers=headers, timeout=self.timeout_seconds)
                last_resp = resp
                if resp.status_code in (403, 404) and idx + 1 < len(models_to_try):
                    self.last_ai_error_code = resp.status_code
                    logger.warning(
                        "[AIFallback] Gemini model '%s' returned HTTP %d; falling back to '%s'",
                        model_candidate, resp.status_code, models_to_try[idx + 1]
                    )
                    continue

                if resp.status_code >= 400:
                    self.last_ai_error_code = resp.status_code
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
                    reply_text or "No response generated by Gemini.",
                    model_used=model_candidate,
                )

            if last_resp is not None:
                last_resp.raise_for_status()
            return self._normalize_response("No response generated by Gemini.")

        if self.provider in ("openai", "custom"):
            if not endpoint:
                endpoint = "https://api.openai.com/v1/chat/completions"
            headers = {
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            }
            payload = {
                "model": self.model_name,
                "messages": [
                    {"role": "system", "content": self.system_prompt},
                    {"role": "user", "content": combined_user_msg},
                ],
                "temperature": 0.35,
            }
            resp = requests.post(endpoint, json=payload, headers=headers, timeout=self.timeout_seconds)
            if resp.status_code >= 400:
                self.last_ai_error_code = resp.status_code
            resp.raise_for_status()
            self.last_ai_error_code = None
            data = resp.json()
            reply_text = data["choices"][0]["message"]["content"]
            return self._normalize_response(reply_text, model_used=self.model_name)

        return {
            "ok": False,
            "error": f"Unsupported AI_PROVIDER: {self.provider}",
            "source": "ai_fallback",
        }

    def _normalize_response(self, text: str, model_used: Optional[str] = None) -> Dict[str, Any]:
        return {
            "ok": True,
            "active": True,
            "source": f"ai_{self.provider}",
            "is_emergency": False,
            "triage_level": "moderate",
            "label": "NeuroBuddyy AI Assistant",
            "response": text.strip(),
            "provider": self.provider,
            "model": model_used or self.model_name,
        }


ai_fallback_adapter = AIFallbackAdapter()
