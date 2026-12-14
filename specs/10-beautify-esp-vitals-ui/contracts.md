# UI & DOM Contracts: `10-beautify-esp-vitals-ui`

## 1. Preserved DOM IDs & Hooks (Zero Regressions)
- Container & modes: `#vitalsDashboard[data-vitals-mode="compact|popup|pinned_slider"]`, `#vitalsPopupBackdrop`, `#vitalsCollapsibleBody`
- Compact controls: `#vitalsDemoSecretTrigger` (5-tap secret trigger), `#vitalsCompactGlance`, `#vitalsMenuBtn` (`⋮`)
- Popup controls: `#vitalsPopupCloseBtn` (`✕` top-right), `#vitalsPinSliderBtn` (`Pin on Screen`), `#vitalsModeCompactBtn` (`Compact Bar`)
- Pinned strip controls: `#vitalsSliderPopupBtn` (`⋮`), `#vitalsSliderCloseBtn` (`✕`)
- Metric elements: `#vitalsMetricsGrid`, `#vitalBpmValue`, `#vitalFingerStatus`, `#vitalTempValue`, `#vitalTempStatus`, `#vitalSpo2Card`, `#vitalSpo2Value`, `#vitalSpo2Status`, `#vitalLocationValue`, `#vitalLocationSource`, `#vitalLocationMapLink`, `#vitalHumidityValue`
- Pairing & actions: `#vitalsPairingBar`, `#vitalsPairingMsg`, `#vitalsPairingControls`, `#linkDeviceIdInput`, `#linkPairingCodeInput`, `#vitalsLoginPromptBtn`, `#vitalsRefreshBtn`, `#vitalsUnlinkBtn`, `#vitalsAskAiBtn`
- Secondary utilities & alerts: `#vitalsFamilyToggleBtn`, `#vitalsFamilyPanel`, `#vitalsGuideToggleBtn`, `#vitalsGuidePanel`, `#vitalsRulesToggleBtn`, `#vitalsRulesLogPanel`, `#vitalsDemoPanel`, `#vitalsCountdownBanner`, `#vitalsDoctorAlertBanner`
- Global JS API: `getVitalsViewMode()`, `setVitalsViewMode()`, `openVitalsPopup()`, `pinVitalsSlider()`, `closeVitalsPanel()`, `registerDemoSecretTap()`, `startVitalsDemo()`, `stopVitalsDemo()`, `nbInjectSimulatedVitals()`

## 2. Geometric Invariants (Verified via `getBoundingClientRect()` at `360×800` and `1280×800`)
- **Compact Bar**: `bar.height <= 52px`, `bar.scrollWidth <= bar.clientWidth`, all visible children satisfy `child.left >= bar.left - 1 && child.right <= bar.right + 1`.
- **Popup Modal**: `popup.width <= 400px`, `popup.scrollWidth <= popup.clientWidth`, all visible children satisfy `child.left >= popup.left - 1 && child.right <= popup.right + 1`.
- **Top-Right Close Button**: `#vitalsPopupCloseBtn` center lies in the top-right quadrant of `#vitalsDashboard` (`closeRect.left >= popupRect.left + popupRect.width * 0.65` and `closeRect.top <= popupRect.top + 64`).
- **Pinned Strip**: `strip.scrollWidth <= strip.clientWidth`, `#vitalsSliderCloseBtn` center lies in the top-right quadrant (`closeRect.left >= stripRect.left + stripRect.width * 0.65`).
- **Page Horizontal Overflow**: `document.documentElement.scrollWidth <= window.innerWidth` in all modes.
