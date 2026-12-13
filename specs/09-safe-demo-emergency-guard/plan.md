# Plan 09: Safe-Demo Emergency Guard Implementation Plan

## 1. Backend Dry-Run Latch (`api/index.py`, `.env.example`, `render.yaml`)
1. Add `is_live_emergency_dispatch_enabled() -> bool` near env configuration in `api/index.py`:
   ```python
   def is_live_emergency_dispatch_enabled() -> bool:
       return os.getenv("EMERGENCY_LIVE_DISPATCH", "false").strip().lower() in ("1", "true", "yes")
   ```
2. Expose `"emergency_live_dispatch": is_live_emergency_dispatch_enabled()` in `/api/health` (`health_check()`).
3. Gate all 4 outbound helper functions (`send_emergency_email`, `send_emergency_sms`, `send_family_vitals_email`, `send_triage_family_summary_email`) before any `smtplib.SMTP` or `requests.post` call:
   - When `not is_live_emergency_dispatch_enabled()`, return `{"status": "simulated_demo_safe"}`.
4. Update route responses in `/api/vitals/family-alert`, `/api/triage/family-summary`, and `/api/emergency` (`/api/emergency-alert`):
   - Execute full validation, hospital/GPS resolution, and 5-minute cooldown tracking unchanged.
   - Preserve existing response fields (`success`, `tel_number`, `sms_uri`, `hospital_name`, `regulatory_notice`, `email_status`, `sms_status`, `demo_mode`, etc.).
   - Attach dry-run receipt metadata (`simulated`, `dispatch_mode`, `real_dispatch_blocked`, `sms_status`, `target_hospital`, `gps`, `notice`) when `not is_live_emergency_dispatch_enabled()` (and include `dispatch_mode: "live"` / `simulated: false` / `real_dispatch_blocked: false` when live dispatch is explicitly enabled).
5. Document `EMERGENCY_LIVE_DISPATCH=false` in `.env.example` and add `key: EMERGENCY_LIVE_DISPATCH, value: "false"` to `render.yaml`.

## 2. Frontend Global Interceptor & Simulation Modal (`frontend/js/emergency_demo_guard.js`)
1. Implement UMD module `frontend/js/emergency_demo_guard.js` exporting `window.NBEmergencyDemoGuard` (and `module.exports` for Node unit tests):
   - Default `SAFE_DEMO_MODE = true` (fail-safe).
   - Optional async `/api/health` sync (`syncWithBackendHealth`) that only clears `SAFE_DEMO_MODE` if server explicitly returns `emergency_live_dispatch === true`.
   - `parseEmergencyUri(uri)` parsing `tel:...` and `sms:...?body=...` cleanly.
   - `simulateAction(actionSpec)` building context-aware payload preview (target hospital/number, GPS coordinates from `localStorage`/`nbLatestVitalsSnapshot`, patient summary/vitals, SMS preview body, timestamped simulated log) and rendering `#nbDemoDispatchModal`.
   - Capture-phase click interceptor (`installClickInterceptor`) blocking default navigation on any `<a href="tel:...">` or `<a href="sms:...">` while `isSafeDemoActive()`.
   - `window.open` wrapper intercepting `tel:`/`sms:` URIs while `isSafeDemoActive()`.
2. Style `#nbDemoDispatchModal` via injected scoped stylesheet or inline styles (CSP-safe) responsive at both `360×800` and `1280×800`, with high contrast, zero layout shift, Escape key + backdrop + `End Simulation / Close` button dismissal.

## 3. Minimal Wiring & Service Worker Sync
1. Mount `<script src="/js/emergency_demo_guard.js"></script>` early in `frontend/index.html` (`<head>` right after `/offline_engine.js`).
2. Update `callAmbulanceNow()` and `triggerSOSModal()` in `frontend/index.html` so `SAFE_DEMO_MODE` routes 108 dial / countdown completion through `window.NBEmergencyDemoGuard.simulateAction(...)` instead of `window.location.href = 'tel:108'`.
3. Add `data-nb-dispatch-label` / hospital call affordance in `frontend/js/hospital_locator.js` so hospital phone clicks display the exact hospital name in `#nbDemoDispatchModal`.
4. Recognize `'simulated_demo_safe'` in `frontend/js/loop_triage.js` response handling so deduplication/cooldown state updates cleanly without offline requeueing.
5. Add `'/js/emergency_demo_guard.js'` to `SHELL_ASSETS` in `frontend/sw.js` and `frontend/service-worker.js` and bump `CACHE_VERSION` from `'3.1.5'` to `'3.1.6'` (keeping legacy cache version notes intact).

## 4. Verification Strategy
1. `tests/test_safe_demo_emergency_guard.py`:
   - Monkeypatch `smtplib.SMTP`, `smtplib.SMTP_SSL`, and `requests.post` with `GMAIL_*` and `FAST2SMS_*` credentials populated and `EMERGENCY_LIVE_DISPATCH` unset / `"false"` -> assert ZERO SMTP or HTTP calls across `/api/emergency`, `/api/emergency-alert`, `/api/vitals/family-alert`, and `/api/triage/family-summary`, HTTP `200` receipts, preserved cooldowns, and `/api/health` `"emergency_live_dispatch": false`.
   - Test `EMERGENCY_LIVE_DISPATCH=true` opt-in behavior in isolated `patch.dict(os.environ, ...)`.
   - Node VM / DOM harness tests for `frontend/js/emergency_demo_guard.js` verifying `tel:`/`sms:` click interception, `window.open` interception, `callAmbulanceNow` safe routing, and modal rendering.
2. Full regression test run (`tests/` + root `test*.py`) + `py_compile` + `node --check`.
3. Live Headless Chrome CDP E2E at `360×800` and `1280×800` verifying `"fainting"`, `"nerve weakness"`, `"muh tedha ho gaya"`, `"fever with stiff neck"`, Critical Health Watch vitals, Hospital Locator calls, `#nbDemoDispatchModal`, 0 `tel:`/`sms:` navigations, 0 console errors, 0 failed same-origin requests.
4. Safe rebase onto `origin/main`, re-test, push to `origin/main`, and verify live Render endpoints.
