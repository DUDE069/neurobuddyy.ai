# Tasks 07: WebRTC RMP Tiers, Patient Brief & Adaptive Quality

- [x] **T1 — Phase 1 SpecKit Docs**: Author `spec.md`, `plan.md`, `tasks.md`, and `contracts.md` in `specs/07-webrtc-doctor-tiers/`.
- [x] **T2 — Backend Dual ICE Endpoint (`api/index.py`)**:
  - Add `/api/webrtc-config` route alias pointing to `get_rtc_config()` with multi-STUN fallback and optional `TURN_URL`/`TURN_USERNAME`/`TURN_CREDENTIAL`.
- [x] **T3 — Modular JS Teleconsult Upgrade (`frontend/js/teleconsult_upgrade.js`)**:
  - Implement 3-tier Indian RMP directory + seed profiles + tier filter pills + MoHFW explicit patient consent & identification check.
  - Implement read-only Pre-Call Patient Brief assembler (`NB_PATIENT_BRIEF`) + PeerJS DataChannel transport + Firestore fallback + doctor-side collapsible clinical brief card.
  - Implement `RTCPeerConnection.getStats()` 2,000 ms delta analyzer (negative `packetsLost` & SSRC reset guards), `RTCRtpSender.setParameters()` bitrate/resolution throttling, auto Audio-Only fallback banner with `[Restore Video]`, and manual 1-tap Audio-Only Mode toggle.
- [x] **T4 — UI Mounts & Service Worker Sync**:
  - Add `<script src="/js/teleconsult_upgrade.js"></script>` and `#activeCallModal` quality/audio-only/brief mounts in `frontend/index.html`.
  - Add `'/js/teleconsult_upgrade.js'` to `SHELL_ASSETS` and bump cache patch version in `frontend/sw.js` and `frontend/service-worker.js`.
- [x] **T5 — Autonomous Verification Suite (`tests/test_webrtc_rmp_tiers.py`)**:
  - Verify `/api/rtc-config` and `/api/webrtc-config` (without and with TURN env vars), tier filtering, zero disallowed terminology, Patient Brief full/partial/empty cases, and `getStats()` edge cases & transitions.
- [x] **T6 — Regression & Live Chrome CDP E2E**:
  - Run all existing unit tests + `py_compile`.
  - Run Headless Chrome CDP on desktop & mobile (`360×800`) verifying tier pills, MoHFW consent gate, Pre-Call Patient Brief preview, manual Audio-Only toggle, and 0 console errors / 0 failed requests.
- [ ] **T7 — Safe Rebase, Push to Render & Live Probe**:
  - Commit on `feat/pillar7-webrtc-rmp-tiers`, rebase onto `origin/main`, re-run tests, push to `origin/main`, and verify `https://neurobuddyy-ai.onrender.com/healthz`.
