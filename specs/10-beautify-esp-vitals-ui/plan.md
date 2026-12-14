# Architecture Plan: `10-beautify-esp-vitals-ui`

## 1. Three-State View Architecture (`data-vitals-mode="compact | popup | pinned_slider"`)
All CSS rules use `box-sizing: border-box` and `min-width: 0` on flex/grid children, with harmonious light & `[data-theme="dark"]` glassmorphism tokens matching NEUROBUDDYY.AI.

### 1.1 Default Compact Bar (`data-vitals-mode="compact"`)
- Single-line sleek pill/bar (`max-height: 44px`, `overflow: hidden`, zero wrapping).
- **Left**: Tiny status dot (`#vitalsCompactDot`: green = live, amber = standby/demo, gray = not linked) + **`Live ESP Vitals`** (`#vitalsDemoSecretTrigger`, preserving 5-tap secret demo trigger) + concise single-line readout (`#vitalsCompactGlance`: e.g., `76 BPM · 98.4°F` when live, or muted `Not Linked`, truncated cleanly with `text-overflow: ellipsis`).
- **Right**: Crisp **`⋮`** icon button (`#vitalsMenuBtn`, `min-width: 36px; min-height: 36px`) pinned cleanly to the right edge.

### 1.2 Three-Dots (`⋮`) Popup Modal / Sheet (`data-vitals-mode="popup"`)
- Centered card on desktop (`max-width: 400px`) & fitted modal/sheet on mobile (`width: calc(100vw - 24px); max-width: 400px; max-height: 85vh; overflow-y: auto`), backdrop click-to-close (`#vitalsPopupBackdrop`), and `Escape` key handler.
- **Section 1 — Dedicated Header Bar**:
  - Left: Title **`Live ESP Vitals`** + single clear status pill (`#vitalsStreamBadge`: `Connected` / `Offline` / `Not Linked` / `Demo`).
  - Top-Right Corner: Dedicated circular **`✕`** button (`#vitalsPopupCloseBtn`, `40×40px` touch target, `aria-label="Close Live ESP Vitals"`).
- **Section 2 — Clean 2×2 Metric Cards (`#vitalsMetricsGrid`)**:
  - `grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px`.
  - Cards: **Heart Rate** (`#vitalBpmValue`), **Temperature** (`#vitalTempValue`), **SpO₂** (`#vitalSpo2Card` / `#vitalSpo2Value`, always visible in grid), **GPS Location** (`#vitalLocationValue` showing concise `Active` / `Fallback` / `Offline` + `#vitalLocationSource`).
  - Legacy `#vitalUserBadge` & `#vitalsGpsBadge` & `#vitalHumidityValue` remain present in DOM (visually tucked/non-cluttering) so HealthWatch scripts & unit tests have zero missing IDs.
- **Section 3 — Dedicated Device Sync / Pairing Action Row (`#vitalsPairingBar`)**:
  - Clean horizontal row showing connection summary (`#vitalsPairingMsg`) on the left and primary action button on the right (`#vitalsLoginPromptBtn` / `#vitalsSyncLinkBtn` / `#vitalsRefreshBtn` + `#vitalsUnlinkBtn`), expanding `#vitalsPairingControls` cleanly inline when pairing inputs are active.
- **Section 4 — Dedicated Display Mode Switch (`#vitalsDisplayModeSwitch`)**:
  - 2-option segmented control (`Compact Bar` `#vitalsModeCompactBtn` | `Pin on Screen` `#vitalsPinSliderBtn`).
- **Section 5 — Clean Secondary Footer Row (`#vitalsUtilityFooter`)**:
  - Evenly spaced subtle ghost buttons in one clean bottom row: **`Family Alert`** (`#vitalsFamilyToggleBtn`), **`Guide`** (`#vitalsGuideToggleBtn`), **`Rules & Log`** (`#vitalsRulesToggleBtn`), plus optional **`Ask AI`** (`#vitalsAskAiBtn`) when readings exist.

### 1.3 Pinned / Slider Strip (`data-vitals-mode="pinned_slider"`)
- Compact horizontal strip (`overflow: hidden` container + smooth horizontal scrollable metric strip `#vitalsPinnedMetricsStrip` or horizontal `.vitals-grid`, zero child overflow outside container).
- Top-right corner docked icons ONLY: **`⋮`** (`#vitalsSliderPopupBtn`) and **`✕`** (`#vitalsSliderCloseBtn`).

## 2. Service Worker Cache Sync
- Bump `CACHE_VERSION` from `'3.2.3'` to `'3.2.4'` in both `frontend/sw.js` and `frontend/service-worker.js` (keeping them byte-identical).
