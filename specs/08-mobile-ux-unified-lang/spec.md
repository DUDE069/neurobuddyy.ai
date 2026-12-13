# Feature Specification: Mobile UX Declutter, Unified Language Switcher & 3-State Live ESP Vitals

**Feature Branch:** `feat/mobile-ux-unified-lang-vitals`  
**Base Commit:** `origin/main` (`326d343`)  
**Scope:** Cross-cutting frontend/backend UX declutter, single-source-of-truth localization (`auto | en | as | hi`), 3-state collapsible Live ESP Vitals (`compact | popup | pinned_slider`), and offline/online multilingual Loop Triage (`frontend/js/loop_triage.js`, `frontend/offline_engine.js`, `frontend/index.html`, `frontend/sw.js`).

---

## 1. Problem Statement
On mobile smartphones (`360x800`), two permanent chrome regions consume excessive vertical space and fragment language selection:
1. `#vitalsDashboard` opens permanently expanded with pairing controls, badges, and metric cards, eating 25–35% of screen height above the chat.
2. Language controls are split across two conflicting places: `#langSelect` in the topbar (`en/as/hi`) and `#langPillsBar` at the bottom (`Auto / অসমীয়া / हिन्दी / English`), alongside cramped technical toolbar buttons (`Online AI`, `Loop Triage`, `End Consultation`).
3. `frontend/js/loop_triage.js` and `frontend/offline_engine.js` render English-only prompts/cards even when Assamese (`as`) or Hindi (`hi`) is selected or detected.

---

## 2. Functional Requirements

### FR-1 — Mobile Viewport Budget (`>= 70%` Chat Space on `360x800`)
- On initial load, `#vitalsDashboard` MUST default to `'compact'` mode: a single-line compact strip (`<= 56px` tall, target ~36–40px) showing only `🩺 Live ESP Vitals`, a subtle live status dot/glance (`#vitalsCompactGlance`), and a 3-dot `⋮` menu button (`#vitalsMenuBtn`).
- The bottom `#langPillsBar` Language Bridge strip MUST be removed completely.
- The chat toolbar (`#chatToolbarBar`) MUST be slim, single-row, non-overflowing (`scrollWidth <= innerWidth`), with human-friendly localized symptom-check trigger (`🩺 Symptom Check`) and `#endConsultationBtn` hidden until an active consultation session begins.
- Total chat container + input bar MUST occupy `>= 70%` (`>= 560px` on an `800px` screen) of vertical viewport height.

### FR-2 — Live ESP Vitals 3-State Display Mode (`nb_vitals_view_mode`)
- Supported modes persisted in `localStorage['nb_vitals_view_mode']`:
  1. `'compact'` *(default)*: 36–40px top bar with `Live ESP Vitals`, status dot/glance, hidden 5-tap `#vitalsDemoSecretTrigger`, and `⋮` menu button.
  2. `'popup'`: Modal/sheet displaying full live vitals (BPM, Temp °F/°C, SpO2, Humidity, GPS, ESP pairing bar, Family contact, Guide, Rules & Log) plus explicit **`Pin / Slider Mode`** and **`✕ Close`** actions.
  3. `'pinned_slider'`: Expanded horizontal top strip with live metrics & controls AND a visible **`✕ Close`** / Minimize button that collapses immediately back to `'compact'`.
- Preserves ALL safety alerts (`#vitalsCountdownBanner`, `#vitalsDoctorAlertBanner`) and `?demo=1` / 5-tap secret demo simulator regardless of mode (emergency anomaly banners surface visibly even when collapsed).

### FR-3 — Unified Single-Source-of-Truth Language Store (`window.NBLanguage`)
- Persisted in `localStorage['nb_unified_lang']` with 4 exact modes: `'auto' | 'en' | 'as' | 'hi'` (default `'auto'`).
- Consolidates ALL language switching into the single top-right header switcher (`#langMenuBtn` + `#langMenuDropdown`), displaying the active label (`🌐 Auto`, `🌐 EN`, `🌐 অসমীয়া`, `🌐 हिन्दी`) and syncing hidden `#langSelect` for compatibility.
- Behavior per mode:
  - `'auto'` *(default)*: Core UI stays cleanly in **English**; chat input auto-detects EN / Hindi-Hinglish (`hi`) / Assamese-Axomish (`as`) per message and replies in the detected language.
  - `'en'`: Core UI + chat + Loop Triage + OfflineEngine in English.
  - `'as'`: Core UI + chat (`forced_lang='as'`) + Loop Triage + OfflineEngine in **Assamese**.
  - `'hi'`: Core UI + chat (`forced_lang='hi'`)+ Loop Triage + OfflineEngine in **Hindi**.
- Dispatches `CustomEvent('nb:language-change', { detail: { mode, uiLang } })` on every change.

### FR-4 — Complete Multilingual Loop Triage & Offline Fallback
- `frontend/js/loop_triage.js` embeds a complete EN / HI / AS clinical localization dictionary covering Turn 1, Turn 2, Turn 3 clinical disposition cards (mild/moderate/severe), Module 0 emergency red flags, quick-reply chips, End Consultation banner, HealthWatch/NeuroScore alert prompts, and 4–6h Re-Check cards (`Better / Same / Worse`).
- Works 100% offline with zero external translation API calls required, while preserving all English defaults for headless unit tests.

### FR-5 — Security & Regression Preservation
- Keep Firebase Auth, CSP, CORS, `backend/app.py` 40-line wrapper, `offline_qa_pack.json` (5,585 Q&As), HealthWatch NEWS2 3-sample median + 2-reading debounce, NeuroScore SVG trend, WebRTC RMP tiers, DPDP banner, and 57 hospitals untouched.
- Bump `CACHE_VERSION` identically in `frontend/sw.js` and `frontend/service-worker.js` while keeping all `SHELL_ASSETS` and legacy test assertions intact.
