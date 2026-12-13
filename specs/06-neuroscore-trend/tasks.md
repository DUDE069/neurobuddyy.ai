# Tasks 06: NeuroScore Trend & Sparkline

- [x] **T1 — Phase 1 SpecKit Docs**: Author `spec.md`, `plan.md`, `tasks.md`, and `contracts.md` in `specs/06-neuroscore-trend/`.
- [x] **T2 — Core Trajectory & SVG Sparkline Engine (`frontend/js/neuro_trend.js`)**:
  - Implement rolling 3–7 entry baseline SMA, percentage delta, consecutive drop detector, and 4-state clinical classifier (`Baseline Established`, `Improving`, `Stable`, `Declining Alert`).
  - Implement `nb_neuroscore_history` persistence (100-entry cap) and Firestore + `localStorage` deduplication (`mergeAndDeduplicateHistory`).
  - Implement `@fnando/sparkline`-pattern responsive `<svg viewBox="0 0 320 96">` with threshold band, area fill, polyline, spots, cursor line, and hover/touch tooltip.
  - Implement `neuroscore:decline` `CustomEvent` emission, 1-click **"Consult Doctor Now"** CTA, and `?demo=1` quick buttons.
- [x] **T3 — Offline Mirror Append (`frontend/neuroscore_assessment.html`)**:
  - Append timestamped entries to `localStorage['nb_neuroscore_history']` in `displayResults` while keeping `latestNeuroScore` and Firestore saves intact.
- [x] **T4 — History Panel & Patient History Modal Integration (`frontend/index.html`)**:
  - Add `<script src="/js/neuro_trend.js">`, `#neuroTrendWidgetMount`, `#patientNeuroTrendMount`, `openTeleconsultationHub()`, and offline-capable merged `openNeuroHistoryPanel()` / `loadPatientHistoryData()`.
- [x] **T5 — Service Worker Shell Sync (`frontend/sw.js` & `frontend/service-worker.js`)**:
  - Add `'/js/neuro_trend.js'` to `SHELL_ASSETS` and bump `CACHE_VERSION` to `'3.1.3'`.
- [x] **T6 — Verification Loop (`tests/test_neuroscore_trend.py`, Full Suite, Headless Chrome E2E & Render Deploy)**:
  - Verify all unit tests, `py_compile`, desktop (`1280x800`) + mobile (`360x800`) Chrome CDP E2E, rebase on `origin/main`, push to Render, and probe `/healthz`.
