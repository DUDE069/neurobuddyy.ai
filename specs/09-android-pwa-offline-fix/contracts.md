# Contracts (`09-android-pwa-offline-fix`)

## 1. Service Worker Navigation Contract (`frontend/sw.js` v3.2.0)
- Same-origin check runs BEFORE external passthrough filters; `'onrender.com'` MUST NOT disable SW caching when running on `https://neurobuddyy-ai.onrender.com`.
- `install`: caches every URL in `SHELL_ASSETS` and `PACK_ASSETS` via `Promise.allSettled` (`cache: 'reload'`), only writing `response.ok` responses; `'/'` clone stored under both `'/'` and `'/index.html'`. Calls `self.skipWaiting()`.
- `activate`: prunes stale caches not in `ACTIVE_CACHES`; calls `self.clients.claim()`.
- `fetch` (`event.request.mode === 'navigate'`): tries `fetchWithTimeout(request, 2500)`; on network error/non-OK/offline, returns `(await caches.match(event.request, { ignoreSearch: true })) || (await caches.match('/', { ignoreSearch: true })) || (await caches.match('/index.html', { ignoreSearch: true }))`.

## 2. Offline Readiness Status Pill Contract (`#aiModeStatusPill`)
- Readiness gate: `swReady` (`navigator.serviceWorker.ready` resolved with active worker) AND `idbReady` (`OfflineEngine.getStatus().ready === true`).
- When online & ready: `#aiModeStatusText` displays `Online · Offline Ready`.
- When offline & ready: `#aiModeStatusText` displays `Offline · 5,585 Ready` (or formatted pack count).
