"""
SpecKit Phase 5 Verification Suite for Loop Triage, NHS Pathways Module 0/1,
OpenTriage Local FSM, Family Summary Cooldown, Offline Queue, 4-6h Re-Check,
and Passive Event Integration.
"""

import os
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.abspath("."))

import api.index as api_module


class LoopTriageBackendTests(unittest.TestCase):
    def setUp(self):
        self.client = api_module.app.test_client()
        with api_module._triage_summary_lock:
            api_module._triage_sent_sessions.clear()
            api_module._triage_email_cooldowns.clear()

    @patch.object(api_module, "send_triage_family_summary_email", return_value={"status": "sent"})
    def test_mild_disposition_never_sends_family_email(self, mock_email):
        resp = self.client.post(
            "/api/triage/family-summary",
            json={
                "sessionId": "triage_mild_001",
                "patientName": "Asha",
                "familyEmail": "family@example.com",
                "chiefSymptom": "Fever",
                "severity": "mild",
                "duration": "<24h",
                "disposition": "mild",
                "urgency": "routine",
            },
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(data["email_status"], "skipped_mild")
        self.assertEqual(mock_email.call_count, 0)

    @patch.object(api_module, "send_triage_family_summary_email", return_value={"status": "sent"})
    def test_moderate_summary_dedupes_and_enforces_5min_cooldown(self, mock_email):
        payload = {
            "sessionId": "triage_mod_001",
            "patientName": "Asha",
            "familyEmail": "family@example.com",
            "chiefSymptom": "Fever",
            "severity": "moderate",
            "duration": "1-3 days",
            "temperature": "101.5°F",
            "disposition": "moderate",
            "homeMonitoringSteps": ["Hydrate", "Monitor every 4h"],
            "urgency": "routine",
        }
        r1 = self.client.post("/api/triage/family-summary", json=payload)
        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r1.get_json()["email_status"], "sent")
        self.assertEqual(mock_email.call_count, 1)

        # Same sessionId is deduped
        r_dup = self.client.post("/api/triage/family-summary", json=payload)
        self.assertEqual(r_dup.status_code, 200)
        self.assertEqual(r_dup.get_json()["email_status"], "deduped_session")
        self.assertEqual(mock_email.call_count, 1)

        # Different sessionId to same familyEmail within 5 min hits cooldown
        r_cd = self.client.post(
            "/api/triage/family-summary",
            json={**payload, "sessionId": "triage_mod_002"},
        )
        self.assertEqual(r_cd.status_code, 200)
        cd_json = r_cd.get_json()
        self.assertEqual(cd_json["email_status"], "cooldown_active")
        self.assertGreater(cd_json["cooldown_remaining_s"], 0)
        self.assertEqual(mock_email.call_count, 1)

        # Urgent escalation (6h re-check Worse / Module 0) bypasses routine cooldown
        r_urg = self.client.post(
            "/api/triage/family-summary",
            json={
                **payload,
                "sessionId": "triage_mod_001_recheck_worse",
                "disposition": "severe",
                "urgency": "urgent",
            },
        )
        self.assertEqual(r_urg.status_code, 200)
        self.assertEqual(r_urg.get_json()["email_status"], "sent")
        self.assertEqual(mock_email.call_count, 2)

    @patch.object(api_module, "send_triage_family_summary_email", return_value={"status": "sent"})
    def test_demo_missing_email_and_forged_bearer(self, mock_email):
        r_demo = self.client.post(
            "/api/triage/family-summary",
            json={"sessionId": "demo_1", "disposition": "moderate", "demoMode": True},
        )
        self.assertEqual(r_demo.status_code, 200)
        self.assertEqual(r_demo.get_json()["email_status"], "demo_simulated")
        self.assertEqual(mock_email.call_count, 0)

        r_no_email = self.client.post(
            "/api/triage/family-summary",
            json={"sessionId": "no_mail_1", "disposition": "moderate", "familyEmail": ""},
        )
        self.assertEqual(r_no_email.status_code, 200)
        self.assertEqual(r_no_email.get_json()["email_status"], "skipped_no_email")

        r_bad_auth = self.client.post(
            "/api/triage/family-summary",
            headers={"Authorization": "Bearer forged.jwt.token"},
            json={"sessionId": "bad_1", "disposition": "moderate"},
        )
        self.assertEqual(r_bad_auth.status_code, 401)

    def test_static_js_and_sw_shell_sync(self):
        js_resp = self.client.get("/js/loop_triage.js")
        self.assertEqual(js_resp.status_code, 200)
        self.assertIn(b"LoopTriageEngine", js_resp.data)
        js_resp.close()

        for sw_name in ("/sw.js", "/service-worker.js"):
            sw_resp = self.client.get(sw_name)
            self.assertEqual(sw_resp.status_code, 200)
            self.assertIn(b"/js/loop_triage.js", sw_resp.data)
            self.assertIn(b"3.1.3", sw_resp.data)
            sw_resp.close()


class LoopTriageJsTests(unittest.TestCase):
    def test_fsm_module0_mild_moderate_offline_and_recheck(self):
        js_harness = r"""
const assert = require('assert');
const fs = require('fs');
const vm = require('vm');
const LoopTriage = require('./frontend/js/loop_triage.js');

// 1. Module 0 Red-Flag Short-Circuit on Turn 1 ("fever with stiff neck" & "muh tedha ho gaya")
{
  const fsm = LoopTriage.createTriageFsm({ now: () => 1000000 });
  const r1 = fsm.start('I have fever with stiff neck');
  assert.strictEqual(r1.handled, true);
  assert.strictEqual(r1.state, LoopTriage.STATES.ESCALATED_SOS);
  assert.strictEqual(r1.disposition, 'severe');
  assert.strictEqual(r1.module0Triggered, true);
  assert.strictEqual(r1.shortCircuited, true);
  assert.strictEqual(r1.chips.length, 0, 'Must abort probing and skip Turn 2');

  const fsmFast = LoopTriage.createTriageFsm({ now: () => 1000000 });
  const rFast = fsmFast.start('muh tedha ho gaya');
  assert.strictEqual(rFast.state, LoopTriage.STATES.ESCALATED_SOS);
  assert.strictEqual(rFast.disposition, 'severe');
  assert.strictEqual(rFast.module0Triggered, true);
  assert.strictEqual(rFast.shortCircuited, true);

  // Cross-turn Module 0: Turn 0 fever -> Turn 1 moderate -> Turn 2 stiff neck
  const fsmCross = LoopTriage.createTriageFsm({ now: () => 1000000 });
  const c0 = fsmCross.start('I have a fever');
  assert.strictEqual(c0.state, LoopTriage.STATES.PROBING_SEVERITY);
  const c1 = fsmCross.handleTurn('Moderate (100.4–102.5°F / 1–3 days)');
  assert.strictEqual(c1.state, LoopTriage.STATES.PROBING_ASSOCIATED);
  const c2 = fsmCross.handleTurn('Stiff neck');
  assert.strictEqual(c2.state, LoopTriage.STATES.ESCALATED_SOS);
  assert.strictEqual(c2.disposition, 'severe');
  assert.strictEqual(c2.module0Triggered, true);
}

// 2. Mild flow -> 0 family emails sent, saved quietly to nb_triage_sessions
{
  let nowMs = 2000000;
  const store = {
    nb_family_emergency_contact: JSON.stringify({ email: 'family@example.com', phone: '+919876543210' })
  };
  const storage = {
    getItem: (k) => (k in store ? store[k] : null),
    setItem: (k, v) => { store[k] = String(v); },
    removeItem: (k) => { delete store[k]; }
  };
  const fetchCalls = [];
  const coord = LoopTriage.createConsultationCoordinator({
    storage,
    now: () => nowMs,
    isOnline: () => true,
    fetch: async (url, opts) => {
      fetchCalls.push({ url, body: JSON.parse(opts.body) });
      return { ok: true, status: 200, json: async () => ({ success: true, email_status: 'sent' }) };
    }
  });

  const fsm = LoopTriage.createTriageFsm({ now: () => nowMs });
  const t1 = fsm.start('I have a fever');
  assert.strictEqual(t1.state, LoopTriage.STATES.PROBING_SEVERITY);
  const t2 = fsm.handleTurn('Mild (<100.4°F / <24h)');
  assert.strictEqual(t2.state, LoopTriage.STATES.PROBING_ASSOCIATED);
  const t3 = fsm.handleTurn('None of these');
  assert.strictEqual(t3.state, LoopTriage.STATES.DISPOSITION_READY);
  assert.strictEqual(t3.disposition, 'mild');

  ;(async () => {
    const out = await coord.finalizeConsultation(t3.session);
    assert.strictEqual(out.disposition, 'mild');
    assert.strictEqual(out.email_status, 'skipped_mild');
    assert.strictEqual(fetchCalls.length, 0, 'Mild consultation must NEVER email family');
    assert.strictEqual(coord.getSessions().length, 1);
    assert.strictEqual(coord.getPendingRechecks().length, 0);

    // 3. Moderate flow -> End Consultation sends 1 summary, blocks dupes/cooldown, queues offline, flushes online
    let online = true;
    const modFetch = [];
    const modStore = {
      nb_family_emergency_contact: JSON.stringify({ email: 'fam@test.org', phone: '+919876543210' })
    };
    const modStorage = {
      getItem: (k) => (k in modStore ? modStore[k] : null),
      setItem: (k, v) => { modStore[k] = String(v); },
      removeItem: (k) => { delete modStore[k]; }
    };
    const modCoord = LoopTriage.createConsultationCoordinator({
      storage: modStorage,
      now: () => nowMs,
      isOnline: () => online,
      fetch: async (url, opts) => {
        modFetch.push({ url, body: JSON.parse(opts.body) });
        return { ok: true, status: 200, json: async () => ({ success: true, email_status: 'sent' }) };
      }
    });

    const fsmMod = LoopTriage.createTriageFsm({ now: () => nowMs });
    fsmMod.start('I have a fever');
    fsmMod.handleTurn('Moderate (100.4–102.5°F / 1–3 days)');
    const dispMod = fsmMod.handleTurn('None of these');
    assert.strictEqual(dispMod.disposition, 'moderate');

    const res1 = await modCoord.finalizeConsultation(dispMod.session);
    assert.strictEqual(res1.email_status, 'sent');
    assert.strictEqual(modFetch.length, 1);
    assert.strictEqual(modFetch[0].url, '/api/triage/family-summary');
    assert.strictEqual(modFetch[0].body.disposition, 'moderate');
    assert.strictEqual(modCoord.getPendingRechecks().length, 1);

    // Same session dedupe
    const resDup = await modCoord.finalizeConsultation(dispMod.session);
    assert.strictEqual(resDup.email_status, 'deduped_session');
    assert.strictEqual(modFetch.length, 1);

    // Second moderate session within 5 min blocked by cooldown
    nowMs += 60000;
    const fsmMod2 = LoopTriage.createTriageFsm({ now: () => nowMs });
    fsmMod2.start('I have headache');
    fsmMod2.handleTurn('Moderate · 1–3 days');
    const dispMod2 = fsmMod2.handleTurn('None of these');
    const resCd = await modCoord.finalizeConsultation(dispMod2.session);
    assert.strictEqual(resCd.email_status, 'cooldown_active');
    assert.strictEqual(modFetch.length, 1);

    // Offline queueing after cooldown expires, then auto-flush when online
    nowMs += 310000;
    online = false;
    const fsmOff = LoopTriage.createTriageFsm({ now: () => nowMs });
    fsmOff.start('feeling dizzy');
    fsmOff.handleTurn('Moderate · 1–3 days');
    const dispOff = fsmOff.handleTurn('None of these');
    const resOff = await modCoord.finalizeConsultation(dispOff.session);
    assert.strictEqual(resOff.email_status, 'queued_offline');
    assert.strictEqual(modCoord.getPendingSummaries().length, 1);
    assert.strictEqual(modFetch.length, 1);

    online = true;
    const flushRes = await modCoord.flushPendingSummaries();
    assert.strictEqual(flushRes.flushed, 1);
    assert.strictEqual(modCoord.getPendingSummaries().length, 0);
    assert.strictEqual(modFetch.length, 2);

    // 4. 4-6h Re-Check: Better resolves, Same advises consult, Worse escalates urgently
    const recheckId = modCoord.getPendingRechecks()[0].id;
    const betterOut = await modCoord.resolveRecheck(recheckId, 'better');
    assert.strictEqual(betterOut.outcome, 'better');
    assert.strictEqual(betterOut.escalated, false);
    assert.strictEqual(modCoord.getPendingRechecks().find(r => r.id === recheckId).status, 'better');

    const seededSame = modCoord.fastForwardOrSeedRecheckForDemo('Headache');
    nowMs += 310000;
    const sameOut = await modCoord.resolveRecheck(seededSame.id, 'same');
    assert.strictEqual(sameOut.outcome, 'same');
    assert.strictEqual(sameOut.escalated, false);
    assert(sameOut.message.includes('doctor consultation'));
    assert.strictEqual(modFetch.length, 3);

    const seeded = modCoord.fastForwardOrSeedRecheckForDemo('Fever');
    assert.strictEqual(modCoord.getDueRechecks().length, 1);
    const worseOut = await modCoord.resolveRecheck(seeded.id, 'worse');
    assert.strictEqual(worseOut.outcome, 'worse');
    assert.strictEqual(worseOut.escalated, true);
    assert.strictEqual(worseOut.upgradedDisposition, 'severe');
    assert.strictEqual(modFetch.length, 4);
    assert.strictEqual(modFetch[3].body.urgency, 'urgent');

    // 5. Browser event integration test (healthwatch:anomaly & neuroscore:decline)
    const code = fs.readFileSync('frontend/js/loop_triage.js', 'utf8');
    const listeners = {};
    const appended = [];
    const els = {
      chatWindow: { appendChild: (n) => appended.push(n), scrollHeight: 0, scrollTop: 0 },
      loopTriageStartBtn: { textContent: '', onclick: null },
      endConsultationBtn: { style: { display: 'none' }, onclick: null },
      demoSimulateRecheckBtn: { style: { display: 'none' }, onclick: null }
    };
    const consoleErrors = [];
    const makeNode = (tag) => ({
      tag,
      className: '',
      id: '',
      dataset: {},
      style: { cssText: '' },
      textContent: '',
      _html: '',
      set innerHTML(v) { this._html = v; },
      get innerHTML() { return this._html; },
      querySelector: () => ({ onclick: null, appendChild() {} }),
      querySelectorAll: () => [],
      appendChild() {}
    });
    const fw = {
      location: { search: '?demo=1' },
      addEventListener: (t, fn) => { (listeners[t] = listeners[t] || []).push(fn); },
      dispatchEvent: (ev) => { (listeners[ev.type] || []).forEach(fn => fn(ev)); },
      triggerSOSModal: () => {}
    };
    const sb = {
      console: { log() {}, warn() {}, error: (...a) => consoleErrors.push(a.join(' ')) },
      Math, Number, Date, Boolean, JSON, Array, Set, String, RegExp, URLSearchParams,
      window: fw,
      navigator: { onLine: true },
      localStorage: modStorage,
      document: {
        readyState: 'complete',
        getElementById: (id) => els[id] || null,
        createElement: makeNode,
        addEventListener() {}
      },
      fetch: async () => ({ ok: true, status: 200, json: async () => ({ success: true, email_status: 'sent' }) }),
      setTimeout, clearTimeout
    };
    sb.self = fw;
    vm.runInNewContext(code, sb);
    assert.strictEqual(els.demoSimulateRecheckBtn.style.display, 'inline-flex');
    fw.dispatchEvent({ type: 'healthwatch:anomaly', detail: { level: 1, reason: 'Moderate Fever (101.8°F)' } });
    fw.dispatchEvent({ type: 'neuroscore:decline', detail: { score: 42, delta: -18, reason: 'Cognitive drop' } });
    assert(appended.some(n => n.className.includes('loop-triage-event-prompt')));
    assert(appended.some(n => n.className.includes('loop-triage-neuro-prompt')));
    assert.strictEqual(consoleErrors.length, 0);

    console.log('LOOP_TRIAGE_JS_OK');
  })().catch((err) => {
    console.error(err);
    process.exit(1);
  });
}
"""
        proc = subprocess.run(["node", "-e", js_harness], capture_output=True, text=True, check=False)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("LOOP_TRIAGE_JS_OK", proc.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
