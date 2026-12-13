"""
SpecKit Phase 4 Autonomous Verification Suite for HealthWatch Anomaly Engine,
3-Tier Emergency Bridge, Judge Demo Simulator, and Live Headless Browser Check.
"""

import json
import os
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.abspath("."))

import api.index as api_module
import backend.app as backend_module


class HealthWatchBackendTests(unittest.TestCase):
    def setUp(self):
        self.api_client = api_module.app.test_client()
        self.backend_client = backend_module.app.test_client()

    def test_unit_normalization_celsius_fahrenheit_auto_detection(self):
        # 38.5°C -> 101.3°F
        r1 = self.api_client.post(
            "/api/vitals",
            json={
                "deviceId": "NB-NORM-01",
                "pairingCode": "111222",
                "temp": 38.5,
                "bpm": 80,
                "finger": True,
            },
        )
        self.assertEqual(r1.status_code, 200)
        d1 = r1.get_json()["reading"]
        self.assertAlmostEqual(d1["tempC"], 38.5, places=1)
        self.assertAlmostEqual(d1["tempF"], 101.3, places=1)

        # Unitless > 45 treated as Fahrenheit (101.3°F -> 38.5°C)
        r2 = self.api_client.post(
            "/api/vitals",
            json={
                "deviceId": "NB-NORM-02",
                "pairingCode": "111222",
                "temp": 101.3,
                "bpm": 80,
                "finger": True,
            },
        )
        self.assertEqual(r2.status_code, 200)
        d2 = r2.get_json()["reading"]
        self.assertAlmostEqual(d2["tempF"], 101.3, places=1)
        self.assertAlmostEqual(d2["tempC"], 38.5, places=1)

    @patch.object(api_module, "send_family_vitals_email", return_value={"status": "sent"})
    def test_family_alert_respects_5_minute_per_level_cooldown(self, mock_email):
        # Clear any existing cooldown state for this test device
        api_module.vitals_store._alert_cooldowns.pop(("NB-COOLDOWN-01", 1), None)
        api_module.vitals_store._alert_cooldowns.pop(("NB-COOLDOWN-01", 2), None)

        payload = {
            "deviceId": "NB-COOLDOWN-01",
            "level": 1,
            "reason": "Moderate Fever (101.8°F)",
            "familyEmail": "family@example.com",
            "vitals": {"tempF": 101.8, "tempC": 38.78, "bpm": 98},
            "gps": {"lat": 26.1445, "lng": 91.7362, "gpsFix": True},
        }
        first = self.api_client.post("/api/vitals/family-alert", json=payload)
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.get_json()["email_status"], "sent")
        self.assertEqual(mock_email.call_count, 1)

        # Second Level 1 within 5 minutes is throttled (no duplicate Gmail)
        second = self.api_client.post("/api/vitals/family-alert", json=payload)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(second.get_json()["email_status"], "cooldown_active")
        self.assertGreater(second.get_json()["cooldown_remaining_s"], 0)
        self.assertEqual(mock_email.call_count, 1)

        # Escalation to Level 2 bypasses Level 1 cooldown immediately
        third = self.api_client.post("/api/vitals/family-alert", json={**payload, "level": 2})
        self.assertEqual(third.status_code, 200)
        self.assertEqual(third.get_json()["email_status"], "sent")
        self.assertEqual(mock_email.call_count, 2)


class HealthWatchJsEngineTests(unittest.TestCase):
    def test_noise_proof_median_debounce_disconnect_cooldown_and_3tier_bridge(self):
        js_harness = r"""
const fs = require('fs');
const vm = require('vm');
const assert = require('assert');

const html = fs.readFileSync('frontend/index.html', 'utf8');
const marker = 'LIVE ESP DATA STREAM, NEWS2 ANOMALY ENGINE, 3-TIER BRIDGE & DEMO SIMULATOR';
const idx = html.indexOf(marker);
assert(idx !== -1, 'Engine marker missing');
const start = html.indexOf('<script>', idx) + '<script>'.length;
const end = html.indexOf('</script>', start);
const code = html.slice(start, end);

// Check pure functions in isolated VM
const sandbox = {
  console, Math, Number, Date, Boolean, JSON, Array, Set, String,
  AbortController, setInterval, clearInterval, setTimeout, clearTimeout,
  window: undefined
};
vm.createContext(sandbox);
vm.runInContext(code, sandbox);

const api = sandbox.NeuroVitalsAnalyzer;
assert.strictEqual(api.VITALS_THRESHOLDS.CONSECUTIVE_BREACH_LIMIT, 2);
assert.strictEqual(api.VITALS_THRESHOLDS.EMERGENCY_COOLDOWN_MS, 300000);
assert.strictEqual(api.VITALS_THRESHOLDS.STALE_SIGNAL_MS, 30000);

// 1. Auto °C / °F detection
const normC = api.normalizeTemperature({ temp: 38.5 });
assert.strictEqual(normC.tempC, 38.5);
assert.strictEqual(normC.tempF, 101.3);
const normF = api.normalizeTemperature({ temp: 101.8 });
assert.strictEqual(normF.tempF, 101.8);
assert(Math.abs(normF.tempC - 38.78) < 0.05);

// 2. Single noisy glitch spike (e.g., 210 BPM for 1 reading then normal) -> ZERO alerts
let events = [];
let nowMs = 1000000;
const analyzer = api.createVitalsAnalyzer({
  now: () => nowMs,
  dispatchEvent: (name, detail) => events.push({ name, detail }),
  isDemoMode: () => false
});

const spikeSeq = [
  { seq: 1, tempC: 36.8, bpm: 76, finger: true, spo2: 98, receivedAtMs: nowMs },
  { seq: 2, tempC: 36.8, bpm: 78, finger: true, spo2: 98, receivedAtMs: nowMs + 1000 },
  { seq: 3, tempC: 36.8, bpm: 210, finger: true, spo2: 98, receivedAtMs: nowMs + 2000 },
  { seq: 4, tempC: 36.8, bpm: 77, finger: true, spo2: 98, receivedAtMs: nowMs + 3000 }
];
for (const r of spikeSeq) {
  nowMs += 1000;
  const out = analyzer.process(r, null, nowMs);
  assert.strictEqual(out.triggered, false, 'Spike sequence must never trigger alert');
}
assert.strictEqual(events.length, 0, '3-sample median + debounce must block single 210 BPM spike');

// Cold-start 1-reading spike [210, 77] -> ZERO alerts
analyzer.reset(true);
const cs1 = analyzer.process({ seq: 10, tempC: 36.8, bpm: 210, finger: true, receivedAtMs: nowMs }, null, nowMs);
assert.strictEqual(cs1.triggered, false);
const cs2 = analyzer.process({ seq: 11, tempC: 36.8, bpm: 77, finger: true, receivedAtMs: nowMs }, null, nowMs);
assert.strictEqual(cs2.triggered, false);
assert.strictEqual(events.length, 0);

// 3. Disconnected / null / stale (>30s) sensor -> "Watch Disconnected", NEVER false emergency
analyzer.reset(true);
const dNull = analyzer.process(null, null, nowMs);
assert.strictEqual(dNull.disconnected, true);
assert.strictEqual(dNull.reason, 'Watch Disconnected');
assert.strictEqual(dNull.triggered, false);

const dEmpty = analyzer.process({ seq: 12, tempC: null, bpm: 0, finger: false, spo2: null, receivedAtMs: nowMs }, null, nowMs);
assert.strictEqual(dEmpty.disconnected, true);
assert.strictEqual(dEmpty.triggered, false);

const dStale = analyzer.process({ seq: 13, tempC: 40.5, bpm: 150, finger: true, receivedAtMs: nowMs - 35000 }, null, nowMs);
assert.strictEqual(dStale.disconnected, true);
assert.strictEqual(dStale.triggered, false);
assert.strictEqual(events.length, 0);

// 4. Two consecutive Level 1 readings emit level: 1 once and respect 5-min cooldown
analyzer.reset(true);
const l1a = analyzer.process({ seq: 20, tempF: 101.8, bpm: 96, finger: true, spo2: 97, receivedAtMs: nowMs }, null, nowMs);
assert.strictEqual(l1a.triggered, false);
nowMs += 1000;
const l1b = analyzer.process({ seq: 21, tempF: 101.8, bpm: 98, finger: true, spo2: 97, receivedAtMs: nowMs }, null, nowMs);
assert.strictEqual(l1b.triggered, true);
assert.strictEqual(events.length, 1);
assert.strictEqual(events[0].name, 'healthwatch:anomaly');
assert.strictEqual(events[0].detail.level, 1);
assert(typeof events[0].detail.reason === 'string' && events[0].detail.reason.length > 0);
assert.strictEqual(events[0].detail.demoMode, false);

// Another Level 1 reading 30s later -> suppressed by 5-minute cooldown
nowMs += 30000;
const l1c = analyzer.process({ seq: 22, tempF: 101.8, bpm: 99, finger: true, spo2: 97, receivedAtMs: nowMs }, null, nowMs);
assert.strictEqual(l1c.triggered, false);
assert.strictEqual(l1c.cooldownSuppressed, true);
assert.strictEqual(events.length, 1);

// 5. Two consecutive Level 3 readings trigger 10s countdown + AbortController cancel & finish
analyzer.reset(true);
events = [];
nowMs += 1000;
const l3a = analyzer.process({ seq: 30, tempF: 104.2, bpm: 138, finger: true, spo2: 94, receivedAtMs: nowMs }, { lat: 26.15, lng: 91.74 }, nowMs);
assert.strictEqual(l3a.triggered, false);
nowMs += 1000;
const l3b = analyzer.process({ seq: 31, tempF: 104.2, bpm: 138, finger: true, spo2: 94, receivedAtMs: nowMs }, { lat: 26.15, lng: 91.74 }, nowMs);
assert.strictEqual(l3b.triggered, true);
assert.strictEqual(events.length, 1);
assert.strictEqual(events[0].detail.level, 3);

let ticks = [];
let abortedSignals = 0;
let dispatched = [];
let activeCb = null;
const ctrl = api.createEmergencyDispatchController({
  countdownSeconds: 10,
  setIntervalFn: (cb) => { activeCb = cb; return 99; },
  clearIntervalFn: () => { activeCb = null; },
  onTick: ({ remaining, signal }) => {
    ticks.push(remaining);
    if (signal && ticks.length === 1) {
      signal.addEventListener('abort', () => { abortedSignals += 1; });
    }
  },
  onDispatch: (d) => dispatched.push(d)
});

ctrl.start(events[0].detail);
assert.strictEqual(ticks[0], 10);
activeCb();
assert.strictEqual(ticks[1], 9);
ctrl.cancel('user_cancelled');
assert.strictEqual(abortedSignals, 1, 'AbortController must abort countdown cleanly');
assert.strictEqual(dispatched.length, 0, 'Cancelled countdown must not dispatch SOS');

ctrl.start(events[0].detail);
for (let i = 0; i < 10; i++) activeCb();
assert.strictEqual(dispatched.length, 1);
assert.strictEqual(dispatched[0].level, 3);

// 6. Verify 5-tap secret trigger & 4-button Judge Demo Simulator in DOM
const els = {};
for (const id of [
  'vitalsDemoPanel', 'vitalsDemoBadge', 'vitalsDemoStopBtn', 'vitalsDemoStatus',
  'vitalsFamilyPanel', 'familyContactEmailInput', 'familyContactPhoneInput', 'familyContactSavedMsg',
  'vitalsPairingBar', 'vitalsPairingMsg', 'vitalsPairingControls', 'vitalsLoginPromptBtn', 'vitalsUnlinkBtn',
  'vitalsMetricsGrid', 'vitalsAskAiBtn', 'vitalUserBadge', 'vitalsStreamBadge', 'vitalsGpsBadge',
  'vitalsAnalyzerBadge', 'vitalBpmValue', 'vitalFingerStatus', 'vitalTempValue', 'vitalTempStatus',
  'vitalSpo2Card', 'vitalSpo2Value', 'vitalSpo2Status', 'vitalHumidityValue', 'vitalLocationValue',
  'vitalLocationSource', 'vitalLocationMapLink', 'vitalsCountdownBanner', 'vitalsCountdownText',
  'vitalsDoctorAlertBanner', 'vitalsDoctorAlertText', 'vitalsCallFamilyLink', 'vitalsCall108Link',
  'vitalsOfflineSmsLink', 'vitalsBannerSosBtn', 'vitalsHistoryList', 'vitalLastUpdated',
  'vitalResetAlertBtn', 'vitalThresholdsInfo', 'vitalsSosCountdownOverlay', 'emergencyBtn'
]) {
  els[id] = {
    id,
    value: id === 'familyContactPhoneInput' ? '+919876543210' : '',
    style: { display: (id === 'vitalsDemoPanel' || id === 'vitalsFamilyPanel') ? 'none' : '' },
    textContent: '', innerHTML: '', className: '', href: '',
    remove() { delete els[this.id]; }
  };
}
const listeners = {};
const timeouts = [];
const intervals = [];
const fetchCalls = [];
const consoleErrors = [];
class FakeCE { constructor(t, i) { this.type = t; this.detail = i && i.detail; } }
const fw = {
  location: { hostname: '127.0.0.1', port: '5000', search: '' },
  firebaseAuth: null,
  addEventListener(t, f) { (listeners[t] = listeners[t] || []).push(f); },
  dispatchEvent(ev) { for (const f of (listeners[ev.type] || [])) f(ev); return true; }
};
fw.window = fw;
const ls = { nb_family_emergency_contact: JSON.stringify({ email: 'fam@test.local', phone: '+919876543210' }) };
const domSb = {
  console: { log() {}, warn() {}, error: (...a) => consoleErrors.push(a.join(' ')) },
  Math, Number, Date, Boolean, JSON, Array, Set, String, URLSearchParams, AbortController,
  CustomEvent: FakeCE, window: fw, navigator: {},
  localStorage: { getItem: (k) => ls[k] || null, setItem: (k, v) => { ls[k] = String(v); }, removeItem: (k) => delete ls[k] },
  document: {
    readyState: 'complete',
    getElementById: (id) => els[id] || null,
    createElement: () => ({ id: '', style: { cssText: '' }, innerHTML: '', remove() {} }),
    body: { appendChild(el) { if (el.id) els[el.id] = el; } },
    addEventListener() {}
  },
  fetch: async (url, opts) => {
    fetchCalls.push({ url, opts });
    return { ok: true, status: 200, json: async () => ({ success: true, demo_mode: true, reference_id: 'EMG-DEMO-99' }) };
  },
  setTimeout: (fn, ms) => { timeouts.push({ fn, ms }); return timeouts.length; },
  clearTimeout() {},
  setInterval: (fn, ms) => { intervals.push({ fn, ms }); return intervals.length; },
  clearInterval() {}
};
domSb.globalThis = fw;
vm.createContext(domSb);
vm.runInContext(code, domSb);

// Hidden initially when ?demo=1 is off
assert.strictEqual(els.vitalsDemoPanel.style.display, 'none');
// 5-tap trigger reveals demo panel
for (let t = 0; t < 5; t++) fw.registerDemoSecretTap();
assert.strictEqual(els.vitalsDemoPanel.style.display, 'flex');

// Glitch scenario produces ZERO anomaly events
const domEvents = [];
fw.addEventListener('healthwatch:anomaly', (e) => domEvents.push(e.detail));
fw.startVitalsDemo('glitch');
timeouts[timeouts.length - 1].fn(); // step 1 (78)
const glitchStream = intervals.filter((x) => x.ms === 700).pop().fn;
glitchStream(); // step 2 (210 BPM spike!)
glitchStream(); // step 3 (77 BPM)
assert.strictEqual(domEvents.length, 0, 'Demo glitch spike must trigger ZERO alerts');

// Critical demo populates tel:108, tel:<family>, and sms:<family>?body=...
fw.startVitalsDemo('critical');
timeouts[timeouts.length - 1].fn();
assert.strictEqual(domEvents.length, 1);
assert.strictEqual(domEvents[0].level, 3);
assert.strictEqual(domEvents[0].demoMode, true);
assert.strictEqual(els.vitalsCall108Link.href, 'tel:108');
assert.strictEqual(els.vitalsCall108Link.style.display, 'inline-block');
assert.strictEqual(els.vitalsCallFamilyLink.href, 'tel:+919876543210');
assert(els.vitalsOfflineSmsLink.href.startsWith('sms:+919876543210?body='));
assert.strictEqual(consoleErrors.length, 0);

console.log('HEALTHWATCH_PHASE4_JS_OK');
"""
        proc = subprocess.run(["node", "-e", js_harness], capture_output=True, text=True, check=False)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("HEALTHWATCH_PHASE4_JS_OK", proc.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
