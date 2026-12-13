# Task Breakdown: Mobile UX Declutter & Unified Localization

- [x] **T01** Create branch `feat/mobile-ux-unified-lang-vitals` from `origin/main`.
- [x] **T02** Write SpecKit documentation (`spec.md`, `plan.md`, `tasks.md`, `contracts.md`).
- [x] **T03** Inspect `normalize_target_lang` in `api/index.py` and header/mobile CSS hooks in `frontend/index.html`.
- [x] **T04** Implement `window.NBLanguage` store + top-right 4-option dropdown menu (`#langMenuBtn`, `#langMenuDropdown`) + bottom `#langPillsBar` removal + `#chatToolbarBar` declutter in `frontend/index.html`.
- [x] **T05** Add `forced_lang` & `'auto'` support to `frontend/offline_engine.js` (greetings, triage, H2H fallback).
- [x] **T06** Implement 3-state Live ESP Vitals (`compact` | `popup` | `pinned_slider`) with `⋮` menu sheet, Pin/Slider switch, `✕ Close`, and mobile viewport height `>= 70%` styling in `frontend/index.html`.
- [x] **T07** Localize `frontend/js/loop_triage.js` cleanly for `en`, `as`, `hi`, and `auto` input detection across all turns, chips, disposition cards, red flags, and 6h re-check.
- [x] **T08** Bump `CACHE_VERSION` (`'3.1.6'`) identically in `frontend/sw.js` and `frontend/service-worker.js`.
- [x] **T09** Create `tests/test_mobile_ux_unified_lang.py` and run full `py_compile`, `node --check`, and `unittest` suites.
- [x] **T10** Run headless Chrome CDP E2E at `360x800` (mobile) and `1280x800` (desktop) confirming zero console/network errors and `>= 70%` viewport compliance.
- [x] **T11** Rebase onto `origin/main`, push to GitHub, and verify Render live deployment (`/healthz`, `/js/loop_triage.js`).
