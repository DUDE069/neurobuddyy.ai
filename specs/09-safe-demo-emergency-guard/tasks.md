# Tasks 09: Safe-Demo Emergency Guard

- [x] **T0 — Branch & Repo Audit**: Fetch `origin`, create `feat/safe-demo-emergency-guard` off latest `origin/main`, and audit every `tel:`, `sms:`, SMTP, and Fast2SMS trigger across `api/`, `frontend/`, and `backend/`.
- [x] **T1 — SpecKit Documentation**: Author `spec.md`, `plan.md`, `tasks.md`, and `contracts.md` in `specs/09-safe-demo-emergency-guard/`.
- [x] **T2 — Backend Safety Gate (`api/index.py`, `.env.example`, `render.yaml`)**:
  - Implement `is_live_emergency_dispatch_enabled()` defaulting strictly to `False`.
  - Gate `send_emergency_email`, `send_emergency_sms`, `send_family_vitals_email`, `send_triage_family_summary_email`, `/api/emergency`, `/api/emergency-alert`, `/api/vitals/family-alert`, and `/api/triage/family-summary`.
  - Expose `emergency_live_dispatch` in `/api/health` and document `EMERGENCY_LIVE_DISPATCH=false` in `.env.example` and `render.yaml`.
- [x] **T3 — Frontend Global Guard & Simulation Modal (`frontend/js/emergency_demo_guard.js`)**:
  - Build CSP-safe, zero-dependency `window.NBEmergencyDemoGuard` with capture-phase `tel:`/`sms:` click interception, `window.open` guard, and `#nbDemoDispatchModal` simulation screen.
  - Mount early in `frontend/index.html`, route `callAmbulanceNow()` safely, annotate hospital phone links in `frontend/js/hospital_locator.js`, handle `simulated_demo_safe` in `frontend/js/loop_triage.js`, and sync `SHELL_ASSETS` + `CACHE_VERSION` in `frontend/sw.js` and `frontend/service-worker.js`.
- [x] **T4 — Comprehensive Verification Suite (`tests/test_safe_demo_emergency_guard.py`)**:
  - Verify zero real SMTP/Fast2SMS calls by default, cooldown preservation, `/api/health` flag, and JS DOM interception behavior.
  - Run all unit tests across root and `tests/`, `py_compile`, and `node --check`.
- [x] **T5 — Live Headless Chrome CDP E2E (`360×800` & `1280×800`)**:
  - Verify `"fainting"`, `"nerve weakness"`, `"muh tedha ho gaya"`, `"fever with stiff neck"`, SOS modal buttons, Hospital Locator phone link, and `#nbDemoDispatchModal` with 0 `tel:`/`sms:` navigations and 0 console/network errors.
- [ ] **T6 — Safe Rebase, Push & Live Render Audit**:
  - Commit cleanly, rebase onto `origin/main`, re-run tests, push to `origin/main`, and verify `/api/health`, `/healthz`, and `/js/emergency_demo_guard.js` on `https://neurobuddyy-ai.onrender.com`.
