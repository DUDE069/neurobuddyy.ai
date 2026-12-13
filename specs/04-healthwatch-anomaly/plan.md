# Plan 04: HealthWatch Anomaly Engine, 3-Tier Bridge & Autonomous Verification

## Architecture Decisions
1. **Backend Telemetry & Family/Hospital Dispatch (`api/` & `backend/`)**
   - `vitals_monitor.py`: Normalize `tempC`, `tempF`, `temp` (auto °C/°F), `spo2`/`SpO2`, `bpm`, `finger`, `humidity`, `gpsFix`, `lat`, `lng`. Validate ranges (`spo2` 0..100), never break existing ESP8266 payloads.
   - `api/index.py` & `backend/app.py`:
     - Add `/api/vitals/family-alert` (and support `tier` / `familyEmail` / `demoMode` in `/api/emergency`) with a server-side 5-minute per-device+level cooldown guard in addition to frontend cooldown so Gmail/SMTP cannot be flooded even under repeated retries.
     - Preserve existing `/api/emergency` contract: `{}` -> `404`, valid `{state, district}` -> `200`. When `demoMode: true`, simulate email/SMS dispatch (`email_status: "demo_simulated"`, `sms_status: "demo_simulated"`) without sending real hospital/family emails.

2. **Frontend Noise-Proof Rule Engine & Action Bridge (`frontend/index.html`)**
   - Pure, deterministic functions exported via `window.NeuroVitalsAnalyzer` so Node `vm`, Jest/Mocha-style harnesses, and headless Chrome all execute identical logic:
     - `normalizeTemperature(reading)` -> `{ tempC, tempF }`
     - `computeMedian(values)` & rolling 3-sample window tracker inside `createVitalsAnalyzer`
     - `evaluateReadingAnomaly(reading, thresholds)` -> `{ level, severity, reason, breaches, tempC, tempF, bpm, spo2, hasData }`
     - `createVitalsAnalyzer(options)` -> handles Watch Disconnected / stale > 30s (`STALE_SIGNAL_MS = 30000`), 3-sample median filtering, 2-reading debounce (`CONSECUTIVE_BREACH_LIMIT = 2`), 5-minute per-level cooldown (`COOLDOWN_MS = 300000`), and `healthwatch:anomaly` `CustomEvent` dispatch.
     - `createEmergencyDispatchController(options)` -> `AbortController` + 10-second countdown (`CANCEL_COUNTDOWN_SECONDS = 10`) + optional Web Audio beep.
   - 3-Tier UI & Action Bridge:
     - Family contact config (`nb_family_emergency_contact` in `localStorage` for optional `email` and `phone`), cleanly collapsed in the pairing bar.
     - Level 1 amber banner + silent background family Gmail alert call when `familyEmail` is configured.
     - Level 2 & Level 3 high-contrast countdown & post-dispatch overlays with giant 1-tap `Call Family Now` (`tel:...`), `Call 108 Ambulance` (`tel:108`), and pre-filled offline GPS SMS (`sms:...?body=...`).
   - Hidden Judge Demo Simulator:
     - `?demo=1` or 5-tap trigger opens the floating/inline demo drawer with the 4 required buttons + `Stop Demo`.

3. **Verification Plan**
   - `tests/test_healthwatch_anomaly.py` + `test_vitals_emergency.py` covering every backend & JS analyzer/bridge requirement.
   - Real Flask server + headless Chrome CDP test script verifying `?demo=1` (all 4 buttons, zero console errors, zero failed network calls) and `?demo=1` OFF (real `/api/vitals` + `/api/vitals/latest` ESP8266 stream, zero console errors).
