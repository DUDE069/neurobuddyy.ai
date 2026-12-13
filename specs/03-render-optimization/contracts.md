# Contracts 03 — API, Header, and Memory Contracts

## 1. Existing Routes (100% Backward-Compatible)
- `POST /api/get-suggestions`
  - Request: `{"text": "<string>"}`
  - Response `200`: `{"suggestions": [<string>, ...]}` (up to 10 items)
- `POST /api/get-answer`
  - Request: `{"question": "<string>", "src_lang": "<optional>"}`
  - Response `200`:
    - Direct/exact/greeting match: `{"answer": "<string>", ...}`
    - Disambiguation suggestions: `{"error": true, "message": "<string>", "suggestions": [<string>, ...]}`
    - AI fallback: `{"answer": "<string>", "source": "<string>", "is_fallback": true, "suggestions": [...]}`
- `POST /api/chat`
  - Request: `{"text": "<string>", "src_lang": "<optional>"}`
  - Response `200`: `{"ok": true, "is_emergency": <bool>, "triage_level": <string>, "label": <string>, "response": <string>, "english_response": <string>, "selected_lang": <string>, "symptom_key": <string|null>, "matched_phrase": <string|null>, "source": <string>, "translation_meta": <dict>, "suggestions": <list>}`
- `GET /api/health`, `GET /api/health-check`, `GET /test`
  - Preserves all existing JSON keys including `total_questions`.

## 2. Readiness & Memory Diagnostics Route
- `GET /healthz` (exempt from rate limiting)
  - Response `200` (when `questions_loaded > 0`) or `503` (if 0 loaded):
    ```json
    {
      "ok": true,
      "status": "ready",
      "questions_loaded": 8258,
      "unique_answers": 3329,
      "rss_mb": 103.5,
      "uptime_s": 1.2,
      "project": "NEUROBUDDYY.AI"
    }
    ```
  - Must never expose environment variables, API keys, or filesystem secrets.

## 3. Compression & Caching Headers Contract
- When client sends `Accept-Encoding: gzip` and response is compressible (`application/json`, `text/html`, `text/css`, `application/javascript`, `text/javascript`, `application/manifest+json`, `image/svg+xml`, `text/plain`) with `len >= 512` bytes:
  - `Content-Encoding: gzip`
  - `Vary: Accept-Encoding`
  - `Content-Length: <compressed byte length>`
- Never compresses `text/event-stream` (`/api/vitals/stream`) or `HEAD` requests.
- Cache rules match by URL filename suffix (`/offline_qa_pack.json`, `/static/data/offline_qa_pack.json`, etc.):
- Static Q&A Pack (`offline_qa_pack.json`):
  - `Cache-Control: public, max-age=86400, stale-while-revalidate=604800`
  - Weak `ETag`, supports `If-None-Match` -> `304 Not Modified`.
- Dataset Version Metadata (`offline_pack_meta.json`):
  - `Cache-Control: no-cache, max-age=0, must-revalidate` (ensures Chrome immediately detects new Q&A dataset versions)
  - Weak `ETag`, supports `If-None-Match` -> `304 Not Modified`.
- Service Worker (`service-worker.js`, `sw.js`):
  - `Cache-Control: no-cache, max-age=0, must-revalidate`
- Dynamic `/api/*` routes:
  - `Cache-Control: no-store` (unless route explicitly sets `Cache-Control`, e.g. `/api/vitals/stream`).

## 4. Performance & Memory Gate
- Post-load RSS for 10,603+ Q&As: `< 180 MB`.
- Cold-start load time: `< 2.0 s`.
- `/api/get-suggestions` p95 latency: `< 25 ms`.
- RSS growth across 200 requests: `< 5 MB`; 0 HTTP 5xx responses.
- Gzip payload reduction on large JSON/HTML responses: `>= 60%`.
