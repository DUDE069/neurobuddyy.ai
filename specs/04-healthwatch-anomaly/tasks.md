# Tasks 04: HealthWatch Anomaly Detection & Demo Simulator

- [x] **T1 — Phase 1 SpecKit Docs**: Author `spec.md`, `plan.md`, `tasks.md`, and `contracts.md` in `specs/04-healthwatch-anomaly/`.
- [x] **T2 — Backend Telemetry Normalization & Family/Demo Alert Safeguards**:
  - Updated `api/vitals_monitor.py` & `backend/vitals_monitor.py` for unitless `temp` °C/°F auto-detection, `tempF`, `spo2`/`SpO2`, and 300s per-device/per-level SMTP cooldown (`check_and_mark_alert_cooldown`).
  - Updated `api/index.py` & `backend/app.py` with `POST /api/vitals/family-alert` (5-min cooldown + Gmail SMTP + Google Maps GPS link) and `demoMode` handling in `/api/emergency`.
- [x] **T3 — Firmware Sync (`health_monitor/health_monitor.ino`)**:
  - Aligned firmware clinical constants & `evaluateVitalsAnomalyLevel()` with NEWS2 thresholds (`55-105 BPM`, `< 100.4°F`, `106-125 / 46-54 BPM / 100.4-102.9°F`, `> 125 / <= 45 BPM / >= 103.0°F`, 2-reading debounce).
- [x] **T4 — Frontend Noise-Proof Anomaly Rule Engine (`frontend/index.html`)**:
  - Implemented `normalizeTemperature`, 3-sample rolling median filter (`computeMedian`), 2-reading hysteresis debounce, Watch Disconnected / null / stale > 30s state (`isReadingDisconnected`), and 5-minute per-level cooldown.
- [x] **T5 — 3-Tier Action Bridge & `AbortController` 10s Countdown (`frontend/index.html`)**:
  - Emits `healthwatch:anomaly` `CustomEvent` with `{ level, reason, vitals, gps, timestamp, demoMode }`.
  - Implemented Level 1 amber banner + silent family Gmail alert; Level 2 countdown -> urgent family alert + `Call Family Now` (`tel:`); Level 3 countdown -> family + hospital SOS + `Call 108 Ambulance` (`tel:108`) + offline GPS `sms:` link.
- [x] **T6 — Hidden Judge Demo Simulator (`?demo=1` & 5-tap trigger)**:
  - Added 4-button floating demo drawer: `Normal Stream`, `Sensor Glitch Spike`, `Moderate Fever (101.8°F → Level 1)`, `Critical Emergency (104.2°F + 138 BPM → 10s Countdown → Level 3 SOS)` + `Stop Demo`.
- [x] **T7 — Autonomous Verification Loop (`tests/test_healthwatch_anomaly.py` + `test_vitals_emergency.py` + Headless Chrome CDP)**:
  - All unit tests, JS engine/DOM checks, and live Flask + Headless Chrome CDP checks passed with 0 console errors and 0 failed local network calls.
