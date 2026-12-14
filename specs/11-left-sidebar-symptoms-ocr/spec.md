# Feature Specification: Left Sidebar Symptoms Gallery & 100% Client-Side Smart Medical Report Reader

**Feature Branch:** `feat/left-sidebar-symptoms-smart-ocr`  
**Base Commit:** `origin/main` (`687f177`)  
**Ownership Boundary:** `frontend/js/symptoms_gallery.js`, `frontend/js/ocr_report.js`, Left Sidebar Symptoms Gallery & Report Upload UI hooks in `frontend/index.html`, `SHELL_ASSETS` + `CACHE_VERSION` patch bump in `frontend/sw.js` & `frontend/service-worker.js`, `specs/11-left-sidebar-symptoms-ocr/`, and `tests/test_symptoms_gallery_and_ocr.py`.  
**Strictly Excluded:** `backend/data/`, `api/data/`, `frontend/offline_qa_pack.json`, `services/qa_*`, `api/index.py`, `backend/app.py`, `health_monitor/`, and Live ESP Vitals CSS/markup.

---

## 1. Problem Statement
1. **Symptoms Gallery (`#galleryPanel`) is dated and unstructured:** It relies on unverified external Unsplash image URLs (`symptomDatabase`), mixes duplicate card layouts in `#galleryPanel`, lacks search/category filtering, lacks structured clinical guidance (what it feels like, common causes, red flags, immediate steps), and does not offer one-tap `Guided Check` (Loop Triage) or localized labels (`en` / `hi` / `as`).
2. **Medical Report OCR (`frontend/js/ocr_report.js`) accepts non-medical images:** Currently, uploading a school ID card, Aadhaar/PAN, invoice, meme, or blurry photo auto-submits raw extracted text straight to `/api/chat` after 400ms, causing the medical chatbot to hallucinate/attempt a medical interpretation of non-medical text.
3. **Zero-Server-Load Requirement:** Render hosts on a 512MB container. All image preprocessing, Tesseract.js v5 OCR, confidence filtering, medical-vs-non-medical gatekeeping, and lab-value extraction MUST run 100% client-side in the browser (`₹0` cost, `0` image bytes uploaded to Render, `0` new server endpoints).

---

## 2. Functional Requirements

### FR-1 — Structured Symptoms Gallery (`frontend/js/symptoms_gallery.js`)
- Provides a rich, curated clinical catalog of **28 distinct symptoms** (>= 24 required) across **6 clear categories**:
  1. **Emergency Red Flags (108)** (`emergency`): FAST Stroke Signs, Thunderclap Worst Headache, Stiff Neck + High Fever, Chest Pain / Pressure, Severe Breathing Difficulty, Fainting / Blackout.
  2. **Neurology & Brain** (`neurology`): Migraine / One-Sided Headache, Tension Headache, Vertigo / Room Spinning, Sudden Numbness or Tingling, Hand Tremor / Shaking, Seizure / Fits Warning, Sudden Confusion / Memory Fog, Bell's Palsy / Facial Weakness.
  3. **Fever & Infections** (`fever`): Viral Fever, Dengue Warning Signs, Chills & Shivering (Malaria/Infection), Persistent Cough & Cold.
  4. **Spine & Nerves** (`spine`): Sciatica / Leg Nerve Pain, Lower Back / Slipped Disc Pain, Neck Pain Radiating to Arm, Burning Feet (Neuropathy).
  5. **Everyday & General** (`general`): High/Low Blood Pressure Symptoms, Low Blood Sugar (Sweating/Shaking), Dizziness on Standing, Insomnia & Chronic Fatigue, Acidity / Severe Stomach Pain, Dehydration & Vomiting.
- Supports compact instant search (`Filter symptoms...`) and horizontally scrollable category filter pills (`All`, `Emergency`, `Neurology`, `Fever`, `Spine & Nerves`, `General`) with **zero horizontal page overflow** on `360×800` mobile viewports (`scrollWidth <= innerWidth`).
- Displays clean symptom cards with icon, title, color-coded severity badge (`Mild` / `Consult Doctor` / `Emergency`), and 1-line summary.
- Expanding/tapping a card smoothly reveals:
  - **What it feels like** (`feelsLike`)
  - **Common causes** (`commonCauses`)
  - **Red flags (Act fast if...)** (`redFlags`)
  - **Safe immediate steps** (`firstSteps`)
  - **`Ask AI`** button -> prefills `#userInput` with `chatPrompt`, submits cleanly, and closes gallery + left sidebar smoothly.
  - **`Guided Check`** button -> launches `window.LoopTriage` (if available) with `triageTrigger` and closes gallery + left sidebar smoothly.
- Respects active `window.NBLanguage` (`en` / `hi` / `as`, where `'auto'` maps UI chrome to `'en'`) and updates live on `nb:language-change`.
- Preserves compatibility with `#galleryPanel`, `#galleryGrid`, `toggleGallery()`, `closeGallery()`, and `toggleGalleryMobileSafe()`.

### FR-2 — 100% Client-Side 4-Stage Report & Image Reader (`frontend/js/ocr_report.js`, `window.NBReportReader`)
1. **Stage 1 — HTML5 Canvas Document Preprocessor (`preprocessImageForOCR(file)`):**
   - Decodes image safely with `URL.createObjectURL` and revokes the object URL immediately in `finally` to prevent mobile memory leaks.
   - Resizes proportionally on offscreen `<canvas>`: clamps max dimension to `1600px` for large camera photos and upscales tiny images (`< 1200px` wide) up to `1200px` wide.
   - Converts RGB to luminance grayscale (`0.299R + 0.587G + 0.114B`), applies percentile histogram contrast stretching, and applies adaptive/Otsu-blended contrast enhancement for sharp dark text on paper.
2. **Stage 2 — Confidence-Filtered Tesseract.js v5 OCR (`extractStructuredOCR(source, options)`):**
   - Uses client-side Tesseract.js v5 WASM with live progress states (`Preprocessing image...` → `Reading text...` → `Verifying medical report...`).
   - Filters garbled low-confidence junk words (`word.confidence < 45` unless matching a valid numeric/unit pattern such as `9.2`, `g/dL`, `148`, `mg/dL`, `%`, `/`) and computes real mean confidence across surviving tokens.
   - If meaningful characters `< 15` OR mean confidence `< 38%` (or surviving alphanumeric content is noisy gibberish), returns `status: 'unreadable'` with clear photo guidance.
3. **Stage 3 — Strict Medical Document Gatekeeper (`classifyMedicalDocument(ocrResult)`):**
   - Scores non-medical identity/commercial signals (school/college ID cards, Kendriya Vidyalaya, student, roll no, principal, Aadhaar/UIDAI, PAN, driving licence, voter ID, passport, boarding pass, tax invoice, GSTIN, MRP, etc.).
   - Scores clinical/medical signals (lab units like `mg/dL`, `g/dL`, `IU/L`, `uIU/mL`, `lakhs/cumm`, `mmHg`, `SpO2`, `reference range`, plus lab/imaging/Rx terms like `hemoglobin`, `cbc`, `hba1c`, `platelet`, `tsh`, `creatinine`, `mri`, `ct scan`, `eeg`, `prescription`, `rx`, `tablet`, `dr.`, `mbbs`, `pathology`, `laboratory`, `hospital`, etc.).
   - Enforces hard gate:
     - `unreadable` if `< 15` meaningful chars or confidence `< 38` or unreadable token ratio is too high.
     - `non_medical` if `nonMedicalHits >= 2 && medicalScore < 3`, OR if `medicalScore < 2` (random photos, book pages, memes, screenshots without clinical cues).
     - `valid_medical` otherwise.
   - **Hard Safety Rule:** `non_medical` and `unreadable` results MUST NEVER be sent to `/api/chat` or `/api/get-suggestions` and MUST NEVER generate a medical diagnosis. Instead, the modal displays a friendly rejection card (*"⚠️ Not a Medical Report or Prescription"* or *"📷 Image Unreadable"*), exact reason, collapsible *"See what was read"* preview, and **`Upload Another Image`** button.
4. **Stage 4 — Indian Lab Value & Prescription Parser (`parseClinicalEntities(text)`) & Verified Preview:**
   - Extracts structured entities with Indian reference ranges: Hemoglobin (`g/dL`), Fasting Blood Sugar (`mg/dL`), PP Blood Sugar (`mg/dL`), Random Blood Sugar (`mg/dL`), HbA1c (`%`), Platelets (`lakhs/cumm` or `/cumm`), WBC (`/cumm`), TSH (`uIU/mL`), Serum Creatinine (`mg/dL`), Total Cholesterol (`mg/dL`), Vitamin B12 (`pg/mL`), Vitamin D (`ng/mL`), Blood Pressure (`mmHg`), plus MRI/CT/EEG/Prescription findings.
   - Renders a Verified Medical Report Card with color-coded `Normal` / `Low` / `High` status pills, editable extracted text preview, educational disclaimer (*"Educational interpretation only — confirm with your doctor."*), and **`Ask NEUROBUDDYY AI to Explain`** button that sends ONLY a compact structured text summary (never raw image bytes).

### FR-3 — Offline PWA Service Worker Sync
- Add `'/js/symptoms_gallery.js'` to `SHELL_ASSETS` in both `frontend/sw.js` and `frontend/service-worker.js` and bump `CACHE_VERSION` identically (`'3.2.2'` → `'3.2.3'`).
