# Spec 03 — Render Free-Tier Memory & Performance Optimization

## Overview
Optimize NEUROBUDDYY.AI's Python backend (`api/index.py` and `backend/app.py`) so hosting 10,603+ Q&A entries remains safely under Render's 512 MB free-tier container RAM limit with zero OOM restarts, sub-25 ms p95 search latency, and bandwidth-efficient gzip responses + cache headers for mobile clients.

## Parallel Ownership Boundary
- **Owned**: `services/qa_store.py`, `services/http_cache.py`, Q&A loading/indexing and `/healthz` in `api/index.py` & `backend/app.py`, Gunicorn/Render startup config (`gunicorn.conf.py`, `Procfile`, `render.yaml`), and `scripts/benchmark_render_memory.py`.
- **Do Not Touch**: `backend/data/category*_questions.json`, `api/data/category*_questions.json`, `frontend/` HTML/CSS/JS, `sw.js`, or `health_monitor/`.
- **Compatibility**: Preserve 100% backward compatibility for every existing Flask route, JSON payload schema, CORS header, and dynamic discovery of `category*_questions.json`.

## Hard Acceptance Targets
1. **RAM Budget**: Total process RSS after loading 10,603+ Q&A entries `< 180 MB` (safe headroom under Render's 512 MB limit).
2. **Zero Duplicate Q&A Copies**:
   - Load `category*_questions.json` dynamically via glob from a single canonical data folder first (never loading both `backend/data/` and `api/data/` simultaneously).
   - Intern/deduplicate unique `"answer"` strings once in an answer table and reference them by integer index.
   - Intern category names and vocabulary tokens via `sys.intern()`; drop temporary JSON structures and call `gc.collect()` right after startup index build.
3. **Cold-Start & Query Speed**:
   - Cold-start load time `< 2.0 s`.
   - `/api/get-suggestions` p95 latency `< 25 ms` across 200 sequential/concurrent requests.
   - Zero HTTP 5xx errors and RSS memory growth `< 5 MB` over 200 requests.
4. **Compression & Static Caching**:
   - Gzip compression (`Content-Encoding: gzip`, `Vary: Accept-Encoding`) active on JSON, JS, CSS, HTML, and static packs when `Accept-Encoding: gzip` is sent, reducing large payload size by `>= 60%`.
   - Proper `ETag` (with `If-None-Match` 304 support) and `Cache-Control` headers on static packs (`offline_qa_pack.json`, `offline_pack_meta.json`).
5. **Worker Safety & Readiness Diagnostics**:
   - Gunicorn configured with `--preload --workers 1 --threads 4 --worker-class gthread --max-requests 1000 --max-requests-jitter 100 --timeout 120`.
   - Lightweight `/healthz` endpoint reporting readiness status, loaded Q&A count, unique answers, uptime, and current RSS MB (no secrets).
