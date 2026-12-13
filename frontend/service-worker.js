// ============================================================
// NEUROBUDDYY.AI — Workbox-Pattern Service Worker (sw.js)
// Strategies:
//  - CacheFirst (versioned shell): HTML, JS, manifest, icons
//  - NetworkFirst (2s timeout): offline_pack_meta.json (instant SHA-256 sync)
//  - StaleWhileRevalidate (pack): offline_qa_pack.json
//  - NetworkFirst (2.5s timeout): same-origin /api/* GET endpoints
//  - Pass-through: POST / cross-origin APIs (Firebase, Render, PeerJS, Fast2SMS)
// ============================================================

const CACHE_VERSION = '3.1.7'; // Supersedes legacy shell cache v2.6.2, v3.1.2, v3.1.3, v3.1.4, v3.1.5 & v3.1.6
const SHELL_CACHE = `neurobuddyy-shell-v3-1-7`;
const PACK_CACHE  = `neurobuddyy-pack-v3-1-7`;
const API_CACHE   = `neurobuddyy-api-v3-1-7`;
const ACTIVE_CACHES = new Set([SHELL_CACHE, PACK_CACHE, API_CACHE]);

const SHELL_ASSETS = [
  '/',
  '/index.html',
  '/neuroscore_assessment.html',
  '/404.html',
  '/js/emergency_demo_guard.js',
  '/js/hospital_locator.js',
  '/js/emergency_sos.js',
  '/js/ocr_report.js',
  '/js/loop_triage.js',
  '/js/neuro_trend.js',
  '/js/teleconsult_upgrade.js',
  '/js/consent_banner.js',
  '/offline_engine.js',
  '/manifest.json',
  '/images/neurobuddyy-logo.png'
];

const PACK_META_PATH = '/offline_pack_meta.json';
const PACK_DATA_PATH = '/offline_qa_pack.json';
const PACK_ASSETS = [
  PACK_DATA_PATH,
  PACK_META_PATH
];

const META_NETWORK_TIMEOUT_MS  = 2000;
const NETWORK_FIRST_TIMEOUT_MS = 2500;

const EXTERNAL_PASSTHROUGH_PATTERNS = [
  'firestore.googleapis.com',
  'firebase.googleapis.com',
  'identitytoolkit.googleapis.com',
  'securetoken.googleapis.com',
  'googleapis.com',
  'gstatic.com',
  'fast2sms.com',
  'onrender.com',
  'peerjs.com'
];

function isExternalPassthrough(url) {
  return EXTERNAL_PASSTHROUGH_PATTERNS.some(pattern => url.includes(pattern));
}

function fetchWithTimeout(request, timeoutMs) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  return fetch(request, { signal: controller.signal }).finally(() => clearTimeout(timer));
}

// ── Install: Pre-cache immutable app shell + offline Q&A pack & meta ──
self.addEventListener('install', event => {
  console.log(`[SW] Installing NEUROBUDDYY.AI sw.js v${CACHE_VERSION}...`);
  event.waitUntil(
    Promise.all([
      caches.open(SHELL_CACHE).then(cache =>
        Promise.allSettled(
          SHELL_ASSETS.map(url =>
            cache.add(new Request(url, { cache: 'reload' })).catch(err => {
              console.warn(`[SW] Could not pre-cache shell ${url}:`, err);
            })
          )
        )
      ),
      caches.open(PACK_CACHE).then(cache =>
        Promise.allSettled(
          PACK_ASSETS.map(url =>
            cache.add(new Request(url, { cache: 'reload' })).catch(err => {
              console.warn(`[SW] Could not pre-cache pack ${url}:`, err);
            })
          )
        )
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

  if (request.method !== 'GET' || isExternalPassthrough(url)) {
    return;
  }

  let parsedUrl;
  try {
    parsedUrl = new URL(url);
  } catch (_) {
    return;
  }

  if (parsedUrl.origin !== self.location.origin) {
    return;
  }

  const pathname = parsedUrl.pathname;

  // 1. Navigation & App Shell -> CacheFirst
  if (request.mode === 'navigate' || SHELL_ASSETS.includes(pathname)) {
    event.respondWith((async () => {
      const cache = await caches.open(SHELL_CACHE);
      const cached =
        (await cache.match(request, { ignoreSearch: true })) ||
        (request.mode === 'navigate' ? ((await cache.match('/index.html')) || (await cache.match('/'))) : null);

      if (cached) {
        return cached;
      }

      try {
        const networkResp = await fetch(request);
        if (networkResp && networkResp.status === 200) {
          cache.put(request.mode === 'navigate' ? '/index.html' : pathname, networkResp.clone());
        }
        return networkResp;
      } catch (_) {
        if (request.mode === 'navigate') {
          const fallback = (await cache.match('/index.html')) || (await cache.match('/'));
          if (fallback) return fallback;
        }
        return new Response('Offline — app shell unavailable.', {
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
