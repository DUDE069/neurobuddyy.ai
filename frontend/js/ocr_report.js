/**
 * NEUROBUDDYY.AI — 100% Client-Side Smart Medical Report & Image Reader
 * Zero image bytes uploaded to backend; zero paid APIs; zero Render RAM impact.
 *
 * 4-Stage Pipeline (window.NBReportReader + UMD exports):
 *   1. preprocessImageForOCR(file)       — HTML5 Canvas grayscale + contrast stretch + Otsu blend
 *   2. extractStructuredOCR(source)      — Confidence-filtered Tesseract.js v5 OCR
 *   3. classifyMedicalDocument(ocrData)  — Strict medical vs non-medical/unreadable gatekeeper
 *   4. parseClinicalEntities(text)       — Indian Pathology Lab & Rx/Imaging parser
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory(root);
  } else {
    const api = factory(root);
    root.NBReportReader = api;
    root.handleFileUpload = api.handleFileUpload;
    root.closeImageModal = api.closeImageModal;
    root.analyseExtractedText = api.analyseExtractedText;
    root.selectReportQuestion = api.selectReportQuestion;
  }
}(typeof self !== 'undefined' ? self : (typeof window !== 'undefined' ? window : globalThis), function (globalScope) {
  'use strict';

  let _ocrExtractedText = '';
  let _lastClassification = null;

  function esc(str) {
    if (typeof globalScope.sanitizeHTML === 'function') return globalScope.sanitizeHTML(str);
    return String(str ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function getApiBase() {
    return (typeof globalScope.BACKEND_URL === 'string') ? globalScope.BACKEND_URL : '';
  }

  async function getHeaders(extra) {
    if (typeof globalScope.nbGetAuthHeaders === 'function') {
      return globalScope.nbGetAuthHeaders(extra || {});
    }
    return extra || {};
  }

  // ── Non-Medical & Clinical Dictionaries ─────────────────────────────────
  const NON_MEDICAL_PATTERNS = [
    { label: 'school', re: /\bschool\b/i },
    { label: 'vidyalaya', re: /\bvidyalaya\b/i },
    { label: 'kendriya', re: /\bkendriya\b/i },
    { label: 'student', re: /\bstudents?\b/i },
    { label: 'identity card', re: /\bidentity\s+card\b/i },
    { label: 'id card', re: /\bid\s*card\b/i },
    { label: 'roll no', re: /\broll\s*(?:no\.?|number)\b/i },
    { label: 'admission no', re: /\badmission\s*(?:no\.?|number)\b/i },
    { label: 'principal', re: /\bprincipal\b/i },
    { label: 'class', re: /\bclass\s*(?:[:\-]?\s*[ivx0-9]+|\b)/i },
    { label: 'section', re: /\bsection\s*[:\-]?\s*[a-z0-9]?\b/i },
    { label: 'academic session', re: /\bacademic\s+(?:session|year)\b/i },
    { label: 'guardian', re: /\bguardian\b/i },
    { label: 'college', re: /\bcollege\b/i },
    { label: 'university', re: /\buniversity\b/i },
    { label: 'aadhaar', re: /\baadh?aa?r\b/i },
    { label: 'uidai', re: /\buidai\b/i },
    { label: 'permanent account number', re: /\bpermanent\s+account\s+number\b/i },
    { label: 'income tax', re: /\bincome\s+tax\b/i },
    { label: 'driving licence', re: /\bdriving\s+licen[cs]e\b/i },
    { label: 'election commission', re: /\belection\s+commission\b/i },
    { label: 'voter', re: /\bvoter(?:'s)?\b/i },
    { label: 'passport', re: /\bpassport\b/i },
    { label: 'boarding pass', re: /\bboarding\s+pass\b/i },
    { label: 'tax invoice', re: /\btax\s+invoice\b/i },
    { label: 'gstin', re: /\bgstin\b/i },
    { label: 'subtotal', re: /\bsub\s*-?\s*total\b/i },
    { label: 'mrp', re: /\bm\.?r\.?p\.?\b/i }
  ];

  const MEDICAL_UNIT_PATTERNS = [
    { label: 'mg/dL', re: /\bmg\s*\/\s*dl\b/i },
    { label: 'g/dL', re: /\bg\s*\/\s*dl\b/i },
    { label: 'gm/dL', re: /\bgm\s*\/\s*dl\b/i },
    { label: 'mmol/L', re: /\bmmol\s*\/\s*l\b/i },
    { label: 'IU/L', re: /\biu\s*\/\s*l\b/i },
    { label: 'U/L', re: /\bu\s*\/\s*l\b/i },
    { label: 'ng/mL', re: /\bng\s*\/\s*ml\b/i },
    { label: 'pg/mL', re: /\bpg\s*\/\s*ml\b/i },
    { label: 'uIU/mL', re: /\b(?:u|m|µ)?iu\s*\/\s*ml\b/i },
    { label: 'cells/cumm', re: /\bcells\s*\/\s*cumm\b/i },
    { label: 'lakhs/cumm', re: /\blakhs?\s*\/\s*cumm\b/i },
    { label: '/cumm', re: /\/\s*cumm\b/i },
    { label: 'fL', re: /\b\d+(?:\.\d+)?\s*fl\b/i },
    { label: 'mm/hr', re: /\bmm\s*\/\s*hr\b/i },
    { label: 'mmHg', re: /\bmm\s*hg\b/i },
    { label: 'bpm', re: /\b\d+\s*bpm\b/i },
    { label: 'SpO2', re: /\bspo2\b/i },
    { label: 'reference range', re: /\breference\s+range\b/i },
    { label: 'biological ref', re: /\bbiological\s+ref/i },
    { label: 'normal range', re: /\bnormal\s+range\b/i }
  ];

  const MEDICAL_TERM_PATTERNS = [
    { label: 'hemoglobin', re: /\bha?emoglobin\b/i },
    { label: 'hb', re: /\bhb\b/i },
    { label: 'cbc', re: /\bcbc\b/i },
    { label: 'wbc', re: /\bwbc\b/i },
    { label: 'rbc', re: /\brbc\b/i },
    { label: 'platelet', re: /\bplatelets?\b/i },
    { label: 'hba1c', re: /\bhba1c\b/i },
    { label: 'glucose', re: /\bglucose\b/i },
    { label: 'fasting', re: /\bfasting\b/i },
    { label: 'post prandial', re: /\bpost\s*-?\s*prandial\b/i },
    { label: 'cholesterol', re: /\bcholesterol\b/i },
    { label: 'triglyceride', re: /\btriglycerides?\b/i },
    { label: 'hdl', re: /\bhdl\b/i },
    { label: 'ldl', re: /\bldl\b/i },
    { label: 'tsh', re: /\btsh\b/i },
    { label: 't3', re: /\bt3\b/i },
    { label: 't4', re: /\bt4\b/i },
    { label: 'creatinine', re: /\bcreatinine\b/i },
    { label: 'urea', re: /\burea\b/i },
    { label: 'bilirubin', re: /\bbilirubin\b/i },
    { label: 'sgpt', re: /\bsgpt\b/i },
    { label: 'sgot', re: /\bsgot\b/i },
    { label: 'alt', re: /\balt\b/i },
    { label: 'ast', re: /\bast\b/i },
    { label: 'vitamin b12', re: /\bvitamin\s*b\s*12\b/i },
    { label: 'vitamin d', re: /\bvitamin\s*d\b/i },
    { label: 'esr', re: /\besr\b/i },
    { label: 'crp', re: /\bcrp\b/i },
    { label: 'pathology', re: /\bpathology\b/i },
    { label: 'diagnostic', re: /\bdiagnostics?\b/i },
    { label: 'laboratory', re: /\blaboratory\b/i },
    { label: 'lab report', re: /\blab\s+report\b/i },
    { label: 'radiology', re: /\bradiology\b/i },
    { label: 'mri', re: /\bmri\b/i },
    { label: 'ct scan', re: /\bct\s*scan\b/i },
    { label: 'eeg', re: /\beeg\b/i },
    { label: 'ecg', re: /\becg\b/i },
    { label: 'emg', re: /\bemg\b/i },
    { label: 'nerve conduction', re: /\bnerve\s+conduction\b/i },
    { label: 'impression', re: /\bimpression\b/i },
    { label: 'findings', re: /\bfindings\b/i },
    { label: 'diagnosis', re: /\bdiagnosis\b/i },
    { label: 'prescription', re: /\bprescription\b/i },
    { label: 'rx', re: /\brx\b/i },
    { label: 'tablet', re: /\btablets?\b/i },
    { label: 'tab.', re: /\btab\.?\s+[a-z]/i },
    { label: 'cap.', re: /\bcap\.?\s+[a-z]/i },
    { label: 'syrup', re: /\bsyrup\b/i },
    { label: 'dosage', re: /\bdosage\b/i },
    { label: 'dr.', re: /\bdr\.?\s+[a-z]/i },
    { label: 'mbbs', re: /\bmbbs\b/i },
    { label: 'md', re: /\bmd\b/i },
    { label: 'hospital', re: /\bhospital\b/i },
    { label: 'clinic', re: /\bclinic\b/i },
    { label: 'opd', re: /\bopd\b/i },
    { label: 'discharge summary', re: /\bdischarge\s+summary\b/i },
    { label: 'blood sugar', re: /\bblood\s+sugar\b/i },
    { label: 'blood pressure', re: /\bblood\s+pressure\b/i },
    { label: 'infarct', re: /\binfarct\b/i },
    { label: 'ischemic', re: /\bischemi(?:c|a)\b/i },
    { label: 'mg', re: /\b\d+\s*mg\b/i }
  ];

  // ── Stage 1: HTML5 Canvas Document Preprocessor ─────────────────────────
  function computeOtsuThreshold(histogram, totalPixels) {
    let sum = 0;
    for (let i = 0; i < 256; i++) sum += i * histogram[i];
    let sumB = 0;
    let wB = 0;
    let maxBetween = 0;
    let threshold = 128;
    for (let t = 0; t < 256; t++) {
      wB += histogram[t];
      if (wB === 0) continue;
      const wF = totalPixels - wB;
      if (wF === 0) break;
      sumB += t * histogram[t];
      const mB = sumB / wB;
      const mF = (sum - sumB) / wF;
      const between = wB * wF * (mB - mF) * (mB - mF);
      if (between > maxBetween) {
        maxBetween = between;
        threshold = t;
      }
    }
    return threshold;
  }

  function enhanceGrayscaleBuffer(rgbaData, width, height) {
    const total = width * height;
    const gray = new Uint8Array(total);
    const hist = new Uint32Array(256);

    for (let i = 0, p = 0; p < total; i += 4, p++) {
      const lum = Math.round(0.299 * rgbaData[i] + 0.587 * rgbaData[i + 1] + 0.114 * rgbaData[i + 2]);
      const clamped = lum < 0 ? 0 : (lum > 255 ? 255 : lum);
      gray[p] = clamped;
      hist[clamped]++;
    }

    // 2nd–98th percentile contrast stretch
    const lowTarget = Math.floor(total * 0.02);
    const highTarget = Math.floor(total * 0.98);
    let acc = 0;
    let pLow = 0;
    let pHigh = 255;
    for (let b = 0; b < 256; b++) {
      acc += hist[b];
      if (acc >= lowTarget) { pLow = b; break; }
    }
    acc = 0;
    for (let b = 0; b < 256; b++) {
      acc += hist[b];
      if (acc >= highTarget) { pHigh = b; break; }
    }
    const span = Math.max(24, pHigh - pLow);

    const stretchedHist = new Uint32Array(256);
    for (let p = 0; p < total; p++) {
      let s = Math.round(((gray[p] - pLow) * 255) / span);
      if (s < 0) s = 0;
      else if (s > 255) s = 255;
      gray[p] = s;
      stretchedHist[s]++;
    }

    const otsu = computeOtsuThreshold(stretchedHist, total);

    // Otsu-blended adaptive contrast boost (preserves decimal dots & anti-aliased strokes)
    for (let i = 0, p = 0; p < total; i += 4, p++) {
      const v = gray[p];
      let out;
      if (v >= otsu + 18) {
        out = Math.min(255, Math.round(v * 0.35 + 255 * 0.65));
      } else if (v <= otsu - 12) {
        out = Math.max(0, Math.round(v * 0.45));
      } else {
        // Steep soft ramp across threshold boundary
        const t = (v - (otsu - 12)) / 30;
        out = Math.round(t * t * 255);
      }
      rgbaData[i] = out;
      rgbaData[i + 1] = out;
      rgbaData[i + 2] = out;
      rgbaData[i + 3] = 255;
    }

    return { threshold: otsu, pLow, pHigh };
  }

  async function preprocessImageForOCR(file) {
    if (!file) throw new Error('No image file provided');
    if (typeof document === 'undefined' || typeof URL === 'undefined' || typeof Image === 'undefined') {
      throw new Error('Canvas preprocessing requires a browser DOM environment');
    }

    const objUrl = URL.createObjectURL(file);
    try {
      const img = await new Promise((resolve, reject) => {
        const image = new Image();
        image.onload = () => resolve(image);
        image.onerror = () => reject(new Error('Could not decode image'));
        image.src = objUrl;
      });

      const origW = img.naturalWidth || img.width || 0;
      const origH = img.naturalHeight || img.height || 0;
      if (!origW || !origH) throw new Error('Invalid image dimensions');

      let targetW = origW;
      let targetH = origH;
      const maxDim = Math.max(origW, origH);
      if (maxDim > 1600) {
        const scale = 1600 / maxDim;
        targetW = Math.round(origW * scale);
        targetH = Math.round(origH * scale);
      } else if (origW < 1200) {
        const scale = Math.min(1200 / origW, 1600 / Math.max(origW, origH));
        targetW = Math.max(1, Math.round(origW * scale));
        targetH = Math.max(1, Math.round(origH * scale));
      }

      const canvas = document.createElement('canvas');
      canvas.width = targetW;
      canvas.height = targetH;
      const ctx = canvas.getContext('2d', { willReadFrequently: true });
      if (!ctx) throw new Error('2D canvas context unavailable');

      ctx.fillStyle = '#ffffff';
      ctx.fillRect(0, 0, targetW, targetH);
      ctx.imageSmoothingEnabled = true;
      ctx.imageSmoothingQuality = 'high';
      ctx.drawImage(img, 0, 0, targetW, targetH);

      const imageData = ctx.getImageData(0, 0, targetW, targetH);
      const stats = enhanceGrayscaleBuffer(imageData.data, targetW, targetH);
      ctx.putImageData(imageData, 0, 0);

      return {
        dataUrl: canvas.toDataURL('image/png'),
        width: targetW,
        height: targetH,
        originalWidth: origW,
        originalHeight: origH,
        threshold: stats.threshold
      };
    } finally {
      try {
        URL.revokeObjectURL(objUrl);
      } catch (_) {}
    }
  }

  // ── Stage 2: Confidence-Filtered Tesseract.js v5 OCR ────────────────────
  const MEDICAL_TOKEN_ALLOW_RE = /^(?:[<>~]?\d+(?:[.,:/-]\d+)*%?|mg\/dl|g\/dl|gm\/dl|mmol\/l|iu\/l|u\/l|ng\/ml|pg\/ml|uiu\/ml|fl|mm\/hr|mmhg|spo2|bpm|hb|hba1c|cbc|wbc|rbc|tsh|rx|dr\.?|mbbs|md)$/i;

  function collectWordsFromTesseractData(data) {
    if (!data || typeof data !== 'object') return [];
    if (Array.isArray(data.words) && data.words.length > 0) return data.words;
    const nested = [];
    if (Array.isArray(data.blocks)) {
      for (const b of data.blocks) {
        for (const p of (b.paragraphs || [])) {
          for (const l of (p.lines || [])) {
            for (const w of (l.words || [])) nested.push(w);
          }
        }
      }
    }
    return nested;
  }

  function filterOCRWords(data) {
    const rawText = String((data && data.text) || '').trim();
    const allWords = collectWordsFromTesseractData(data);

    if (!allWords.length) {
      const cleaned = rawText.replace(/[ \t]+/g, ' ').trim();
      const meaningfulCharCount = (cleaned.match(/[A-Za-z0-9]/g) || []).length;
      const conf = (data && typeof data.confidence === 'number' && !Number.isNaN(data.confidence))
        ? Math.round(data.confidence)
        : (meaningfulCharCount >= 15 ? 75 : 25);
      return {
        text: cleaned,
        rawText,
        confidence: conf,
        meaningfulCharCount,
        keptWordCount: cleaned ? cleaned.split(/\s+/).length : 0,
        droppedWordCount: 0,
        words: []
      };
    }

    const kept = [];
    let droppedWordCount = 0;
    let confSum = 0;
    const linesMap = new Map();

    allWords.forEach((w, idx) => {
      const tok = String((w && w.text) || '').trim();
      if (!tok) return;
      const conf = typeof w.confidence === 'number' ? w.confidence : 0;
      const isValidMedToken = MEDICAL_TOKEN_ALLOW_RE.test(tok);
      const isAlphaNumWord = /[A-Za-z0-9]{2,}/.test(tok);

      if ((conf >= 45 && (isAlphaNumWord || isValidMedToken || tok.length === 1 && /[0-9%]/.test(tok))) || (conf >= 25 && isValidMedToken)) {
        kept.push({ text: tok, confidence: conf });
        confSum += conf;
        const lineKey = (w.line && (w.line.text || w.line.baseline)) || Math.floor(idx / 12);
        const yBucket = (w.bbox && typeof w.bbox.y0 === 'number') ? Math.round(w.bbox.y0 / 14) : lineKey;
        if (!linesMap.has(yBucket)) linesMap.set(yBucket, []);
        linesMap.get(yBucket).push(tok);
      } else {
        droppedWordCount++;
      }
    });

    const reconstructed = linesMap.size > 0
      ? Array.from(linesMap.values()).map(arr => arr.join(' ')).join('\n')
      : kept.map(k => k.text).join(' ');
    const finalText = reconstructed.trim() || rawText;
    const meanConfidence = kept.length > 0
      ? Math.round(confSum / kept.length)
      : (typeof data.confidence === 'number' ? Math.round(data.confidence) : 0);
    const meaningfulCharCount = (finalText.match(/[A-Za-z0-9]/g) || []).length;

    return {
      text: finalText,
      rawText,
      confidence: meanConfidence,
      meaningfulCharCount,
      keptWordCount: kept.length,
      droppedWordCount,
      words: kept
    };
  }

  async function extractStructuredOCR(source, options = {}) {
    if (typeof globalScope.Tesseract === 'undefined' || typeof globalScope.Tesseract.recognize !== 'function') {
      throw new Error('Tesseract.js v5 client-side OCR library is not loaded.');
    }
    const onProgress = typeof options.onProgress === 'function' ? options.onProgress : () => {};
    const result = await globalScope.Tesseract.recognize(source, 'eng', {
      logger: (m) => {
        if (m && m.status === 'recognizing text') {
          onProgress(Math.round((m.progress || 0) * 100));
        }
      }
    });
    return filterOCRWords((result && result.data) || {});
  }

  // ── Stage 4: Indian Lab Value & Prescription Parser ─────────────────────
  function evaluateRange(val, low, high) {
    if (Number.isNaN(val)) return 'Normal';
    if (low !== null && val < low) return 'Low';
    if (high !== null && val > high) return 'High';
    return 'Normal';
  }

  function parseClinicalEntities(text) {
    const src = String(text || '');
    const parsedLabs = [];
    const seenKeys = new Set();

    function addLab(key, name, rawVal, unit, refRange, low, high) {
      if (seenKeys.has(key)) return;
      const num = parseFloat(String(rawVal).replace(/,/g, ''));
      if (Number.isNaN(num)) return;
      seenKeys.add(key);
      parsedLabs.push({
        key,
        name,
        value: num,
        displayValue: `${num} ${unit}`.trim(),
        unit,
        referenceRange: refRange,
        flag: evaluateRange(num, low, high)
      });
    }

    // Hemoglobin
    const hbMatch = src.match(/\b(?:ha?emoglobin|hb(?:\s*\(?\s*cyanmeth\s*\)?)?)\b[^0-9\n]{0,24}(\d{1,2}(?:\.\d{1,2})?)\s*(?:g\/dl|gm\/dl|g%|gm%)?/i);
    if (hbMatch) addLab('hemoglobin', 'Hemoglobin', hbMatch[1], 'g/dL', '12.0–17.0 g/dL', 12.0, 17.5);

    // HbA1c
    const hba1cMatch = src.match(/\b(?:hba1c|glycated\s+ha?emoglobin)\b[^0-9\n]{0,24}(\d{1,2}(?:\.\d{1,2})?)\s*%?/i);
    if (hba1cMatch) addLab('hba1c', 'HbA1c', hba1cMatch[1], '%', '< 5.7 %', null, 5.69);

    // Fasting Blood Sugar
    const fbsMatch = src.match(/\b(?:fasting\s+(?:blood\s+)?(?:sugar|glucose)|fbs)\b[^0-9\n]{0,24}(\d{2,3}(?:\.\d+)?)\s*(?:mg\/dl)?/i);
    if (fbsMatch) addLab('fbs', 'Fasting Blood Sugar', fbsMatch[1], 'mg/dL', '70–99 mg/dL', 70, 99);

    // PP Blood Sugar
    const ppMatch = src.match(/\b(?:(?:post\s*-?\s*prandial|pp)\s+(?:blood\s+)?(?:sugar|glucose)|ppbs)\b[^0-9\n]{0,24}(\d{2,3}(?:\.\d+)?)\s*(?:mg\/dl)?/i);
    if (ppMatch) addLab('ppbs', 'PP Blood Sugar', ppMatch[1], 'mg/dL', '70–140 mg/dL', 70, 140);

    // Random Blood Sugar
    const rbsMatch = src.match(/\b(?:random\s+(?:blood\s+)?(?:sugar|glucose)|rbs)\b[^0-9\n]{0,24}(\d{2,3}(?:\.\d+)?)\s*(?:mg\/dl)?/i);
    if (rbsMatch) addLab('rbs', 'Random Blood Sugar', rbsMatch[1], 'mg/dL', '70–140 mg/dL', 70, 140);

    // Platelets (lakhs/cumm or absolute /cumm)
    const pltMatch = src.match(/\bplatelet(?:\s+count)?\b[^0-9\n]{0,24}(\d+(?:[.,]\d+)?)\s*(lakhs?\s*\/?\s*cumm|lacs?|\/\s*cumm|x?10\^3)?/i);
    if (pltMatch) {
      const unitHint = (pltMatch[2] || '').toLowerCase();
      const val = parseFloat(pltMatch[1].replace(/,/g, ''));
      if (!Number.isNaN(val)) {
        if (unitHint.includes('lakh') || unitHint.includes('lac') || val < 15) {
          addLab('platelets', 'Platelet Count', val, 'lakhs/cumm', '1.5–4.5 lakhs/cumm', 1.5, 4.5);
        } else {
          addLab('platelets', 'Platelet Count', val, '/cumm', '150000–450000 /cumm', 150000, 450000);
        }
      }
    }

    // WBC
    const wbcMatch = src.match(/\b(?:wbc(?:\s+count)?|total\s+leucocyte\s+count|tlc)\b[^0-9\n]{0,24}(\d[\d,]*(?:\.\d+)?)/i);
    if (wbcMatch) {
      const raw = parseFloat(wbcMatch[1].replace(/,/g, ''));
      if (!Number.isNaN(raw)) {
        if (raw < 30) addLab('wbc', 'WBC Count', raw, '×10³/µL', '4.0–11.0 ×10³/µL', 4.0, 11.0);
        else addLab('wbc', 'WBC Count', raw, '/cumm', '4000–11000 /cumm', 4000, 11000);
      }
    }

    // TSH
    const tshMatch = src.match(/\btsh\b[^0-9\n]{0,24}(\d{1,2}(?:\.\d{1,3})?)/i);
    if (tshMatch) addLab('tsh', 'TSH', tshMatch[1], 'uIU/mL', '0.4–4.5 uIU/mL', 0.4, 4.5);

    // Serum Creatinine
    const creatMatch = src.match(/\b(?:serum\s+)?creatinine\b[^0-9\n]{0,24}(\d{1,2}(?:\.\d{1,2})?)/i);
    if (creatMatch) addLab('creatinine', 'Serum Creatinine', creatMatch[1], 'mg/dL', '0.6–1.3 mg/dL', 0.6, 1.3);

    // Total Cholesterol
    const cholMatch = src.match(/\btotal\s+cholesterol\b[^0-9\n]{0,24}(\d{2,3}(?:\.\d+)?)/i);
    if (cholMatch) addLab('cholesterol', 'Total Cholesterol', cholMatch[1], 'mg/dL', '< 200 mg/dL', null, 199.9);

    // Vitamin B12
    const b12Match = src.match(/\bvitamin\s*b\s*12\b[^0-9\n]{0,24}(\d{2,4}(?:\.\d+)?)/i);
    if (b12Match) addLab('vit_b12', 'Vitamin B12', b12Match[1], 'pg/mL', '200–900 pg/mL', 200, 900);

    // Vitamin D
    const vitdMatch = src.match(/\bvitamin\s*d(?:\s*\(?25[-\s]?oh\)?)?\b[^0-9\n]{0,24}(\d{1,3}(?:\.\d+)?)/i);
    if (vitdMatch) addLab('vit_d', 'Vitamin D', vitdMatch[1], 'ng/mL', '30–100 ng/mL', 30, 100);

    // Blood Pressure
    const bpMatch = src.match(/\b(?:bp|blood\s+pressure)\b[^0-9\n]{0,16}(\d{2,3})\s*\/\s*(\d{2,3})/i);
    if (bpMatch && !seenKeys.has('bp')) {
      const sys = parseInt(bpMatch[1], 10);
      const dia = parseInt(bpMatch[2], 10);
      if (sys >= 60 && sys <= 260 && dia >= 30 && dia <= 160) {
        seenKeys.add('bp');
        let flag = 'Normal';
        if (sys < 90 || dia < 60) flag = 'Low';
        else if (sys >= 130 || dia >= 85) flag = 'High';
        parsedLabs.push({
          key: 'bp',
          name: 'Blood Pressure',
          value: `${sys}/${dia}`,
          displayValue: `${sys}/${dia} mmHg`,
          unit: 'mmHg',
          referenceRange: '90–129 / 60–84 mmHg',
          flag
        });
      }
    }

    // Imaging / Prescription findings
    const findings = [];
    const lines = src.split(/\r?\n/).map(l => l.trim()).filter(Boolean);
    for (const line of lines) {
      if (/\b(?:impression|findings|diagnosis|rx|tab\.?|cap\.?|syrup|mri|ct\s*scan|eeg|nerve\s+conduction|advice)\b/i.test(line)) {
        findings.push(line.slice(0, 180));
      }
    }

    return { parsedLabs, findings: findings.slice(0, 6) };
  }

  // ── Stage 3: Strict Medical Document Gatekeeper ─────────────────────────
  function buildCleanSummary(parsedLabs, findings, rawText) {
    const parts = [];
    if (parsedLabs.length > 0) {
      parts.push('Parsed Lab Values: ' + parsedLabs.map(l => `${l.name}: ${l.displayValue} (${l.flag})`).join('; '));
    }
    if (findings.length > 0) {
      parts.push('Clinical / Rx Notes: ' + findings.slice(0, 4).join(' | '));
    }
    if (!parts.length && rawText) {
      parts.push(rawText.replace(/\s+/g, ' ').trim().slice(0, 600));
    }
    return parts.join('\n').slice(0, 1500);
  }

  function classifyMedicalDocument(ocrInput) {
    const input = (typeof ocrInput === 'string')
      ? { text: ocrInput, confidence: 75 }
      : (ocrInput || {});

    const text = String(input.text || '').trim();
    const confidence = (typeof input.confidence === 'number' && !Number.isNaN(input.confidence))
      ? Math.round(input.confidence)
      : 75;
    const meaningfulChars = (typeof input.meaningfulCharCount === 'number')
      ? input.meaningfulCharCount
      : (text.match(/[A-Za-z0-9]/g) || []).length;

    const tokens = text.split(/\s+/).filter(Boolean);
    const alphaNumWords = tokens.filter(t => /[A-Za-z]{2,}|\d+(?:\.\d+)?/.test(t));

    if (meaningfulChars < 15 || confidence < 38 || alphaNumWords.length < 3) {
      return {
        status: 'unreadable',
        reason: 'Text appears too blurry, dim, or short to verify safely. Hold your phone steady in bright light and keep the full report flat inside the frame.',
        confidence,
        medicalScore: 0,
        nonMedicalHits: 0,
        matchedMedicalTerms: [],
        matchedNonMedicalTerms: [],
        parsedLabs: [],
        findings: [],
        cleanSummary: ''
      };
    }

    const matchedNonMedicalTerms = [];
    for (const p of NON_MEDICAL_PATTERNS) {
      if (p.re.test(text)) matchedNonMedicalTerms.push(p.label);
    }

    const matchedMedicalTerms = [];
    for (const p of MEDICAL_UNIT_PATTERNS) {
      if (p.re.test(text)) matchedMedicalTerms.push(p.label);
    }
    for (const p of MEDICAL_TERM_PATTERNS) {
      if (p.re.test(text)) matchedMedicalTerms.push(p.label);
    }

    const entities = parseClinicalEntities(text);
    const uniqueMed = [...new Set(matchedMedicalTerms)];
    const nonMedicalHits = matchedNonMedicalTerms.length;
    const medicalScore = uniqueMed.length + (entities.parsedLabs.length > 0 ? 1 : 0);

    if ((nonMedicalHits >= 2 && medicalScore < 3) || medicalScore < 2) {
      const reason = nonMedicalHits >= 2
        ? `Detected non-medical document cues (${matchedNonMedicalTerms.slice(0, 4).join(', ')}) instead of clinical lab values or prescription details.`
        : 'No recognizable clinical lab values, units, imaging findings, or prescription cues were detected in this image.';
      return {
        status: 'non_medical',
        reason,
        confidence,
        medicalScore,
        nonMedicalHits,
        matchedMedicalTerms: uniqueMed,
        matchedNonMedicalTerms,
        parsedLabs: [],
        findings: [],
        cleanSummary: ''
      };
    }

    const cleanSummary = buildCleanSummary(entities.parsedLabs, entities.findings, text);
    return {
      status: 'valid_medical',
      reason: 'Verified clinical report / prescription cues detected.',
      confidence,
      medicalScore,
      nonMedicalHits,
      matchedMedicalTerms: uniqueMed,
      matchedNonMedicalTerms,
      parsedLabs: entities.parsedLabs,
      findings: entities.findings,
      cleanSummary
    };
  }

  // ── Modal UI Rendering & Strict Chat Gate ───────────────────────────────
  function renderClassificationOutcome(classification, extractedText) {
    _lastClassification = classification;
    const resultCard = document.getElementById('ocrGateResultCard');
    const txtWrap = document.getElementById('ocrTextWrap');
    const anaBtn = document.getElementById('analyseReportBtn');
    const txtArea = document.getElementById('ocrExtractedText');

    if (txtArea) txtArea.value = extractedText || '';

    if (!resultCard) return;

    if (classification.status === 'non_medical' || classification.status === 'unreadable') {
      const isUnreadable = classification.status === 'unreadable';
      const title = isUnreadable
        ? '📷 Image Unreadable — Please Retake Photo'
        : '⚠️ Not a Medical Report or Prescription';
      const tipsHtml = isUnreadable
        ? `<ul style="margin:8px 0 0 18px; padding:0; font-size:0.82rem; color:#78350f;">
             <li>Hold phone steady in bright, even lighting</li>
             <li>Keep the full lab report or prescription flat in frame</li>
             <li>Avoid shadows or glare over numbers</li>
           </ul>`
        : '';

      resultCard.style.display = 'block';
      resultCard.innerHTML = `
        <div style="background:${isUnreadable ? '#fffbeb' : '#fef2f2'}; border:1.5px solid ${isUnreadable ? '#f59e0b' : '#ef4444'}; border-radius:12px; padding:14px; margin-bottom:14px;">
          <div style="font-weight:800; font-size:0.95rem; color:${isUnreadable ? '#92400e' : '#991b1b'}; margin-bottom:5px;">
            ${esc(title)}
          </div>
          <p style="margin:0; font-size:0.84rem; line-height:1.45; color:${isUnreadable ? '#78350f' : '#7f1d1d'};">
            ${esc(classification.reason)}
          </p>
          ${tipsHtml}
          <details style="margin-top:10px; font-size:0.8rem; color:#475569;">
            <summary style="cursor:pointer; font-weight:600;">See what was read (Confidence: ${esc(classification.confidence)}%)</summary>
            <pre style="margin:6px 0 0; padding:8px; background:rgba(255,255,255,0.8); border-radius:8px; white-space:pre-wrap; word-break:break-word; max-height:110px; overflow:auto; font-family:inherit;">${esc(extractedText || '(No readable text detected)')}</pre>
          </details>
        </div>
      `;
      if (txtWrap) txtWrap.style.display = 'none';
      if (anaBtn) anaBtn.style.display = 'none';
      return;
    }

    // Verified medical report!
    const labsHtml = classification.parsedLabs.length > 0
      ? `<div style="display:flex; flex-direction:column; gap:6px; margin-top:8px;">
           ${classification.parsedLabs.map(lab => {
             const pillBg = lab.flag === 'Low' ? '#dbeafe' : (lab.flag === 'High' ? '#fee2e2' : '#dcfce7');
             const pillFg = lab.flag === 'Low' ? '#1e40af' : (lab.flag === 'High' ? '#991b1b' : '#166534');
             return `
               <div style="display:flex; align-items:center; justify-content:space-between; gap:8px; background:#ffffff; border:1px solid #e2e8f0; border-radius:8px; padding:7px 10px; font-size:0.82rem;">
                 <div>
                   <strong style="color:#0f172a;">${esc(lab.name)}</strong>
                   <div style="font-size:0.73rem; color:#64748b;">Ref: ${esc(lab.referenceRange)}</div>
                 </div>
                 <div style="text-align:right; flex-shrink:0;">
                   <span style="font-weight:700; color:#0f172a; margin-right:6px;">${esc(lab.displayValue)}</span>
                   <span style="background:${pillBg}; color:${pillFg}; font-size:0.71rem; font-weight:700; padding:2px 8px; border-radius:999px;">${esc(lab.flag)}</span>
                 </div>
               </div>
             `;
           }).join('')}
         </div>`
      : `<div style="font-size:0.81rem; color:#334155; margin-top:6px;">Clinical/prescription cues verified (${esc(classification.matchedMedicalTerms.slice(0, 5).join(', '))}). Review the extracted text below before asking AI.</div>`;

    resultCard.style.display = 'block';
    resultCard.innerHTML = `
      <div style="background:#f0fdf4; border:1.5px solid #22c55e; border-radius:12px; padding:14px; margin-bottom:14px;">
        <div style="display:flex; justify-content:space-between; align-items:center; gap:8px; flex-wrap:wrap;">
          <strong style="color:#166534; font-size:0.93rem;">✅ Verified Medical Report Card</strong>
          <span style="font-size:0.73rem; font-weight:700; color:#15803d; background:#dcfce7; padding:2px 8px; border-radius:999px;">100% Client-Side OCR • ${esc(classification.confidence)}%</span>
        </div>
        ${labsHtml}
        <p style="margin:9px 0 0; font-size:0.75rem; color:#475569; font-style:italic;">
          Educational interpretation only — confirm with your doctor.
        </p>
      </div>
    `;

    if (txtWrap) txtWrap.style.display = 'block';
    if (anaBtn) {
      anaBtn.style.display = 'block';
      anaBtn.textContent = '🧠 Ask NEUROBUDDYY AI to Explain';
    }
  }

  async function handleFileUpload(event) {
    const file = event && event.target && event.target.files ? event.target.files[0] : null;
    if (!file) return;

    if (!file.type || !file.type.startsWith('image/')) {
      const msg = 'Please upload a clear photo or screenshot of your report (JPG, PNG, or WebP). Direct PDF files are not supported.';
      if (typeof globalScope.showAppNotification === 'function') globalScope.showAppNotification(msg, 'warning');
      else if (typeof globalScope.alert === 'function') globalScope.alert(msg);
      return;
    }

    const modal = document.getElementById('imageAnalysisModal');
    const preview = document.getElementById('imgPreview');
    const preWrap = document.getElementById('imgPreviewWrap');
    const status = document.getElementById('ocrStatus');
    const txtWrap = document.getElementById('ocrTextWrap');
    const anaBtn = document.getElementById('analyseReportBtn');
    const statusTxt = document.getElementById('ocrStatusText');
    const resultCard = document.getElementById('ocrGateResultCard');

    const thumbUrl = (typeof URL !== 'undefined' && typeof URL.createObjectURL === 'function')
      ? URL.createObjectURL(file)
      : '';
    if (preview && thumbUrl) {
      preview.onload = () => {
        try { URL.revokeObjectURL(thumbUrl); } catch (_) {}
      };
      preview.src = thumbUrl;
    }
    if (preWrap) preWrap.style.display = 'block';
    if (status) status.style.display = 'block';
    if (txtWrap) txtWrap.style.display = 'none';
    if (anaBtn) anaBtn.style.display = 'none';
    if (resultCard) {
      resultCard.style.display = 'none';
      resultCard.innerHTML = '';
    }
    if (statusTxt) statusTxt.textContent = 'Preprocessing image…';
    if (modal) modal.classList.add('show');
    if (event && event.target) event.target.value = '';

    try {
      let ocrSource = thumbUrl;
      try {
        const pre = await preprocessImageForOCR(file);
        ocrSource = pre.dataUrl;
      } catch (preErr) {
        console.warn('[OCR] Canvas preprocessing fallback:', preErr);
      }

      if (statusTxt) statusTxt.textContent = 'Reading text… 0%';
      const ocrResult = await extractStructuredOCR(ocrSource, {
        onProgress: (pct) => {
          if (statusTxt) statusTxt.textContent = `Reading text… ${pct}%`;
        }
      });

      if (statusTxt) statusTxt.textContent = 'Verifying medical report…';
      _ocrExtractedText = ocrResult.text;
      const classification = classifyMedicalDocument(ocrResult);

      if (status) status.style.display = 'none';
      renderClassificationOutcome(classification, ocrResult.text);
    } catch (err) {
      if (status) status.style.display = 'none';
      const fallbackClass = {
        status: 'unreadable',
        reason: 'Could not extract readable text from this image in browser OCR. Please try a sharper, brighter photo or enter lab values manually below.',
        confidence: 0,
        medicalScore: 0,
        nonMedicalHits: 0,
        matchedMedicalTerms: [],
        matchedNonMedicalTerms: [],
        parsedLabs: [],
        findings: [],
        cleanSummary: ''
      };
      renderClassificationOutcome(fallbackClass, '');
      if (txtWrap) txtWrap.style.display = 'block';
      if (anaBtn) {
        anaBtn.style.display = 'block';
        anaBtn.textContent = '🧠 Ask NEUROBUDDYY AI to Explain';
      }
      console.warn('[OCR] Pipeline error:', err);
    }
  }

  function closeImageModal() {
    if (typeof document === 'undefined') return;
    const modal = document.getElementById('imageAnalysisModal');
    if (modal) modal.classList.remove('show');
  }

  function selectReportQuestion(question, btn) {
    if (btn) {
      btn.style.background = '#ede9fe';
      btn.style.fontWeight = '700';
    }
    const input = document.getElementById('userInput');
    if (input) {
      input.value = question;
      input.focus();
      input.dispatchEvent(new Event('input'));
      setTimeout(() => {
        if (typeof globalScope.sendMessage === 'function') globalScope.sendMessage();
      }, 450);
    }
  }

  async function analyseExtractedText() {
    const txtEl = typeof document !== 'undefined' ? document.getElementById('ocrExtractedText') : null;
    const text = String((txtEl && txtEl.value) || _ocrExtractedText || '').trim();
    if (!text) {
      const msg = 'No medical report text found. Please upload a clear lab report or enter clinical values.';
      if (typeof globalScope.showAppNotification === 'function') globalScope.showAppNotification(msg, 'warning');
      return { blocked: true, status: 'unreadable' };
    }

    const baseConf = _lastClassification && typeof _lastClassification.confidence === 'number'
      ? _lastClassification.confidence
      : 75;
    const classification = classifyMedicalDocument({ text, confidence: Math.max(baseConf, 65) });

    if (classification.status !== 'valid_medical') {
      renderClassificationOutcome(classification, text);
      return { blocked: true, status: classification.status, classification };
    }

    closeImageModal();

    const chatWindow = document.getElementById('chatWindow');
    if (!chatWindow) return { blocked: false, status: 'valid_medical', classification };

    const safePreview = esc(classification.cleanSummary || text.substring(0, 220));
    const pillsPreview = classification.parsedLabs.length > 0
      ? `<div style="display:flex;flex-wrap:wrap;gap:6px;margin-top:8px;">${classification.parsedLabs.map(l => {
          const bg = l.flag === 'Low' ? '#dbeafe' : (l.flag === 'High' ? '#fee2e2' : '#dcfce7');
          const fg = l.flag === 'Low' ? '#1e40af' : (l.flag === 'High' ? '#991b1b' : '#166534');
          return `<span style="background:${bg};color:${fg};padding:3px 8px;border-radius:999px;font-size:0.76rem;font-weight:700;">${esc(l.name)}: ${esc(l.displayValue)} (${esc(l.flag)})</span>`;
        }).join('')}</div>`
      : '';

    chatWindow.innerHTML += `
      <div class="bot-msg" style="border-left:3px solid #6366f1; background:#f5f3ff;">
        🔬 <strong>Verified Medical Report Summary</strong><br>
        ${pillsPreview}
        <div style="background:#ede9fe; border-radius:8px; padding:10px; font-size:0.82rem; color:#4c1d95; max-height:100px; overflow:auto; margin-top:6px;">
          📄 ${safePreview}
        </div>
        <div style="font-size:0.75rem; color:#64748b; margin-top:5px;">Educational interpretation only — confirm with your doctor.</div>
      </div>`;

    const pendingEl = document.createElement('div');
    pendingEl.className = 'bot-msg';
    pendingEl.textContent = '⏳ Explaining verified report findings with NeuroBuddyy.AI...';
    chatWindow.appendChild(pendingEl);
    chatWindow.scrollTop = chatWindow.scrollHeight;

    const compactPrompt = `Summarize & highlight key terms in this report text (educational interpretation only — confirm with your doctor):\n\n${classification.cleanSummary}`;
    const suggestionTerms = [
      ...classification.parsedLabs.map(l => l.name),
      ...classification.matchedMedicalTerms
    ];
    const suggestionQuery = [...new Set(suggestionTerms)].slice(0, 4).join(' ') || 'medical report';

    try {
      const authHeaders = await getHeaders({ 'Content-Type': 'application/json' });
      const [chatRes, sugRes] = await Promise.allSettled([
        fetch(`${getApiBase()}/api/chat`, {
          method: 'POST',
          headers: authHeaders,
          body: JSON.stringify({ text: compactPrompt.slice(0, 1800) })
        }),
        fetch(`${getApiBase()}/api/get-suggestions`, {
          method: 'POST',
          headers: authHeaders,
          body: JSON.stringify({ query: suggestionQuery })
        })
      ]);

      pendingEl.remove();

      let summaryReply = '';
      let isEmergency = false;
      let suggestions = [];

      if (chatRes.status === 'fulfilled' && chatRes.value.ok) {
        const chatData = await chatRes.value.json();
        summaryReply = chatData.response || chatData.answer || '';
        isEmergency = Boolean(chatData.is_emergency);
        if (Array.isArray(chatData.suggestions)) suggestions = chatData.suggestions;
      }

      if (sugRes.status === 'fulfilled' && sugRes.value.ok) {
        const sugData = await sugRes.value.json();
        if (Array.isArray(sugData.suggestions) && sugData.suggestions.length > 0) {
          suggestions = [...new Set([...suggestions, ...sugData.suggestions])];
        }
      }

      const summaryDiv = document.createElement('div');
      summaryDiv.className = 'bot-msg';
      summaryDiv.style.cssText = isEmergency
        ? 'background:#fff5f5; border-left:4px solid #ef4444; padding:14px;'
        : 'background:#f5f3ff; border-left:3px solid #6366f1; padding:14px;';
      const formattedSummary = typeof globalScope.formatBotMarkdown === 'function'
        ? globalScope.formatBotMarkdown(summaryReply)
        : esc(summaryReply).replace(/\n/g, '<br>');
      summaryDiv.innerHTML = summaryReply
        ? `<strong style="color:${isEmergency ? '#b91c1c' : '#4c1d95'};">🧠 Report Explanation (Educational):</strong><br><div style="margin-top:6px;font-size:0.9rem;line-height:1.55;">${formattedSummary}</div><div style="margin-top:8px;font-size:0.75rem;color:#64748b;">Educational interpretation only — confirm with your doctor.</div>`
        : `<strong style="color:#4c1d95;">🧠 Report Summary Ready:</strong><br><span style="font-size:0.88rem;color:#374151;">Verified report values are listed above. Educational interpretation only — confirm with your doctor.</span>`;
      chatWindow.appendChild(summaryDiv);

      if (isEmergency && typeof globalScope.triggerSOSModal === 'function') {
        setTimeout(() => globalScope.triggerSOSModal(summaryReply), 500);
      }

      if (suggestions.length > 0) {
        const containerDiv = document.createElement('div');
        containerDiv.className = 'bot-msg';
        containerDiv.style.cssText = 'background:#f5f3ff; border-left:3px solid #6366f1; padding:14px;';
        containerDiv.innerHTML = `
          <strong style="color:#4c1d95;">💡 Follow-Up Questions for Your Report:</strong>
          <p style="font-size:0.83rem; color:#6b7280; margin:4px 0 10px;">Tap a question to ask:</p>
        `;
        suggestions.slice(0, 6).forEach((q, i) => {
          const btn = document.createElement('button');
          btn.type = 'button';
          btn.style.cssText = 'display:block; width:100%; text-align:left; padding:9px 12px; margin:5px 0; background:white; border:1.5px solid #c4b5fd; border-radius:9px; cursor:pointer; font-size:0.88rem; color:#3730a3; transition:0.15s;';
          btn.textContent = `${i + 1}. ${q}`;
          btn.addEventListener('click', () => selectReportQuestion(q, btn));
          containerDiv.appendChild(btn);
        });
        chatWindow.appendChild(containerDiv);
      }
    } catch (err) {
      pendingEl.remove();
      console.warn('[OCR Analysis] Backend request failed:', err);
      chatWindow.innerHTML += `
        <div class="bot-msg" style="background:#fff5f5; border-left:3px solid #ef4444;">
          ⚠️ Could not reach the AI explanation endpoint right now. Your extracted report values are shown above for review with your doctor.
        </div>`;
    }

    chatWindow.scrollTop = chatWindow.scrollHeight;
    return { blocked: false, status: 'valid_medical', classification };
  }

  return {
    NON_MEDICAL_PATTERNS,
    MEDICAL_UNIT_PATTERNS,
    MEDICAL_TERM_PATTERNS,
    computeOtsuThreshold,
    enhanceGrayscaleBuffer,
    preprocessImageForOCR,
    filterOCRWords,
    extractStructuredOCR,
    parseClinicalEntities,
    classifyMedicalDocument,
    handleFileUpload,
    closeImageModal,
    analyseExtractedText,
    selectReportQuestion
  };
}));
