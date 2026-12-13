# Spec 04: HealthWatch Wearable Anomaly Detection, 3-Tier Action Bridge & Judge Demo Mode

## 1. Overview
Upgrade NEUROBUDDYY.AI's ESP8266/ESP32 wearable Health Monitor (`health_monitor/`, `api/vitals_monitor.py`, `backend/vitals_monitor.py`, `api/index.py`, `backend/app.py`, and the wearable dashboard in `frontend/index.html`) with a noise-proof clinical anomaly detection engine modeled on **NEWS2** early warning thresholds, a **3-sample rolling median + 2-reading debounce + 5-minute per-level cooldown** pipeline, a **3-tier action bridge** (`healthwatch:anomaly` `CustomEvent` + 10-second `AbortController` cancel countdown), and a hidden **Judge Demo Simulator** (`?demo=1` or subtle 5-tap trigger).

## 2. Parallel Ownership Boundary (Strict)
- **Owned**:
  - `specs/04-healthwatch-anomaly/*`
  - `health_monitor/health_monitor.ino`
  - `api/vitals_monitor.py`, `backend/vitals_monitor.py`
  - Vitals & emergency routes in `api/index.py`, `backend/app.py`
  - Wearable Health Monitor dashboard & JS engine in `frontend/index.html`
  - `test_vitals_emergency.py` and `tests/test_healthwatch_anomaly.py`
- **Untouched**:
  - `category*_questions.json`, `greetings.json`, `sw.js` / `frontend/service-worker.js`, `offline_engine.js`, NeuroScore history storage, WebRTC files.

## 3. Clinical Thresholds (NEWS2-Aligned)
- **Normal (`level: 0`)**:
  - Heart Rate: `55–105 BPM` (when `finger === true && bpm > 0`)
  - Temperature: `< 100.4°F` (`< 38.0°C`)
  - SpO2 (when present & `> 0`): `>= 95%`
- **Level 1 — Moderate Warning (`level: 1`)**:
  - Heart Rate: `106–125 BPM` or `46–54 BPM`
  - Temperature: `100.4°F–102.9°F` (`38.0°C–39.4°C`)
  - SpO2 (when present & `> 0`): `92–94%`
- **Level 2/3 — Critical Emergency (`level: 2` or `3`)**:
  - Heart Rate: `> 125 BPM` or `<= 45 BPM` (covers `< 45 BPM` and boundary `45 BPM`)
  - Temperature: `>= 103.0°F` (`>= 39.44°C` / `39.5°C`)
  - SpO2 (when present & `> 0`): `< 92%`
  - **Level 3 escalation**: `criticalCount >= 2`, OR extreme single critical reading (`Temp >= 104.0°F`, `HR >= 135 BPM`, `HR < 40 BPM`, or `SpO2 < 88%`). Otherwise single critical breach is `Level 2`.

## 4. Noise Rejection, Disconnects & Anti-Spam
1. **Unit Normalization (°C <-> °F auto-detection)**:
   - Explicit `tempF` / `tempC` fields are honored first.
   - Unitless `temp` > `45` is interpreted as °F; `<= 45` is interpreted as °C (`38.5°C` <-> `101.3°F`).
2. **3-Sample Rolling Median Filter**:
   - Maintains up to 3 recent valid numeric samples per metric (`hr`, `tempF`, `spo2`).
   - When 3 samples are present, the median (`sorted[1]`) is evaluated so a single-sample sensor glitch (e.g., `[76, 78, 210, 77]`) is suppressed completely at the filter stage.
   - When `< 3` samples exist (cold start), the latest sample is evaluated so genuine 2-reading abnormal sequences still confirm on reading 2 without artificial delay, and a cold-start spike `[210, 77]` resets on reading 2.
3. **2-Reading Hysteresis Debounce**:
   - Requires `2` consecutive abnormal evaluated windows before confirming an anomaly.
   - Any normal window resets the abnormal streak (`consecutiveBreaches = 0`) and clears active level state.
4. **Watch Disconnected / Null / Stale (> 30s) Handling**:
   - Missing payload, all-null sensors, or packet age `> 30,000 ms` sets UI state to **"Watch Disconnected"** (`disconnected: true`), resets streak, and NEVER emits a false emergency.
5. **5-Minute Per-Level Cooldown (`300,000 ms`)**:
   - Tracks `lastTriggeredAtByLevel[1|2|3]`.
   - Two consecutive Level 1 readings emit `level: 1` once and suppress duplicate Level 1 alerts/emails for 5 minutes.
   - Escalation from Level 1 to Level 2 or Level 3 fires immediately because higher tiers track independent cooldown timestamps.

## 5. 3-Tier Action Bridge & Countdown
- **Event Emission**: On confirmation, dispatches `window.dispatchEvent(new CustomEvent('healthwatch:anomaly', { detail: { level, reason, vitals, gps, timestamp, demoMode } }))`.
- **Level 1**: Non-intrusive amber warning banner + silent background family Gmail alert (if family email is configured and not in suppressed duplicate cooldown) with vitals + Google Maps GPS link.
- **Level 2**: 10-second audible/visual `AbortController`-backed countdown (`"Critical vitals detected — Alerting family in 10s... [Cancel False Alarm]"`) -> urgent family email + high-contrast overlay with giant 1-tap `Call Family Now` (`tel:<family_number>`).
- **Level 3**: 10-second audible/visual `AbortController`-backed countdown -> urgent family + nearest hospital alert (`/api/emergency`) with GPS + giant 1-tap `Call 108 Ambulance` (`tel:108`) + pre-filled offline GPS SMS (`sms:<family_number>?body=...`).

## 6. Hidden Judge Demo Simulator
- Hidden by default when `?demo=1` is not present; revealed via `?demo=1` URL parameter or a subtle **5-tap trigger** (`#vitalsDemoTrigger`).
- Clean floating/collapsible drawer with 4 scenario buttons:
  1. `Normal Stream`
  2. `Sensor Glitch Spike` (injects `[76, 78, 210, 77]` to prove 3-sample median + debounce blocks false alarm)
  3. `Moderate Fever (101.8°F -> Level 1)`
  4. `Critical Emergency (104.2°F + 138 BPM -> 10s Countdown -> Level 3 SOS)`
