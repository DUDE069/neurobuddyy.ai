import os
import re
import subprocess
import unittest
from html.parser import HTMLParser
from unittest.mock import patch

import api.index as api_mod
import backend.app as backend_mod


class _BalancedHtmlChecker(HTMLParser):
    VOID_TAGS = {
        "area", "base", "br", "col", "embed", "hr", "img", "input",
        "link", "meta", "param", "source", "track", "wbr",
    }

    def __init__(self):
        super().__init__()
        self.in_script_or_style = False

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.in_script_or_style = True

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.in_script_or_style = False


class Phase1BackendSecurityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.api_client = api_mod.app.test_client()
        cls.backend_client = backend_mod.app.test_client()

    def test_cors_options_blocks_null_missing_and_evil_origins(self):
        for client in (self.api_client, self.backend_client):
            resp_ok = client.options(
                "/api/chat",
                headers={"Origin": "http://127.0.0.1:5000"},
            )
            self.assertEqual(resp_ok.status_code, 204)
            self.assertEqual(
                resp_ok.headers.get("Access-Control-Allow-Origin"),
                "http://127.0.0.1:5000",
            )

            for bad_headers in (
                {"Origin": "https://evil.attacker.example"},
                {"Origin": "null"},
                {},
            ):
                resp_bad = client.options("/api/chat", headers=bad_headers)
                self.assertEqual(resp_bad.status_code, 403)
                self.assertIsNone(resp_bad.headers.get("Access-Control-Allow-Origin"))

    def test_strict_csp_has_no_open_https_or_wss_wildcards(self):
        for client in (self.api_client, self.backend_client):
            resp = client.get("/api/health")
            self.assertEqual(resp.status_code, 200)
            csp = resp.headers.get("Content-Security-Policy", "")
            self.assertIn("default-src 'self'", csp)
            self.assertNotIn("connect-src 'self' https:", csp)
            self.assertNotIn(" https:;", csp)
            self.assertNotIn(" wss:;", csp)
            self.assertIn("https://firestore.googleapis.com", csp)
            self.assertIn("wss://0.peerjs.com", csp)

    def test_protected_endpoints_require_valid_firebase_token(self):
        protected_calls = [
            ("POST", "/api/neuroscore/submit", {"responses": {}}),
            ("GET", "/api/neuroscore/history/user-1", None),
            ("GET", "/api/doctor/list", None),
            ("GET", "/api/doctor/profile/doc-1", None),
            ("POST", "/api/doctor/status", {"doctor_id": "doc-1", "status": "available"}),
            ("POST", "/api/doctor/login", {"email": "a@b.com", "password": "secret"}),
        ]
        for method, path, payload in protected_calls:
            resp = (
                self.api_client.post(path, json=payload)
                if method == "POST"
                else self.api_client.get(path)
            )
            self.assertEqual(resp.status_code, 401, f"Expected 401 on unauthenticated {path}")

            forged = (
                self.api_client.post(
                    path,
                    json=payload,
                    headers={"Authorization": "Bearer forged.jwt.token"},
                )
                if method == "POST"
                else self.api_client.get(
                    path,
                    headers={"Authorization": "Bearer forged.jwt.token"},
                )
            )
            self.assertEqual(forged.status_code, 401, f"Expected 401 on forged token for {path}")

    def test_guest_mode_endpoints_work_without_auth_but_reject_forged_bearer(self):
        guest_calls = [
            ("GET", "/api/health", None),
            ("POST", "/api/chat", {"text": "headache"}),
            ("POST", "/api/get-suggestions", {"text": "headache"}),
            ("POST", "/api/translate", {"text": "matha betha", "src_lang": "as"}),
            ("GET", "/api/translate-status", None),
            ("GET", "/api/hospitals/resolve?query=GMCH", None),
        ]
        for method, path, payload in guest_calls:
            resp = (
                self.api_client.post(path, json=payload)
                if method == "POST"
                else self.api_client.get(path)
            )
            self.assertEqual(resp.status_code, 200, f"Guest mode failed for {path}: {resp.data}")

        # Sending a forged Authorization header on optional-auth routes must still fail closed with 401
        bad_guest = self.api_client.post(
            "/api/chat",
            json={"text": "headache"},
            headers={"Authorization": "Bearer forged.jwt.token"},
        )
        self.assertEqual(bad_guest.status_code, 401)

    @patch("api.firebase_auth.id_token.verify_firebase_token")
    def test_authenticated_neuroscore_enforces_token_uid_and_history_ownership(self, mock_verify):
        mock_verify.return_value = {
            "uid": "uid-patient-1",
            "email": "patient1@example.com",
        }
        headers = {"Authorization": "Bearer valid.mock.token"}

        submit = self.api_client.post(
            "/api/neuroscore/submit",
            json={
                "user_id": "attacker-spoofed-uid",
                "user_role": "patient",
                "responses": {"sleep_hours": 8, "stress_level": 2},
            },
            headers=headers,
        )
        self.assertEqual(submit.status_code, 200)
        body = submit.get_json()
        self.assertTrue(body["success"])
        self.assertEqual(body["user_id"], "uid-patient-1")
        self.assertNotIn("user_email", body)

        own_hist = self.api_client.get("/api/neuroscore/history/uid-patient-1", headers=headers)
        self.assertEqual(own_hist.status_code, 200)

        other_hist = self.api_client.get("/api/neuroscore/history/other-patient-999", headers=headers)
        self.assertEqual(other_hist.status_code, 403)


class Phase1StaticAndFirestoreSecurityTests(unittest.TestCase):
    def test_firestore_rules_lock_down_cross_patient_and_doctor_verified_writes(self):
        with open("firestore.rules", "r", encoding="utf-8") as fp:
            rules = fp.read()

        self.assertNotIn("allow read: if isSignedIn(); // Doctors need", rules)
        self.assertNotIn("match /patientRequests/{requestId} {\n      allow read, write: if isSignedIn();", rules)
        self.assertIn("match /supportTickets/{ticketId}", rules)
        self.assertIn("match /activeConsultations/{consultId}", rules)
        self.assertIn("match /iotDevices/{deviceId}", rules)
        self.assertIn("!('verified' in request.resource.data.diff(resource.data).affectedKeys())", rules)
        self.assertIn("allow read, write: if false;", rules)

    def test_frontend_html_js_syntax_and_security_cleanups(self):
        for path in ("frontend/index.html", "frontend/neuroscore_assessment.html"):
            with open(path, "r", encoding="utf-8") as fp:
                content = fp.read()
            checker = _BalancedHtmlChecker()
            checker.feed(content)

        with open("frontend/index.html", "r", encoding="utf-8") as fp:
            index_html = fp.read()

        # Legacy plaintext password reset & fabricated demo data must be gone
        self.assertNotIn("async function sendPasswordResetEmail(", index_html)
        self.assertNotIn("async function resetPassword(", index_html)
        self.assertNotIn("CONS-9021", index_html)
        self.assertNotIn("Dr. Sarah Connor", index_html)
        self.assertNotIn("specialization:", index_html)
        self.assertNotIn("EU GDPR)</strong> and <strong>India's Digital Personal Data Protection Act", index_html)
        self.assertIn("Demo / Test Clinician", index_html)
        self.assertIn("nbExportMyData", index_html)
        self.assertIn("nbDeleteMyAccountAndData", index_html)
        self.assertIn("patientConsentCheckbox", index_html)

        # Syntax check every non-module inline <script> block using Node vm
        scripts = re.findall(r"<script(?![^>]*type=['\"]module['\"]).*?>([\s\S]*?)</script>", index_html)
        self.assertGreater(len(scripts), 0)
        node_check = (
            "const fs=require('fs'),vm=require('vm');"
            "for (const file of ['frontend/index.html','frontend/neuroscore_assessment.html']) {"
            "  const html=fs.readFileSync(file,'utf8');"
            "  const rx=/<script(?![^>]*src=)([^>]*)>([\\s\\S]*?)<\\/script>/gi;"
            "  let m,i=0;while((m=rx.exec(html))!==null){"
            "    const isMod=/type\\s*=\\s*['\"]module['\"]/i.test(m[1]);"
            "    const code=isMod ? m[2].replace(/^\\s*import\\s+.*?;\\s*$/gm,'') : m[2];"
            "    new vm.Script(code,{filename:file+':block_'+i+'.js'});i++;"
            "  }"
            "}"
            "console.log('checked_all_blocks_ok');"
        )
        proc = subprocess.run(["node", "-e", node_check], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, f"JS syntax check failed: {proc.stderr}")
        self.assertIn("checked_all_blocks_ok", proc.stdout)

        # Ensure all fetch() calls in frontend send Bearer token helper or Authorization header
        with open("frontend/neuroscore_assessment.html", "r", encoding="utf-8") as fp:
            ns_html = fp.read()
        frontend_bundle = index_html
        for module_path in (
            "frontend/js/hospital_locator.js",
            "frontend/js/emergency_sos.js",
            "frontend/js/ocr_report.js",
        ):
            with open(module_path, "r", encoding="utf-8") as fp:
                frontend_bundle += "\n" + fp.read()
        self.assertIn("requestHeaders['Authorization']", ns_html)
        for fetch_target in ("/api/save-user-location", "/api/emergency", "/api/get-suggestions", "/api/chat", "/api/translate", "/api/vitals/latest"):
            self.assertIn(fetch_target, frontend_bundle)
        self.assertGreaterEqual(frontend_bundle.count("nbGetAuthHeaders("), 6)


if __name__ == "__main__":
    unittest.main()
