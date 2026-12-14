# Task Breakdown: Left Sidebar Symptoms Gallery & Client-Side Smart OCR

- [x] **T01** Fetch `origin` and create clean branch `feat/left-sidebar-symptoms-smart-ocr` off `origin/main`.
- [x] **T02** Inspect existing left sidebar, `#galleryPanel`, `symptomDatabase`, `ocr_report.js`, `sw.js`, and `service-worker.js`.
- [x] **T03** Write SpecKit docs (`spec.md`, `plan.md`, `tasks.md`, `contracts.md`) in `specs/11-left-sidebar-symptoms-ocr/`.
- [x] **T04** Create `frontend/js/symptoms_gallery.js` with 28 structured clinical symptoms across 6 categories, search + scrollable category pills, accordion clinical cards, `Ask AI` & `Guided Check` hooks, and EN/HI/AS `NBLanguage` support.
- [x] **T05** Upgrade `frontend/js/ocr_report.js` with Canvas Otsu/contrast preprocessing, Tesseract.js v5 confidence filtering, strict `classifyMedicalDocument` gatekeeper (blocking school IDs/non-medical/unreadable images), Indian lab parser, and verified preview UI.
- [x] **T06** Update `#galleryPanel`, `#imageAnalysisModal`, symptom CSS, and script loading in `frontend/index.html` cleanly without touching Vitals/ESP or backend files.
- [x] **T07** Add `'/js/symptoms_gallery.js'` to `SHELL_ASSETS` and bump `CACHE_VERSION` to `'3.2.3'` identically in `frontend/sw.js` and `frontend/service-worker.js`.
- [x] **T08** Write `tests/test_symptoms_gallery_and_ocr.py` and run full `unittest` + `node --check` suites.
- [x] **T09** Run live Headless Chrome CDP E2E on mobile (`360×800`) and desktop (`1280×800`) with synthetic School ID PNG & Lab Report PNG verifying 0 image uploads, 0 console errors, 0 overflow.
- [x] **T10** Rebase onto `origin/main`, push to GitHub, and verify live Render endpoints (`/healthz`, `/js/symptoms_gallery.js`, `/js/ocr_report.js`).
