# Spec 06: NeuroScore Longitudinal Trajectory & Early-Warning Sparkline

## 1. Overview
Add a zero-dependency longitudinal NeuroScore analytics engine (`frontend/js/neuro_trend.js`), offline-first timeline synchronization (`localStorage['nb_neuroscore_history']` merged with Firestore `neuroscores` and `latestNeuroScore`), and an interactive inline SVG sparkline widget inside `#neuroHistoryPanel` and `#patientHistoryModal` in `frontend/index.html`.

Static point-in-time NeuroScores miss gradual cognitive/motor decline and cause alert fatigue. Adapted from the **MPRT-WS Temporal Early Warning Trajectory Model (PMC10090377)** and the **`@fnando/sparkline`** pure-SVG geometry pattern, this feature computes a rolling baseline (3–7 prior entries), detects consecutive declines, classifies trajectory into 4 clinical states, emits a structured `neuroscore:decline` `CustomEvent`, and surfaces a 1-click **"Consult Doctor Now"** teleconsultation action.

## 2. Parallel Ownership Boundary (Strict)
- **Owned**:
  - `specs/06-neuroscore-trend/*` (`spec.md`, `plan.md`, `tasks.md`, `contracts.md`)
  - `frontend/js/neuro_trend.js`
  - Minimal `<script src="/js/neuro_trend.js">` hook + trend widget mount & merged history loader in `frontend/index.html` (`#neuroHistoryPanel` / `#patientHistoryModal`)
  - Offline mirror append in `frontend/neuroscore_assessment.html` (`displayResults` & `saveNeuroScoreToFirestore`)
  - SW shell cache sync (`'/js/neuro_trend.js'` + patch version bump in `frontend/sw.js` and `frontend/service-worker.js`)
  - `tests/test_neuroscore_trend.py`
- **Untouched**:
  - `api/data/`, `backend/data/`, `services/qa_store.py`, `services/qa_search.py`, `frontend/offline_engine.js`, WebRTC PeerJS functions, `health_monitor/`, `backend/app.py`.

## 3. Clinical Trajectory Model (MPRT-WS Temporal Adaptation)
Given chronologically sorted assessments `E = [e_0, e_1, ..., e_{n-1}]` (`score` in `0..100`):
1. **Insufficient History (`n < 2`)**:
   - State: **`Baseline Established`** (Slate/Gray).
   - `baseline = n === 1 ? e_0.score : null`, `deltaPct = 0`, `consecutiveDrops = 0`, `alert = false`.
   - Zero false alerts.
2. **Rolling Baseline (`n >= 2`)**:
   - Take up to the prior `7` entries excluding the latest reading (`window = E.slice(Math.max(0, n - 8), n - 1)`, minimum 1 prior entry when `n === 2`, 3–7 prior entries when `n >= 4`).
   - `baseline = mean(window.map(e => e.score))`.
   - `deltaPct = baseline > 0 ? ((latest - baseline) / baseline) * 100 : 0`.
3. **Consecutive Drop Detector**:
   - Count `consecutiveDrops` backwards from `n - 1` while `E[i].score < E[i - 1].score`.
   - Compute `streakDropPct` from the pre-streak peak `E[n - 1 - consecutiveDrops].score` down to `latest`.
4. **4-State Classification (`n >= 2`)**:
   - **`Declining Alert`** (Amber/Red): `deltaPct <= -15` OR (`consecutiveDrops >= 2` AND `streakDropPct >= 10`) OR `latest < 45` (critical floor).
   - **`Improving`** (Green): not `Declining Alert` AND `deltaPct >= 5`.
   - **`Stable`** (Blue): not `Declining Alert` AND `-15 < deltaPct < 5` (within `-14.9%` to `+4.9%` and `< 2` sharp consecutive drops).

## 4. Zero-Dependency Interactive SVG Sparkline (`@fnando/sparkline` Pattern)
- Pure inline `<svg viewBox="0 0 320 96" role="img" aria-label="...">` with 0 KB external dependencies.
- Includes:
  - Threshold/baseline horizontal band (`<rect class="nb-spark-band">`) & baseline dashed guide (`<line class="nb-spark-baseline">`).
  - Smooth area gradient (`<path class="nb-spark-fill">`) & stroke polyline (`<path class="nb-spark-line">`).
  - Interactive data spots (`<circle class="nb-spark-spot">`), vertical cursor (`<line class="nb-spark-cursor">`), and hover/touch tooltip displaying exact date, score (`/100`), and domain breakdown (`sleep`, `stress`, `focus`, `lifestyle`, `mental`).
- Responsive across both `360px` mobile and `1280px` desktop viewports.

## 5. Offline Storage, Cloud Deduplication & Action Bridge
- `frontend/neuroscore_assessment.html` (`displayResults`) appends `{ id, score, category, domains, risk_flags, timestamp, source }` to `localStorage['nb_neuroscore_history']` (capped at 100 entries) while preserving `localStorage['latestNeuroScore']` and Firestore `neuroscores` writes.
- `openNeuroHistoryPanel()` and `loadPatientHistoryData()` merge Firestore `neuroscores` (when online and signed in) with `nb_neuroscore_history` and `latestNeuroScore`, deduplicating by `id` and cross-source timestamp/score proximity so Airplane Mode works 100%.
- When `Declining Alert` triggers:
  - Renders plain-English clinical insight + 1-click **"Consult Doctor Now"** button opening the teleconsultation hub.
  - Emits `window.dispatchEvent(new CustomEvent('neuroscore:decline', { detail: { latest, baseline, deltaPct, consecutiveDrops, state, entries, timestamp } }))`.
- When `?demo=1` is present in URL, renders **`Load Improving Demo`** and **`Load Declining -20% Demo`** quick buttons inside the history panel.
