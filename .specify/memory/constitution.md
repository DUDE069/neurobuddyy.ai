# NEUROBUDDYY.AI Project Constitution

## 1. Architecture
- **Frontend:** Vanilla HTML/CSS/JS offline-first PWA (`frontend/`).
- **Backend API:** Canonical Flask API (`api/index.py`, re-exported/mirrored by `backend/app.py`) with shared search/data modules under `services/`.
- **Auth & Data:** Firebase Auth + UID-scoped `firestore.rules`.
- **Wearable:** ESP8266 wearable (`health_monitor/health_monitor.ino`) with BearSSL TLS + NTP.

## 2. Free-Tier Ceilings
- **Render Free Tier:** `512 MB` RAM maximum. Keep startup RSS `< 150 MB`, CPU-only, no heavy ONNX when `RENDER=true`, and zero heavy ML search dependencies.
- **Firebase Spark Free Tier:** No Blaze-only Cloud Functions.

## 3. Clinical & Ethical Integrity
- **Honest Prototype:** Clearly labeled demo clinicians and simulator.
- **Deterministic Safety Gate:** First-priority stroke/cardiac red-flag gate must run *before* AI/FAQ.
- **Zero Fabrication:** Zero fabricated phone numbers, emails, or clinical claims.
- **Offline Emergency Fallback:** Offline-capable `tel:108` + GPS `sms:` fallback.

## 4. Commercial Upgrade Boundary
- All free-tier adapters (LLM, Maps/Overpass, STUN/TURN, SMS, clinician directory) must sit behind clean modular interfaces swappable via environment variables without core rewrites.

## 5. Security & Privacy
- Enforce `@require_firebase_auth`, strict `ALLOWED_ORIGINS` CORS, CSP headers, Flask-Limiter, DPDP consent/export/deletion, and zero secret leaks.

## 6. Dataset & Search Quality Discipline
- Keep `backend/data/` and `api/data/` mirrored with strict 4-key schema (`id`, `question`, `answer`, `category`).
- Never delete existing validated Q&A entries during expansion or merging.
