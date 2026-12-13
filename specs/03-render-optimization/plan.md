# Plan 03 — Render Free-Tier Optimization Architecture

## 1. Dynamic Unified Loader & Deduplicated `QAStore` (`services/qa_store.py`)
- **Single-Folder Glob Discovery**: `discover_question_files(candidate_dirs, pattern="category*_questions.json")` iterates candidate directories in canonical priority order and loads all matching `category*_questions.json` files (naturally sorted: `category1`, `category2`, ..., `category10`, ...) from the **first** directory containing matches—never double-loading `backend/data/` and `api/data/`.
- **In-RAM Answer & String Deduplication**:
  - `answer_pool: tuple[str, ...]` holds each unique `"answer"` string once.
  - `category_pool: tuple[str, ...]` holds interned category strings once.
  - Per-entry metadata uses compact arrays/tuples (`questions`, `clean_questions`, `answer_indices: array('i')`, `category_indices: array('H')`, `question_ids: array('i')`) instead of 10,600+ dicts and per-question `set` objects.
  - Vocabulary tokens are interned with `sys.intern()` into `word_index: dict[str, array('I')]`.
  - Temporary build mappings (`answer_to_idx`, `category_to_idx`) are deleted and `gc.collect()` is invoked immediately after index build.
- **Backward-Compatible View**: `QuestionListView` (`Sequence`) + `_QuestionRecord` (`Mapping` with `__slots__`) exposes `id`, `question`, `answer`, and `category` on demand for any legacy consumer of `questions_database`.
- **Fast Search**: O(1) `exact_raw` / `exact_clean` hash lookup + inverted-index candidate pruning with `difflib.SequenceMatcher` upper-bound early exit and `@lru_cache` word typo correction.

## 2. HTTP Gzip Compression, `ETag`, & `Cache-Control` (`services/http_cache.py`)
- Pure-stdlib `gzip` compression in `@app.after_request` for compressible MIME types (`application/json`, `text/html`, `text/css`, `application/javascript`, `text/javascript`, `application/manifest+json`, `image/svg+xml`, `text/plain`) `>= 512` bytes when `Accept-Encoding: gzip` is present, skipping `HEAD`, non-2xx, already-encoded, and `text/event-stream` (SSE).
- Compute weak `ETag` (`W/"<len>-<crc32>"`) for static assets and packs (`offline_qa_pack.json`, `offline_pack_meta.json`), honoring `If-None-Match` with `304 Not Modified`.
- Serve `/offline_qa_pack.json` and `/offline_pack_meta.json` with `Cache-Control: public, max-age=86400, stale-while-revalidate=604800`, `service-worker.js` / `sw.js` with `no-cache, max-age=0, must-revalidate`, HTML with `public, max-age=300, stale-while-revalidate=3600`, and `/api/*` with `no-store` (preserving existing `Cache-Control` such as `/api/vitals/stream`).

## 3. Flask Entrypoints & `/healthz` (`api/index.py`, `backend/app.py`)
- Wire `discover_question_files` + `QAStore` + `register_http_optimizations` identically in both `api/index.py` and `backend/app.py`.
- Add lightweight `/healthz` GET route (exempt from rate limiting) returning readiness, loaded Q&A count, unique answers, and process RSS MB.
- Precompile greeting regexes once at startup to remove per-request regex compilation overhead.

## 4. Gunicorn & Render Configuration (`gunicorn.conf.py`, `Procfile`, `render.yaml`)
- Configure `--preload --workers 1 --threads 4 --worker-class gthread --max-requests 1000 --max-requests-jitter 100 --timeout 120` in `gunicorn.conf.py`, `Procfile`, and `render.yaml` while preserving local `python backend/app.py` and `python api/index.py` execution.

## 5. Autonomous Verification Loop (`scripts/benchmark_render_memory.py`)
- Measure baseline (unoptimized naive dict+set loader) vs. optimized `QAStore` RSS & `tracemalloc` peak for 10,603+ Q&As.
- Execute 200 sequential + concurrent requests against `/api/get-suggestions` and `/api/get-answer`, checking 0 HTTP 5xx, p95 < 25 ms, RSS drift < 5 MB, gzip >= 60% byte reduction, `ETag`/`Cache-Control`, `/healthz`, and backward-compatible keys.
