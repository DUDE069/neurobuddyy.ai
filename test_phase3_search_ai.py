import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import api.index as app_mod
from api.ai_fallback_adapter import AIFallbackAdapter, detect_red_flags
from api.language_bridge import LanguageBridge
from api.search_index import MedicalKnowledgeIndex, normalize_question


class Phase3DatasetAndFts5Tests(unittest.TestCase):
    def setUp(self):
        app_mod.app.testing = True
        self.client = app_mod.app.test_client()

    def test_datasets_deduplicated_and_synced_across_api_and_backend(self):
        seen = set()
        for fn in (
            "category1_questions.json",
            "category2_questions.json",
            "category3_questions.json",
            "category4_questions.json",
        ):
            a_raw = Path("api/data") / fn
            b_raw = Path("backend/data") / fn
            self.assertEqual(a_raw.read_text(encoding="utf-8"), b_raw.read_text(encoding="utf-8"))
            rows = json.loads(a_raw.read_text(encoding="utf-8"))["questions"]
            self.assertGreater(len(rows), 100)
            for row in rows:
                norm = normalize_question(row["question"])
                self.assertNotIn(norm, seen, f"Duplicate question found in {fn}: {row['question']}")
                seen.add(norm)

        self.assertEqual(
            Path("api/data/phonetic_lexicon.json").read_text(encoding="utf-8"),
            Path("backend/data/phonetic_lexicon.json").read_text(encoding="utf-8"),
        )

    def test_fts5_index_speed_deduplication_and_suggestions_endpoint(self):
        idx = MedicalKnowledgeIndex(app_mod.questions_database)
        try:
            self.assertGreater(idx.total_indexed, 3000)
            self.assertLess(idx.build_seconds, 1.0)
        finally:
            idx.close()

        res = self.client.post("/api/get-suggestions", json={"text": "migraine headache"})
        self.assertEqual(res.status_code, 200)
        sugs = res.get_json()["suggestions"]
        self.assertTrue(sugs)
        self.assertEqual(len(sugs), len(set(s.lower() for s in sugs)), "Suggestions must be deduplicated")

        res_query_param = self.client.post("/api/get-suggestions", json={"query": "migraine stroke"})
        self.assertEqual(res_query_param.status_code, 200)
        self.assertTrue(res_query_param.get_json()["suggestions"])


class Phase3AiFallbackAndContextTests(unittest.TestCase):
    def setUp(self):
        app_mod.app.testing = True
        self.client = app_mod.app.test_client()

    def test_no_standby_mode_and_report_synthesis(self):
        with patch.dict(os.environ, {"GEMINI_API_KEY": "", "AI_API_KEY": "", "AI_PROVIDER": "none"}, clear=False):
            res = self.client.post(
                "/api/chat",
                json={
                    "text": "Summarize & highlight key terms in this report text:\n\nMRI brain normal, Vitamin B12 190 pg/mL low, HbA1c 6.4%.",
                    "context": {
                        "neuroscore": {"total_score": 58, "category": "Fair Brain Wellness", "risk_flags": ["Elevated stress"]},
                        "vitals": {"bpm": 135, "tempC": 37.9, "finger": True, "gpsFix": True},
                        "history": [{"role": "user", "text": "I feel dizzy sometimes"}],
                    },
                },
            )
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertTrue(data["ok"])
        self.assertNotIn("standby mode", data["response"].lower())
        self.assertIn("135", data["response"])
        self.assertIn("58/100", data["response"])

    def test_gemini_free_tier_context_injection(self):
        adapter = AIFallbackAdapter()
        fake_resp = MagicMock()
        fake_resp.status_code = 200
        fake_resp.json.return_value = {
            "candidates": [{"content": {"parts": [{"text": "Gentle wellness reply mentioning hydration and follow-up."}]}}]
        }
        fake_resp.raise_for_status.return_value = None

        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-gemini-key", "AI_PROVIDER": ""}, clear=False):
            with patch("api.ai_fallback_adapter.requests.post", return_value=fake_resp) as mock_post:
                out = adapter.route_query(
                    "Why am I tired lately?",
                    context={
                        "neuroscore": {"total_score": 62, "category": "Fair", "risk_flags": ["Short sleep"]},
                        "vitals": {"bpm": 92, "tempC": 37.1, "finger": True, "gpsFix": True},
                        "history": [{"role": "user", "text": "Earlier I had a headache"}],
                        "rag_snippets": [{"question": "Why does fatigue happen?", "answer": "Sleep debt and dehydration."}],
                    },
                )
        self.assertTrue(out["ok"])
        self.assertEqual(out["provider"], "gemini")
        self.assertEqual(out["model"], "gemini-3.5-flash-lite")
        called_payload = mock_post.call_args.kwargs["json"]
        prompt_text = called_payload["contents"][0]["parts"][0]["text"]
        self.assertIn("62/100", prompt_text)
        self.assertIn("BPM=92", prompt_text)
        self.assertIn("Why does fatigue happen?", prompt_text)
        self.assertIn("Earlier I had a headache", prompt_text)

    def test_red_flag_escalation_multilingual(self):
        self.assertTrue(detect_red_flags("Sudden face drooping and slurred speech"))
        self.assertTrue(detect_red_flags("mukh beka hoise"))

        res = self.client.post("/api/chat", json={"text": "My father has face drooping and slurred speech"})
        self.assertEqual(res.status_code, 200)
        body = res.get_json()
        self.assertTrue(body["is_emergency"])
        self.assertEqual(body["triage_level"], "critical")
        self.assertIn("108", body["response"])


class Phase3MultilingualAndRenderMemoryTests(unittest.TestCase):
    def test_emoji_and_url_preservation_in_phrase_resolution(self):
        bridge = LanguageBridge()
        res = bridge.to_plain_english("👋 mor jor uthi ase 🌡️🚨")
        self.assertTrue(res["ok"])
        self.assertEqual(res["symptom_key"], "fever")
        self.assertIn("fever", res["english_text"].lower())
        self.assertIn("👋", res["english_text"])
        self.assertIn("🌡️", res["english_text"])

    def test_render_mode_memory_under_200mb_and_no_onnx_loaded(self):
        probe_script = r"""
import os, psutil
os.environ['RENDER'] = 'true'
import api.index as idx
client = idx.app.test_client()
st = client.get('/api/translate-status').get_json()
chat = client.post('/api/chat', json={'text': 'mor jor uthi ase', 'src_lang': 'as'}).get_json()
native_chat = client.post('/api/chat', json={'text': 'মোৰ মূৰৰ বিষ হৈছে'}).get_json()
sugs = client.post('/api/get-suggestions', json={'text': 'seizure migraine'}).get_json()
rss_mb = psutil.Process().memory_info().rss / (1024 * 1024)
assert st['onnx_allowed'] is False, st
assert st['sessions_loaded'] is False, st
assert st['active_mode'] in ('lightweight_lexicon_render_safe', 'bhashini_cloud', 'gemini_cloud'), st
assert chat['ok'] is True and chat['symptom_key'] == 'fever', chat
assert native_chat['ok'] is True and 'headache' in native_chat['translation_meta']['english_text'].lower(), native_chat
assert len(sugs['suggestions']) > 0, sugs
assert rss_mb < 200.0, f'RSS too high: {rss_mb:.2f} MB'
print(f'RENDER_MEM_OK rss_mb={rss_mb:.2f} active_mode={st["active_mode"]}')
"""
        env = dict(os.environ)
        env["RENDER"] = "true"
        proc = subprocess.run([sys.executable, "-c", probe_script], env=env, capture_output=True, text=True, check=False)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("RENDER_MEM_OK", proc.stdout)


if __name__ == "__main__":
    unittest.main()
