"""Verification tests for SpecKit Feature 08:
Mobile UX declutter, 3-state Live ESP Vitals, Unified Topbar Language Store,
and EN / HI / AS / Auto-detect Loop Triage + OfflineEngine localization.
"""

import os
import re
import subprocess
import unittest


ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INDEX_HTML_PATH = os.path.join(ROOT_DIR, "frontend", "index.html")
LOOP_TRIAGE_JS_PATH = os.path.join(ROOT_DIR, "frontend", "js", "loop_triage.js")
OFFLINE_ENGINE_JS_PATH = os.path.join(ROOT_DIR, "frontend", "offline_engine.js")
SW_JS_PATH = os.path.join(ROOT_DIR, "frontend", "sw.js")
SERVICE_WORKER_JS_PATH = os.path.join(ROOT_DIR, "frontend", "service-worker.js")


class MobileUxAndUnifiedLangTests(unittest.TestCase):
    def test_html_removes_bottom_bridge_bar_and_exposes_unified_top_menu_and_3state_vitals(self):
        with open(INDEX_HTML_PATH, "r", encoding="utf-8") as f:
            html = f.read()

        # Bottom Language Bridge bar completely removed
        self.assertNotIn('id="langPillsBar"', html)
        self.assertNotIn('id="pillLangAuto"', html)
        self.assertNotIn('id="detectedLangIndicator"', html)

        # Single top-right 4-option dropdown present
        for token in (
            'id="langMenuWrap"',
            'id="langMenuBtn"',
            'id="langMenuDropdown"',
            'data-lang-option="auto"',
            'data-lang-option="en"',
            'data-lang-option="as"',
            'data-lang-option="hi"',
            'id="chatToolbarBar"',
            'id="loopTriageStartBtn"',
        ):
            self.assertIn(token, html, f"Expected HTML token {token!r}")

        # 3-State Live ESP Vitals defaults cleanly to compact and includes controls
        for token in (
            'id="vitalsDashboard"',
            'data-vitals-mode="compact"',
            'id="vitalsMenuBtn"',
            'id="vitalsPinSliderBtn"',
            'id="vitalsPopupCloseBtn"',
            'id="vitalsSliderCloseBtn"',
            'id="vitalsPopupBackdrop"',
            'id="vitalsCompactGlance"',
        ):
            self.assertIn(token, html, f"Expected Vitals token {token!r}")

    def test_sw_version_bumped_and_synced(self):
        with open(SW_JS_PATH, "r", encoding="utf-8") as f:
            sw = f.read()
        with open(SERVICE_WORKER_JS_PATH, "r", encoding="utf-8") as f:
            sw2 = f.read()
        self.assertEqual(sw, sw2, "sw.js and service-worker.js must remain byte-identical")
        self.assertIn("CACHE_VERSION = '3.1.7'", sw)

    def test_node_unified_language_vitals_and_multilingual_loop_triage(self):
        js_script = rf"""
const fs = require('fs');
const vm = require('vm');
const assert = require('assert');

const html = fs.readFileSync({LOOP_TRIAGE_JS_PATH!r}.replace('js\\loop_triage.js', 'index.html').replace('js/loop_triage.js', 'index.html'), 'utf8');
const Triage = require({LOOP_TRIAGE_JS_PATH!r});
const OfflineEngine = require({OFFLINE_ENGINE_JS_PATH!r});

// 1) Assert Vitals 3-state transitions via extracted script + DOM harness
function makeEl(id, attrs = {{}}) {{
  const classes = new Set();
  return {{
    id,
    value: attrs.value || '',
    textContent: '',
    innerHTML: '',
    placeholder: '',
    style: {{ display: (id === 'vitalsDemoPanel' || id === 'vitalsFamilyPanel' || id === 'langMenuDropdown') ? 'none' : '' }},
    attrs: {{ ...(attrs.attrs || {{}}) }},
    classList: {{
      add: (c) => classes.add(c),
      remove: (c) => classes.delete(c),
      toggle: (c, f) => (f === undefined ? (classes.has(c) ? classes.delete(c) : classes.add(c)) : (f ? classes.add(c) : classes.delete(c))),
      contains: (c) => classes.has(c)
    }},
    setAttribute(k, v) {{ this.attrs[k] = String(v); }},
    getAttribute(k) {{ return this.attrs[k] ?? null; }},
    querySelectorAll() {{ return menuItems; }},
    contains() {{ return false; }},
    addEventListener() {{}}
  }};
}}

// Extract initUnifiedLanguageStore IIFE from index.html
const langMatch = html.match(/\(function initUnifiedLanguageStore\(\)\s*\{{[\s\S]*?\}}\)\(\);/);
assert(langMatch, 'initUnifiedLanguageStore block must exist in index.html');

// Extract HealthWatch IIFE from index.html (starts after <!-- Phase 4 HealthWatch script)
const hwIdx = html.lastIndexOf('VITALS_THRESHOLDS');
assert(hwIdx !== -1, 'HealthWatch script must exist');
const hwStart = html.lastIndexOf('(function', hwIdx);
const hwEnd = html.indexOf('</script>', hwIdx);
const hwCode = html.slice(hwStart, hwEnd);

const ls = {{}};
const els = {{}};
for (const id of [
  'langMenuWrap', 'langMenuBtn', 'langMenuBtnLabel', 'langMenuDropdown', 'langSelect', 'speechLangSelect', 'userInput',
  'vitalsDashboard', 'vitalsPopupBackdrop', 'vitalsCollapsibleBody', 'vitalsToggleBtn', 'vitalsDemoPanel', 'vitalsFamilyPanel',
  'vitalsPairingBar', 'vitalsPairingMsg', 'vitalsPairingControls', 'vitalsLoginPromptBtn', 'vitalsUnlinkBtn',
  'vitalsMetricsGrid', 'vitalsAskAiBtn', 'vitalUserBadge', 'vitalsStreamBadge', 'vitalsGpsBadge', 'vitalsAnalyzerBadge',
  'vitalBpmValue', 'vitalFingerStatus', 'vitalTempValue', 'vitalTempStatus', 'vitalSpo2Card', 'vitalSpo2Value',
  'vitalSpo2Status', 'vitalHumidityValue', 'vitalLocationValue', 'vitalLocationSource', 'vitalLocationMapLink',
  'vitalsCountdownBanner', 'vitalsCountdownText', 'vitalsDoctorAlertBanner', 'vitalsDoctorAlertText',
  'vitalsCallFamilyLink', 'vitalsCall108Link', 'vitalsOfflineSmsLink', 'vitalsBannerSosBtn', 'vitalsHistoryList',
  'vitalLastUpdated', 'vitalResetAlertBtn', 'vitalThresholdsInfo', 'vitalsCompactGlance', 'emergencyBtn',
  'familyContactEmailInput', 'familyContactPhoneInput', 'familyContactSavedMsg'
]) {{
  els[id] = makeEl(id, {{ attrs: id === 'vitalsDashboard' ? {{ 'data-vitals-mode': 'compact' }} : {{}} }});
}}
const menuItems = ['auto', 'en', 'as', 'hi'].map((m) => makeEl('', {{ attrs: {{ 'data-lang-option': m }} }}));

const emittedEvents = [];
class FakeCE {{ constructor(type, init) {{ this.type = type; this.detail = init && init.detail; }} }}
const fakeWindow = {{
  location: {{ hostname: '127.0.0.1', port: '5000', search: '' }},
  innerWidth: 360,
  addEventListener() {{}},
  dispatchEvent(ev) {{ emittedEvents.push(ev); return true; }},
  LC: {{ setLanguage(l) {{ fakeWindow.documentElementLang = l; }} }}
}};
fakeWindow.window = fakeWindow;

const ctx = {{
  window: fakeWindow,
  globalThis: fakeWindow,
  navigator: {{}},
  console: {{ log() {{}}, warn() {{}}, error() {{}} }},
  CustomEvent: FakeCE,
  URLSearchParams,
  AbortController,
  localStorage: {{
    getItem: (k) => (Object.prototype.hasOwnProperty.call(ls, k) ? ls[k] : null),
    setItem: (k, v) => {{ ls[k] = String(v); }},
    removeItem: (k) => {{ delete ls[k]; }}
  }},
  document: {{
    readyState: 'complete',
    documentElement: {{ lang: 'en' }},
    getElementById: (id) => els[id] || null,
    querySelectorAll: (sel) => (sel.includes('.lang-menu-item') ? menuItems : []),
    createElement: () => makeEl('dyn'),
    body: {{ appendChild() {{}} }},
    addEventListener() {{}}
  }},
  fetch: async () => ({{ ok: true, status: 200, json: async () => ({{}}) }}),
  setTimeout: () => 1,
  clearTimeout() {{}},
  setInterval: () => 1,
  clearInterval() {{}}
}};
vm.createContext(ctx);
vm.runInContext(langMatch[0], ctx);
vm.runInContext(hwCode, ctx);

// Assertion A: Vitals default mode = compact -> popup -> pinned_slider -> compact
assert.strictEqual(fakeWindow.getVitalsViewMode(), 'compact');
assert.strictEqual(els.vitalsDashboard.getAttribute('data-vitals-mode'), 'compact');
fakeWindow.openVitalsPopup();
assert.strictEqual(fakeWindow.getVitalsViewMode(), 'popup');
assert.strictEqual(els.vitalsDashboard.getAttribute('data-vitals-mode'), 'popup');
assert.strictEqual(els.vitalsPopupBackdrop.classList.contains('active'), true);
fakeWindow.pinVitalsSlider();
assert.strictEqual(fakeWindow.getVitalsViewMode(), 'pinned_slider');
assert.strictEqual(els.vitalsDashboard.getAttribute('data-vitals-mode'), 'pinned_slider');
fakeWindow.closeVitalsPanel();
assert.strictEqual(fakeWindow.getVitalsViewMode(), 'compact');
assert.strictEqual(els.vitalsDashboard.getAttribute('data-vitals-mode'), 'compact');
assert.strictEqual(els.vitalsPopupBackdrop.classList.contains('active'), false);

// Assertion B: Unified Language Store defaults to auto, UI stays English, supports 4 modes + nb:language-change
assert.strictEqual(fakeWindow.NBLanguage.getMode(), 'auto');
assert.strictEqual(fakeWindow.NBLanguage.getUiLang(), 'en');
assert.strictEqual(fakeWindow.NBLanguage.getApiSrcLang(), undefined);

fakeWindow.NBLanguage.setMode('as');
assert.strictEqual(fakeWindow.NBLanguage.getMode(), 'as');
assert.strictEqual(fakeWindow.NBLanguage.getUiLang(), 'as');
assert.strictEqual(ls['nb_unified_lang'], 'as');
assert(emittedEvents.some(e => e.type === 'nb:language-change' && e.detail.mode === 'as'));

fakeWindow.NBLanguage.setMode('hi');
assert.strictEqual(fakeWindow.NBLanguage.getMode(), 'hi');
assert.strictEqual(fakeWindow.NBLanguage.getUiLang(), 'hi');

fakeWindow.NBLanguage.setMode('auto');
assert.strictEqual(fakeWindow.NBLanguage.getUiLang(), 'en');

// Assertion C: Selecting Assamese ('as') produces Assamese across Turn 1, Turn 2, Turn 3 & 6h Re-Check
const fsmAs = Triage.createTriageFsm({{ lang: 'as', now: () => 1000000 }});
const asT1 = fsmAs.start('I have fever');
assert.strictEqual(asT1.lang, 'as');
assert(/[\u0980-\u09FF]/.test(asT1.question), 'Assamese Turn 1 question must contain Assamese script');
assert(asT1.chips.some(c => /[\u0980-\u09FF]/.test(c)), 'Assamese Turn 1 chips must contain Assamese script');

const asT2 = fsmAs.handleTurn(asT1.chips[1]);
assert.strictEqual(asT2.lang, 'as');
assert(/[\u0980-\u09FF]/.test(asT2.question), 'Assamese Turn 2 question must contain Assamese script');
assert(asT2.chips.some(c => /[\u0980-\u09FF]/.test(c)), 'Assamese Turn 2 chips must contain Assamese script');

const asT3 = fsmAs.handleTurn(asT2.chips[0]);
assert.strictEqual(asT3.state, Triage.STATES.DISPOSITION_READY);
assert.strictEqual(asT3.disposition, 'moderate');
assert(asT3.homeMonitoringSteps.some(s => /[\u0980-\u09FF]/.test(s)), 'Assamese Turn 3 steps must be in Assamese script');

// Assertion D: Selecting Hindi ('hi') produces Hindi across Turn 1, Turn 2, Turn 3 & 6h Re-Check
const fsmHi = Triage.createTriageFsm({{ lang: 'hi', now: () => 2000000 }});
const hiT1 = fsmHi.start('I have fever');
assert.strictEqual(hiT1.lang, 'hi');
assert(/[\u0900-\u097F]/.test(hiT1.question), 'Hindi Turn 1 question must contain Devanagari script');
assert(hiT1.chips.some(c => /[\u0900-\u097F]/.test(c)), 'Hindi Turn 1 chips must contain Devanagari script');

const hiT2 = fsmHi.handleTurn(hiT1.chips[1]);
assert.strictEqual(hiT2.lang, 'hi');
assert(/[\u0900-\u097F]/.test(hiT2.question), 'Hindi Turn 2 question must contain Devanagari script');
assert(hiT2.chips.some(c => /[\u0900-\u097F]/.test(c)), 'Hindi Turn 2 chips must contain Devanagari script');

const hiT3 = fsmHi.handleTurn(hiT2.chips[0]);
assert.strictEqual(hiT3.state, Triage.STATES.DISPOSITION_READY);
assert.strictEqual(hiT3.disposition, 'moderate');
assert(hiT3.homeMonitoringSteps.some(s => /[\u0900-\u097F]/.test(s)), 'Hindi Turn 3 steps must be in Devanagari script');

// Coordinator 6h Re-check localization test (AS + HI)
(async () => {{
  const storeMem = {{}};
  const coord = Triage.createConsultationCoordinator({{
    storage: {{
      getItem: (k) => storeMem[k] || null,
      setItem: (k, v) => {{ storeMem[k] = String(v); }},
      removeItem: (k) => delete storeMem[k]
    }},
    now: () => 3000000
  }});
  const rAs = coord.fastForwardOrSeedRecheckForDemo('জ্বৰ');
  const outAs = await coord.resolveRecheck(rAs.id, 'better', {{ lang: 'as' }});
  assert(/[\u0980-\u09FF]/.test(outAs.message), 'Assamese 6h Re-Check resolution must be in Assamese');

  const rHi = coord.fastForwardOrSeedRecheckForDemo('बुखार');
  const outHi = await coord.resolveRecheck(rHi.id, 'better', {{ lang: 'hi' }});
  assert(/[\u0900-\u097F]/.test(outHi.message), 'Hindi 6h Re-Check resolution must be in Hindi');

  // Assertion E: Auto mode detects "jor lagise" -> Assamese, "mujhe bukhar hai" -> Hindi, while UI stays English
  assert.strictEqual(fakeWindow.NBLanguage.getMode(), 'auto');
  assert.strictEqual(fakeWindow.NBLanguage.getUiLang(), 'en');

  const fsmAuto1 = Triage.createTriageFsm({{ lang: 'auto', now: () => 4000000 }});
  const autoAs = fsmAuto1.start('jor lagise');
  assert.strictEqual(autoAs.lang, 'as');
  assert(/[\u0980-\u09FF]/.test(autoAs.question), 'Auto-mode "jor lagise" must reply in Assamese');

  const fsmAuto2 = Triage.createTriageFsm({{ lang: 'auto', now: () => 5000000 }});
  const autoHi = fsmAuto2.start('mujhe bukhar hai');
  assert.strictEqual(autoHi.lang, 'hi');
  assert(/[\u0900-\u097F]/.test(autoHi.question), 'Auto-mode "mujhe bukhar hai" must reply in Hindi');

  // OfflineEngine multilingual greeting & fallback
  OfflineEngine.loadPack({{
    version: 'test',
    greetings: [],
    answers: ['Fever answer text'],
    questions: [['What helps with mild fever?', 0, 'General']]
  }});
  const offAs = OfflineEngine.answer('hi', 'as');
  assert.strictEqual(offAs.selected_lang, 'as');
  assert(/[\u0980-\u09FF]/.test(offAs.response));

  const offHi = OfflineEngine.answer('hi', 'hi');
  assert.strictEqual(offHi.selected_lang, 'hi');
  assert(/[\u0900-\u097F]/.test(offHi.response));

  console.log('MOBILE_UX_UNIFIED_LANG_NODE_OK');
}})().catch((e) => {{ console.error(e); process.exit(1); }});
"""
        proc = subprocess.run(
            ["node", "-e", js_script],
            cwd=ROOT_DIR,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        self.assertEqual(
            proc.returncode,
            0,
            f"Node verification failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}",
        )
        self.assertIn("MOBILE_UX_UNIFIED_LANG_NODE_OK", proc.stdout)


if __name__ == "__main__":
    unittest.main()
