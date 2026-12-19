// ============================================================
// NEUROBUDDYY.AI — Workbox-Pattern Service Worker (sw.js)
// Strategies:
//  - Fault-tolerant Install: Promise.allSettled pre-cache (shell + pack + dual '/' & '/index.html')
//  - Navigate (WebAPK / HTML): NetworkFirst (2.5s timeout) -> { ignoreSearch: true } '/', '/index.html'
//  - CacheFirst (versioned shell): JS, manifest, icons, secondary HTML
//  - NetworkFirst (2s timeout): offline_pack_meta.json (instant SHA-256 sync)
//  - StaleWhileRevalidate (pack): offline_qa_pack.json
//  - NetworkFirst (2.5s timeout): same-origin /api/* GET endpoints
//  - Pass-through: POST / cross-origin APIs ONLY (Firebase, Google, PeerJS, Fast2SMS)
// ============================================================

const CACHE_VERSION = '3.2.10'; // Supersedes legacy shell cache v2.6.2, v3.1.2, v3.1.3, v3.1.4, v3.1.5, v3.1.6, v3.1.7, v3.2.0, v3.2.1, v3.2.2, v3.2.3, v3.2.4, v3.2.5, v3.2.6, v3.2.7, v3.2.8 & v3.2.9
const SHELL_CACHE = `neurobuddyy-shell-v3-2-10`;
const PACK_CACHE  = `neurobuddyy-pack-v3-2-10`;
const API_CACHE   = `neurobuddyy-api-v3-2-10`;
const ACTIVE_CACHES = new Set([SHELL_CACHE, PACK_CACHE, API_CACHE]);

const SHELL_ASSETS = [
  '/',
  '/index.html',
  '/neuroscore_assessment.html',
  '/404.html',
  '/js/emergency_demo_guard.js',
  '/js/hospital_locator.js',
  '/js/emergency_sos.js',
  '/js/symptoms_gallery.js',
  '/js/ocr_report.js',
  '/js/loop_triage.js',
  '/js/neuro_trend.js',
  '/js/teleconsult_upgrade.js',
  '/js/consent_banner.js',
  '/js/category7-matcher.js',
  '/js/i18n-engine.js',
  '/js/chatbot-router.js',
  '/js/smart-suggestions.js',
  '/js/mobile-chat-viewport.js',
  '/offline_engine.js',
  '/manifest.json',
  '/images/neurobuddyy-logo.png',
  '/assets/headache.svg',
  '/assets/chest-pain.svg',
  '/assets/shortness-breath.svg',
  '/assets/dizziness.svg',
  '/assets/seizure.svg',
  '/assets/numbness.svg',
  '/assets/memory-loss.svg',
  '/assets/joint-pain.svg',
  '/assets/cough.svg',
  '/assets/abdominal-pain.svg',
  '/assets/back-pain.svg',
  '/assets/nausea.svg'
];

const PACK_META_PATH = '/offline_pack_meta.json';
const PACK_DATA_PATH = '/offline_qa_pack.json';
const PACK_ASSETS = [
  PACK_DATA_PATH,
  PACK_META_PATH
];

const META_NETWORK_TIMEOUT_MS  = 2000;
const NETWORK_FIRST_TIMEOUT_MS = 2500;

// Only external/third-party API hosts — NEVER match same-origin production host
const EXTERNAL_PASSTHROUGH_PATTERNS = [
  'firestore.googleapis.com',
  'firebase.googleapis.com',
  'identitytoolkit.googleapis.com',
  'securetoken.googleapis.com',
  'googleapis.com',
  'gstatic.com',
  'fast2sms.com',
  'peerjs.com'
];

function isExternalPassthrough(hostname) {
  return EXTERNAL_PASSTHROUGH_PATTERNS.some(pattern => hostname === pattern || hostname.endsWith('.' + pattern));
}

function fetchWithTimeout(request, timeoutMs) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  return fetch(request, { signal: controller.signal }).finally(() => clearTimeout(timer));
}

async function preCacheAssetList(cache, urls, options = {}) {
  return Promise.allSettled(
    urls.map(async assetUrl => {
      try {
        const req = new Request(assetUrl, { cache: 'reload' });
        const resp = await fetch(req);
        if (!resp || !resp.ok) {
          console.warn(`[SW] Skipped non-OK pre-cache ${assetUrl}: status=${resp ? resp.status : 'none'}`);
          return;
        }
        await cache.put(assetUrl, resp.clone());
        if (options.mirrorRootAndIndex) {
          if (assetUrl === '/') {
            await cache.put('/index.html', resp.clone());
          } else if (assetUrl === '/index.html') {
            const existingRoot = await cache.match('/');
            if (!existingRoot) {
              await cache.put('/', resp.clone());
            }
          }
        }
      } catch (err) {
        console.warn(`[SW] Could not pre-cache ${assetUrl}:`, err);
      }
    })
  );
}

// ── Install: Fault-tolerant pre-cache for app shell + offline Q&A pack ──
self.addEventListener('install', event => {
  console.log(`[SW] Installing NEUROBUDDYY.AI sw.js v${CACHE_VERSION}...`);
  event.waitUntil(
    Promise.all([
      caches.open(SHELL_CACHE).then(cache =>
        preCacheAssetList(cache, SHELL_ASSETS, { mirrorRootAndIndex: true })
      ),
      caches.open(PACK_CACHE).then(cache =>
        preCacheAssetList(cache, PACK_ASSETS)
      )
    ]).then(() => self.skipWaiting())
  );
});

// ── Activate: Prune old caches & claim clients immediately ──
self.addEventListener('activate', event => {
  console.log(`[SW] Activating NEUROBUDDYY.AI sw.js v${CACHE_VERSION}...`);
  event.waitUntil(
    caches.keys()
      .then(names =>
        Promise.all(
          names
            .filter(name => !ACTIVE_CACHES.has(name))
            .map(name => caches.delete(name))
        )
      )
      .then(() => self.clients.claim())
  );
});

// ── Fetch Strategies ──
self.addEventListener('fetch', event => {
  const request = event.request;
  const url = request.url;

  if (request.method !== 'GET') {
    return;
  }

  let parsedUrl;
  try {
    parsedUrl = new URL(url);
  } catch (_) {
    return;
  }

  if (parsedUrl.origin !== self.location.origin || isExternalPassthrough(parsedUrl.hostname)) {
    return;
  }

  const pathname = parsedUrl.pathname;

  // 1a. Navigation / Android WebAPK Launch (/, /?source=pwa, /?demo=1, /index.html)
  //     Try network with 2.5s timeout -> ALWAYS fall back deterministically with { ignoreSearch: true }
  if (request.mode === 'navigate') {
    event.respondWith((async () => {
      const shellCache = await caches.open(SHELL_CACHE);
      try {
        const networkResp = await fetchWithTimeout(request, NETWORK_FIRST_TIMEOUT_MS);
        if (networkResp && networkResp.ok && networkResp.status === 200) {
          if (pathname === '/' || pathname === '/index.html') {
            shellCache.put('/', networkResp.clone());
            shellCache.put('/index.html', networkResp.clone());
          } else {
            shellCache.put(pathname, networkResp.clone());
          }
          return networkResp;
        }
      } catch (_) {
        // Offline or >2.5s timeout — fall through immediately to cached shell
      }

      const fallback =
        (await caches.match(request, { ignoreSearch: true })) ||
        (await caches.match('/', { ignoreSearch: true })) ||
        (await caches.match('/index.html', { ignoreSearch: true }));
      if (fallback) {
        return fallback;
      }

      return new Response('Offline — app shell unavailable.', {
        status: 503,
        headers: { 'Content-Type': 'text/plain; charset=utf-8' }
      });
    })());
    return;
  }

  // 1b. Non-navigate App Shell Subresources (JS, manifest, icons, static HTML) -> CacheFirst
  if (SHELL_ASSETS.includes(pathname)) {
    event.respondWith((async () => {
      const cache = await caches.open(SHELL_CACHE);
      const cached =
        (await cache.match(request, { ignoreSearch: true })) ||
        (await cache.match(pathname, { ignoreSearch: true }));
      if (cached) {
        return cached;
      }

      try {
        const networkResp = await fetch(request);
        if (networkResp && networkResp.ok && networkResp.status === 200) {
          cache.put(pathname, networkResp.clone());
        }
        return networkResp;
      } catch (_) {
        return new Response('Offline — shell asset unavailable.', {
          status: 503,
          headers: { 'Content-Type': 'text/plain; charset=utf-8' }
        });
      }
    })());
    return;
  }

  // 2a. SHA-256 Meta Manifest -> NetworkFirst (2s timeout fallback to cache)
  //     Ensures Chrome detects new dataset SHA-256 hashes on the very first online load.
  if (pathname === PACK_META_PATH) {
    event.respondWith((async () => {
      const cache = await caches.open(PACK_CACHE);
      try {
        const networkResp = await fetchWithTimeout(
          new Request(request, { cache: 'no-cache' }),
          META_NETWORK_TIMEOUT_MS
        );
        if (networkResp && networkResp.status === 200) {
          cache.put(PACK_META_PATH, networkResp.clone());
          return networkResp;
        }
      } catch (_) {
        // Offline or >2s timeout — fall back to cached meta
      }

      const cachedMeta = await cache.match(PACK_META_PATH, { ignoreSearch: true });
      if (cachedMeta) return cachedMeta;

      return new Response('{"version":"0","count":0}', {
        status: 200,
        headers: { 'Content-Type': 'application/json; charset=utf-8' }
      });
    })());
    return;
  }

  // 2b. Offline Q&A Pack -> StaleWhileRevalidate
  if (pathname === PACK_DATA_PATH) {
    event.respondWith((async () => {
      const cache = await caches.open(PACK_CACHE);
      const cached = await cache.match(PACK_DATA_PATH, { ignoreSearch: true });

      const revalidatePromise = fetch(request)
        .then(networkResp => {
          if (networkResp && networkResp.status === 200) {
            cache.put(PACK_DATA_PATH, networkResp.clone());
          }
          return networkResp;
        })
        .catch(() => null);

      if (cached) {
        event.waitUntil(revalidatePromise);
        return cached;
      }

      const fresh = await revalidatePromise;
      if (fresh) return fresh;

      return new Response('{"version":"0","answers":[],"questions":[],"greetings":[]}', {
        status: 200,
        headers: { 'Content-Type': 'application/json; charset=utf-8' }
      });
    })());
    return;
  }

  // 3. Same-origin /api/* GET endpoints -> NetworkFirst with 2.5s timeout
  if (pathname.startsWith('/api/')) {
    event.respondWith((async () => {
      const cache = await caches.open(API_CACHE);
      try {
        const networkResp = await fetchWithTimeout(request, NETWORK_FIRST_TIMEOUT_MS);
        if (networkResp && networkResp.status === 200) {
          cache.put(request, networkResp.clone());
        }
        return networkResp;
      } catch (_) {
        const cachedApi = await cache.match(request);
        if (cachedApi) return cachedApi;
        return new Response(JSON.stringify({ ok: false, offline: true, error: 'Offline fallback active' }), {
          status: 503,
          headers: { 'Content-Type': 'application/json; charset=utf-8' }
        });
      }
    })());
    return;
  }

  // 4. Other same-origin GET assets -> CacheFirst with network fallback
  event.respondWith((async () => {
    const cache = await caches.open(SHELL_CACHE);
    const cached = await cache.match(request, { ignoreSearch: true });
    if (cached) return cached;

    try {
      const networkResp = await fetch(request);
      if (networkResp && networkResp.status === 200 && networkResp.type !== 'opaque') {
        cache.put(request, networkResp.clone());
      }
      return networkResp;
    } catch (_) {
      return new Response('', { status: 504, statusText: 'Offline' });
    }
  })());
});

self.addEventListener('sync', event => {
  if (event.tag === 'retry-emergency') {
    console.log('[SW] Background sync: retrying emergency alert...');
  }
});

console.log(`[SW] NEUROBUDDYY.AI sw.js v${CACHE_VERSION} loaded.`);
