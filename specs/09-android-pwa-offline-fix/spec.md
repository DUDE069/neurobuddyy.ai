# Feature Specification: Android WebAPK & PWA Offline Cold-Launch Fix

**Branch:** `fix/android-pwa-offline-cold-launch`  
**Base Commit:** `origin/main` (`20dd0fd`)

---

## 1. Root Cause Analysis
Audit of live `https://neurobuddyy-ai.onrender.com/sw.js` and `frontend/sw.js` identified the primary failure mechanism causing Chrome's offline dinosaur screen (`ERR_INTERNET_DISCONNECTED`) when launching the installed Android PWA in Airplane Mode:
1. **`onrender.com` Pass-Through Bug in `frontend/sw.js` (line 53 / line 115):**
   `EXTERNAL_PASSTHROUGH_PATTERNS` included `'onrender.com'` BEFORE the `parsedUrl.origin !== self.location.origin` check. Since the production app is served from `https://neurobuddyy-ai.onrender.com`, `isExternalPassthrough(url)` matched EVERY same-origin request (`/` navigation, `/js/*`, `/offline_qa_pack.json`), causing the Service Worker to return immediately and let Chrome hit the disconnected network.
2. **Navigation Cache Fallback Guarantee:**
   Android WebAPK cold launches often open `/?source=pwa`, `/?action=emergency`, `/?demo=1`, `/`, or `/index.html`. A dedicated `event.request.mode === 'navigate'` handler with 2.5s NetworkFirst + `{ ignoreSearch: true }` fallback (`caches.match(event.request, { ignoreSearch: true }) || caches.match('/', { ignoreSearch: true }) || caches.match('/index.html', { ignoreSearch: true })`) plus dual-key caching (`'/'` and `'/index.html'`) ensures every launch URL renders immediately offline.
3. **Resilient Install Pre-Cache & Visible Offline Readiness:**
   Pre-caching `SHELL_ASSETS` and `PACK_ASSETS` with `Promise.allSettled` + `fetch(..., { cache: 'reload' })` prevents single transient failures from blocking `install`, while `#aiModeStatusPill` displays `Online · Offline Ready` (or `Offline · 5,585 Ready` when disconnected) once both SW activation and IndexedDB initialization succeed.

---

## 2. Acceptance Criteria
- **AC-1 (No Self-Origin Bypass):** `sw.js` / `service-worker.js` MUST check `parsedUrl.origin !== self.location.origin` BEFORE any external passthrough filter and MUST NOT include `'onrender.com'` in `EXTERNAL_PASSTHROUGH_PATTERNS`.
- **AC-2 (Fault-Tolerant Dual-Key Install):** `install` caches all `SHELL_ASSETS` and `PACK_ASSETS` via `Promise.allSettled` (`cache: 'reload'`, storing only `response.ok`), explicitly storing cloned copies of `'/'` under BOTH `'/'` and `'/index.html'`, followed by `self.skipWaiting()` and `self.clients.claim()` on `activate`.
- **AC-3 (Android WebAPK Navigation Resilience):** `event.request.mode === 'navigate'` uses a 2.5s network timeout and falls back deterministically to `(await caches.match(event.request, { ignoreSearch: true })) || (await caches.match('/', { ignoreSearch: true })) || (await caches.match('/index.html', { ignoreSearch: true }))`.
- **AC-4 (Readiness Indicator & Scope Safety):** `frontend/index.html` registers `/sw.js` with `{ scope: '/', updateViaCache: 'none' }`, unregisters stale non-root scopes if found, listens for `controllerchange`, and displays `Online · Offline Ready` / `Offline · 5,585 Ready` in `#aiModeStatusPill`.
- **AC-5 (Automated + Live Render E2E):** All 19 `SHELL_ASSETS` / PWA routes return HTTP 200 on Flask & live Render; Headless Chrome CDP offline WebAPK launch to `/`, `/?source=pwa`, `/?demo=1`, and `/index.html` renders the full UI with zero `ERR_INTERNET_DISCONNECTED` and answers `"bukhar hai"` in `< 50 ms`.
