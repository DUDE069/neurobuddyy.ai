# Implementation Plan: Left Sidebar Symptoms Gallery & 100% Client-Side Smart OCR

## Phase 1 — Reconnaissance & SpecKit Specification
1. Inspect existing `#galleryPanel`, `#sidebar`, `symptomDatabase`, `NBLanguage`, `LoopTriage`, `imageAnalysisModal`, `ocr_report.js`, `sw.js`, and `service-worker.js`.
2. Author `specs/11-left-sidebar-symptoms-ocr/{spec.md, plan.md, tasks.md, contracts.md}`.

## Phase 2 — Modular Symptoms Gallery (`frontend/js/symptoms_gallery.js`)
1. Create UMD module `frontend/js/symptoms_gallery.js` with 28 structured clinical entries across 6 categories (`emergency`, `neurology`, `fever`, `spine`, `general`) + `'all'` filter.
2. Render responsive mobile-first UI inside `#galleryContent` / `#galleryGrid`:
   - Compact sticky header with title, upload report shortcut, close button, search box (`Filter symptoms...`), and horizontally scrollable pill bar (`overflow-x: auto`, zero document overflow).
   - Color-coded severity badges (`Mild`, `Consult Doctor`, `Emergency`) and smooth accordion card details (`What it feels like`, `Common causes`, `Red flags`, `Safe immediate steps`).
   - Action buttons (`Ask AI`, `Guided Check`) that close `#galleryPanel`, mobile overlay, and `#sidebar`, then either submit the clean prompt or invoke `window.LoopTriage`.
3. Subscribe to `nb:language-change` for EN / HI / AS category & button labels while keeping `'auto'` UI in English.

## Phase 3 — 100% Client-Side Smart OCR & Gatekeeper (`frontend/js/ocr_report.js`)
1. Implement `preprocessImageForOCR(file)` using offscreen HTML5 `<canvas>` (luminance grayscale, percentile contrast stretch, Otsu-blended enhancement, dimension clamping `<= 1600px` / tiny upscale `1200px`, object URL revocation).
2. Implement `filterOCRWords` and `extractStructuredOCR` using Tesseract.js v5 with live progress steps (`Preprocessing image...`, `Reading text...`, `Verifying medical report...`) and token confidence filtering (`< 45` dropped unless numeric/unit token).
3. Implement `classifyMedicalDocument(ocrResult)` with non-medical ID/invoice/school detector and clinical/lab/Rx/imaging scorer; enforce `non_medical` and `unreadable` blocks before any chat/AI request.
4. Implement `parseClinicalEntities(text)` for Indian pathology lab values & reference ranges + imaging/Rx findings; render Verified Medical Report Card with `Normal` / `Low` / `High` pills, editable text review, educational disclaimer, and explicit **`Ask NEUROBUDDYY AI to Explain`** button.
5. Update `#imageAnalysisModal` in `frontend/index.html` with clean result containers for rejected/unreadable states, parsed lab pills, and verified preview while preserving `imgPreview`, `ocrStatus`, `ocrTextWrap`, `ocrExtractedText`, and `analyseReportBtn`.

## Phase 4 — Service Worker & Autonomous Verification
1. Include `<script src="/js/symptoms_gallery.js"></script>` in `frontend/index.html` and add `'/js/symptoms_gallery.js'` to `SHELL_ASSETS` with `CACHE_VERSION = '3.2.3'` in `frontend/sw.js` and `frontend/service-worker.js`.
2. Write `tests/test_symptoms_gallery_and_ocr.py` covering catalog completeness, `classifyMedicalDocument` (School ID card -> `non_medical`, blurry gibberish -> `unreadable`, Indian CBC+HbA1c -> `valid_medical`, MRI/Rx -> `valid_medical`), and `parseClinicalEntities`.
3. Run all Python unit tests (`test*.py`, `tests/test*.py`), `node --check`, and live Headless Chrome CDP E2E at `360×800` and `1280×800` using real generated PNGs (School ID card PNG + Lab Report PNG) with network interception verifying zero image uploads to Render and zero JS/network errors.
4. Rebase onto `origin/main`, push to GitHub, and verify live Render endpoints (`/healthz`, `/js/symptoms_gallery.js`, `/js/ocr_report.js`).
