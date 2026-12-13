import json
import os
import pathlib
import subprocess
import unittest
from unittest.mock import patch

import api.index as api_mod

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent


class WebRtcIceAndServingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        api_mod.app.testing = True
        cls.client = api_mod.app.test_client()

    def test_both_rtc_config_and_webrtc_config_without_turn_env(self):
        with patch.dict(os.environ, {"TURN_URL": "", "TURN_USERNAME": "", "TURN_CREDENTIAL": ""}, clear=False):
            for path in ("/api/rtc-config", "/api/webrtc-config"):
                resp = self.client.get(path)
                try:
                    self.assertEqual(resp.status_code, 200, f"{path} returned {resp.status_code}")
                    data = resp.get_json()
                    self.assertTrue(data["success"])
                    servers = data["iceServers"]
                    urls = [s.get("urls", "") for s in servers]
                    self.assertIn("stun:stun.l.google.com:19302", urls)
                    self.assertIn("stun:stun1.l.google.com:19302", urls)
                    self.assertGreaterEqual(len(urls), 2)
                    self.assertFalse(any("turn:" in str(u) for u in urls))
                finally:
                    resp.close()

    def test_both_rtc_config_and_webrtc_config_with_turn_env(self):
        env_patch = {
            "TURN_URL": "turn:turn.neurobuddyy.example:3478",
            "TURN_USERNAME": "nb_turn_user",
            "TURN_CREDENTIAL": "nb_turn_secret",
        }
        with patch.dict(os.environ, env_patch, clear=False):
            for path in ("/api/rtc-config", "/api/webrtc-config"):
                resp = self.client.get(path)
                try:
                    self.assertEqual(resp.status_code, 200, f"{path} returned {resp.status_code}")
                    servers = resp.get_json()["iceServers"]
                    turn_entries = [s for s in servers if s.get("urls") == env_patch["TURN_URL"]]
                    self.assertEqual(len(turn_entries), 1)
                    self.assertEqual(turn_entries[0]["username"], "nb_turn_user")
                    self.assertEqual(turn_entries[0]["credential"], "nb_turn_secret")
                finally:
                    resp.close()

    def test_static_teleconsult_js_and_sw_shell_sync(self):
        resp = self.client.get("/js/teleconsult_upgrade.js")
        try:
            self.assertEqual(resp.status_code, 200)
            self.assertIn("javascript", resp.headers.get("Content-Type", ""))
        finally:
            resp.close()

        sw_text = (REPO_ROOT / "frontend" / "sw.js").read_text(encoding="utf-8")
        legacy_sw_text = (REPO_ROOT / "frontend" / "service-worker.js").read_text(encoding="utf-8")
        self.assertEqual(sw_text, legacy_sw_text)
        self.assertIn("'/js/teleconsult_upgrade.js'", sw_text)
        self.assertNotIn("const CACHE_VERSION = '3.1.2';", sw_text)

    def test_zero_disallowed_terminology_and_speckit_present(self):
        forbidden = "fresh" + "er"
        for spec_name in ("spec.md", "plan.md", "tasks.md", "contracts.md"):
            spec_path = REPO_ROOT / "specs" / "07-webrtc-doctor-tiers" / spec_name
            self.assertTrue(spec_path.exists(), f"Missing {spec_path}")
            self.assertNotIn(forbidden, spec_path.read_text(encoding="utf-8").lower())

        js_text = (REPO_ROOT / "frontend" / "js" / "teleconsult_upgrade.js").read_text(encoding="utf-8")
        self.assertNotIn(forbidden, js_text.lower())

        html_text = (REPO_ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
        self.assertNotIn(forbidden, html_text.lower())
        self.assertIn("/js/teleconsult_upgrade.js", html_text)


class TeleconsultJsEngineTests(unittest.TestCase):
    def test_rmp_tiers_patient_brief_and_adaptive_getstats_engine(self):
        node_script = r"""
const assert = require('assert');
const tc = require('./frontend/js/teleconsult_upgrade.js');

// 1. 3-Tier RMP filtering + zero forbidden terminology
const merged = tc.mergeDoctorsWithSeeds([
  { id: 'real-neuro-1', name: 'Dr. Verified Neuro', specialty: 'Neurologist', verified: true, status: 'available' },
  { id: 'real-phc-1', name: 'Dr. PHC Officer', specialty: 'Govt PHC Medical Officer', verified: true, status: 'available' }
]);
const allText = JSON.stringify(merged).toLowerCase();
assert(!allText.includes('fresh' + 'er'), 'Disallowed term found in RMP directory');

const t1 = tc.filterDoctorsByTier(merged, 'tier1', { includeDemo: true });
const t2 = tc.filterDoctorsByTier(merged, 'tier2', { includeDemo: true });
const t3 = tc.filterDoctorsByTier(merged, 'tier3', { includeDemo: true });
assert(t1.length >= 2 && t1.every(d => d.tier === 'tier1'), 'Tier 1 filter mismatch');
assert(t2.length >= 2 && t2.every(d => d.tier === 'tier2'), 'Tier 2 filter mismatch');
assert(t3.length >= 2 && t3.every(d => d.tier === 'tier3'), 'Tier 3 filter mismatch');
const verifiedOnly = tc.filterDoctorsByTier(merged, 'all', { includeDemo: false });
assert(verifiedOnly.length === 2 && verifiedOnly.every(d => d.verified === true), 'Verified-only filter failed');

// 2. MoHFW Consent validation
const badConsent = tc.validateMoHFWConsent({ patientName: 'A', age: 200, consentGiven: false });
assert.strictEqual(badConsent.valid, false);
assert(badConsent.errors.length === 3);
const goodConsent = tc.validateMoHFWConsent({
  patientName: 'Aarav Baruah',
  age: 34,
  consultationType: 'followup',
  consentGiven: true
});
assert.strictEqual(goodConsent.valid, true);
assert.strictEqual(goodConsent.record.consultationType, 'followup');

// 3. Read-only Pre-Call Patient Brief serializer (full, partial, empty, malformed)
let setItemCalled = false;
const roStorageFull = {
  getItem: (k) => {
    if (k === 'latestNeuroScore') return JSON.stringify({ total_score: 78, category: 'Good', risk_flags: ['mild_headache'], taken_at: '2026-12-13T10:00:00Z' });
    if (k === 'nb_neuroscore_history') return JSON.stringify([{ total_score: 70 }, { total_score: 78 }]);
    return null;
  },
  setItem: () => { setItemCalled = true; }
};
const fullBrief = tc.buildPatientBrief({
  storage: roStorageFull,
  vitalsSnapshot: { bpm: 88, tempF: 98.9, tempC: 37.2, spo2: 98, finger: true, receivedAtMs: 1700000000000 },
  chiefComplaint: 'Morning migraine with aura',
  consent: goodConsent.record
});
assert.strictEqual(setItemCalled, false, 'Patient brief must never write to NeuroScore localStorage');
assert.strictEqual(fullBrief.type, 'NB_PATIENT_BRIEF');
assert.strictEqual(fullBrief.neuroScore.score, 78);
assert.strictEqual(fullBrief.neuroScore.trend, 'Improving');
assert.strictEqual(fullBrief.vitals.bpm, 88);
assert.strictEqual(fullBrief.vitals.spo2, 98);
assert.strictEqual(fullBrief.chiefComplaint, 'Morning migraine with aura');

const partialBrief = tc.buildPatientBrief({
  storage: { getItem: () => '{broken_json' },
  vitalsSnapshot: { bpm: 92 },
  patientName: 'Test'
});
assert.strictEqual(partialBrief.neuroScore, null);
assert.strictEqual(partialBrief.vitals.bpm, 92);
assert.strictEqual(partialBrief.vitals.spo2, null);

const emptyBrief = tc.buildPatientBrief({
  storage: { getItem: () => null },
  vitalsSnapshot: null
});
assert.strictEqual(emptyBrief.type, 'NB_PATIENT_BRIEF');
assert.strictEqual(emptyBrief.neuroScore, null);
assert.strictEqual(emptyBrief.vitals, null);
assert.strictEqual(emptyBrief.chiefComplaint, null);

// 4. getStats() delta analyzer: negative packetsLost & SSRC reset guards
const snap1 = tc.analyzeStatsSnapshot([
  { type: 'inbound-rtp', kind: 'video', ssrc: 1001, packetsLost: 10, packetsReceived: 200 },
  { type: 'remote-inbound-rtp', kind: 'video', ssrc: 1001, roundTripTime: 0.12, jitter: 0.01 }
], null);
assert.strictEqual(snap1.rttMs, 120);

// Negative packetsLost delta (duplicate packet) -> clamped to 0
const snapNeg = tc.analyzeStatsSnapshot([
  { type: 'inbound-rtp', kind: 'video', ssrc: 1001, packetsLost: 8, packetsReceived: 300 },
  { type: 'remote-inbound-rtp', kind: 'video', ssrc: 1001, roundTripTime: 0.11 }
], snap1.nextSnapshot);
assert.strictEqual(snapNeg.packetLossPct, 0);
assert.strictEqual(snapNeg.deltaLost, 0);

// SSRC reset (new stream counter reset to 0) -> ssrcReset=true, 0% spike
const snapReset = tc.analyzeStatsSnapshot([
  { type: 'inbound-rtp', kind: 'video', ssrc: 2002, packetsLost: 0, packetsReceived: 15 },
  { type: 'remote-inbound-rtp', kind: 'video', ssrc: 2002, roundTripTime: 0.09 }
], snapNeg.nextSnapshot);
assert.strictEqual(snapReset.ssrcReset, true);
assert.strictEqual(snapReset.packetLossPct, 0);

// 5. Adaptive Call Quality State Machine transitions
(async () => {
  let currentParams = { encodings: [{ maxBitrate: 1500000, scaleResolutionDownBy: 1 }], degradationPreference: 'balanced' };
  let setParamsCalls = 0;
  const videoTrack = { kind: 'video', enabled: true };
  const audioTrack = { kind: 'audio', enabled: true };
  const mockPc = {
    getSenders: () => [{
      track: videoTrack,
      getParameters: () => JSON.parse(JSON.stringify(currentParams)),
      setParameters: async (p) => { currentParams = p; setParamsCalls++; }
    }]
  };
  const mockStream = {
    getVideoTracks: () => [videoTrack],
    getAudioTracks: () => [audioTrack]
  };
  const stateHistory = [];
  const monitor = tc.createCallStatsMonitor({
    getPeerConnection: () => mockPc,
    getLocalStream: () => mockStream,
    onStateChange: (ev) => stateHistory.push(ev)
  });

  // Baseline healthy window
  await monitor.step([
    { type: 'inbound-rtp', kind: 'video', ssrc: 500, packetsLost: 0, packetsReceived: 100 },
    { type: 'remote-inbound-rtp', kind: 'video', ssrc: 500, roundTripTime: 0.08 }
  ]);
  assert.strictEqual(monitor.getState(), tc.CALL_QUALITY_STATES.HD_VIDEO);

  // Single moderate spike -> must NOT degrade yet (requires 2 consecutive windows)
  await monitor.step([
    { type: 'inbound-rtp', kind: 'video', ssrc: 500, packetsLost: 8, packetsReceived: 192 },
    { type: 'remote-inbound-rtp', kind: 'video', ssrc: 500, roundTripTime: 0.38 }
  ]);
  assert.strictEqual(monitor.getState(), tc.CALL_QUALITY_STATES.HD_VIDEO);

  // Second consecutive moderate window -> throttle via setParameters()
  await monitor.step([
    { type: 'inbound-rtp', kind: 'video', ssrc: 500, packetsLost: 16, packetsReceived: 284 },
    { type: 'remote-inbound-rtp', kind: 'video', ssrc: 500, roundTripTime: 0.39 }
  ]);
  assert.strictEqual(monitor.getState(), tc.CALL_QUALITY_STATES.LOW_BITRATE_VIDEO);
  assert.strictEqual(setParamsCalls, 1);
  assert.strictEqual(currentParams.encodings[0].maxBitrate, 180000);
  assert.strictEqual(currentParams.encodings[0].scaleResolutionDownBy, 2);
  assert.strictEqual(currentParams.degradationPreference, 'maintain-framerate');

  // Two consecutive severe windows -> pause videoTrack, keep Opus audio active
  await monitor.step([
    { type: 'inbound-rtp', kind: 'video', ssrc: 500, packetsLost: 36, packetsReceived: 364 },
    { type: 'remote-inbound-rtp', kind: 'video', ssrc: 500, roundTripTime: 0.62 }
  ]);
  await monitor.step([
    { type: 'inbound-rtp', kind: 'video', ssrc: 500, packetsLost: 56, packetsReceived: 444 },
    { type: 'remote-inbound-rtp', kind: 'video', ssrc: 500, roundTripTime: 0.64 }
  ]);
  assert.strictEqual(monitor.getState(), tc.CALL_QUALITY_STATES.AUDIO_ONLY_LOW_DATA);
  assert.strictEqual(videoTrack.enabled, false);
  assert.strictEqual(audioTrack.enabled, true);
  assert.strictEqual(monitor.isAutoAudioOnly(), true);

  // Restore video + manual Audio-Only toggle
  await monitor.restoreVideo();
  assert.strictEqual(monitor.getState(), tc.CALL_QUALITY_STATES.HD_VIDEO);
  assert.strictEqual(videoTrack.enabled, true);
  await monitor.setManualAudioOnly(true);
  assert.strictEqual(monitor.getState(), tc.CALL_QUALITY_STATES.AUDIO_ONLY_LOW_DATA);
  assert.strictEqual(videoTrack.enabled, false);

  console.log('WEBRTC_RMP_JS_TESTS_OK', JSON.stringify({ states: stateHistory.map(s => s.state) }));
})().catch(err => {
  console.error(err);
  process.exit(1);
});
"""
        proc = subprocess.run(
            ["node", "-e", node_script],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}")
        self.assertIn("WEBRTC_RMP_JS_TESTS_OK", proc.stdout)


if __name__ == "__main__":
    unittest.main()
