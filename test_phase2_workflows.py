import os
import re
import subprocess
import unittest
from unittest.mock import patch

import api.index as app_mod


class Phase2BackendWorkflowTests(unittest.TestCase):
    def setUp(self):
        app_mod.app.testing = True
        self.client = app_mod.app.test_client()

    def test_no_fake_hospital_contacts_in_database(self):
        non_assam_states = ("Delhi", "Maharashtra", "Karnataka", "West Bengal", "Tamil Nadu")
        for state, districts in app_mod.hospitals_database.items():
            for district, hospitals in districts.items():
                for h in hospitals:
                    email = h.get("email") or ""
                    self.assertNotIn("@example.com", email.lower(), f"Fake email in {state}/{district}")
                    if state in non_assam_states:
                        self.assertIsNone(h.get("email"), f"Unverified email in {state}/{district}")
                        self.assertIsNone(h.get("phone"), f"Unverified phone in {state}/{district}")

    def test_neuroscore_unified_factors_and_clamping(self):
        ideal = app_mod.calculate_neuroscore(
            {
                "sleep_hours": 8,
                "sleep_quality": 5,
                "stress_level": 1,
                "took_breaks": True,
                "meditation_done": True,
                "concentration": 5,
                "brain_fog": False,
                "memory_issues": False,
                "exercised": True,
                "exercise_duration": 45,
                "meals_count": 3,
                "water_intake": 9,
                "screen_before_bed": False,
                "dietary_quality": 3,
                "mood_rating": 5,
                "social_interaction": True,
                "family_history": False,
            }
        )
        self.assertIsInstance(ideal, dict)
        self.assertEqual(ideal["total_score"], 100)
        for cat_pts in ideal["breakdown"].values():
            self.assertLessEqual(cat_pts, 20)

        risk = app_mod.calculate_neuroscore(
            {
                "sleep_hours": 3,
                "sleep_quality": 1,
                "stress_level": 5,
                "concentration": 1,
                "brain_fog": True,
                "memory_issues": True,
                "exercised": False,
                "meals_count": 1,
                "water_intake": 1,
                "screen_before_bed": True,
                "dietary_quality": 1,
                "mood_rating": 1,
                "social_interaction": False,
                "family_history": True,
            }
        )
        self.assertGreaterEqual(risk["total_score"], 0)
        self.assertLess(risk["total_score"], ideal["total_score"])
        self.assertTrue(any("Family neurological history" in f for f in risk["risk_flags"]))
        self.assertIn("not a medical diagnosis", risk["disclaimer"].lower())

    def test_save_user_location_resolves_aliases_and_unknown_district_without_404(self):
        res_alias = self.client.post(
            "/api/save-user-location",
            json={"state": "Karnataka", "district": "Bengaluru Urban", "area": "Koramangala"},
        )
        self.assertEqual(res_alias.status_code, 200)
        data_alias = res_alias.get_json()
        self.assertTrue(data_alias["success"])
        self.assertTrue(data_alias["hospital"])

        with patch.object(app_mod.default_location_resolver, "search_hospitals_osm", return_value=[]):
            res_unknown = self.client.post(
                "/api/save-user-location",
                json={"state": "Kerala", "district": "Wayanad", "area": "Kalpetta"},
            )
        self.assertEqual(res_unknown.status_code, 200)
        data_unknown = res_unknown.get_json()
        self.assertTrue(data_unknown["success"])
        self.assertFalse(data_unknown["curated_coverage"])
        self.assertIn("Curated local directory expanding", data_unknown["directory_notice"])
        self.assertTrue(data_unknown["hospital"][0]["maps_url"].startswith("https://www.google.com/maps/search/"))

        fake_osm = [
            {
                "hospital": "Wayanad District Hospital",
                "phone": None,
                "distance": "Live OpenStreetMap match",
                "latitude": 11.61,
                "longitude": 76.08,
                "maps_url": "https://www.google.com/maps/search/?api=1&query=11.61,76.08",
                "directions_url": "https://www.google.com/maps/dir/?api=1&destination=11.61,76.08",
                "coord_source": "osm_nominatim_fallback",
                "is_verified": False,
            }
        ]
        with patch.object(app_mod.default_location_resolver, "search_hospitals_osm", return_value=fake_osm):
            res_osm = self.client.post(
                "/api/save-user-location",
                json={"state": "Kerala", "district": "Wayanad", "area": "Kalpetta"},
            )
        self.assertEqual(res_osm.status_code, 200)
        data_osm = res_osm.get_json()
        self.assertTrue(data_osm["success"])
        self.assertFalse(data_osm["curated_coverage"])
        self.assertEqual(data_osm["hospital"][0]["hospital"], "Wayanad District Hospital")
        self.assertIsNone(data_osm["hospital"][0]["phone"])

    def test_emergency_alert_builds_sms_uri_and_regulatory_notice(self):
        res = self.client.post(
            "/api/emergency",
            json={
                "state": "Assam",
                "district": "Kamrup Metropolitan",
                "area": "Guwahati",
                "hospital": "Gauhati Medical College",
                "emergency_contact": {"name": "Brother", "phone": "+919876500000"},
            },
        )
        self.assertEqual(res.status_code, 200)
        body = res.get_json()
        self.assertTrue(body["success"])
        self.assertEqual(body["tel_number"], "108")
        self.assertTrue(body["sms_uri"].startswith("sms:+919876500000?body="))
        self.assertIn("future milestone", body["regulatory_notice"].lower())


class Phase2FrontendIntegrityTests(unittest.TestCase):
    def test_neuroscore_html_wellness_relabel_and_factors(self):
        with open("frontend/neuroscore_assessment.html", "r", encoding="utf-8") as fp:
            html = fp.read()
        self.assertIn("Wellness Self-Check", html)
        self.assertIn("Not a Medical Diagnosis", html)
        self.assertIn("family_history", html)
        self.assertIn("dietary_quality", html)
        self.assertIn("saveNeuroScoreToFirestore", html)

    def test_index_html_phase2_features_and_script_compilation(self):
        with open("frontend/index.html", "r", encoding="utf-8") as fp:
            html = fp.read()
        bundle_parts = [html]
        for js_name in ("hospital_locator.js", "emergency_sos.js", "ocr_report.js"):
            js_path = os.path.join("frontend", "js", js_name)
            if os.path.exists(js_path):
                with open(js_path, "r", encoding="utf-8") as jfp:
                    bundle_parts.append(jfp.read())
        bundle = "\n".join(bundle_parts)

        self.assertNotIn("simulated mode on Vercel", bundle)
        self.assertIn('accept="image/png,image/jpeg,image/webp"', html)
        self.assertIn("Summarize & highlight key terms in this report text", bundle)
        self.assertIn("nbWarmUpBackend", html)
        self.assertIn("tel:108", bundle)
        self.assertIn("Direct national 108 dispatch is a future milestone", bundle)
        self.assertEqual(len(re.findall(r"function\s+handleFileUpload\s*\(", bundle)), 1)
        self.assertEqual(len(re.findall(r"function\s+saveUserProfile\s*\(", bundle)), 1)

        js_check = r"""
const fs = require('fs');
const vm = require('vm');
for (const path of ['frontend/index.html', 'frontend/neuroscore_assessment.html']) {
  const html = fs.readFileSync(path, 'utf8');
  const re = /<script\b([^>]*)>([\s\S]*?)<\/script>/gi;
  let m;
  while ((m = re.exec(html))) {
    if (m[1].includes('module') || !m[2].trim()) continue;
    new vm.Script(m[2]);
  }
}
console.log('PHASE2_JS_COMPILE_OK');
"""
        proc = subprocess.run(["node", "-e", js_check], capture_output=True, text=True, check=False)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("PHASE2_JS_COMPILE_OK", proc.stdout)


if __name__ == "__main__":
    unittest.main()
