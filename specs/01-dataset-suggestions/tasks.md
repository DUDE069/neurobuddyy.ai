# Tasks: `01-dataset-suggestions`

## Phase 1 — SpecKit Specification
- [x] Read/create `.specify/memory/constitution.md` and inspect `api/index.py`, `backend/app.py`, `test_fast_search.py`, and `frontend/index.html`.
- [x] Author `specs/01-dataset-suggestions/spec.md`, `plan.md`, `tasks.md`, and `contracts.md`.

## Phase 2 & 3 — Dataset & Hybrid Search Implementation
- [x] Write and run `scripts/audit_qa_dataset.py` across all category1–category5 files in `backend/data/` and `api/data/`.
- [x] Write and run `scripts/expand_synonym_coverage.py` to add 20 missing Hinglish, Assamese-Roman, and emergency short-fragment Q&As into `category5_questions.json` (mirrored to `backend/data/` and `api/data/`, total `10,623` entries).
- [x] Build `services/qa_search.py` (MiniSearch BM25 + prefix inverted index + SymSpell 1–2 edit typo correction + Hinglish/Assamese synonym table + red-flag boost + near-duplicate suppression).
- [x] Wire `services/qa_search.py` into both `api/index.py` and `backend/app.py` for `/api/get-suggestions` (`GET`/`POST`) and `/api/get-answer` (`GET`/`POST`), keeping both 100% in sync.
- [x] Upgrade `frontend/index.html` autocomplete dropdown UX (W3C ARIA combobox, 120 ms debounce, `AbortController`, keyboard navigation, matched-term bolding, >=44px mobile touch targets, instant click-to-ask).

## Phase 4 — Autonomous Verification Loop
- [x] Create and run `tests/test_suggestion_accuracy.py` (45 queries, Top-3 hit rate `100.0%` >= 95%, `p95=13.06ms` < 25 ms).
- [x] Run HTTP checks against local server (`http://127.0.0.1:5056`, `/api/get-suggestions`, `/api/get-answer`) and live browser check (0 JS console errors, 0 404/500 responses, ARIA + ArrowDown + click-to-ask verified).
- [x] Run `py_compile`, `test_fast_search.py`, `test_api.py`, `test_language_bridge.py`, and `test_location_resolver.py`.
- [x] Complete SpecKit converge check confirming `spec.md`, `contracts.md`, and code match 100%.

## SpecKit Converge Checklist
- [x] `spec.md` FR-1..FR-5 implemented and verified (10,623 mirrored entries, 0 schema/encoding errors, 0 missing top-20 intents).
- [x] `contracts.md` `/api/get-suggestions` (`GET|POST`) and `/api/get-answer` (`GET|POST`) JSON payloads match `api/index.py` and `backend/app.py` 100%.
- [x] Ownership boundary respected: `service-worker.js`, `manifest.json`, `offline_engine.js`, `offline_qa_pack.json`, WebRTC, and `health_monitor/` untouched relative to `HEAD`.
