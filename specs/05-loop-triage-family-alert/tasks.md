# Tasks 05: Loop Triage & Family Alert

- [x] **T1 — Phase 1 SpecKit Docs**: Author `spec.md`, `plan.md`, `tasks.md`, and `contracts.md` in `specs/05-loop-triage-family-alert/`.
- [x] **T2 — Backend Family Summary Endpoint (`api/index.py`)**:
  - Implemented `send_triage_family_summary_email()` using existing Gmail SMTP config and `_html.escape`.
  - Implemented `POST /api/triage/family-summary` with `mild` block, `demoMode` simulation, per-session dedupe, and 5-minute (`300s`) per-recipient/per-urgency anti-spam cooldown.
- [x] **T3 — Modular Deterministic Loop Triage Engine (`frontend/js/loop_triage.js`)**:
  - Implemented NHS Pathways Module 0 immediate red-flag short-circuit (all turns, English + Hinglish + Assamese).
  - Implemented Module 1 structured slot-filling probing (Turn 1 severity/temp/duration -> Turn 2 associated neuro/red flags -> Turn 3 Clinical Disposition Card).
  - Implemented Post-Consultation classifier, 3-min inactivity auto-evaluator, offline queue (`nb_pending_family_summaries`) + `online` auto-flush, 4–6h re-check scheduler (`nb_pending_rechecks`), `?demo=1` simulator trigger, and passive `healthwatch:anomaly` + `neuroscore:decline` listeners.
- [x] **T4 — Frontend Mount & Service Worker Shell Sync**:
  - Mounted `<script src="/js/loop_triage.js">` and chat toolbar hooks (`Loop Triage`, `End Consultation`, `?demo=1` `Simulate 6h Follow-Up`) in `frontend/index.html`.
  - Appended `'/js/loop_triage.js'` to `SHELL_ASSETS` and bumped `CACHE_VERSION` to `'3.1.3'` in `frontend/sw.js` and `frontend/service-worker.js`.
- [x] **T5 — Autonomous Verification Suite (`tests/test_loop_triage.py`)**:
  - Verified Module 0 short-circuit, mild silence, moderate summary + cooldown + offline queue, and 4–6h re-check (`Better`, `Same`, `Worse`) in Python + Node VM.
  - Ran all existing unittest suites (68 tests) + `py_compile` -> 0 regressions.
- [x] **T6 — Live Headless Chrome CDP E2E & Render Deploy**:
  - Verified multi-turn fever triage, End Consultation summary trigger, `?demo=1` 6h re-check escalation, 0 JS console errors, and 0 failed same-origin requests.
  - Committed, rebased onto `origin/main`, pushed to Render (`git push origin HEAD:main`), and verified `/healthz`.
