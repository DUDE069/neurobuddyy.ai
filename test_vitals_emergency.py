"""Automated tests for live ESP vitals streaming, GPS fallback, and debounced emergency analyzer."""

import json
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

    def test_post_and_get_vitals_gps_offline_and_finger_off(self):
        for client in (self.api_client, self.backend_client):
            payload = {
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
            data = resp.get_json()
            self.assertTrue(data["success"])
            reading = data["reading"]
            self.assertEqual(reading["bpm"], 0)
            self.assertFalse(reading["finger"])
            self.assertFalse(reading["gpsFix"])
            self.assertIsNone(reading["lat"])
            self.assertIsNone(reading["lng"])
            self.assertIsInstance(reading["seq"], int)

            latest_resp = client.get("/api/vitals/latest")
            self.assertEqual(latest_resp.status_code, 200)
            latest_data = latest_resp.get_json()
            self.assertTrue(latest_data["success"])
            self.assertEqual(latest_data["reading"]["seq"], reading["seq"])

    def test_post_vitals_handles_null_dht_and_invalid_payload(self):
        resp = self.api_client.post(
            "/api/vitals",
            json={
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
        self.assertAlmostEqual(reading["lat"], 26.1445, places=4)

        bad_resp = self.api_client.post("/api/vitals", data="not-json", content_type="text/plain")
        self.assertEqual(bad_resp.status_code, 400)

    def test_sse_stream_emits_initial_vitals_event(self):
        self.api_client.post(
            "/api/vitals",
            json={
                "tempC": 31.2,
                "humidity": 58.0,
                "bpm": 78,
                "finger": True,
                "gpsFix": False,
                "lat": None,
                "lng": None,
            },
        )
        resp = self.api_client.get("/api/vitals/stream")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("text/event-stream", resp.content_type)
        chunk = next(resp.response).decode("utf-8")
        chunk2 = next(resp.response).decode("utf-8")
        combined = chunk + chunk2
        self.assertIn("event: vitals", combined)
        self.assertIn('"bpm": 78', combined)
        resp.close()

    def test_backend_vitals_exempt_from_rate_limiter(self):
        # Default limiter in backend/app.py is 50/hour; 60 rapid calls must succeed
        for i in range(60):
            r = self.backend_client.post(
                "/api/vitals",
                json={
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
        # Missing state/district continues returning 404 (location not set)
        resp_missing = self.api_client.post("/api/emergency", json={})
        self.assertEqual(resp_missing.status_code, 404)

        # Legacy state/district payload works identically to baseline
        resp_legacy = self.api_client.post(
            "/api/emergency",
            json={"state": "Delhi", "district": "Central Delhi", "area": "Karol Bagh"},
        )
        self.assertEqual(resp_legacy.status_code, 200, resp_legacy.get_data(as_text=True))
        self.assertTrue(resp_legacy.get_json()["success"])


class FrontendAnalyzerJsTests(unittest.TestCase):
    def test_frontend_analyzer_script_with_node(self):
        js_test = r"""
const fs = require('fs');
const vm = require('vm');
const assert = require('assert');

const html = fs.readFileSync('frontend/index.html', 'utf8');
const marker = 'LIVE ESP DATA STREAM, GPS FALLBACK & CONTINUOUS EMERGENCY ANALYZER';
const idx = html.indexOf(marker);
assert(idx !== -1, 'Analyzer marker not found in frontend/index.html');
const scriptStart = html.indexOf('<script>', idx);
const scriptEnd = html.indexOf('</script>', scriptStart);
assert(scriptStart !== -1 && scriptEnd !== -1, 'Analyzer script tags not found');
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

// 1. Ignore bpm == 0 when finger === false (even 5 times in a row)
let emergencies = [];
let clock = 100000;
const analyzer = api.createVitalsAnalyzer({
  onEmergency: (e) => emergencies.push(e),
  now: () => clock
});

for (let i = 1; i <= 5; i++) {
  const res = analyzer.process({ seq: i, tempC: 30.0, humidity: 60, bpm: 0, finger: false, gpsFix: false, lat: null, lng: null }, null);
  assert.strictEqual(res.breaches.length, 0);
  assert.strictEqual(res.consecutiveBreaches, 0);
  assert.strictEqual(res.triggered, false);
}
assert.strictEqual(emergencies.length, 0);

// 2. Single noisy spike followed by normal reading resets debounce counter
let r6 = analyzer.process({ seq: 6, tempC: 30.0, humidity: 60, bpm: 165, finger: true, gpsFix: false, lat: null, lng: null }, null);
assert.strictEqual(r6.consecutiveBreaches, 1);
assert.strictEqual(r6.triggered, false);

// Duplicate seq polling must NOT increment debounce
let r6dup = analyzer.process({ seq: 6, tempC: 30.0, humidity: 60, bpm: 165, finger: true, gpsFix: false, lat: null, lng: null }, null);
assert.strictEqual(r6dup.duplicate, true);
assert.strictEqual(r6dup.consecutiveBreaches, 1);

let r7 = analyzer.process({ seq: 7, tempC: 30.0, humidity: 60, bpm: 78, finger: true, gpsFix: false, lat: null, lng: null }, null);
assert.strictEqual(r7.consecutiveBreaches, 0);
assert.strictEqual(emergencies.length, 0);

// 3. 3 consecutive breaches trigger emergency on the 3rd update, with fallback geolocation
const browserCoords = { lat: 26.2006, lng: 92.9376 };
let r8 = analyzer.process({ seq: 8, tempC: 40.2, humidity: 60, bpm: 80, finger: true, gpsFix: false, lat: null, lng: null }, browserCoords);
let r9 = analyzer.process({ seq: 9, tempC: 40.3, humidity: 60, bpm: 80, finger: true, gpsFix: false, lat: null, lng: null }, browserCoords);
assert.strictEqual(r8.triggered, false);
assert.strictEqual(r9.triggered, false);
let r10 = analyzer.process({ seq: 10, tempC: 40.4, humidity: 60, bpm: 80, finger: true, gpsFix: false, lat: null, lng: null }, browserCoords);
assert.strictEqual(r10.triggered, true);
assert.strictEqual(r10.location.source, 'browser_geolocation');
assert.strictEqual(r10.location.lat, 26.2006);
assert.strictEqual(emergencies.length, 1);

// 4. Cooldown prevents immediate re-trigger on 4th breach
clock += 3000;
let r11 = analyzer.process({ seq: 11, tempC: 40.5, humidity: 60, bpm: 80, finger: true, gpsFix: false, lat: null, lng: null }, null);
assert.strictEqual(r11.triggered, false);
assert.strictEqual(r11.location.source, 'fallback_coords');
assert.strictEqual(emergencies.length, 1);

// 5. Hardware GPS overrides fallback when gpsFix === true
let locHw = api.resolveEmergencyLocation({ gpsFix: true, lat: 28.6139, lng: 77.2090 }, browserCoords);
assert.strictEqual(locHw.source, 'hardware_gps');
assert.strictEqual(locHw.lat, 28.6139);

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
    def test_ino_contains_required_wifi_nonblocking_gps_and_json_fields(self):
        with open("health_monitor/health_monitor.ino", "r", encoding="utf-8") as fp:
            src = fp.read()

        self.assertNotIn("```", src)
        self.assertEqual(src.count("{"), src.count("}"))
        for token in (
            "WIFI_SSID",
            "WIFI_PASSWORD",
            "API_ENDPOINT",
            "WiFiClientSecure",
            "setInsecure()",
            "UPLOAD_INTERVAL_MS",
            "3000",
            "ensureWiFiConnected",
            "sendVitalsPayload",
            "feedGPS()",
            "updatePulse()",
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
