# Architecture Plan: `02-offline-pwa-sync`

## 1. Workbox-Inspired Service Worker (`frontend/sw.js`)
- **App Shell (CacheFirst)**: Versioned cache `neurobuddyy-shell-v3-1-0` pre-caches `/`, `/index.html`, `/offline_engine.js`, `/manifest.json`, `/images/neurobuddyy-logo.png`. Navigation requests (`mode === 'navigate'`) serve cached `/index.html` instantaneously in Airplane Mode (`ignoreSearch: true`) and revalidate in background when online.
- **Dataset & Meta (StaleWhileRevalidate)**: Versioned cache `neurobuddyy-pack-v3-1-0` serves `/offline_qa_pack.json` and `/offline_pack_meta.json` immediately from cache while revalidating when online.
- **Chat / Dynamic APIs (NetworkFirst with 2.5s timeout)**: Client transport router wraps `fetch` with a `2500 ms` `AbortController` timeout and falls back immediately to `OfflineEngine` if `!navigator.onLine`, on timeout, or on HTTP error. Same-origin `/api/*` GETs inside `sw.js` also enforce a 2.5s timeout before falling back cleanly.

## 2. IndexedDB Schema (`neurobuddyy_offline_db`, v2)
- **`qa_pack`** (key-value): key `'active_pack'` -> `{ version, answers, questions, greetings, cachedAt }`.
- **`meta`** (key-value): key `'pack_meta'` -> `{ version, count, updated_at, synced_at, quota_estimate }`.
- **`pending_sync_logs`** (`keyPath: 'id', autoIncrement: true`): `{ id, type, query, source, triage_level, timestamp, synced }`.
- **Resilience**:
  - Atomic `readwrite` transactions with explicit `oncomplete` / `onerror` handling.
  - `navigator.storage.estimate()` check before heavy writes (warning/skipping persist without crashing if quota is critically low).
  - Graceful in-memory fallback when private browsing blocks `indexedDB`.

## 3. MiniSearch-Style Compact Inverted Index (`frontend/offline_engine.js`)
- Pre-computes normalized question strings, token posting lists (`Map<token, number[]>`), IDF weights, exact-match map, and length-bucketed vocabulary (`Map<len, string[]>`).
- For large packs (> 5,000 items), supports chunked async indexing (`init()`) to avoid blocking budget Android main threads, while keeping synchronous `loadPack()` available for deterministic tests.
- **Hinglish & Axomish Normalization**: Maps common Romanized Hindi/Assamese medical phrases and tokens (`bukhar`, `muh tedha`, `sir dard`, `chakkar`, `seene me dard`, `saas`, `mirgi`, `jor`, `mur bikh`, etc.) before tokenization and triage detection.
- **Typo Tolerance**: Bounded Wagner-Fischer Levenshtein (`maxDist <= 2`) over length-filtered buckets plus prefix expansion for live keystroke autocomplete.

## 4. Build & Hash Sync (`scripts/build_offline_pack.py`)
- Globs `backend/data/category*_questions.json` (naturally sorted) + `greetings.json`.
- Deduplicates `answer` strings into `answers: [...]`, emits compact `[question, answer_idx, category]` tuples.
- Computes deterministic SHA-256 hex digest over canonical pack payload (`answers`, `questions`, `greetings`) for `"version"`.
- Outputs minified `frontend/offline_qa_pack.json` and `frontend/offline_pack_meta.json`.
