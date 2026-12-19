"""Verification tests for SpecKit Feature 11:
Left Sidebar Symptoms Gallery (frontend/js/symptoms_gallery.js)
and 100% Client-Side Smart Medical Report Reader & Gatekeeper (frontend/js/ocr_report.js).
"""

import os
import subprocess
import sys
import unittest

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

import api.index as api_module

SYMPTOMS_JS = os.path.join(ROOT_DIR, "frontend", "js", "symptoms_gallery.js")
OCR_JS = os.path.join(ROOT_DIR, "frontend", "js", "ocr_report.js")
INDEX_HTML = os.path.join(ROOT_DIR, "frontend", "index.html")
SW_JS = os.path.join(ROOT_DIR, "frontend", "sw.js")
SERVICE_WORKER_JS = os.path.join(ROOT_DIR, "frontend", "service-worker.js")


class SymptomsGalleryAndOcrUnitTests(unittest.TestCase):
    def test_node_symptoms_gallery_catalog_and_filtering(self):
        js = rf"""
const assert = require('assert');
const SG = require({SYMPTOMS_JS!r});

const catalog = SG.getCatalog();
assert(Array.isArray(catalog) && catalog.length >= 24, `Expected >= 24 symptoms, got ${{catalog.length}}`);

const cats = SG.getCategories('en');
assert.strictEqual(cats.length, 6, 'Expected 6 category pills including All');

const seenIds = new Set();
const validSeverities = new Set(['mild', 'moderate', 'emergency']);
const validCategories = new Set(['emergency', 'neurology', 'fever', 'spine', 'general']);

for (const item of catalog) {{
  assert(item.id && !seenIds.has(item.id), `Duplicate or missing id: ${{item.id}}`);
  seenIds.add(item.id);
  for (const field of ['title', 'category', 'severity', 'icon', 'summary', 'feelsLike', 'chatPrompt', 'triageTrigger']) {{
    assert(typeof item[field] === 'string' && item[field].trim().length > 0, `Empty ${{field}} on ${{item.id}}`);
  }}
  assert(validSeverities.has(item.severity), `Invalid severity on ${{item.id}}: ${{item.severity}}`);
  assert(validCategories.has(item.category), `Invalid category on ${{item.id}}: ${{item.category}}`);
  for (const arrField of ['commonCauses', 'redFlags', 'firstSteps']) {{
    assert(Array.isArray(item[arrField]) && item[arrField].length >= 1, `Empty array ${{arrField}} on ${{item.id}}`);
  }}
}}

for (const c of ['emergency', 'neurology', 'fever', 'spine', 'general']) {{
  const items = SG.filterSymptoms('', c);
  assert(items.length >= 4, `Category ${{c}} should have >= 4 symptoms, got ${{items.length}}`);
}}

const sciatica = SG.filterSymptoms('sciatica', 'all');
assert(sciatica.some(s => s.id === 'sciatica-leg-nerve-pain'), 'Search should find sciatica');

const hi = SG.getUiStrings('hi');
const as = SG.getUiStrings('as');
assert(/[\u0900-\u097F]/.test(hi.askAi), 'Hindi Ask AI label must be localized');
assert(/[\u0980-\u09FF]/.test(as.askAi), 'Assamese Ask AI label must be localized');

console.log('SYMPTOMS_GALLERY_NODE_OK');
"""
        proc = subprocess.run(["node", "-e", js], capture_output=True, text=True, encoding="utf-8", check=False)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("SYMPTOMS_GALLERY_NODE_OK", proc.stdout)

    def test_node_ocr_gatekeeper_and_clinical_parser(self):
        js = rf"""
const assert = require('assert');
const OCR = require({OCR_JS!r});

// 1) School ID Card -> MUST be rejected as non_medical
const schoolId = OCR.classifyMedicalDocument({{
  text: 'KENDRIYA VIDYALAYA STUDENT IDENTITY CARD Name: Aarav Das Class: XI Section: A Roll No: 5 Principal Signature Academic Session 2026',
  confidence: 88
}});
assert.strictEqual(schoolId.status, 'non_medical', 'School ID must classify as non_medical');
assert.strictEqual(schoolId.cleanSummary, '', 'non_medical must have empty cleanSummary');
assert.strictEqual(schoolId.parsedLabs.length, 0, 'non_medical must have no parsedLabs');

// 2) Aadhaar / Invoice -> MUST be rejected as non_medical
const invoice = OCR.classifyMedicalDocument({{
  text: 'TAX INVOICE GSTIN 18AABCU9603R1ZM Subtotal Rs 450 MRP 500 Thank you for shopping',
  confidence: 90
}});
assert.strictEqual(invoice.status, 'non_medical');

// 3) Random scenery / text with zero medical signals -> MUST be rejected as non_medical
const randomText = OCR.classifyMedicalDocument({{
  text: 'The sunset over the Brahmaputra river looked golden and peaceful this evening.',
  confidence: 85
}});
assert.strictEqual(randomText.status, 'non_medical');

// 4) Blurry / Garbled OCR -> MUST be rejected as unreadable
const garbled = OCR.classifyMedicalDocument({{
  text: 'x8# k@ q! 1a',
  confidence: 70
}});
assert.strictEqual(garbled.status, 'unreadable');
assert.strictEqual(garbled.cleanSummary, '');

const lowConf = OCR.classifyMedicalDocument({{
  text: 'Hemoglobin 9.2 g/dL Pathology Lab',
  confidence: 28
}});
assert.strictEqual(lowConf.status, 'unreadable');

// 5) Valid Indian CBC + Diabetes Lab Report -> valid_medical + accurate lab parsing
const labText = `PATHOLOGY LABORATORY
Patient Name: Ramesh Kumar
Hemoglobin 9.2 g/dL Reference Range 13-17
HbA1c 7.9 %
Fasting Glucose 148 mg/dL
Platelet Count 1.8 lakhs/cumm
Blood Pressure: 144/92 mmHg`;
const validLab = OCR.classifyMedicalDocument({{ text: labText, confidence: 86 }});
assert.strictEqual(validLab.status, 'valid_medical', 'Valid Indian lab report must pass');

const byKey = Object.fromEntries(validLab.parsedLabs.map(l => [l.key, l]));
assert(byKey.hemoglobin && byKey.hemoglobin.value === 9.2 && byKey.hemoglobin.flag === 'Low', 'Hemoglobin 9.2 must be Low');
assert(byKey.hba1c && byKey.hba1c.value === 7.9 && byKey.hba1c.flag === 'High', 'HbA1c 7.9 must be High');
assert(byKey.fbs && byKey.fbs.value === 148 && byKey.fbs.flag === 'High', 'FBS 148 must be High');
assert(byKey.platelets && byKey.platelets.value === 1.8 && byKey.platelets.flag === 'Normal', 'Platelets 1.8 lakhs must be Normal');
assert(byKey.bp && byKey.bp.flag === 'High', 'BP 144/92 must be High');
assert(validLab.cleanSummary.includes('Hemoglobin: 9.2 g/dL (Low)'));

// 6) Valid Neurology MRI Impression & Prescription -> valid_medical
const mriReport = OCR.classifyMedicalDocument({{
  text: 'RADIOLOGY MRI BRAIN REPORT\nFindings: Mild chronic small vessel ischemic changes.\nImpression: No acute infarct or hemorrhage seen.',
  confidence: 84
}});
assert.strictEqual(mriReport.status, 'valid_medical');
assert(mriReport.findings.length >= 1);

const rxReport = OCR.classifyMedicalDocument({{
  text: 'Dr. A. Baruah MBBS, MD (Neurology)\nOPD Prescription\nRx Tab. Levetiracetam 500 mg BD\nDiagnosis: Focal epilepsy follow up',
  confidence: 82
}});
assert.strictEqual(rxReport.status, 'valid_medical');

// 7) Word-level confidence filter strips low-confidence junk tokens
const filtered = OCR.filterOCRWords({{
  text: 'junk Hemoglobin 9.2 g/dL zzz',
  words: [
    {{ text: 'x@#', confidence: 18 }},
    {{ text: 'Hemoglobin', confidence: 88 }},
    {{ text: '9.2', confidence: 35 }},
    {{ text: 'g/dL', confidence: 82 }},
    {{ text: 'q!z', confidence: 15 }}
  ]
}});
assert(!filtered.text.includes('x@#'), 'Low-confidence junk should be stripped');
assert(filtered.text.includes('Hemoglobin') && filtered.text.includes('9.2'), 'Medical numeric token should survive');

console.log('OCR_GATEKEEPER_NODE_OK');
"""
        proc = subprocess.run(["node", "-e", js], capture_output=True, text=True, encoding="utf-8", check=False)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("OCR_GATEKEEPER_NODE_OK", proc.stdout)

    def test_analyse_extracted_text_blocks_non_medical_before_fetch(self):
        js = rf"""
const assert = require('assert');
let fetchCalled = false;
global.fetch = () => {{ fetchCalled = true; throw new Error('fetch must not be called for non-medical input'); }};
const elements = {{
  ocrExtractedText: {{ value: 'KENDRIYA VIDYALAYA STUDENT ID CARD Roll No: 12 Class: X Principal' }},
  ocrGateResultCard: {{ style: {{ display: 'none' }}, innerHTML: '' }},
  ocrTextWrap: {{ style: {{ display: 'block' }} }},
  analyseReportBtn: {{ style: {{ display: 'block' }}, textContent: '' }}
}};
global.document = {{
  getElementById: (id) => elements[id] || null
}};
const OCR = require({OCR_JS!r});
(async () => {{
  const res = await OCR.analyseExtractedText();
  assert.strictEqual(res.blocked, true);
  assert.strictEqual(res.status, 'non_medical');
  assert.strictEqual(fetchCalled, false, 'Backend /api/chat must NEVER be called for School ID text');
  assert(elements.ocrGateResultCard.innerHTML.includes('Not a Medical Report'), 'Rejection card must render');
  console.log('OCR_FETCH_GUARD_OK');
}})().catch(err => {{ console.error(err); process.exit(1); }});
"""
        proc = subprocess.run(["node", "-e", js], capture_output=True, text=True, encoding="utf-8", check=False)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("OCR_FETCH_GUARD_OK", proc.stdout)

    def test_html_sw_and_flask_static_assets_synced(self):
        with open(INDEX_HTML, "r", encoding="utf-8") as f:
            html = f.read()
        with open(SW_JS, "r", encoding="utf-8") as f:
            sw = f.read()
        with open(SERVICE_WORKER_JS, "r", encoding="utf-8") as f:
            sw2 = f.read()

        self.assertEqual(sw, sw2, "sw.js and service-worker.js must remain byte-identical")
        self.assertRegex(sw, r"CACHE_VERSION = '3\.2\.\d+'")
        self.assertIn("CACHE_VERSION = '3.2.10'", sw)
        self.assertIn("'/js/symptoms_gallery.js'", sw)
        self.assertIn('/js/symptoms_gallery.js', html)
        self.assertIn('id="ocrGateResultCard"', html)
        self.assertIn('id="sidebarScanReportBtn"', html)
        self.assertNotIn("images.unsplash.com", html)

        client = api_module.app.test_client()
        for path in ("/js/symptoms_gallery.js", "/js/ocr_report.js"):
            r = client.get(path)
            self.assertEqual(r.status_code, 200, f"Expected 200 for {path}")
            r.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
