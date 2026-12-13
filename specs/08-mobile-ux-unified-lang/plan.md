# Implementation Plan: Mobile UX Declutter, Unified Language & 3-State Vitals

## Phase 1 — Inspect Remaining Hooks
1. Verify `normalize_target_lang` in `api/index.py` handles `'auto'` / `''` / `'en'` / `'as'` / `'hi'` accurately.
2. Verify existing `.topbar`, `.vitals-dashboard`, and bottom scripts in `frontend/index.html` to preserve every existing test DOM ID (`vitalsDashboard`, `vitalsDemoPanel`, `vitalsDemoSecretTrigger`, `vitalsPairingBar`, `vitalsMetricsGrid`, `vitalsCountdownBanner`, `vitalsDoctorAlertBanner`, `loopTriageStartBtn`, `endConsultationBtn`, `demoSimulateRecheckBtn`).

## Phase 2 — Unified Language Controller & Offline Engine (`frontend/index.html`, `frontend/offline_engine.js`)
1. Replace top-right `#langSelect` dropdown visual with accessible `#langMenuBtn` (`🌐 Auto ▾`) + `#langMenuDropdown` (`auto`, `en`, `as`, `hi`), keeping hidden `#langSelect` synchronized.
2. Implement `window.NBLanguage` singleton (`getMode`, `setMode`, `getUiLang`, `resolveEffectiveLang`, `detectInputLang`, `subscribe`) backed by `localStorage['nb_unified_lang']` (default `'auto'`).
3. Remove bottom `#langPillsBar` Bridge strip (`pillLangAuto/As/Hi/En`, `#detectedLangIndicator`) completely; extract slim `#chatToolbarBar` (`#aiModeStatusPill`, `#loopTriageStartBtn`, `#endConsultationBtn`, `#demoSimulateRecheckBtn`).
4. Update `sendMessage()`, `toggleMicrophone()`, `nbGatherChatContext()`, and `OfflineEngine.answer(query, forcedLang)` to honor `'auto' | 'en' | 'as' | 'hi'`.

## Phase 3 — 3-State Live ESP Vitals (`compact` | `popup` | `pinned_slider`) & Mobile CSS (`frontend/index.html`, `sw.js`)
1. Restructure `#vitalsDashboard` so `data-vitals-mode` controls CSS layout without removing any child DOM IDs:
   - `'compact'`: 36–40px header strip showing `Live ESP Vitals` (`#vitalsDemoSecretTrigger`), `#vitalsCompactGlance` status dot/glance, and `⋮` menu button (`#vitalsMenuBtn`).
   - `'popup'`: modal sheet overlay centering `#vitalsCollapsibleBody` with full vitals cards, pairing, family, guide, rules/log, `Pin / Slider Mode`, and `✕ Close`.
   - `'pinned_slider'`: expanded top horizontal slider/card view with visible `✕ Close` / Minimize button returning immediately to `'compact'`.
2. Ensure emergency alerts (`#vitalsCountdownBanner`, `#vitalsDoctorAlertBanner`) remain rendered visibly above chat whenever active, even in `'compact'` mode.
3. Refine mobile `@media (max-width: 768px)` spacing so `scrollWidth <= innerWidth`, chat + input fills `>= 70%` viewport height, and action buttons have `>= 40px` touch target height.
4. Bump `CACHE_VERSION = '3.1.6'` in `frontend/sw.js` and sync `frontend/service-worker.js` byte-for-byte.

## Phase 4 — Multilingual Local FSM Localization (`frontend/js/loop_triage.js`)
1. Add full `I18N` dictionary for `'en'`, `'as'`, and `'hi'` covering every UI button, Turn 1 prompt/chips, Turn 2 prompt/chips, severity/duration/associated-flag keyword matching, Module 0 red flags, Disposition Cards (mild/moderate/severe), End Consultation banner, Re-Check 4–6h follow-up card, and HealthWatch/NeuroScore prompts.
2. Add `detectTextLanguage(text)` supporting Unicode Devanagari (`\u0900-\u097F`), Unicode Assamese/Bengali (`\u0980-\u09FF`), Hinglish markers (`bukhar`, `mujhe`, `sar dard`, etc.), and Axomish markers (`jor`, `lagise`, `mur`, `bikhai`, etc.).
3. Subscribe to `nb:language-change` in `initBrowserController` so toolbar buttons and active UI copy update immediately.

## Phase 5 — Autonomous Verification & Live Rollout
1. Add `tests/test_mobile_ux_unified_lang.py` validating all 3-state vitals transitions, bottom-bar removal, 4-mode language store, and EN/HI/AS/Auto Loop Triage outputs.
2. Run `py_compile`, `node --check`, all root + `tests/` unittest suites, and headless Chrome CDP E2E at `360x800` and `1280x800`.
3. Rebase onto `origin/main`, push cleanly, and verify live Render endpoints (`/healthz` and `/js/loop_triage.js`).
