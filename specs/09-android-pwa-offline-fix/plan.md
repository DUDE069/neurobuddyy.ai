# Implementation Plan: Android PWA Offline Cold-Launch Fix

1. **Harden `frontend/sw.js` (and mirror identically to `frontend/service-worker.js`):**
   - Bump `CACHE_VERSION` to `'3.2.0'`.
   - Remove `'onrender.com'` from `EXTERNAL_PASSTHROUGH_PATTERNS`; move origin check (`parsedUrl.origin !== self.location.origin`) cleanly before external passthrough checks so same-origin origins are NEVER skipped.
   - Replace `cache.add` with explicit fault-tolerant `Promise.allSettled` helper (`preCacheUrls(cacheName, urls)`) fetching with `{ cache: 'reload' }`, checking `response.ok`, and explicitly saving `'/'` under both `'/'` and `'/index.html'`.
   - Implement dedicated `event.request.mode === 'navigate'` NetworkFirst (2.5s timeout) handler updating `'/'` & `'/index.html'` when online and falling back to `(await caches.match(event.request, { ignoreSearch: true })) || (await caches.match('/', { ignoreSearch: true })) || (await caches.match('/index.html', { ignoreSearch: true }))`.
2. **Verify `frontend/manifest.json`:** Ensure consistent icon/shortcut paths and `start_url: "/"` / `scope: "/"`.
3. **Upgrade SW registration & Offline Ready pill in `frontend/index.html`:**
   - Unregister any mismatched non-root scope SW registrations on load, register `/sw.js` with `{ scope: '/', updateViaCache: 'none' }`, wire `controllerchange` + `navigator.serviceWorker.ready` check alongside `OfflineEngine.init()`.
   - Update `updateAiStatusPill` to show `Online · Offline Ready` when both SW + IndexedDB pack are ready while online, and `Offline · <N> Ready` when offline.
4. **Extend Tests & Verify:**
   - Extend `test_offline_chatbot_pwa.py` to test all `SHELL_ASSETS` + `manifest.json` `start_url` HTTP 200 parity + `sw.js` `{ ignoreSearch: true }` fallback & no self-origin `'onrender.com'` passthrough bug.
   - Run all unittest suites + Headless Chrome CDP offline WebAPK launch simulation (`/`, `/?source=pwa`, `/?demo=1`, `/index.html`, and `"bukhar hai"` `< 50 ms`).
   - Rebase onto `origin/main`, push live, wait for Render deploy, and probe `/sw.js` + every `SHELL_ASSETS` URL on `https://neurobuddyy-ai.onrender.com`.
