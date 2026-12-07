"""Automated tests for live ESP vitals streaming, per-device pairing security, chat JS syntax, and analyzer."""

import os
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.abspath("."))

import api.index as api_module
import backend.app as backend_module


class BackendVitalsAndEmergencyTests(unittest.TestCase):
    def setUp(self):
        self.api_client = api_module.app.test_client()
        self.backend_client = backend_module.app.test_client()

    def test_post_and_get_vitals_require_matching_device_id_and_pairing_code(self):
        for client in (self.api_client, self.backend_client):
            # Missing deviceId/pairingCode rejected on POST
            bad_post = client.post("/api/vitals", json={"tempC": 25.0, "bpm": 72})
            self.assertEqual(bad_post.status_code, 400)

            payload = {
                "deviceId": "NB-TEST-01",
                "pairingCode": "991122",
                "tempC": 29.4,
                "humidity": 65.0,
                "bpm": 0,
                "finger": False,
                "gpsFix": False,
                "lat": None,
                "lng": None,
            }
            resp = client.post("/api/vitals", json=payload)
            self.assertEqual(resp.status_code, 200, resp.get_data(as_text=True))
            reading = resp.get_json()["reading"]
            self.assertEqual(reading["deviceId"], "NB-TEST-01")

            # Spoofed POST with wrong pairingCode rejected
            spoof_post = client.post(
                "/api/vitals",
                json={**payload, "pairingCode": "000000"},
            )
            self.assertEqual(spoof_post.status_code, 403)

            # Unauthenticated / unlinked GET rejected (3rd party cannot see data)
            unlinked = client.get("/api/vitals/latest")
            self.assertEqual(unlinked.status_code, 403)
            self.assertIsNone(unlinked.get_json()["reading"])

            wrong_code = client.get("/api/vitals/latest?deviceId=NB-TEST-01&pairingCode=000000")
            self.assertEqual(wrong_code.status_code, 403)
            self.assertIsNone(wrong_code.get_json()["reading"])

            # Linked GET with matching pairingCode succeeds
            ok_get = client.get("/api/vitals/latest?deviceId=NB-TEST-01&pairingCode=991122")
            self.assertEqual(ok_get.status_code, 200)
            ok_data = ok_get.get_json()
            self.assertTrue(ok_data["linked"])
            self.assertEqual(ok_data["reading"]["seq"], reading["seq"])

    def test_post_vitals_handles_null_dht_and_invalid_payload(self):
        resp = self.api_client.post(
            "/api/vitals",
            json={
                "deviceId": "NB-TEST-02",
                "pairingCode": "123456",
                "tempC": None,
                "humidity": None,
                "bpm": 74,
                "finger": True,
                "gpsFix": True,
                "lat": 26.1445,
                "lng": 91.7362,
            },
        )
        self.assertEqual(resp.status_code, 200)
        reading = resp.get_json()["reading"]
        self.assertIsNone(reading["tempC"])
        self.assertIsNone(reading["humidity"])
        self.assertTrue(reading["gpsFix"])

        bad_resp = self.api_client.post("/api/vitals", data="not-json", content_type="text/plain")
        self.assertEqual(bad_resp.status_code, 400)

    def test_sse_snapshot_is_non_blocking_and_enforces_pairing(self):
        self.api_client.post(
            "/api/vitals",
            json={
                "deviceId": "NB-TEST-03",
                "pairingCode": "555666",
                "tempC": 31.2,
                "humidity": 58.0,
                "bpm": 78,
                "finger": True,
                "gpsFix": False,
                "lat": None,
                "lng": None,
            },
        )
        denied = self.api_client.get("/api/vitals/stream?deviceId=NB-TEST-03&pairingCode=wrong")
        self.assertEqual(denied.status_code, 403)
        denied.close()

        resp = self.api_client.get("/api/vitals/stream?deviceId=NB-TEST-03&pairingCode=555666")
        self.assertEqual(resp.status_code, 200)
        body = b"".join(resp.response).decode("utf-8")
        self.assertIn("event: vitals", body)
        self.assertIn('"bpm": 78', body)
        resp.close()

    def test_backend_vitals_exempt_from_rate_limiter(self):
        for i in range(60):
            r = self.backend_client.post(
                "/api/vitals",
                json={
                    "deviceId": "NB-RATE-01",
                    "pairingCode": "444444",
                    "tempC": 30.0,
                    "humidity": 60.0,
                    "bpm": 72,
                    "finger": True,
                    "gpsFix": False,
                    "lat": None,
                    "lng": None,
                },
            )
            self.assertEqual(r.status_code, 200, f"Rate limited at iteration {i}")

    @patch.object(api_module, "send_emergency_email", return_value={"status": "skipped"})
    @patch.object(api_module, "send_emergency_sms", return_value={"status": "skipped"})
    def test_existing_emergency_endpoint_untouched(self, _mock_sms, _mock_email):
        resp_missing = self.api_client.post("/api/emergency", json={})
        self.assertEqual(resp_missing.status_code, 404)

        resp_legacy = self.api_client.post(
            "/api/emergency",
            json={"state": "Delhi", "district": "Central Delhi", "area": "Karol Bagh"},
        )
        self.assertEqual(resp_legacy.status_code, 200, resp_legacy.get_data(as_text=True))
        self.assertTrue(resp_legacy.get_json()["success"])

    def test_chat_skips_heavy_onnx_on_render_512mb_env(self):
        with patch.dict(os.environ, {"RENDER": "true"}):
            api_module.language_bridge._cached_translate_chunk.cache_clear()
            with patch.object(api_module.language_bridge, "_init_onnx_sessions") as mock_onnx:
                resp = self.api_client.post(
                    "/api/chat",
                    json={"text": "I have mild headache today", "src_lang": "as-IN"},
                )
                self.assertEqual(resp.status_code, 200, resp.get_data(as_text=True))
                self.assertTrue(resp.get_json()["ok"])
                mock_onnx.assert_not_called()


class FrontendAnalyzerJsTests(unittest.TestCase):
    def test_all_frontend_inline_scripts_valid_syntax_and_analyzer_behavior(self):
        js_test = r"""
const fs = require('fs');
const vm = require('vm');
const assert = require('assert');

const html = fs.readFileSync('frontend/index.html', 'utf8');

// 1. Verify EVERY inline script block compiles with zero SyntaxErrors (ensures sendMessage works)
const re = /<script\b([^>]*)>([\s\S]*?)<\/script>/gi;
let m, count = 0;
while ((m = re.exec(html))) {
  count++;
  if (m[1].includes('module') || !m[2].trim()) continue;
  new vm.Script(m[2]);
}
assert(count >= 10, 'Expected multiple script blocks');
assert(!html.includes("new EventSource("), 'Frontend must use non-blocking polling instead of blocking SSE');

// 2. Verify analyzer logic
const marker = 'LIVE ESP DATA STREAM, GPS FALLBACK & CONTINUOUS EMERGENCY ANALYZER';
const idx = html.indexOf(marker);
assert(idx !== -1, 'Analyzer marker not found in frontend/index.html');
const scriptStart = html.indexOf('<script>', idx);
const scriptEnd = html.indexOf('</script>', scriptStart);
const code = html.slice(scriptStart + '<script>'.length, scriptEnd);

const sandbox = { console, Math, Number, Date, Boolean, JSON, window: undefined };
vm.createContext(sandbox);
vm.runInContext(code, sandbox);

const api = sandbox.NeuroVitalsAnalyzer;
assert(api && api.VITALS_THRESHOLDS, 'NeuroVitalsAnalyzer should be exported');
assert.strictEqual(api.VITALS_THRESHOLDS.CONSECUTIVE_BREACH_LIMIT, 3);
assert.strictEqual(api.VITALS_THRESHOLDS.DISABLE_REAL_EMERGENCY_SMS, true);
assert(!code.includes('/api/emergency'), 'Auto analyzer must NOT dispatch real /api/emergency SMS');
assert(!code.includes('tel:108'), 'Auto analyzer must NOT open tel:108');

let emergencies = [];
let clock = 100000;
const analyzer = api.createVitalsAnalyzer({
  onEmergency: (e) => emergencies.push(e),
  now: () => clock
});

for (let i = 1; i <= 5; i++) {
  const res = analyzer.process({ seq: i, tempC: 30.0, humidity: 60, bpm: 0, finger: false, gpsFix: false, lat: null, lng: null }, null);
  assert.strictEqual(res.breaches.length, 0);
  assert.strictEqual(res.triggered, false);
}

let r6 = analyzer.process({ seq: 6, tempC: 30.0, humidity: 60, bpm: 165, finger: true, gpsFix: false, lat: null, lng: null }, null);
assert.strictEqual(r6.consecutiveBreaches, 1);
let r7 = analyzer.process({ seq: 7, tempC: 30.0, humidity: 60, bpm: 78, finger: true, gpsFix: false, lat: null, lng: null }, null);
assert.strictEqual(r7.consecutiveBreaches, 0);

const browserCoords = { lat: 26.2006, lng: 92.9376 };
analyzer.process({ seq: 8, tempC: 40.2, humidity: 60, bpm: 80, finger: true, gpsFix: false, lat: null, lng: null }, browserCoords);
analyzer.process({ seq: 9, tempC: 40.3, humidity: 60, bpm: 80, finger: true, gpsFix: false, lat: null, lng: null }, browserCoords);
let r10 = analyzer.process({ seq: 10, tempC: 40.4, humidity: 60, bpm: 80, finger: true, gpsFix: false, lat: null, lng: null }, browserCoords);
assert.strictEqual(r10.triggered, true);
assert.strictEqual(r10.location.source, 'browser_geolocation');
assert.strictEqual(emergencies.length, 1);

console.log('ALL_JS_ANALYZER_CHECKS_PASSED');
"""
        proc = subprocess.run(
            ["node", "-e", js_test],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("ALL_JS_ANALYZER_CHECKS_PASSED", proc.stdout)


class ArduinoSketchSanityTests(unittest.TestCase):
    def test_ino_contains_required_wifi_pairing_nonblocking_gps_and_json_fields(self):
        with open("health_monitor/health_monitor.ino", "r", encoding="utf-8") as fp:
            src = fp.read()

        self.assertNotIn("```", src)
        self.assertNotIn("setInsecure(", src)
        self.assertEqual(src.count("{"), src.count("}"))
        for token in (
            "WIFI_SSID",
            "WIFI_PASSWORD",
            "API_ENDPOINT",
            "DEVICE_ID",
            "PAIRING_CODE",
            "WiFiClientSecure",
            "setTrustAnchors",
            "UPLOAD_INTERVAL_MS",
            "3000",
            "ensureWiFiConnected",
            "sendVitalsPayload",
            "feedGPS()",
            "updatePulse()",
            '\\"deviceId\\"',
            '\\"pairingCode\\"',
            '\\"tempC\\"',
            '\\"humidity\\"',
            '\\"bpm\\"',
            '\\"finger\\"',
            '\\"gpsFix\\"',
            '\\"lat\\"',
            '\\"lng\\"',
        ):
            self.assertIn(token, src, f"Missing expected token in .ino: {token}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
