"""Regression tests for the 6 chat & translation pipeline fixes on top of Phases 1-4."""

import os
import subprocess
import sys
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.abspath("."))

import api.index as api_module
import backend.app as backend_module
from api.ai_fallback_adapter import AIFallbackAdapter, detect_red_flags, detect_red_flags_detailed
from api.language_bridge import LanguageBridge, language_bridge


class ChatTranslationRegressionTests(unittest.TestCase):
    def setUp(self):
        self.api_client = api_module.app.test_client()
        self.backend_client = backend_module.app.test_client()

    # ------------------------------------------------------------------
    # 1. Typo-tolerant & first-priority emergency red-flag detection
    # ------------------------------------------------------------------
    def test_red_flag_typo_and_contraction_normalization(self):
        rf = detect_red_flags_detailed("face droping and cant speak properly")
        self.assertIsNotNone(rf)
        self.assertTrue(rf["is_emergency"])
        self.assertEqual(rf["severity"], "EMERGENCY")
        self.assertEqual(rf["symptom_key"], "stroke_sign")
        self.assertTrue(detect_red_flags("face droping and cant speak properly"))

        for phrase, expected_key in [
            ("wont wake up and unconcious", "loss_of_consciousness"),
            ("slurred speach and one side week", "stroke_sign"),
            ("bukur bish", "chest_pain"),
            ("মুখ বেঁকা", "stroke_sign"),
            ("কথা ক'ব পৰা নাই", "stroke_sign"),
            ("seizur", "seizure"),
        ]:
            hit = detect_red_flags_detailed(phrase)
            self.assertIsNotNone(hit, f"Expected red-flag match for '{phrase}'")
            self.assertEqual(hit["symptom_key"], expected_key, f"Wrong key for '{phrase}'")
            self.assertEqual(hit["severity"], "EMERGENCY")

        for benign in [
            "I have a mild headache",
            "I cannot sleep properly",
            "I have back pain since yesterday",
            "fitness advice please",
        ]:
            self.assertIsNone(detect_red_flags_detailed(benign), f"False positive red-flag on '{benign}'")
            self.assertEqual(detect_red_flags(benign), [])

    def test_chat_endpoint_returns_emergency_first_priority(self):
        for client in (self.api_client, self.backend_client):
            resp = client.post("/api/chat", json={"text": "face droping and cant speak properly"})
            self.assertEqual(resp.status_code, 200)
            data = resp.get_json()
            self.assertTrue(data["ok"])
            self.assertTrue(data["is_emergency"])
            self.assertEqual(data["severity"], "EMERGENCY")
            self.assertEqual(data["triage_level"], "critical")
            self.assertEqual(data["source"], "red_flag_detector")

    # ------------------------------------------------------------------
    # 2. Follow-up context, FTS5 threshold, Turn 1 context & LLM routing
    # ------------------------------------------------------------------
    def test_vague_followup_uses_history_and_never_matches_unrelated_faq(self):
        with patch.object(api_module.ai_fallback_adapter, "is_active", return_value=False):
            resp = self.api_client.post(
                "/api/chat",
                json={
                    "text": "What if it doesn't go away by tomorrow?",
                    "context": {
                        "history": [
                            {"role": "user", "text": "I have a headache"},
                            {"role": "assistant", "text": "MODERATE: You have a headache."},
                        ]
                    },
                },
            )
            self.assertEqual(resp.status_code, 200)
            data = resp.get_json()
            self.assertIn("headache", data["response"].lower())
            self.assertNotIn("lower back pain", data["response"].lower())
            self.assertNotIn("back pain", data["response"].lower())

            resp_no_hist = self.api_client.post(
                "/api/chat",
                json={"text": "What if it doesn't go away by tomorrow?"},
            )
            self.assertEqual(resp_no_hist.status_code, 200)
            data_no_hist = resp_no_hist.get_json()
            self.assertEqual(data_no_hist["source"], "targeted_followup")
            self.assertNotIn("lower back pain", data_no_hist["response"].lower())

        resp_faq = self.api_client.post("/api/chat", json={"text": "What is the cerebrum?"})
        self.assertEqual(resp_faq.status_code, 200)
        faq_data = resp_faq.get_json()
        self.assertEqual(faq_data["source"], "fts5_knowledge_base")
        self.assertIn("cerebrum", faq_data["response"].lower())

    def test_turn1_symptom_match_includes_linked_neuroscore_and_vitals(self):
        resp = self.api_client.post(
            "/api/chat",
            json={
                "text": "I have a headache",
                "context": {
                    "neuroscore": {"total_score": 64, "category": "Fair Brain Health", "risk_flags": ["High stress"]},
                    "vitals": {"bpm": 92, "tempC": 37.3, "humidity": 60, "finger": True},
                },
            },
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(data["symptom_key"], "headache")
        self.assertIn("64/100", data["response"])
        self.assertIn("92 BPM", data["response"])
        self.assertIn("37.3", data["response"])

    def test_personalized_query_routes_to_active_gemini_first(self):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.raise_for_status.return_value = None
        mock_resp.json.return_value = {
            "candidates": [{"content": {"parts": [{"text": "**Assessment:** Your NeuroScore of 64/100 and 92 BPM pulse look stable."}]}}]
        }

        with patch.dict(os.environ, {"GEMINI_API_KEY": "fake-gemini-key", "AI_PROVIDER": ""}):
            api_module.ai_fallback_adapter.reload_config()
            try:
                with patch("api.ai_fallback_adapter.requests.post", return_value=mock_resp) as mock_post:
                    resp = self.api_client.post(
                        "/api/chat",
                        json={
                            "text": "based on my recent score, how am I doing?",
                            "context": {
                                "neuroscore": {"total_score": 64, "category": "Fair Brain Health"},
                                "vitals": {"bpm": 92, "tempC": 37.0, "finger": True},
                            },
                        },
                    )
                self.assertEqual(resp.status_code, 200)
                data = resp.get_json()
                self.assertTrue(data["source"].startswith("ai_"))
                self.assertIn("64/100", data["response"])
                mock_post.assert_called_once()
                sent_body = mock_post.call_args.kwargs["json"]["contents"][0]["parts"][0]["text"]
                self.assertIn("64/100", sent_body)
                self.assertIn("BPM=92", sent_body)
            finally:
                api_module.ai_fallback_adapter.reload_config()

    # ------------------------------------------------------------------
    # 3. Gemini 3.5-flash-lite default, 404/403 fallback, diagnostics
    # ------------------------------------------------------------------
    def test_gemini_default_model_fallback_and_safe_diagnostics(self):
        with patch.dict(os.environ, {"GEMINI_API_KEY": "secret-test-key-123"}, clear=False):
            os.environ.pop("AI_MODEL_NAME", None)
            os.environ.pop("AI_PROVIDER", None)
            adapter = AIFallbackAdapter()
            self.assertEqual(adapter.model_name, "gemini-3.5-flash-lite")
            self.assertTrue(adapter.is_active())

            resp_404 = MagicMock()
            resp_404.status_code = 404

            resp_ok = MagicMock()
            resp_ok.status_code = 200
            resp_ok.raise_for_status.return_value = None
            resp_ok.json.return_value = {
                "candidates": [{"content": {"parts": [{"text": "Fallback model response."}]}}]
            }

            with patch("api.ai_fallback_adapter.requests.post", side_effect=[resp_404, resp_ok]) as mock_post:
                out = adapter.route_query("Explain migraine triggers")

            self.assertTrue(out["ok"])
            self.assertEqual(out["model"], "gemini-3.8-flash")
            self.assertIn("gemini-3.5-flash-lite", mock_post.call_args_list[0].args[0])
            self.assertIn("gemini-3.8-flash", mock_post.call_args_list[1].args[0])
            self.assertEqual(mock_post.call_args_list[0].kwargs["headers"]["x-goog-api-key"], "secret-test-key-123")
            self.assertNotIn("secret-test-key-123", mock_post.call_args_list[0].args[0])
            self.assertIsNone(adapter.last_ai_error_code)

        for ep in ("/api/health", "/api/translate-status"):
            r = self.api_client.get(ep)
            self.assertEqual(r.status_code, 200)
            body = r.get_json()
            self.assertIn("ai_provider_configured", body)
            self.assertIn("ai_model", body)
            self.assertIn("last_ai_error_code", body)
            self.assertNotIn("secret-test-key-123", r.get_data(as_text=True))

    # ------------------------------------------------------------------
    # 4. Axomish vs Hindi detection & Assamese ('as') reply
    # ------------------------------------------------------------------
    def test_axomish_detection_and_assamese_reply(self):
        sample = "mor muror bish hoise aru bomi bhab lagise"
        mode, script = LanguageBridge.detect_mode_and_script(sample)
        self.assertEqual(mode, "axomish")
        self.assertEqual(script, "asm_Beng")

        mode2, _ = LanguageBridge.detect_mode_and_script("tumar nuhua hoise ase", forced_lang="as-IN")
        self.assertEqual(mode2, "axomish")

        resp = self.api_client.post("/api/chat", json={"text": sample})
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(data["selected_lang"], "as")
        self.assertEqual(data["translation_meta"]["detected_mode"], "axomish")
        has_assamese = any(0x0980 <= ord(ch) <= 0x09FF for ch in data["response"])
        has_hindi = any(0x0900 <= ord(ch) <= 0x097F and ch not in ("\u0964", "\u0965") for ch in data["response"])
        self.assertTrue(has_assamese, f"Expected Assamese reply, got: {data['response']}")
        self.assertFalse(has_hindi, f"Unexpected Hindi reply: {data['response']}")

    # ------------------------------------------------------------------
    # 5. Multi-symptom preservation in resolve_romanized_or_fuzzy()
    # ------------------------------------------------------------------
    def test_multi_symptom_preservation_in_resolve_romanized_or_fuzzy(self):
        sample = "mor muror bish hoise aru bomi bhab lagise"
        resolved_en, primary_key, _ = language_bridge.resolve_romanized_or_fuzzy(sample, "axomish")
        lower_en = resolved_en.lower()
        self.assertIn("headache", lower_en)
        self.assertTrue("nausea" in lower_en or "vomit" in lower_en, f"Missing nausea/vomiting in: {resolved_en}")
        self.assertIsNotNone(primary_key)

        bridge_out = language_bridge.to_plain_english(sample)
        self.assertIn("headache", bridge_out["english_text"].lower())
        self.assertTrue(
            "nausea" in bridge_out["english_text"].lower() or "vomit" in bridge_out["english_text"].lower()
        )

        multi2, _, _ = language_bridge.resolve_romanized_or_fuzzy("mor jor uthi ase, petor bikh", "axomish")
        self.assertIn("fever", multi2.lower())
        self.assertIn("stomach pain", multi2.lower())

    # ------------------------------------------------------------------
    # 6. Safe bold markdown rendering, single NeuroScore key & SOS trigger
    # ------------------------------------------------------------------
    def test_frontend_safe_bold_markdown_and_sos_trigger(self):
        js_check = r"""
const fs = require('fs');
const vm = require('vm');
const assert = require('assert');

const html = fs.readFileSync('frontend/index.html', 'utf8');
const nsHtml = fs.readFileSync('frontend/neuroscore_assessment.html', 'utf8');

assert(html.includes('if (data.is_emergency && typeof triggerSOSModal === "function")'), 'Missing SOS modal hook');
assert(html.includes('formatBotMarkdown(primaryText)'), 'Chat bubble should use formatBotMarkdown');
assert(!html.includes('neurobuddy_latest_neuroscore') && !nsHtml.includes('neurobuddy_latest_neuroscore'), 'Must use single latestNeuroScore key');
assert(html.includes("localStorage.getItem('latestNeuroScore'") && nsHtml.includes("localStorage.setItem('latestNeuroScore'"), 'Must share latestNeuroScore key');

const startIdx = html.indexOf('function escapeHtml(str)');
const endIdx = html.indexOf('window.formatBotMarkdown = formatBotMarkdown;');
assert(startIdx !== -1 && endIdx !== -1, 'formatBotMarkdown definition not found');
const snippet = html.slice(startIdx, endIdx + 'window.formatBotMarkdown = formatBotMarkdown;'.length);

const sandbox = { window: {} };
vm.createContext(sandbox);
vm.runInContext(snippet, sandbox);

const fmt = sandbox.window.formatBotMarkdown;
assert.strictEqual(typeof fmt, 'function');

const normal = fmt('**Treatment & Solution:** Rest well\nDrink water');
assert.strictEqual(normal, '<strong>Treatment &amp; Solution:</strong> Rest well<br>Drink water');
assert(!normal.includes('**'), 'Raw ** markers must be converted');

const xss = fmt('<img src=x onerror=alert(1)> **Alert <script>alert(1)</script>**');
assert(!xss.includes('<img'), 'HTML tags must be escaped');
assert(!xss.includes('<script'), 'Script tags must be escaped');
assert(xss.includes('<strong>Alert &lt;script&gt;alert(1)&lt;/script&gt;</strong>'));

console.log('FRONTEND_MARKDOWN_XSS_PASS');
"""
        proc = subprocess.run(["node", "-e", js_check], capture_output=True, text=True, check=False)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("FRONTEND_MARKDOWN_XSS_PASS", proc.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
