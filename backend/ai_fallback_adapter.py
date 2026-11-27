"""
ai_fallback_adapter.py - Modular AI-Chatbot Fallback Architecture
Part of NeuroBuddyy Production AI Architecture (Phase 7).

Provides a decoupled, plug-and-play AI fallback adapter that gracefully
handles queries not present in the local database or FAQ knowledge base.
Ready for instant activation once AI provider credentials are provided.
"""

import os
import logging
import requests
from typing import Optional, Dict, Any, List

logger = logging.getLogger("neurobuddyy.ai_fallback")

class AIFallbackAdapter:
    """
    Decoupled adapter interface for upstream generative AI providers (Gemini, OpenAI, Anthropic, Custom HTTP).
    Operates in standby/scaffold mode until valid credentials are supplied.
    """

    def __init__(self):
        self.reload_config()

    def reload_config(self):
        """Read configuration from environment variables."""
        self.provider = os.getenv("AI_PROVIDER", "none").strip().lower()
        self.api_key = os.getenv("AI_API_KEY", "").strip()
        self.endpoint_url = os.getenv("AI_ENDPOINT_URL", "").strip()
        self.model_name = os.getenv("AI_MODEL_NAME", "gemini-2.5-flash").strip()
        self.system_prompt = os.getenv(
            "AI_SYSTEM_PROMPT",
            "You are NeuroBuddyy, an empathetic, evidence-based neurological health information assistant. "
            "Provide helpful, concise, and medically grounded health guidance with safety disclaimers."
        ).strip()
        try:
            self.timeout_seconds = float(os.getenv("AI_TIMEOUT_SECONDS", "10.0"))
        except (ValueError, TypeError):
            self.timeout_seconds = 10.0

    def is_active(self) -> bool:
        """
        Determines whether the live AI adapter is active.
        Returns False if provider is 'none', empty, or api_key is missing/placeholder.
        """
        if not self.provider or self.provider in ("none", "disabled", "false", "off"):
            return False
        if not self.api_key or self.api_key in ("YOUR_API_KEY_HERE", "placeholder"):
            return False
        return True

    def get_status(self) -> Dict[str, Any]:
        """Returns non-sensitive configuration status for telemetry/audit."""
        return {
            "active": self.is_active(),
            "provider": self.provider,
            "model_name": self.model_name,
            "has_endpoint": bool(self.endpoint_url),
            "has_key": bool(self.api_key and self.api_key != "YOUR_API_KEY_HERE"),
            "timeout_seconds": self.timeout_seconds
        }

    def route_query(self, user_query: str, context: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        Routes an open-ended/unmatched user query through the AI fallback layer.
        Normalizes the response format so downstream callers receive a uniform schema.
        """
        query_clean = (user_query or "").strip()
        if not query_clean:
            return {
                "ok": False,
                "error": "Empty query received by fallback adapter",
                "source": "ai_fallback"
            }

        # 1. Inactive standby mode (Default during Phase 7 setup)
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
                    "What causes sudden dizziness?"
                ],
                "provider": self.provider or "unconfigured",
                "model": self.model_name
            }

        # 2. Active dispatch mode (invoked when credentials are provided)
        logger.info("[AIFallback] Actively dispatching query to provider '%s' (model='%s')", self.provider, self.model_name)
        try:
            return self._dispatch_to_provider(query_clean, context)
        except requests.Timeout:
            logger.warning("[AIFallback] Request to %s timed out after %.1fs", self.provider, self.timeout_seconds)
            return {
                "ok": True,
                "active": True,
                "source": "ai_fallback_timeout",
                "is_emergency": False,
                "triage_level": "unknown",
                "label": "AI Assistant (Timeout)",
                "response": "The AI assistant took too long to respond. Please try again or select from the suggested questions below.",
                "suggestions": [
                    "What are common migraine triggers?",
                    "Emergency symptoms for neurological care"
                ]
            }
        except Exception as exc:
            logger.error("[AIFallback] Error dispatching to %s: %s", self.provider, exc, exc_info=True)
            return {
                "ok": True,
                "active": True,
                "source": "ai_fallback_error",
                "is_emergency": False,
                "triage_level": "unknown",
                "label": "AI Assistant (Error)",
                "response": "We encountered an issue reaching the AI health service. Please consult a physician or retry shortly.",
                "suggestions": []
            }

    def _dispatch_to_provider(self, query: str, context: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        Provider-specific dispatching implementation with normalized outputs.
        """
        # Generic OpenAI/Gemini/Custom HTTP endpoint adapter
        endpoint = self.endpoint_url
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}"
        }

        if self.provider == "gemini":
            if not endpoint:
                endpoint = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model_name}:generateContent?key={self.api_key}"
                headers = {"Content-Type": "application/json"}
            payload = {
                "contents": [
                    {
                        "parts": [
                            {"text": f"{self.system_prompt}\n\nPatient Query: {query}"}
                        ]
                    }
                ]
            }
            resp = requests.post(endpoint, json=payload, headers=headers, timeout=self.timeout_seconds)
            resp.raise_for_fail = resp.raise_for_status()
            data = resp.json()
            # Extract candidates text
            candidates = data.get("candidates", [])
            reply_text = ""
            if candidates:
                parts = candidates[0].get("content", {}).get("parts", [])
                if parts:
                    reply_text = parts[0].get("text", "")

            return self._normalize_response(reply_text or "No response generated by AI provider.")

        elif self.provider in ("openai", "custom"):
            if not endpoint:
                endpoint = "https://api.openai.com/v1/chat/completions"
            payload = {
                "model": self.model_name,
                "messages": [
                    {"role": "system", "content": self.system_prompt},
                    {"role": "user", "content": query}
                ],
                "temperature": 0.4
            }
            resp = requests.post(endpoint, json=payload, headers=headers, timeout=self.timeout_seconds)
            resp.raise_for_status()
            data = resp.json()
            reply_text = data["choices"][0]["message"]["content"]
            return self._normalize_response(reply_text)

        else:
            return {
                "ok": False,
                "error": f"Unsupported AI_PROVIDER: {self.provider}",
                "source": "ai_fallback"
            }

    def _normalize_response(self, text: str) -> Dict[str, Any]:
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
            "model": self.model_name
        }

# Global singleton instance
ai_fallback_adapter = AIFallbackAdapter()
