# Plan 07: WebRTC RMP Tiers, Patient Brief & Adaptive Quality

## Architecture Decisions
1. **Backend ICE Config Alias (`api/index.py`)**:
   - Expose `@app.route('/api/webrtc-config', methods=['GET'])` directly above `@app.route('/api/rtc-config', methods=['GET'])` on `get_rtc_config()`.
   - Return multi-STUN fallback (`stun.l.google.com:19302`, `stun1.l.google.com:19302`, `stun2.l.google.com:19302`) plus optional `TURN_URL`, `TURN_USERNAME`, `TURN_CREDENTIAL` from environment variables without failing when unset.

2. **Modular Teleconsultation Engine (`frontend/js/teleconsult_upgrade.js`)**:
   - Export pure, testable state/logic functions on both `window.NeuroTeleconsult` and CommonJS `module.exports` for Node unit tests:
     - `RMP_TIERS`, `DEMO_RMP_SEED_DOCTORS`, `inferDoctorTier`, `normalizeDoctorProfile`, `filterDoctorsByTier`
     - `validateMoHFWConsent`
     - `buildPatientBrief` (strictly read-only against `latestNeuroScore`, `nb_neuroscore_history`, `nbLatestVitalsSnapshot`)
     - `analyzeStatsSnapshot` (delta calculation + negative-loss clamp + SSRC reset guard)
     - `createCallStatsMonitor` (2,000 ms polling + 2-window hysteresis + `RTCRtpSender.setParameters()` + `videoTrack.enabled = false` + `[Restore Video]` + manual Audio-Only toggle)
   - Wrap `displayDoctors`, `loadRealDoctors`, `showDoctorConnectionModal`, `confirmDoctorConnection`, `initializePeerJS`, `reinitializePeerIfNeeded`, `startVideoCall`, `startVoiceCall`, `handleIncomingCall`, `handleRemoteStream`, `endCall`, and `startDoctorChat` cleanly without adding duplicate named function declarations in `frontend/index.html`.

3. **Minimal UI & Service Worker Mounts (`frontend/index.html`, `frontend/sw.js`, `frontend/service-worker.js`)**:
   - Mount `<script src="/js/teleconsult_upgrade.js"></script>` in `frontend/index.html`.
   - Add `#nbCallQualityBadge`, `#nbActiveCallAudioOnlyBtn`, `#nbAdaptiveNetworkBanner`, and `#nbCallPatientBriefDrawer` inside `#activeCallModal`.
   - Add `'/js/teleconsult_upgrade.js'` to `SHELL_ASSETS` in `frontend/sw.js` and `frontend/service-worker.js`, and bump `CACHE_VERSION` to `'3.1.3'`.

4. **Verification Strategy**:
   - `tests/test_webrtc_rmp_tiers.py`: Flask test client checks for `/api/rtc-config` and `/api/webrtc-config` (with and without TURN env vars) + Node harness tests for RMP tiers, zero disallowed terminology, Patient Brief edge cases, and mocked `getStats()` state transitions (negative delta, SSRC reset, moderate throttle, severe audio-only switch).
   - Full existing unittest discovery + `py_compile`.
   - Live local Flask + Headless Chrome CDP E2E at desktop (`1280×800`) and mobile (`360×800`).
