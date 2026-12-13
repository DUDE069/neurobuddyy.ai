# Specification: Offline-First Local Chatbot Engine & Zero App Store Barrier PWA

Feature ID: `02-offline-pwa-sync`  
Status: `Merge-Ready (Verified)`  
Project: `NEUROBUDDYY.AI`

## 1. Problem Statement
Rural and low-connectivity patients using NEUROBUDDYY.AI frequently experience intermittent mobile data, Render backend cold starts (>2.5–3 s), or complete Airplane Mode. Previously, chat queries and autocomplete failed whenever the cloud backend was slow or unreachable, and first-visit modals blocked immediate access to symptom triage and Emergency SOS.

## 2. Goals & Non-Functional Targets
- **Zero App Store Barrier**: Installable directly from Chrome/Edge via `beforeinstallprompt` with a 1-tap **"Install App (< 3 MB)"** banner/button that auto-hides once installed.
- **Pack Size Budget**:
  - `offline_qa_pack.json` < **2.5 MB raw** and < **600 KB gzipped**.
  - `offline_pack_meta.json` < **200 bytes**.
- **Latency Targets**:
  - Airplane Mode cold launch < **1.5 s**.
  - Offline autocomplete & answer query < **30 ms** (verified < **50 ms** end-to-end in headless Chrome).
- **Zero Forced Login Wall**: Guests can run symptom triage and trigger Emergency SOS immediately on first visit, online or offline.
- **Automatic Dataset Synchronization**: Pack builder globs all `backend/data/category*_questions.json` plus `greetings.json`, emits a deterministic SHA-256 `"version"`, and the client fetches only `offline_pack_meta.json` (< 200 bytes) while online, re-downloading `offline_qa_pack.json` only when the SHA-256 hash changes.

## 3. Scope & Ownership Boundaries
- **Owned**:
  - `specs/02-offline-pwa-sync/*`
  - `scripts/build_offline_pack.py`
  - `frontend/offline_qa_pack.json`, `frontend/offline_pack_meta.json`
  - `frontend/offline_engine.js`
  - `frontend/sw.js` (and `frontend/service-worker.js` parity)
  - `frontend/manifest.json`
  - `frontend/index.html` (PWA install UI, status pill, offline/online transport router, guest access safety)
- **Strictly Untouched**:
  - `backend/data/category*_questions.json`, `api/data/category*_questions.json`, `greetings.json`
  - Backend search ranking internals (`backend/app.py`)
  - WebRTC / PeerJS call logic
  - `health_monitor/` and NeuroScore files (`frontend/neuroscore_assessment.html`)

## 4. User Flows
1. **Online First Visit**:
   - Service worker (`/sw.js`) registers and pre-caches app shell + `offline_qa_pack.json` + `offline_pack_meta.json`.
   - `OfflineEngine.init()` checks `offline_pack_meta.json`, stores `offline_qa_pack.json` in IndexedDB (`qa_pack`, `meta`), builds the MiniSearch-style inverted index, and exposes status `Online AI` (green).
2. **Repeat Visit & Automatic Hash Sync**:
   - `OfflineEngine.init()` loads instantly from IndexedDB `qa_pack` so search works immediately.
   - In background while online, fetches `offline_pack_meta.json` (< 200 bytes). Only if `remoteMeta.version !== localMeta.version` does it fetch `offline_qa_pack.json` and atomically update IndexedDB.
3. **Airplane Mode / Render Timeout (>2.5 s)**:
   - Reloading in Airplane Mode serves the shell from `sw.js` CacheFirst with zero console errors.
   - Status pill switches to `Offline Brain Ready (N Q&As)`.
   - Typing `"bukhar hai"` or `"muh tedha ho gaya"` populates live autocomplete suggestions and returns accurate clinical/triage answers in < 30 ms, queueing telemetry in `pending_sync_logs`.
4. **Reconnection**:
   - `online` event flips status pill back to `Online AI` and flushes `pending_sync_logs`.
