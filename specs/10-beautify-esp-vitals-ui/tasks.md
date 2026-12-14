# Tasks: `10-beautify-esp-vitals-ui`

- [x] **T1 — Branch Safety**: Fetch `origin` and create `feat/beautify-esp-vitals-ui` directly from `origin/main` (`f3419b2`).
- [x] **T2 — SpecKit Specs**: Write `spec.md`, `plan.md`, `tasks.md`, and `contracts.md` under `specs/10-beautify-esp-vitals-ui/`.
- [x] **T3 — Redesign Live ESP Vitals HTML/CSS/JS**: Implement Apple Health / Material 3 compact bar, 5-section popup modal (`✕` strictly top-right, 2×2 metric cards, dedicated Device Sync row, segmented Display Mode switch, subtle footer row), clean pinned strip, and Escape key close in `frontend/index.html`.
- [x] **T4 — Service Worker Cache Bump**: Bump `CACHE_VERSION` to `3.2.4` in both `frontend/sw.js` and `frontend/service-worker.js`.
- [x] **T5 — Automated Unit & Layout Tests**: Write `tests/test_esp_vitals_ui_layout.py` and run all unit test suites (`test*.py` in `.` and `tests/`) + `node --check`.
- [x] **T6 — Live Headless Chrome CDP Verification**: Run E2E geometry verification against `api.index` at `360×800` and `1280×800` (compact bar containment, popup containment & top-right `✕` placement, pinned strip containment & collapse, `/?demo=1`, 0 horizontal overflow, 0 console/network errors).
- [x] **T7 — Safe Rebase, Push & Live Render Check**: Rebase cleanly onto `origin/main`, re-run tests, push to `main`, and verify `https://neurobuddyy-ai.onrender.com/healthz` and `/sw.js` return HTTP 200.
