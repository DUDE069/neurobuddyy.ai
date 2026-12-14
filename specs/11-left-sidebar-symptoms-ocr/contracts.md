# Contracts & Public Interfaces (`11-left-sidebar-symptoms-ocr`)

## 1. Symptoms Gallery Module (`frontend/js/symptoms_gallery.js`)

### UMD & Global API (`window.NBSymptomsGallery`)
- Exports via UMD (`module.exports` in Node, `window.NBSymptomsGallery` in browser).
- **Schema per entry in `SYMPTOMS_CATALOG` (28 items across 6 categories):**
  ```ts
  interface SymptomEntry {
    id: string;
    title: string;
    category: 'emergency' | 'neurology' | 'fever' | 'spine' | 'general';
    severity: 'mild' | 'moderate' | 'emergency';
    icon: string;
    summary: string;
    feelsLike: string;
    commonCauses: string[];
    redFlags: string[];
    firstSteps: string[];
    chatPrompt: string;
    triageTrigger: string;
  }
  ```
- **Categories (`CATEGORIES`):**
  - `'all'`, `'emergency'`, `'neurology'`, `'fever'`, `'spine'`, `'general'`
- **Public Methods:**
  - `getCatalog() -> SymptomEntry[]`
  - `getCategories() -> Array<{ id, icon, label }>`
  - `filterSymptoms(query?: string, category?: string) -> SymptomEntry[]`
  - `getUiStrings(lang?: 'en' | 'hi' | 'as') -> LocalizedLabels`
  - `render(containerEl?: HTMLElement)`
  - `askAI(symptomId: string)` -> fills `#userInput`, triggers `window.sendMessage()`, closes gallery & sidebar.
  - `startGuidedCheck(symptomId: string)` -> closes gallery & sidebar, calls `window.LoopTriage.onChatSubmit` or `startManualTriage`.
- **Backward Compatibility Globals:**
  - `window.toggleGallery()`, `window.closeGallery()`, `window.toggleGalleryMobileSafe()`, `window.showImageInfo(title, desc)` preserved cleanly without breaking existing desktop/mobile panel controls.

---

## 2. Client-Side Medical Report Reader (`frontend/js/ocr_report.js`)

### Global API (`window.NBReportReader` + UMD `module.exports`)
- **Zero-Backend-Image Guarantee:** Never posts image blobs, base64 URLs, or `FormData` to any backend endpoint. All image processing occurs inside browser Canvas + Tesseract.js v5 WASM.
- **Stage 1 — `preprocessImageForOCR(file, options?)`:**
  - Accepts `File | Blob`.
  - Normalizes dimensions (clamps max side to `1600px`; upscales width `< 1200px` up to `1200px`).
  - Applies luminance grayscale (`0.299R + 0.587G + 0.114B`), percentile contrast stretch, and Otsu/adaptive blended binarization boost.
  - Revokes temporary object URLs in `finally`.
  - Returns `Promise<{ dataUrl, width, height, threshold, originalWidth, originalHeight }>`.
- **Stage 2 — `filterOCRWords(tesseractData)` & `extractStructuredOCR(source, options?)`:**
  - Drops low-confidence junk tokens (`confidence < 45` unless matching numeric/clinical unit pattern).
  - Computes `confidence` (mean surviving token confidence, `0..100`) and `meaningfulCharCount`.
  - Returns `{ text, rawText, confidence, meaningfulCharCount, keptWordCount, droppedWordCount, words }`.
- **Stage 3 — `classifyMedicalDocument(ocrResult)`:**
  - Input: `{ text: string, confidence?: number, meaningfulCharCount?: number } | string`
  - Output:
    ```ts
    interface MedicalClassification {
      status: 'valid_medical' | 'non_medical' | 'unreadable';
      reason: string;
      confidence: number;
      medicalScore: number;
      nonMedicalHits: number;
      matchedMedicalTerms: string[];
      matchedNonMedicalTerms: string[];
      parsedLabs: ParsedLabResult[];
      findings: string[];
      cleanSummary: string;
    }
    ```
  - **Hard Gate Rules:**
    - `meaningfulCharCount < 15` OR `confidence < 38` OR excessive gibberish ratio → `status: 'unreadable'`, `cleanSummary: ''`, `parsedLabs: []`.
    - `nonMedicalHits >= 2 && medicalScore < 3` → `status: 'non_medical'`, `cleanSummary: ''`, `parsedLabs: []`.
    - `medicalScore < 2` → `status: 'non_medical'`, `cleanSummary: ''`, `parsedLabs: []`.
    - Otherwise → `status: 'valid_medical'` with parsed labs, findings, and compact `cleanSummary`.
- **Stage 4 — `parseClinicalEntities(text)`:**
  - Extracts structured Indian lab analytes (`Hemoglobin`, `Fasting Blood Sugar`, `PP Blood Sugar`, `Random Blood Sugar`, `HbA1c`, `Platelets`, `WBC`, `TSH`, `Serum Creatinine`, `Total Cholesterol`, `Vitamin B12`, `Vitamin D`, `Blood Pressure`) with `flag: 'Normal' | 'Low' | 'High'` and reference range text, plus imaging/prescription lines (`findings`).
- **Chat Integration:**
  - `analyseExtractedText()` checks `classifyMedicalDocument` BEFORE any `/api/chat` or `/api/get-suggestions` call; blocks `non_medical` & `unreadable` unconditionally.
  - Sends ONLY a compact structured summary (plus `nbGetAuthHeaders`) when `status === 'valid_medical'` and user confirms analysis.

---

## 3. Service Worker (`frontend/sw.js` & `frontend/service-worker.js`)
- Identical byte-for-byte contents.
- `CACHE_VERSION = '3.2.3'`
- `SHELL_ASSETS` includes `'/js/symptoms_gallery.js'` alongside `'/js/ocr_report.js'`.
