import os
import re
import subprocess
import unittest
from unittest.mock import patch

import api.index as app_mod
import api.vitals_monitor as vm_mod


class Phase4IoTPersistenceAndRtcTests(unittest.TestCase):
    def setUp(self):
        app_mod.app.testing = True
        self.client = app_mod.app.test_client()

    def test_vitals_store_firestore_hydration_across_cold_restart(self):
        fake_db = {}

        class FakeFirestore:
            def is_configured(self):
                return True

            def get_document(self, collection, doc_id):
                return fake_db.get((collection, doc_id))

            def set_document(self, collection, doc_id, fields, merge=True):
                key = (collection, doc_id)
                cur = dict(fake_db.get(key) or {}) if merge else {}
                cur.update(fields)
                fake_db[key] = cur
                return cur

        with patch.object(vm_mod, "firestore_rest", FakeFirestore()):
            store1 = vm_mod.VitalsStreamStore()
            claim_ok, st1 = store1.claim_device("NB-ESP-99", "654321", owner_uid="user-a")
            self.assertEqual(st1, 200)
            self.assertTrue(claim_ok["claimed"])

            claim_hijack, st_hijack = store1.claim_device("NB-ESP-99", "654321", owner_uid="attacker-b")
            self.assertEqual(st_hijack, 403)
            self.assertFalse(claim_hijack["success"])

            rec_res, rec_st = store1.record_reading(
                {"deviceId": "NB-ESP-99", "pairingCode": "654321", "bpm": 84, "tempC": 36.8, "finger": True}
            )
            self.assertEqual(rec_st, 200)
            self.assertEqual(rec_res["reading"]["bpm"], 84)

            # Simulate fresh worker after cold restart (brand new VitalsStreamStore instance)
            store2 = vm_mod.VitalsStreamStore()
            latest, latest_st = store2.get_latest("NB-ESP-99", "654321")
            self.assertEqual(latest_st, 200)
            self.assertTrue(latest["deviceRegistered"])
            self.assertEqual(latest["reading"]["bpm"], 84)

            hijack_after_restart, hijack_st = store2.claim_device("NB-ESP-99", "000000", owner_uid="attacker-b")
            self.assertEqual(hijack_st, 403)

    def test_claim_endpoint_requires_auth_and_enforces_owner(self):
        unauth = self.client.post("/api/vitals/claim", json={"deviceId": "NB-1", "pairingCode": "123456"})
        self.assertEqual(unauth.status_code, 401)

        with patch("api.firebase_auth.verify_firebase_token", return_value={"uid": "owner-uid-1"}):
            ok_claim = self.client.post(
                "/api/vitals/claim",
                headers={"Authorization": "Bearer valid-token"},
                json={"deviceId": "NB-CLAIM-01", "pairingCode": "778899"},
            )
        self.assertEqual(ok_claim.status_code, 200)

        with patch("api.firebase_auth.verify_firebase_token", return_value={"uid": "other-uid-2"}):
            denied = self.client.post(
                "/api/vitals/claim",
                headers={"Authorization": "Bearer other-token"},
                json={"deviceId": "NB-CLAIM-01", "pairingCode": "778899"},
            )
        self.assertEqual(denied.status_code, 403)

    def test_rtc_config_endpoint_returns_stun_and_optional_env_turn(self):
        with patch.dict(os.environ, {"TURN_URL": "", "TURN_USERNAME": "", "TURN_CREDENTIAL": ""}, clear=False):
            res = self.client.get("/api/rtc-config")
        self.assertEqual(res.status_code, 200)
        servers = res.get_json()["iceServers"]
        self.assertTrue(any("stun:stun.l.google.com:19302" in s["urls"] for s in servers))
        self.assertFalse(any("turn:" in str(s.get("urls", "")) for s in servers))

        with patch.dict(
            os.environ,
            {"TURN_URL": "turn:relay.example.org:3478", "TURN_USERNAME": "u1", "TURN_CREDENTIAL": "p1"},
            clear=False,
        ):
            res_turn = self.client.get("/api/rtc-config")
        turn_servers = res_turn.get_json()["iceServers"]
        self.assertTrue(any(s.get("urls") == "turn:relay.example.org:3478" for s in turn_servers))

    def test_flask_serves_modular_js_files_and_service_worker(self):
        for path in (
            "/js/hospital_locator.js",
            "/js/emergency_sos.js",
            "/js/ocr_report.js",
            "/service-worker.js",
        ):
            r = self.client.get(path)
            self.assertEqual(r.status_code, 200, f"Static route failed for {path}")
            r.close()


class Phase4FrontendCleanupAndIntegrityTests(unittest.TestCase):
    def test_no_shadowed_duplicate_functions_and_features_present(self):
        with open("frontend/index.html", "r", encoding="utf-8") as fp:
            html = fp.read()
        with open("frontend/service-worker.js", "r", encoding="utf-8") as fp:
            sw = fp.read()

        parts = [html]
        for js_name in ("hospital_locator.js", "emergency_sos.js", "ocr_report.js"):
            with open(os.path.join("frontend", "js", js_name), "r", encoding="utf-8") as jfp:
                parts.append(jfp.read())
        bundle = "\n".join(parts)

        singletons = (
            "displayDoctors",
            "loadRealDoctors",
            "toggleDoctorList",
            "loadPatientList",
            "declineConsultation",
            "displayMessageInChat",
            "handleFileUpload",
            "saveUserProfile",
            "confirmEmergency",
            "offlineSOS",
            "showEmergencyModal",
            "triggerEmergency",
            "toggleMenu",
        )
        for fn in singletons:
            matches = re.findall(rf"(?:async\s+)?function\s+{fn}\s*\(", bundle)
            self.assertEqual(len(matches), 1, f"Expected 1 definition of {fn}, found {len(matches)}")

        self.assertIn('/js/hospital_locator.js', html)
        self.assertIn('/js/emergency_sos.js', html)
        self.assertIn('/js/ocr_report.js', html)
        self.assertIn('/api/rtc-config', html)
        self.assertIn('/api/vitals/claim', html)
        self.assertIn('nbShowDemoDoctorsToggle', html)
        self.assertIn('Demo Test Account — Not Clinically Verified', html)
        self.assertIn('runDemoVitalsScenario', html)
        self.assertIn('2.6.0', sw)
        self.assertIn('/js/hospital_locator.js', sw)

        js_compile = r"""
const fs = require('fs');
const vm = require('vm');
for (const jsFile of ['frontend/js/hospital_locator.js', 'frontend/js/emergency_sos.js', 'frontend/js/ocr_report.js', 'frontend/service-worker.js']) {
  new vm.Script(fs.readFileSync(jsFile, 'utf8'), { filename: jsFile });
}
const html = fs.readFileSync('frontend/index.html', 'utf8');
const re = /<script\b([^>]*)>([\s\S]*?)<\/script>/gi;
let m;
while ((m = re.exec(html))) {
  if (m[1].includes('module') || !m[2].trim()) continue;
  new vm.Script(m[2]);
}
console.log('PHASE4_ALL_SCRIPTS_VALID');
"""
        proc = subprocess.run(["node", "-e", js_compile], capture_output=True, text=True, check=False)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("PHASE4_ALL_SCRIPTS_VALID", proc.stdout)


if __name__ == "__main__":
    unittest.main()
