# Specification: Beautify Live ESP Vitals UI (`10-beautify-esp-vitals-ui`)

Feature ID: `10-beautify-esp-vitals-ui`  
Status: `Merge-Ready (Verified)`  
Branch: `feat/beautify-esp-vitals-ui`  
Project: `NEUROBUDDYY.AI`

## 1. Problem Statement
The current Live ESP Vitals dashboard suffers from visual clutter, horizontal box overflow on 360px mobile screens, raw internal metadata leaks (`ID: auN1dkHL`, `unknownface1111 (Age: --)`), and scattered header controls where `✕ Close`, `📌 Pin / Slider`, `Family`, `Guide`, and `Rules & Log` wrap unpredictably.

## 2. UX & Geometric Constraints (Non-Negotiable)
1. **Zero Box Overflow (Strict Containment)**:
   - Every visible label, badge, metric value, input, and button inside the **Compact Bar**, the **Pinned / Slider Strip**, and the **Three-Dots (`⋮`) Popup Modal** MUST remain strictly inside its parent container boundaries (`child.left >= parent.left - 1`, `child.right <= parent.right + 1`, `scrollWidth <= clientWidth`) at both `360×800` mobile and `1280×800` desktop viewports.
   - `document.documentElement.scrollWidth <= window.innerWidth` across all 3 vitals modes.
2. **Minimal, Human-Readable Information Hierarchy (Apple Health / Material 3)**:
   - Strip raw user IDs (`ID: ...`), `(Age: --)`, redundant pill stacks, and overlapping status chips from visible cards/headers.
   - Show 4 clean scannable cards (`Heart Rate`, `Temperature`, `SpO₂`, `GPS Location`) in a uniform `2×2` grid (`repeat(2, minmax(0, 1fr))`) inside the popup.
3. **Standard Dedicated Control Placement**:
   - **Close Button (`✕`)** MUST live strictly in the **top-right corner** of the popup header (`#vitalsPopupCloseBtn`) and top-right of the pinned strip (`#vitalsSliderCloseBtn`) — never mixed inside utility or tab rows.
   - **Sync / Link Watch Button** MUST sit in its own dedicated Device Connection action row (`#vitalsDeviceSyncRow`) — never scattered between unrelated tabs.
   - **Display Mode Switch** (`Compact Bar` | `Pin on Screen`) MUST be a dedicated 2-option segmented toggle row (`#vitalsDisplayModeSwitch`) — separate from secondary footer utilities (`Family Alert`, `Guide`, `Rules & Log`).

## 3. Preserved Functional Contracts
All existing HealthWatch NEWS2 anomaly detection, 3-sample median + 2-reading debounce + 5-min cooldown, ESP8266 live polling, Firebase device claiming/sync, `?demo=1`, hidden 5-tap secret trigger (`#vitalsDemoSecretTrigger`), Family alert settings, Guide, and Rules & Log remain 100% functional without regressions.
