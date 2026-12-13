# Contracts & Public Interfaces (`08-mobile-ux-unified-lang`)

## 1. Unified Language Store (`window.NBLanguage`)
- **Storage Key:** `localStorage['nb_unified_lang']`
- **Valid Modes:** `'auto' | 'en' | 'as' | 'hi'`
- **Default:** `'auto'`
- **Methods:**
  - `getMode() -> 'auto' | 'en' | 'as' | 'hi'`
  - `setMode(mode, { persist = true, broadcast = true }) -> string`
  - `getUiLang() -> 'en' | 'as' | 'hi'` (`'auto'` maps UI strictly to `'en'`)
  - `detectInputLang(text) -> 'en' | 'as' | 'hi'`
  - `resolveEffectiveLang(text) -> 'en' | 'as' | 'hi'` (uses `detectInputLang(text)` if `mode === 'auto'`, otherwise `mode`)
  - `getApiSrcLang() -> undefined | 'en' | 'as' | 'hi'` (`undefined` in `'auto'` mode so `/api/chat` runs backend auto-detection)
- **Broadcast Event:** `window.dispatchEvent(new CustomEvent('nb:language-change', { detail: { mode, uiLang } }))`

## 2. Live ESP Vitals 3-State View Controller
- **Storage Key:** `localStorage['nb_vitals_view_mode']`
- **Valid Modes:** `'compact' | 'popup' | 'pinned_slider'`
- **Default:** `'compact'`
- **DOM Attribute:** `#vitalsDashboard[data-vitals-mode="compact|popup|pinned_slider"]`
- **Global Helpers:**
  - `window.setVitalsViewMode(mode)`
  - `window.openVitalsPopup()` -> sets `'popup'`
  - `window.pinVitalsSlider()` -> sets `'pinned_slider'`
  - `window.closeVitalsPanel()` -> sets `'compact'`
- **Preserved Element IDs:** `#vitalsDashboard`, `#vitalsDemoSecretTrigger`, `#vitalsStreamBadge`, `#vitalsGpsBadge`, `#vitalUserBadge`, `#vitalsDemoBadge`, `#vitalsAnalyzerBadge`, `#vitalsCollapsibleBody`, `#vitalsDemoPanel`, `#vitalsPairingBar`, `#vitalsMetricsGrid`, `#vitalsCountdownBanner`, `#vitalsDoctorAlertBanner`, `#vitalsDoctorAlertText`, `#vitalsOfflineSmsLink`.

## 3. Loop Triage Multilingual Contract (`frontend/js/loop_triage.js`)
- `createTriageFsm(options)`: accepts optional `lang` (`'auto' | 'en' | 'as' | 'hi'`). When `'auto'`, detects language per user input (`detectTextLanguage(text)`) defaulting to `'en'`; remembers session `lang` (`'as'` or `'hi'` or `'en'`) once locked by explicit selection or non-English user utterance.
- Exports UMD helpers cleanly: `detectTextLanguage`, `I18N` (alongside all existing exports).

## 4. Mobile Layout Budget (`360x800`)
- `#vitalsDashboard` compact rendered height: `<= 56px`
- `#langPillsBar`: removed (`document.getElementById('langPillsBar') === null`)
- Horizontal overflow: `document.documentElement.scrollWidth <= window.innerWidth`
- Chat + composer vertical budget: `>= 70%` of viewport (`>= 560px` on `800px` height)
