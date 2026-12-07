"""
ai_fallback_adapter.py - Context-Aware AI & Synthesized Clinical Fallback Layer

Supports Google Gemini Free Tier (`gemini-2.5-flash` via `GEMINI_API_KEY` or
`AI_API_KEY`), OpenAI / Custom HTTP endpoints, red-flag stroke/seizure/emergency
escalation across English/Assamese/Axomish/Hindi/Hinglish, and helpful local
synthesis from FTS5 RAG snippets, NeuroScore trends, and ESP8266 vitals when
no external LLM key is configured.
"""

from __future__ import annotations

import logging
import os
import re
from typing import Any, Dict, List, Optional, Tuple

import requests

logger = logging.getLogger("neurobuddyy.ai_fallback")


_RED_FLAG_PATTERNS: List[Tuple[str, str]] = [
    (
        r"\b(face\s*droop\w*|facial\s*droop\w*|mukh\s*beka|chehra\s*(?:tedha|latak|latka)|মুখ\s*বেঁকা|চেহৰা\s*বেঁকা|चेहरा\s*(?:टेढ़ा|लटक))\b",
        "Possible acute stroke sign (facial drooping)",
    ),
    (
        r"\b(slurred?\s*speech|cannot\s*speak|can't\s*speak|kotha\s*kobo\s*pora\s*nai|bolne\s*me\s*dikkat)\b|(?:কথা\s*ক['’]?বলৈ\s*অসুবিধা|बोलने\s*में\s*(?:दिक्कत|कठिनाई))",
        "Possible acute stroke sign (slurred or impaired speech)",
    ),
    (
        r"\b(arm\s*(?:weakness|numbness)|one[\s-]sided\s*(?:weakness|paralysis)|sudden\s*paralysis|hat\s*dubol|haath\s*sunn)\b|(?:হাত[^\n]{0,12}দুৰ্বল|অৱশ)",
        "Possible acute stroke sign (sudden focal limb weakness/paralysis)",
    ),
    (
        r"\b(unconscious\w*|unresponsive|fainted|passing\s*out|passed\s*out|behosh|gyan\s*heru\w*)\b|(?:অচেতন|জ্ঞান\s*হেৰু|बेहोश)",
        "Loss of consciousness / fainting emergency",
    ),
    (
        r"\b(seizure\w*|convulsion\w*|status\s*epilepticus|fitting|fits|khichuni|mirgi|daura|jhatke)\b|(?:খিঁচুনি|মৃগী|मिर्गी|दौरा)",
        "Active seizure or convulsion warning",
    ),
    (
        r"\b(chest\s*pain|heart\s*attack|bukur\s*bikh|bukut\s*bikh|seene\s*me\s*dard|chhati\s*me\s*dard)\b|(?:বুকুৰ\s*বিষ|বুকুত\s*বিষ|सीने\s*में\s*दर्द|छाती\s*में\s*दर्द)",
        "Severe chest pain / cardiac red flag",
    ),
    (
        r"\b(can(?:not|'t)\s*breathe|unable\s*to\s*breathe|severe\s*breathlessness|sah\s*lobo\s*pora\s*nai|saas\s*lene\s*me\s*dikkat)\b|(?:শ্বাস\s*ল['’]?ব\s*পৰা\s*নাই|সা[ঁস]\s*নেওয়া)",
        "Severe breathing difficulty emergency",
    ),
    (
        r"\b(thunderclap\s*headache|worst\s*headache\s*of\s*(?:my|your)?\s*life|bohut\s*jor\s*matha\s*bikh|bahut\s*tez\s*sir\s*dard)\b",
        "Sudden severe ('thunderclap') headache red flag",
    ),
    (
        r"\b(suicid\w*|kill\s*myself|end\s*my\s*life|want\s*to\s*die|self[\s-]?harm)\b",
        "Immediate mental health crisis",
    ),
]


def detect_red_flags(text: str) -> List[str]:
    """Return list of triggered clinical emergency red-flag descriptions."""
    if not text:
        return []
    matches: List[str] = []
    lowered = text.lower()
    for pattern, label in _RED_FLAG_PATTERNS:
        if re.search(pattern, lowered, flags=re.IGNORECASE | re.UNICODE):
            matches.append(label)
    return matches


class AIFallbackAdapter:
    """
    Context-aware generative AI adapter (Gemini free tier / OpenAI / custom)
    with non-diagnostic safety guardrails and rich local FTS5 fallback synthesis.
    """

    DEFAULT_SYSTEM_PROMPT = (
        "You are NeuroBuddyy.AI, an empathetic, evidence-based neurological wellness "
        "and health information assistant. Provide clear, concise, non-diagnostic "
        "educational guidance. Never claim certainty or diagnose disease. When any "
        "linked vitals (HR, temperature), NeuroScore trends, or medical report terms "
        "are provided in context, weave them gently into actionable wellness advice. "
        "If red-flag symptoms (stroke FAST signs, seizure, chest pain, unconsciousness, "
        "severe breathing trouble) appear, urgently instruct the user to dial 108 / 112 "
        "immediately and seek emergency hospital care."
    )

    def __init__(self) -> None:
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
        self.model_name = os.getenv("AI_MODEL_NAME", "gemini-2.5-flash").strip() or "gemini-2.5-flash"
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
        return {
            "active": self.is_active(),
            "provider": self.provider,
            "model_name": self.model_name,
            "has_endpoint": bool(self.endpoint_url),
            "has_key": bool(self.api_key and self.api_key not in ("YOUR_API_KEY_HERE", "placeholder")),
            "timeout_seconds": self.timeout_seconds,
        }

    @staticmethod
    def _build_context_block(context: Optional[Dict[str, Any]]) -> str:
        if not context or not isinstance(context, dict):
            return ""
        sections: List[str] = []

        ns = context.get("neuroscore")
        if isinstance(ns, dict) and ns.get("total_score") is not None:
            flags = ", ".join(str(x) for x in (ns.get("risk_flags") or [])[:3]) or "none"
            sections.append(
                f"Latest NeuroScore Wellness Self-Check: {ns.get('total_score')}/100 "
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
        if ns.get("total_score") is not None:
            parts.append(
                f"Recent NeuroScore Wellness check: {ns.get('total_score')}/100 ({ns.get('category', 'Wellness Self-Check')})."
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
                "What are the symptoms of migraine?",
                "What are the emergency signs of a stroke?",
                "When should I see a neurologist?",
                "What causes sudden dizziness?",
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
        except Exception as exc:
            logger.warning("[AIFallback] Provider %s failed (%s); falling back to local synthesis.", self.provider, type(exc).__name__)
            return self._synthesize_local_response(query_clean, context=context, red_flags=red_flags)

    def translate_text(self, text: str, src_lang: str, tgt_lang: str) -> Optional[str]:
        """Lightweight single-turn Gemini translation helper for Render hosts without local ONNX."""
        self.reload_config()
        if not self.is_active() or self.provider != "gemini" or not text.strip():
            return None
        endpoint = (
            self.endpoint_url
            or f"https://generativelanguage.googleapis.com/v1beta/models/{self.model_name}:generateContent"
        )
        prompt = (
            f"Translate the following medical/patient text cleanly from {src_lang} to {tgt_lang}. "
            "Preserve placeholders like [[EMJ_0]] and [[URL_0]] verbatim. Output ONLY the translation.\n\n"
            + text.strip()
        )
        try:
            resp = requests.post(
                endpoint,
                json={"contents": [{"parts": [{"text": prompt}]}]},
                headers={"Content-Type": "application/json", "x-goog-api-key": self.api_key},
                timeout=min(self.timeout_seconds, 8.0),
            )
            resp.raise_for_status()
            data = resp.json()
            cands = data.get("candidates") or []
            if cands:
                parts = cands[0].get("content", {}).get("parts") or []
                if parts and parts[0].get("text"):
                    return str(parts[0]["text"]).strip()
        except Exception as exc:
            logger.warning("[AIFallback] Gemini translation failed (%s)", type(exc).__name__)
        return None

    def _dispatch_to_provider(self, query: str, context: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        endpoint = self.endpoint_url
        ctx_block = self._build_context_block(context)
        combined_user_msg = f"{ctx_block}\n\nPatient Query: {query}".strip() if ctx_block else f"Patient Query: {query}"

        if self.provider == "gemini":
            if not endpoint:
                endpoint = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model_name}:generateContent"
            headers = {
                "Content-Type": "application/json",
                "x-goog-api-key": self.api_key,
            }
            payload = {
                "systemInstruction": {"parts": [{"text": self.system_prompt}]},
                "contents": [{"role": "user", "parts": [{"text": combined_user_msg}]}],
                "generationConfig": {"temperature": 0.35, "maxOutputTokens": 650},
            }
            resp = requests.post(endpoint, json=payload, headers=headers, timeout=self.timeout_seconds)
            resp.raise_for_status()
            data = resp.json()
            candidates = data.get("candidates", [])
            reply_text = ""
            if candidates:
                parts = candidates[0].get("content", {}).get("parts", [])
                if parts:
                    reply_text = parts[0].get("text", "")
            return self._normalize_response(reply_text or "No response generated by Gemini.")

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
            resp.raise_for_status()
            data = resp.json()
            reply_text = data["choices"][0]["message"]["content"]
            return self._normalize_response(reply_text)

        return {
            "ok": False,
            "error": f"Unsupported AI_PROVIDER: {self.provider}",
            "source": "ai_fallback",
        }

    def _normalize_response(self, text: str) -> Dict[str, Any]:
        return {
            "ok": True,
            "active": True,
            "source": f"ai_{self.provider}",
            "is_emergency": False,
            "triage_level": "moderate",
            "label": "NeuroBuddyy AI Assistant",
            "response": text.strip(),
            "provider": self.provider,
            "model": self.model_name,
        }


ai_fallback_adapter = AIFallbackAdapter()
