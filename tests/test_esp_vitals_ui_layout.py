"""Verification tests for SpecKit Feature 10: Beautified Live ESP Vitals UI & Strict Containment."""

from __future__ import annotations

import os
import subprocess
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
INDEX_HTML_PATH = ROOT_DIR / "frontend" / "index.html"
SW_JS_PATH = ROOT_DIR / "frontend" / "sw.js"
LEGACY_SW_JS_PATH = ROOT_DIR / "frontend" / "service-worker.js"


class EspVitalsUiLayoutTests(unittest.TestCase):
    def test_required_healthwatch_ids_and_5section_layout_present(self) -> None:
        html = INDEX_HTML_PATH.read_text(encoding="utf-8")

        required_tokens = [
            'id="vitalsDashboard"',
            'data-vitals-mode="compact"',
            'id="vitalsPopupBackdrop"',
            'id="vitalsCompactDot"',
            'id="vitalsDemoSecretTrigger"',
            'id="vitalsCompactGlance"',
            'id="vitalsMenuBtn"',
            'id="vitalsPopupCloseBtn"',
            'id="vitalsSliderPopupBtn"',
            'id="vitalsSliderCloseBtn"',
            'id="vitalsMetricsGrid"',
            'id="vitalBpmValue"',
            'id="vitalTempValue"',
            'id="vitalSpo2Card"',
            'id="vitalSpo2Value"',
            'id="vitalLocationValue"',
            'id="vitalsPairingBar"',
            'id="vitalsPairingControls"',
            'id="linkDeviceIdInput"',
            'id="linkPairingCodeInput"',
            'id="vitalsLoginPromptBtn"',
            'id="vitalsRefreshBtn"',
            'id="vitalsUnlinkBtn"',
            'id="vitalsDisplayModeSwitch"',
            'id="vitalsModeCompactBtn"',
            'id="vitalsPinSliderBtn"',
            'id="vitalsUtilityFooter"',
            'id="vitalsFamilyToggleBtn"',
            'id="vitalsGuideToggleBtn"',
            'id="vitalsRulesToggleBtn"',
            'id="vitalsAskAiBtn"',
            'id="vitalsFamilyPanel"',
            'id="vitalsGuidePanel"',
            'id="vitalsRulesLogPanel"',
            'id="vitalsDemoPanel"',
            'id="vitalsCountdownBanner"',
            'id="vitalsDoctorAlertBanner"',
        ]
        for token in required_tokens:
            self.assertIn(token, html, f"Missing required Vitals token: {token}")

        # Verify noisy legacy user/ID badge is tucked behind .vitals-legacy-hidden
        self.assertIn('class="vitals-legacy-hidden" id="vitalUserBadge"', html)
        # Verify 2x2 grid CSS and compact max-height CSS
        self.assertIn("grid-template-columns: repeat(2, minmax(0, 1fr))", html)
        self.assertIn("max-height: 44px", html)
        self.assertIn("max-width: 400px", html)

    def test_service_worker_version_3_2_4_synced_and_valid_js(self) -> None:
        sw_text = SW_JS_PATH.read_text(encoding="utf-8")
        legacy_sw_text = LEGACY_SW_JS_PATH.read_text(encoding="utf-8")
        self.assertEqual(sw_text, legacy_sw_text)
        self.assertRegex(sw_text, r"CACHE_VERSION = '3\.2\.(?:[4-9]|\d{2,})'")

        for rel_path in ["frontend/sw.js", "frontend/service-worker.js"]:
            res = subprocess.run(
                ["node", "--check", rel_path],
                cwd=str(ROOT_DIR),
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, f"node --check failed for {rel_path}: {res.stderr}")

    def test_node_vitals_ui_hooks_2x2_cards_compact_glance_and_escape_close(self) -> None:
        js_harness = rf"""
const fs = require('fs');
const vm = require('vm');
const assert = require('assert');

const html = fs.readFileSync({str(INDEX_HTML_PATH)!r}, 'utf8');

// Validate all classic inline script blocks compile cleanly
const rx = /<script(?![^>]*src=)(?![^>]*type=['"]module['"])[^>]*>([\s\S]*?)<\/script>/gi;
let match, blockIdx = 0;
while ((match = rx.exec(html)) !== null) {{
  blockIdx++;
  new vm.Script(match[1], {{ filename: 'inline-' + blockIdx + '.js' }});
}}
assert(blockIdx >= 10, 'Expected inline scripts in index.html');

// Extract HealthWatch IIFE and test UI state transitions
const hwIdx = html.lastIndexOf('VITALS_THRESHOLDS');
const hwStart = html.lastIndexOf('(function', hwIdx);
const hwEnd = html.indexOf('</script>', hwIdx);
const hwCode = html.slice(hwStart, hwEnd);

function makeEl(id, attrs = {{}}) {{
  const classes = new Set();
  return {{
    id,
    value: '',
    textContent: '',
    innerHTML: '',
    style: {{ display: (id === 'vitalsDemoPanel' || id === 'vitalsFamilyPanel') ? 'none' : '' }},
    attrs: {{ ...attrs }},
    classList: {{
      add: (c) => classes.add(c),
      remove: (c) => classes.delete(c),
      toggle: (c, f) => (f === undefined ? (classes.has(c) ? classes.delete(c) : classes.add(c)) : (f ? classes.add(c) : classes.delete(c))),
      contains: (c) => classes.has(c)
    }},
    setAttribute(k, v) {{ this.attrs[k] = String(v); }},
    getAttribute(k) {{ return this.attrs[k] ?? null; }},
    addEventListener() {{}}
  }};
}}

const els = {{}};
for (const id of [
  'vitalsDashboard', 'vitalsPopupBackdrop', 'vitalsCollapsibleBody', 'vitalsToggleBtn',
  'vitalsCompactDot', 'vitalsCompactGlance', 'vitalsModeCompactBtn', 'vitalsPinSliderBtn',
  'vitalsDemoPanel', 'vitalsDemoBadge', 'vitalsDemoStopBtn', 'vitalsDemoStatus',
  'vitalsFamilyPanel', 'familyContactEmailInput', 'familyContactPhoneInput', 'familyContactSavedMsg',
  'vitalsPairingBar', 'vitalsPairingMsg', 'vitalsPairingControls', 'vitalsLoginPromptBtn', 'vitalsRefreshBtn', 'vitalsUnlinkBtn',
  'vitalsMetricsGrid', 'vitalsAskAiBtn', 'vitalUserBadge', 'vitalsStreamBadge', 'vitalsGpsBadge', 'vitalsAnalyzerBadge',
  'vitalBpmValue', 'vitalFingerStatus', 'vitalTempValue', 'vitalTempStatus', 'vitalSpo2Card', 'vitalSpo2Value',
  'vitalSpo2Status', 'vitalHumidityValue', 'vitalHumidityStatus', 'vitalLocationValue', 'vitalLocationSource', 'vitalLocationMapLink',
  'vitalsCountdownBanner', 'vitalsCountdownText', 'vitalsDoctorAlertBanner', 'vitalsDoctorAlertText',
  'vitalsCallFamilyLink', 'vitalsCall108Link', 'vitalsOfflineSmsLink', 'vitalsBannerSosBtn', 'vitalsHistoryList',
  'vitalLastUpdated', 'vitalResetAlertBtn', 'vitalThresholdsInfo', 'emergencyBtn', 'userInput'
]) {{
  els[id] = makeEl(id, id === 'vitalsDashboard' ? {{ 'data-vitals-mode': 'compact' }} : {{}});
}}

const docListeners = {{}};
const ls = {{}};
const fw = {{
  location: {{ hostname: '127.0.0.1', port: '5000', search: '' }},
  addEventListener() {{}},
  dispatchEvent() {{ return true; }}
}};
fw.window = fw;

const ctx = {{
  window: fw,
  globalThis: fw,
  navigator: {{ onLine: true }},
  console: {{ log() {{}}, warn() {{}}, error() {{}} }},
  CustomEvent: class {{ constructor(t, i) {{ this.type = t; this.detail = i && i.detail; }} }},
  URLSearchParams,
  AbortController,
  localStorage: {{
    getItem: (k) => (Object.prototype.hasOwnProperty.call(ls, k) ? ls[k] : null),
    setItem: (k, v) => {{ ls[k] = String(v); }},
    removeItem: (k) => {{ delete ls[k]; }}
  }},
  document: {{
    readyState: 'complete',
    getElementById: (id) => els[id] || null,
    createElement: () => makeEl('dyn'),
    body: {{ appendChild() {{}} }},
    addEventListener: (t, fn) => {{ (docListeners[t] = docListeners[t] || []).push(fn); }}
  }},
  fetch: async () => ({{ ok: true, status: 200, json: async () => ({{}}) }}),
  setTimeout: () => 1,
  clearTimeout() {{}},
  setInterval: () => 1,
  clearInterval() {{}}
}};
vm.createContext(ctx);
vm.runInContext(hwCode, ctx);

// 1. All 4 cards stay visible even before linking; compact shows Not Linked
assert.strictEqual(els.vitalsMetricsGrid.style.display, 'grid');
assert.strictEqual(els.vitalsCompactGlance.textContent, 'Not Linked');
assert.strictEqual(els.vitalLocationValue.textContent, 'Fallback');

// 2. Inject live packet -> SpO2 card visible, Temperature concise, GPS concise, compact live readout
fw.nbInjectSimulatedVitals({{ seq: 1, tempF: 98.4, bpm: 76, spo2: 98, finger: true, gpsFix: true, lat: 26.1445, lng: 91.7362 }});
assert.strictEqual(els.vitalBpmValue.textContent, '76 BPM');
assert.strictEqual(els.vitalTempValue.textContent, '98.4°F');
assert.strictEqual(els.vitalSpo2Card.style.display, 'flex');
assert.strictEqual(els.vitalSpo2Value.textContent, '98%');
assert.strictEqual(els.vitalLocationValue.textContent, 'Active');
assert.strictEqual(els.vitalsCompactGlance.textContent, '76 BPM · 98.4°F');
assert(els.vitalsCompactDot.className.includes('vitals-dot-live'));

// 3. Mode switching & Escape key close
fw.openVitalsPopup();
assert.strictEqual(fw.getVitalsViewMode(), 'popup');
assert.strictEqual(els.vitalsModeCompactBtn.classList.contains('active'), true);
fw.pinVitalsSlider();
assert.strictEqual(fw.getVitalsViewMode(), 'pinned_slider');
assert.strictEqual(els.vitalsPinSliderBtn.classList.contains('active'), true);
fw.openVitalsPopup();
for (const fn of (docListeners.keydown || [])) fn({{ key: 'Escape' }});
assert.strictEqual(fw.getVitalsViewMode(), 'compact');
"""
        proc = subprocess.run(
            ["node", "-e", js_harness],
            cwd=str(ROOT_DIR),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
