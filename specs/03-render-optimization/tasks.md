# Tasks 03 — Render Optimization Checklist

- [x] **T1 — Baseline Profiling**: Measure baseline memory and query latency of naive dict/set loading vs. `QAStore`.
- [x] **T2 — Dynamic Glob Loader & Full-Schema `QAStore`**: Update `services/qa_store.py` to dynamically glob `category*_questions.json` from a single canonical folder first (natural sort), intern category strings & store question `id`s cleanly alongside deduplicated answers, and invoke `gc.collect()` after build.
- [x] **T3 — `ETag` + `Cache-Control` + Static Packs**: Update `services/http_cache.py` to generate/preserve weak `ETag`s with `304 Not Modified` support, serve `/offline_qa_pack.json` and `/offline_pack_meta.json`, and compress JSON/JS/CSS/HTML via gzip.
- [x] **T4 — `/healthz` & Unified Loader Wiring**: Update `api/index.py` and `backend/app.py` to use `discover_question_files` (no hardcoded 1–4 list) and expose `/healthz` (rate-limit exempt) with RSS MB + Q&A counts.
- [x] **T5 — Gunicorn/Render Config Verification**: Verify `gunicorn.conf.py`, `Procfile`, and `render.yaml` carry `--preload --workers 1 --threads 4 --worker-class gthread --max-requests 1000 --max-requests-jitter 100 --timeout 120`.
- [x] **T6 — Autonomous Benchmark & Regression Loop**: Create `scripts/benchmark_render_memory.py` (testing 10,603+ entries, 200 concurrent/sequential requests, gzip >= 60% reduction, `ETag`/304, `/healthz`, zero warnings/tracebacks, and existing `test_fast_search.py`, `test_api.py`, `test_location_resolver.py`, `test_vitals_emergency.py`).
