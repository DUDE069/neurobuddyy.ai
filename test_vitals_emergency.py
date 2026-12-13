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

    def test_post_vitals_accepts_optional_spo2_and_tempf(self):
        resp = self.api_client.post(
            "/api/vitals",
            json={
                "deviceId": "NB-SPO2-01",
                "pairingCode": "778899",
                "tempF": 101.8,
                "spo2": 91.4,
                "humidity": 55.0,
                "bpm": 112,
                "finger": True,
                "gpsFix": False,
            },
        )
        self.assertEqual(resp.status_code, 200)
        reading = resp.get_json()["reading"]
        self.assertAlmostEqual(reading["tempF"], 101.8, places=1)
        self.assertAlmostEqual(reading["tempC"], 38.78, places=1)
        self.assertEqual(reading["spo2"], 91.4)
        self.assertEqual(reading["bpm"], 112)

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

    @patch.object(api_module, "send_emergency_email")
    @patch.object(api_module, "send_emergency_sms")
    def test_emergency_demo_mode_simulates_without_real_dispatch(self, mock_sms, mock_email):
        for client in (self.api_client, self.backend_client):
            resp = client.post(
                "/api/emergency",
                json={
                    "demoMode": True,
                    "anomalyLevel": 3,
                    "vitals": {"tempF": 104.2, "bpm": 138, "spo2": 94},
                    "gps": {"lat": 26.1445, "lng": 91.7362, "gpsFix": True},
                },
            )
            self.assertEqual(resp.status_code, 200, resp.get_data(as_text=True))
            data = resp.get_json()
            self.assertTrue(data["success"])
            self.assertTrue(data["demo_mode"])
            self.assertEqual(data["email_status"], "demo_simulated")
            self.assertEqual(data["sms_status"], "demo_simulated")
        mock_email.assert_not_called()
        mock_sms.assert_not_called()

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

// 2. Verify analyzer logic, clinical thresholds, 2-reading debounce, event bridge & countdown
const marker = 'LIVE ESP DATA STREAM, NEWS2 ANOMALY ENGINE, 3-TIER BRIDGE & DEMO SIMULATOR';
const idx = html.indexOf(marker);
assert(idx !== -1, 'Analyzer marker not found in frontend/index.html');
const scriptStart = html.indexOf('<script>', idx);
const scriptEnd = html.indexOf('</script>', scriptStart);
const code = html.slice(scriptStart + '<script>'.length, scriptEnd);

assert(html.includes('id="vitalsDemoPanel"'), 'Demo controls panel should exist in HTML');
assert(html.includes('id="vitalsDemoSecretTrigger"'), 'Subtle 5-tap demo trigger should exist in HTML');
assert(html.includes('Cancel False Alarm'), '10-second cancel countdown button label must exist');
assert(code.includes("new CustomEvent('healthwatch:anomaly'"), 'Must emit healthwatch:anomaly CustomEvent');
assert(code.includes('/api/emergency'), 'Must bridge Level 2/3 anomalies to /api/emergency');

const sandbox = { console, Math, Number, Date, Boolean, JSON, window: undefined, setInterval, clearInterval, setTimeout, clearTimeout };
vm.createContext(sandbox);
vm.runInContext(code, sandbox);

const api = sandbox.NeuroVitalsAnalyzer;
assert(api && api.VITALS_THRESHOLDS, 'NeuroVitalsAnalyzer should be exported');
assert.strictEqual(api.VITALS_THRESHOLDS.CONSECUTIVE_BREACH_LIMIT, 2);
assert.strictEqual(api.VITALS_THRESHOLDS.CANCEL_COUNTDOWN_SECONDS, 10);

// Threshold unit checks
assert.strictEqual(api.evaluateReadingAnomaly({ tempC: 37.0, bpm: 78, finger: true }).level, 0);
assert.strictEqual(api.evaluateReadingAnomaly({ tempC: 30.0, bpm: 0, finger: false }).level, 0);
assert.strictEqual(api.evaluateReadingAnomaly({ tempF: 101.8, bpm: 88, finger: true }).level, 1);
assert.strictEqual(api.evaluateReadingAnomaly({ tempC: 37.0, bpm: 112, finger: true }).level, 1);
assert.strictEqual(api.evaluateReadingAnomaly({ tempF: 103.0, bpm: 88, finger: true }).level, 2);
assert.strictEqual(api.evaluateReadingAnomaly({ tempC: 37.0, bpm: 130, finger: true }).level, 2);
assert.strictEqual(api.evaluateReadingAnomaly({ tempC: 37.0, bpm: 42, finger: true }).level, 2);
assert.strictEqual(api.evaluateReadingAnomaly({ tempC: 37.0, bpm: 80, spo2: 90, finger: true }).level, 2);
assert.strictEqual(api.evaluateReadingAnomaly({ tempF: 104.2, bpm: 138, finger: true }).level, 3);

// Debounce & healthwatch:anomaly CustomEvent bridge checks
let dispatchedEvents = [];
let anomalies = [];
let clock = 100000;
const analyzer = api.createVitalsAnalyzer({
  onAnomaly: (e) => anomalies.push(e),
  dispatchEvent: (name, detail) => dispatchedEvents.push({ name, detail }),
  now: () => clock
});

for (let i = 1; i <= 5; i++) {
  const res = analyzer.process({ seq: i, tempC: 30.0, humidity: 60, bpm: 0, finger: false, gpsFix: false, lat: null, lng: null }, null);
  assert.strictEqual(res.level, 0);
  assert.strictEqual(res.triggered, false);
}

// Single loose spike resets on next normal reading -> no false alarm
let r6 = analyzer.process({ seq: 6, tempC: 30.0, humidity: 60, bpm: 138, finger: true, gpsFix: false, lat: null, lng: null }, null);
assert.strictEqual(r6.consecutiveBreaches, 1);
assert.strictEqual(r6.triggered, false);
let r7 = analyzer.process({ seq: 7, tempC: 30.0, humidity: 60, bpm: 78, finger: true, gpsFix: false, lat: null, lng: null }, null);
assert.strictEqual(r7.consecutiveBreaches, 0);
assert.strictEqual(dispatchedEvents.length, 0);

// After normal baseline, 3-sample median suppresses 1st reading, then 2 consecutive abnormal windows confirm Level 1
const browserCoords = { lat: 26.2006, lng: 92.9376 };
let r8 = analyzer.process({ seq: 8, tempF: 101.8, humidity: 60, bpm: 95, finger: true, gpsFix: false, lat: null, lng: null }, browserCoords);
assert.strictEqual(r8.triggered, false);
let r9 = analyzer.process({ seq: 9, tempF: 101.8, humidity: 60, bpm: 96, finger: true, gpsFix: false, lat: null, lng: null }, browserCoords);
assert.strictEqual(r9.consecutiveBreaches, 1);
assert.strictEqual(r9.triggered, false);
let r9b = analyzer.process({ seq: 91, tempF: 101.8, humidity: 60, bpm: 97, finger: true, gpsFix: false, lat: null, lng: null }, browserCoords);
assert.strictEqual(r9b.triggered, true);
assert.strictEqual(r9b.confirmedLevel, 1);
assert.strictEqual(dispatchedEvents.length, 1);
assert.strictEqual(dispatchedEvents[0].name, 'healthwatch:anomaly');
assert.strictEqual(dispatchedEvents[0].detail.level, 1);
assert.strictEqual(dispatchedEvents[0].detail.gps.source, 'browser_geolocation');

// Sustained escalation to Level 3 (104.2F + 138 BPM) -> 2 abnormal median windows -> triggers Level 3 event
analyzer.process({ seq: 10, tempF: 104.2, humidity: 60, bpm: 138, finger: true, gpsFix: false, lat: null, lng: null }, browserCoords);
let r11 = analyzer.process({ seq: 11, tempF: 104.2, humidity: 60, bpm: 138, finger: true, gpsFix: false, lat: null, lng: null }, browserCoords);
assert.strictEqual(r11.triggered, true);
assert.strictEqual(r11.confirmedLevel, 3);
assert.strictEqual(dispatchedEvents.length, 2);
assert.strictEqual(dispatchedEvents[1].detail.level, 3);

// 10-second cancel countdown controller checks
let ticks = [];
let cancelled = 0;
let dispatched = [];
let fakeIntervalCb = null;
const ctrl = api.createEmergencyDispatchController({
  countdownSeconds: 10,
  setIntervalFn: (cb) => { fakeIntervalCb = cb; return 42; },
  clearIntervalFn: () => { fakeIntervalCb = null; },
  onTick: ({ remaining }) => ticks.push(remaining),
  onCancel: () => { cancelled += 1; },
  onDispatch: (d) => dispatched.push(d)
});

ctrl.start(dispatchedEvents[1].detail);
assert.strictEqual(ticks[0], 10);
fakeIntervalCb();
assert.strictEqual(ticks[1], 9);
ctrl.cancel();
assert.strictEqual(cancelled, 1);
assert.strictEqual(dispatched.length, 0);

// Letting 10-second countdown reach 0 dispatches alert
ticks = [];
ctrl.start(dispatchedEvents[1].detail);
for (let s = 0; s < 10; s++) fakeIntervalCb();
assert.strictEqual(dispatched.length, 1);
assert.strictEqual(dispatched[0].level, 3);

// 3. Full DOM integration check: ?demo=1 OFF (real ESP8266 hardware stream) vs ?demo=1 ON (Demo Controls)
function runDomHarness(searchStr, initialVitalsReading) {
  const elements = {};
  const ids = [
    'vitalsDemoPanel', 'vitalsDemoToggleBtn', 'vitalsDemoBadge', 'vitalsDemoStopBtn', 'vitalsDemoStatus',
    'vitalsPairingBar', 'vitalsPairingMsg', 'vitalsPairingControls', 'vitalsLoginPromptBtn', 'vitalsRefreshBtn', 'vitalsUnlinkBtn',
    'vitalsMetricsGrid', 'vitalsAskAiBtn', 'vitalUserBadge', 'vitalsStreamBadge', 'vitalsGpsBadge',
    'vitalsAnalyzerBadge', 'vitalBpmValue', 'vitalFingerStatus', 'vitalTempValue', 'vitalTempStatus',
    'vitalSpo2Card', 'vitalSpo2Value', 'vitalSpo2Status', 'vitalHumidityValue', 'vitalLocationValue',
    'vitalLocationSource', 'vitalLocationMapLink', 'vitalsCountdownBanner', 'vitalsCountdownText',
    'vitalsDoctorAlertBanner', 'vitalsDoctorAlertText', 'vitalsBannerSosBtn', 'vitalsHistoryList',
    'vitalLastUpdated', 'vitalResetAlertBtn', 'vitalThresholdsInfo', 'vitalsSosCountdownOverlay', 'emergencyBtn'
  ];
  for (const id of ids) {
    elements[id] = {
      id,
      style: { display: id === 'vitalsDemoPanel' ? 'none' : '' },
      textContent: '',
      innerHTML: '',
      className: '',
      href: '',
      classList: { _set: new Set(), toggle(c, v) { if (v) this._set.add(c); else this._set.delete(c); }, add(c) { this._set.add(c); } },
      remove() { delete elements[this.id]; }
    };
  }
  const listeners = {};
  const consoleErrors = [];
  const fetchCalls = [];
  const intervals = [];
  const timeouts = [];
  const localStore = {
    nb_linked_device_u123: JSON.stringify({ deviceId: 'NB-MODEL-01', pairingCode: '749215' })
  };

  class FakeCustomEvent {
    constructor(type, init) { this.type = type; this.detail = init && init.detail; }
  }

  const fakeWindow = {
    innerWidth: 1280,
    location: { hostname: '127.0.0.1', port: '5000', search: searchStr },
    firebaseAuth: { currentUser: { uid: 'u123', displayName: 'Patient Test' } },
    addEventListener(type, fn) { (listeners[type] = listeners[type] || []).push(fn); },
    dispatchEvent(evt) {
      for (const fn of (listeners[evt.type] || [])) fn(evt);
      return true;
    }
  };
  fakeWindow.window = fakeWindow;

  const domSandbox = {
    console: { log: () => {}, warn: () => {}, error: (...a) => consoleErrors.push(a.join(' ')) },
    Math, Number, Date, Boolean, JSON, Array, Set, String, URLSearchParams,
    CustomEvent: FakeCustomEvent,
    window: fakeWindow,
    navigator: {},
    localStorage: {
      getItem: (k) => (k in localStore ? localStore[k] : null),
      setItem: (k, v) => { localStore[k] = String(v); },
      removeItem: (k) => { delete localStore[k]; }
    },
    document: {
      readyState: 'complete',
      getElementById: (id) => elements[id] || null,
      createElement: (tag) => ({ id: '', style: { cssText: '' }, innerHTML: '', remove() {} }),
      body: { appendChild(el) { if (el.id) elements[el.id] = el; } },
      addEventListener() {}
    },
    fetch: async (url, opts) => {
      fetchCalls.push({ url, opts });
      if (url.includes('/api/vitals/latest')) {
        return {
          ok: true,
          status: 200,
          json: async () => ({ success: true, reading: initialVitalsReading, serverTimeMs: Date.now() })
        };
      }
      if (url.includes('/api/emergency')) {
        return {
          ok: true,
          status: 200,
          json: async () => ({ success: true, demo_mode: true, reference_id: 'EMG-DEMO-12345', hospital_name: 'Demo Dispatch' })
        };
      }
      return { ok: false, status: 404, json: async () => ({}) };
    },
    showEmergencyModal: () => {},
    setTimeout: (fn, ms) => { timeouts.push({ fn, ms }); return timeouts.length; },
    clearTimeout: () => {},
    setInterval: (fn, ms) => { intervals.push({ fn, ms }); return intervals.length; },
    clearInterval: () => {}
  };
  domSandbox.globalThis = fakeWindow;
  vm.createContext(domSandbox);
  vm.runInContext(code, domSandbox);

  return { fakeWindow, elements, consoleErrors, fetchCalls, intervals, timeouts, listeners };
}

// 3a. Normal patient mode (?demo=1 OFF) with real ESP8266 hardware data
const hwReading = { seq: 1, deviceId: 'NB-MODEL-01', tempC: 30.2, humidity: 65, bpm: 78, finger: true, gpsFix: false, lat: null, lng: null, receivedAtMs: Date.now() };
const hwEnv = runDomHarness('', hwReading);
assert.strictEqual(hwEnv.elements.vitalsDemoPanel.style.display, 'none', 'Demo panel must stay hidden when ?demo=1 is off');
assert.strictEqual(hwEnv.consoleErrors.length, 0, 'Zero console errors expected in normal hardware mode');

// 3b. Presentation demo mode (?demo=1 ON)
const demoEnv = runDomHarness('?demo=1', hwReading);
assert.strictEqual(demoEnv.elements.vitalsDemoPanel.style.display, 'flex', 'Demo panel must auto-open when ?demo=1 is set');

const observedEvents = [];
demoEnv.fakeWindow.addEventListener('healthwatch:anomaly', (e) => observedEvents.push(e.detail));

// Simulate Moderate Fever (101.8F) -> 2 readings -> Level 1 warning preview
demoEnv.fakeWindow.startVitalsDemo('moderate');
assert(demoEnv.timeouts.length >= 1, 'Moderate demo should schedule 2nd reading');
demoEnv.timeouts[demoEnv.timeouts.length - 1].fn();
assert.strictEqual(observedEvents.length, 1);
assert.strictEqual(observedEvents[0].level, 1);
assert(demoEnv.elements.vitalsDoctorAlertText.innerHTML.includes('Level 1'));
assert.strictEqual(demoEnv.fetchCalls.filter((c) => c.url.includes('/api/emergency')).length, 0);

// Simulate Critical Anomaly (104.2F + 138 BPM) -> 2 readings -> Level 3 + 10s countdown -> False alarm? Cancel aborts SOS
demoEnv.fakeWindow.startVitalsDemo('critical');
demoEnv.timeouts[demoEnv.timeouts.length - 1].fn();
assert.strictEqual(observedEvents.length, 2);
assert.strictEqual(observedEvents[1].level, 3);
assert.strictEqual(demoEnv.elements.vitalsCountdownBanner.style.display, 'flex');
demoEnv.fakeWindow.cancelVitalsSosCountdown();
assert.strictEqual(demoEnv.elements.vitalsCountdownBanner.style.display, 'none');
assert.strictEqual(demoEnv.fetchCalls.filter((c) => c.url.includes('/api/emergency')).length, 0);

// Run Critical Anomaly again -> let 10s countdown complete -> SOS escalation POST /api/emergency
demoEnv.fakeWindow.startVitalsDemo('critical');
demoEnv.timeouts[demoEnv.timeouts.length - 1].fn();
assert.strictEqual(observedEvents.length, 3);
const countdownIntervals = demoEnv.intervals.filter((x) => x.ms === 1000);
const countdownInterval = countdownIntervals[countdownIntervals.length - 1].fn;
for (let i = 0; i < 10; i++) countdownInterval();
assert.strictEqual(demoEnv.fetchCalls.filter((c) => c.url.includes('/api/emergency')).length, 1);
const sosCall = demoEnv.fetchCalls.find((c) => c.url.includes('/api/emergency'));
const sosBody = JSON.parse(sosCall.opts.body);
assert.strictEqual(sosBody.demoMode, true);
assert.strictEqual(sosBody.anomalyLevel, 3);
assert.strictEqual(demoEnv.consoleErrors.length, 0, 'Zero console errors expected in demo mode');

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
        self.assertNotIn("FTTH" + "-WiFi", src)
        self.assertIn("YOUR_WIFI_SSID", src)
        self.assertIn("YOUR_WIFI_PASSWORD", src)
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
            '\\"tempF\\"',
            '\\"humidity\\"',
            '\\"bpm\\"',
            '\\"finger\\"',
            '\\"gpsFix\\"',
            '\\"lat\\"',
            '\\"lng\\"',
            "CLINICAL_TEMP_WARN_F",
            "CLINICAL_TEMP_CRIT_F",
            "ANOMALY_DEBOUNCE_COUNT",
            "evaluateVitalsAnomalyLevel",
        ):
            self.assertIn(token, src, f"Missing expected token in .ino: {token}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
