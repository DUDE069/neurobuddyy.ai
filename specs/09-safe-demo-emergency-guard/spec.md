# Spec 09: Safe-Demo Emergency Dispatch Guard (`EMERGENCY_LIVE_DISPATCH=false`)

## 1. Overview
NEUROBUDDYY.AI is demonstrated live across hackathons, clinical showcases, and user testing where users routinely test severe neurological red-flag phrases (e.g., `"fainting"`, `"nerve weakness"`, `"muh tedha ho gaya"`, `"fever with stiff neck"`) and Critical Health Watch vitals. By default, the platform MUST NEVER trigger an actual phone call (`tel:108`, hospital phone, or family phone), MUST NEVER open or send an actual SMS (`sms:` or Fast2SMS), and MUST NEVER send any real official email/alert to hospitals, emergency services, or contacts via SMTP.

Instead, every emergency workflow must run end-to-end (including input validation, red-flag detection, hospital/GPS lookup, 5-minute cooldown enforcement, and countdown UI) and present a realistic, polished **Simulated Emergency Call / Dispatch Popup** (`#nbDemoDispatchModal`) clearly labeled as a Demonstration/Simulation—while keeping the real production dispatch architecture intact behind a single opt-in environment variable (`EMERGENCY_LIVE_DISPATCH=false` by default).

## 2. Audited Emergency Triggers Across Repository
### Backend (`api/index.py`)
1. `POST /api/emergency` & `POST /api/emergency-alert` (`emergency_alert()`):
   - Resolves curated hospital / Google Maps fallback and registered family contact.
   - Outbound callers: `send_emergency_email(...)` (via `smtplib.SMTP('smtp.gmail.com', 587)`) and `send_emergency_sms(...)` (via `requests.post("https://www.fast2sms.com/dev/bulkV2", ...)`).
2. `POST /api/vitals/family-alert` (`vitals_family_alert()`):
   - Enforces per-device + per-level 5-minute cooldown (`vitals_store.check_and_mark_alert_cooldown`).
   - Outbound caller: `send_family_vitals_email(...)` (via `smtplib.SMTP`).
3. `POST /api/triage/family-summary` (`triage_family_summary()`):
   - Enforces session deduplication and 5-minute per-family/urgency cooldown (`_triage_email_cooldowns`).
   - Outbound caller: `send_triage_family_summary_email(...)` (via `smtplib.SMTP`).
4. `GET /api/health` (`health_check()`):
   - Exposes safe runtime diagnostic state (`emergency_live_dispatch`).

### Frontend (`frontend/`)
1. `frontend/index.html`:
   - `callAmbulanceNow()` (line 14643): previously executed `window.location.href = 'tel:108'` both on button click and when the 10-second `#sosEmergencyModal` countdown reached `0`.
   - `#emergencyConfirmModal` (`<a href="tel:108">Dial 108 Now</a>`).
   - Health Watch banner & `#vitalsSosCountdownOverlay` (`#vitalsCallFamilyLink`, `#vitalsCall108Link`, `#vitalsOfflineSmsLink`, `.vitals-cta-108`, `.vitals-cta-sms`, `.vitals-cta-family`, `nbRaiseFamilyVitalsAlert` `sms:`/`tel:108`).
   - Footer & medical disclaimer links (`<a href="tel:108">`, `<a href="tel:112">`).
2. `frontend/js/emergency_sos.js`:
   - `triggerEmergency()` modal links (`<a href="tel:108">`, `<a href="${safeSmsUri}">`).
   - `showOfflineSOSModal()` links (`<a href="sms:...">`, `<a href="tel:108">`).
3. `frontend/js/loop_triage.js`:
   - `handleSevereEscalation()` emergency card (`<a href="tel:108">Call 108 Now</a>`, plus `triggerSOSModal` invocation and `/api/triage/family-summary` POST).
4. `frontend/js/hospital_locator.js`:
   - Hospital cards render clickable `<a href="tel:...">` links for hospital phone numbers.
5. `frontend/offline_engine.js`:
   - Pure offline Q&A & red-flag triage responder (no network/OS dialer calls; advisory text only).

## 3. Architecture & Sandbox Pattern
Modeled on Stripe Test Mode / Twilio Sandbox centralized outbound dispatch gates:
1. **Backend Centralized Outbound Safety Gate (`api/index.py`)**:
   - `is_live_emergency_dispatch_enabled() -> bool` reads `EMERGENCY_LIVE_DISPATCH` (defaults to `"false"`). Returns `True` ONLY for `"1"`, `"true"`, `"yes"` (case-insensitive).
   - Every outbound email/SMS sender (`send_emergency_email`, `send_emergency_sms`, `send_family_vitals_email`, `send_triage_family_summary_email`) short-circuits before opening SMTP sockets or calling Fast2SMS when live dispatch is disabled, returning `{"status": "simulated_demo_safe"}`.
   - Every emergency HTTP endpoint preserves validation, hospital/GPS resolution, and 5-minute cooldown tracking, returns HTTP `200`, preserves all existing response keys, and adds `simulated: true`, `dispatch_mode: "demo_safe"`, `real_dispatch_blocked: true`, `notice`, and `target_hospital` / `gps` metadata.
   - `/api/health` exposes `"emergency_live_dispatch": is_live_emergency_dispatch_enabled()`.
2. **Frontend Universal Call/SMS/Dispatch Interceptor (`frontend/js/emergency_demo_guard.js`)**:
   - CSP-safe, zero-dependency UMD/browser module mounted early in `frontend/index.html` and pre-cached in `frontend/sw.js` and `frontend/service-worker.js`.
   - `SAFE_DEMO_MODE` defaults to `true` (fail-closed) and can only be turned off if `/api/health` explicitly reports `emergency_live_dispatch === true`.
   - Capture-phase `document.addEventListener('click', ..., true)` intercepts ANY click on `<a href="tel:...">` or `<a href="sms:...">` across static and dynamically injected DOM.
   - Wraps `window.open` to intercept `tel:` and `sms:` URIs.
   - `callAmbulanceNow()` in `frontend/index.html` routes through `window.NBEmergencyDemoGuard.simulateAction(...)` when `isSafeDemoActive()` is `true`.
   - Displays `#nbDemoDispatchModal` with prominent `DEMO SIMULATION — NO REAL CALL OR OFFICIAL ALERT SENT` badge, pulsing call/dispatch state, exact simulated target/GPS/vitals/message preview, timestamped delivery log, responsible emergency disclaimer, and `End Simulation / Close` button.

## 4. Non-Goals / Untouched Surfaces
- `backend/app.py` 40-line wrapper remains untouched (or compatible via `from api.index import *`).
- All existing features, security headers, CSP, rate limiters, and unit tests remain intact.
- Never bypass or weaken red-flag clinical detection; only outbound live calling/SMS/email side effects are safely sandboxed.
