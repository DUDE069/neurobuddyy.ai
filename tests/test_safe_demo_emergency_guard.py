"""
SpecKit 09 Verification Suite: Safe-Demo Emergency Dispatch Guard
Verifies:
  1. EMERGENCY_LIVE_DISPATCH defaults strictly to False.
  2. ZERO real smtplib.SMTP / smtplib.SMTP_SSL / requests.post calls across ALL
     emergency endpoints & helpers when EMERGENCY_LIVE_DISPATCH is unset or "false",
     even when GMAIL_* and FAST2SMS_* credentials are populated.
  3. Clean HTTP 200 simulated receipts with preserved cooldowns & existing keys.
  4. /api/health reports `emergency_live_dispatch: false`.
  5. Service workers & static JS mount `/js/emergency_demo_guard.js` cleanly.
  6. Frontend `NBEmergencyDemoGuard` intercepts `tel:`, `sms:`, `window.open`, and
     `callAmbulanceNow()` and renders `#nbDemoDispatchModal`.
"""

import os
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.abspath("."))

import api.index as api_module
import backend.app as backend_module


class SafeDemoEmergencyGuardBackendTests(unittest.TestCase):
    def setUp(self):
        self.api_client = api_module.app.test_client()
        self.backend_client = backend_module.app.test_client()
        with api_module._triage_summary_lock:
            api_module._triage_sent_sessions.clear()
            api_module._triage_email_cooldowns.clear()
        api_module.vitals_store._alert_cooldowns.pop(("NB-SAFE-DEMO-01", 1), None)
        api_module.vitals_store._alert_cooldowns.pop(("NB-SAFE-DEMO-01", 2), None)
        api_module.vitals_store._alert_cooldowns.pop(("NB-SAFE-DEMO-01", 3), None)

    def test_backend_wrapper_stays_40_lines_and_exports_app(self):
        with open("backend/app.py", "r", encoding="utf-8") as fp:
            lines = fp.readlines()
        self.assertLessEqual(len(lines), 40)
        self.assertIs(backend_module.app, api_module.app)

    def test_env_latch_defaults_strictly_false(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("EMERGENCY_LIVE_DISPATCH", None)
            self.assertFalse(api_module.is_live_emergency_dispatch_enabled())
            resp = self.api_client.get("/api/health")
            self.assertEqual(resp.status_code, 200)
            self.assertFalse(resp.get_json()["emergency_live_dispatch"])

        for falsy in ("false", "FALSE", "0", "no", "", "random"):
            with patch.dict(os.environ, {"EMERGENCY_LIVE_DISPATCH": falsy}):
                self.assertFalse(api_module.is_live_emergency_dispatch_enabled())

        for truthy in ("true", "TRUE", "1", "yes", "Yes"):
            with patch.dict(os.environ, {"EMERGENCY_LIVE_DISPATCH": truthy}):
                self.assertTrue(api_module.is_live_emergency_dispatch_enabled())
                resp = self.api_client.get("/api/health")
                self.assertEqual(resp.status_code, 200)
                self.assertTrue(resp.get_json()["emergency_live_dispatch"])

    def test_zero_real_smtp_or_fast2sms_calls_by_default_across_all_endpoints(self):
        """Even with real Gmail & Fast2SMS keys set, EMERGENCY_LIVE_DISPATCH=false blocks all outbound I/O."""
        with (
            patch.dict(os.environ, {"EMERGENCY_LIVE_DISPATCH": "false"}),
            patch.object(api_module, "GMAIL_SENDER", "alerts@neurobuddyy.example"),
            patch.object(api_module, "GMAIL_APP_PASSWORD", "app-secret-123"),
            patch.object(api_module, "FAST2SMS_API_KEY", "fast2sms-live-key"),
            patch.object(api_module, "ENABLE_SMS", True),
            patch("smtplib.SMTP", side_effect=AssertionError("Real SMTP connection attempted!")) as mock_smtp,
            patch("smtplib.SMTP_SSL", side_effect=AssertionError("Real SMTP_SSL connection attempted!")) as mock_smtp_ssl,
            patch("requests.post", side_effect=AssertionError("Real HTTP POST attempted!")) as mock_req_post,
        ):
            # Direct helper guards
            self.assertEqual(
                api_module.send_emergency_email("doc@hosp.org", "GMCH", {"area": "A", "district": "D", "state": "S"}),
                {"status": "simulated_demo_safe"},
            )
            self.assertEqual(
                api_module.send_emergency_sms("+919876543210", "GMCH", {"area": "A", "district": "D", "state": "S"}),
                {"status": "simulated_demo_safe"},
            )
            self.assertEqual(
                api_module.send_family_vitals_email("fam@example.com", 3, "Critical", "Asha", {}, {}),
                {"status": "simulated_demo_safe"},
            )
            self.assertEqual(
                api_module.send_triage_family_summary_email(
                    "fam@example.com", "Asha", "Stroke", "severe", "acute", "severe", ["Call 108"], "2026-12-14T00:00:00Z"
                ),
                {"status": "simulated_demo_safe"},
            )

            # 1. /api/emergency & /api/emergency-alert
            for endpoint in ("/api/emergency", "/api/emergency-alert"):
                r = self.api_client.post(
                    endpoint,
                    json={
                        "state": "Assam",
                        "district": "Kamrup Metropolitan",
                        "area": "Guwahati",
                        "hospital": "Gauhati Medical College",
                        "emergency_contact": {
                            "name": "Ravi",
                            "phone": "+919876543210",
                            "email": "ravi@example.com",
                        },
                        "gps": {"lat": 26.1445, "lng": 91.7362},
                    },
                )
                self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
                body = r.get_json()
                self.assertTrue(body["success"])
                self.assertTrue(body["simulated"])
                self.assertEqual(body["dispatch_mode"], "demo_safe")
                self.assertTrue(body["real_dispatch_blocked"])
                self.assertEqual(body["email_status"], "simulated_demo_safe")
                self.assertEqual(body["sms_status"], "simulated_demo_safe")
                self.assertEqual(body["tel_number"], "108")
                self.assertIn("target_hospital", body)
                self.assertIn("notice", body)

            # 2. /api/vitals/family-alert + 5-minute cooldown preservation
            v1 = self.api_client.post(
                "/api/vitals/family-alert",
                json={
                    "deviceId": "NB-SAFE-DEMO-01",
                    "level": 2,
                    "reason": "Critical tachycardia 138 BPM",
                    "familyEmail": "family@example.com",
                    "vitals": {"tempF": 103.5, "bpm": 138},
                    "gps": {"lat": 26.15, "lng": 91.74},
                },
            )
            self.assertEqual(v1.status_code, 200)
            vd1 = v1.get_json()
            self.assertTrue(vd1["success"])
            self.assertTrue(vd1["simulated"])
            self.assertEqual(vd1["dispatch_mode"], "demo_safe")
            self.assertTrue(vd1["real_dispatch_blocked"])
            self.assertEqual(vd1["email_status"], "simulated_demo_safe")
            self.assertEqual(vd1["sms_status"], "simulated_demo_safe")

            v2 = self.api_client.post(
                "/api/vitals/family-alert",
                json={
                    "deviceId": "NB-SAFE-DEMO-01",
                    "level": 2,
                    "reason": "Repeat alert",
                    "familyEmail": "family@example.com",
                },
            )
            self.assertEqual(v2.status_code, 200)
            self.assertEqual(v2.get_json()["email_status"], "cooldown_active")

            # 3. /api/triage/family-summary + 5-minute cooldown preservation
            t1 = self.api_client.post(
                "/api/triage/family-summary",
                json={
                    "sessionId": "safe_demo_triage_01",
                    "patientName": "Asha",
                    "familyEmail": "family@example.com",
                    "chiefSymptom": "Fever",
                    "severity": "moderate",
                    "duration": "1-3 days",
                    "disposition": "moderate",
                    "urgency": "routine",
                },
            )
            self.assertEqual(t1.status_code, 200)
            td1 = t1.get_json()
            self.assertTrue(td1["success"])
            self.assertTrue(td1["simulated"])
            self.assertEqual(td1["dispatch_mode"], "demo_safe")
            self.assertTrue(td1["real_dispatch_blocked"])
            self.assertEqual(td1["email_status"], "simulated_demo_safe")
            self.assertEqual(td1["sms_status"], "simulated_demo_safe")

            t2 = self.api_client.post(
                "/api/triage/family-summary",
                json={
                    "sessionId": "safe_demo_triage_02",
                    "patientName": "Asha",
                    "familyEmail": "family@example.com",
                    "chiefSymptom": "Fever",
                    "severity": "moderate",
                    "duration": "1-3 days",
                    "disposition": "moderate",
                    "urgency": "routine",
                },
            )
            self.assertEqual(t2.status_code, 200)
            self.assertEqual(t2.get_json()["email_status"], "cooldown_active")

            mock_smtp.assert_not_called()
            mock_smtp_ssl.assert_not_called()
            mock_req_post.assert_not_called()

    def test_static_guard_asset_and_service_worker_registration(self):
        js_resp = self.api_client.get("/js/emergency_demo_guard.js")
        self.assertEqual(js_resp.status_code, 200)
        self.assertIn(b"NBEmergencyDemoGuard", js_resp.data)
        js_resp.close()

        for sw_path in ("/sw.js", "/service-worker.js"):
            sw_resp = self.api_client.get(sw_path)
            self.assertEqual(sw_resp.status_code, 200)
            self.assertIn(b"/js/emergency_demo_guard.js", sw_resp.data)
            self.assertIn(b"3.1.6", sw_resp.data)
            sw_resp.close()


class SafeDemoEmergencyGuardFrontendTests(unittest.TestCase):
    def test_js_interceptor_click_window_open_and_modal_behavior(self):
        js_harness = r"""
const assert = require('assert');
const fs = require('fs');
const vm = require('vm');

const guard = require('./frontend/js/emergency_demo_guard.js');
assert.strictEqual(guard.SAFE_DEMO_MODE, true);
assert.strictEqual(guard.isSafeDemoActive(), true);

// 1. URI parsing
const pTel = guard.parseEmergencyUri('tel:108');
assert.strictEqual(pTel.kind, 'call');
assert.strictEqual(pTel.target, '108');

const pSms = guard.parseEmergencyUri('sms:+919876543210?body=Help%20needed%20ASAP');
assert.strictEqual(pSms.kind, 'sms');
assert.strictEqual(pSms.target, '+919876543210');
assert.strictEqual(pSms.body, 'Help needed ASAP');

// 2. Full DOM & window.open interception test
const elements = {};
const listeners = {};
const headNodes = [];
const bodyNodes = [];
let openCalls = [];

function makeEl(tag) {
  const attrs = {};
  return {
    tagName: tag.toUpperCase(),
    id: '',
    textContent: '',
    _html: '',
    style: {},
    dataset: {},
    onclick: null,
    focus() {},
    setAttribute(k, v) { attrs[k] = String(v); if (k === 'id') this.id = String(v); },
    getAttribute(k) { return k in attrs ? attrs[k] : null; },
    remove() {
      delete elements[this.id];
      const idx = bodyNodes.indexOf(this);
      if (idx !== -1) bodyNodes.splice(idx, 1);
    },
    set innerHTML(v) {
      this._html = v;
      if (v.includes('id="nbDemoDispatchCloseBtn"')) {
        const closeBtn = makeEl('button');
        closeBtn.id = 'nbDemoDispatchCloseBtn';
        elements.nbDemoDispatchCloseBtn = closeBtn;
      }
      if (v.includes('id="nbDemoPrimaryLogLine"')) {
        const logLine = makeEl('div');
        logLine.id = 'nbDemoPrimaryLogLine';
        elements.nbDemoPrimaryLogLine = logLine;
      }
    },
    get innerHTML() { return this._html; }
  };
}

const fakeWindow = {
  location: { href: 'http://127.0.0.1:5000/' },
  localStorage: {
    getItem(k) {
      if (k === 'nearestHospital') return JSON.stringify({ hospital: 'GMCH Guwahati', phone: '+913612529457' });
      if (k === 'userLocation') return JSON.stringify({ area: 'Dispur', district: 'Kamrup Metropolitan', state: 'Assam' });
      return null;
    }
  },
  open(url) { openCalls.push(url); return { fake: true }; },
  dispatchEvent() { return true; }
};
fakeWindow.window = fakeWindow;

const fakeDocument = {
  readyState: 'complete',
  head: { appendChild(n) { headNodes.push(n); if (n.id) elements[n.id] = n; } },
  body: { appendChild(n) { bodyNodes.push(n); if (n.id) elements[n.id] = n; } },
  createElement: makeEl,
  getElementById: (id) => elements[id] || null,
  addEventListener(type, fn, capture) { (listeners[type] = listeners[type] || []).push({ fn, capture }); }
};

const sandbox = {
  console, Math, Number, Date, Boolean, JSON, Array, Set, String, RegExp, Object,
  window: fakeWindow,
  document: fakeDocument,
  localStorage: fakeWindow.localStorage,
  fetch: async () => ({ ok: true, status: 200, json: async () => ({ emergency_live_dispatch: false }) }),
  setInterval: () => 1,
  clearInterval: () => {}
};
sandbox.self = fakeWindow;
sandbox.globalThis = fakeWindow;
vm.createContext(sandbox);
vm.runInContext(fs.readFileSync('frontend/js/emergency_demo_guard.js', 'utf8'), sandbox);

const domGuard = fakeWindow.NBEmergencyDemoGuard;
assert(domGuard, 'NBEmergencyDemoGuard must attach to window');
assert.strictEqual(domGuard.isSafeDemoActive(), true);

// Test click interception on tel:108, hospital tel:, and sms: links
const clickHandler = listeners.click.find(x => x.capture === true).fn;
for (const testCase of [
  { href: 'tel:108', text: 'Call 108 Ambulance Now', attrs: {} },
  { href: 'tel:%2B913612529457', text: 'Call', attrs: { 'data-nb-dispatch-kind': 'hospital_call', 'data-nb-hospital-name': 'GMCH Guwahati', 'data-nb-dispatch-label': 'GMCH Guwahati' } },
  { href: 'sms:+919876543210?body=Urgent%20SOS', text: 'Send Emergency SMS', attrs: {} }
]) {
  let prevented = false, stopped = false;
  const anchor = makeEl('a');
  anchor.setAttribute('href', testCase.href);
  anchor.textContent = testCase.text;
  for (const [k, v] of Object.entries(testCase.attrs)) anchor.setAttribute(k, v);
  const evt = {
    target: { closest: () => anchor },
    preventDefault() { prevented = true; },
    stopPropagation() { stopped = true; },
    stopImmediatePropagation() { stopped = true; }
  };
  clickHandler(evt);
  assert.strictEqual(prevented, true, `Must preventDefault for ${testCase.href}`);
  assert.strictEqual(stopped, true, `Must stopPropagation for ${testCase.href}`);
  assert(elements.nbDemoDispatchModal, 'Modal must be mounted');
  assert(elements.nbDemoDispatchModal.innerHTML.includes('DEMO SIMULATION'));
  assert(elements.nbDemoDispatchModal.innerHTML.includes('End Simulation / Close'));
  domGuard.closeModal();
  assert(!elements.nbDemoDispatchModal, 'closeModal must remove modal');
}

// Test window.open interception
const wRes = fakeWindow.open('tel:108');
assert.strictEqual(wRes, null, 'window.open("tel:108") must return null when intercepted');
assert.strictEqual(openCalls.length, 0, 'Underlying window.open must NOT be called for tel:');
assert(elements.nbDemoDispatchModal, 'window.open("tel:108") must show simulation modal');
domGuard.closeModal();

const sRes = fakeWindow.open('sms:+919876543210?body=Test');
assert.strictEqual(sRes, null);
assert.strictEqual(openCalls.length, 0);
domGuard.closeModal();

// Non-emergency window.open passes through normally
const okOpen = fakeWindow.open('https://maps.google.com/?q=26.1,91.7');
assert(okOpen && okOpen.fake === true);
assert.strictEqual(openCalls.length, 1);

console.log('SAFE_DEMO_GUARD_JS_OK');
"""
        proc = subprocess.run(["node", "-e", js_harness], capture_output=True, text=True, check=False)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("SAFE_DEMO_GUARD_JS_OK", proc.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
