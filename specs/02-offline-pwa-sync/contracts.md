# Data & API Contracts: `02-offline-pwa-sync`

## 1. `frontend/offline_pack_meta.json` (< 200 bytes)
```json
{
  "version": "<64-char sha256 hex>",
  "count": 8258,
  "updated_at": "2026-12-13T11:45:00Z"
}
```

## 2. `frontend/offline_qa_pack.json` (< 2.5 MB raw, < 600 KB gzipped)
```json
{
  "version": "<64-char sha256 hex>",
  "answers": ["Unique answer 0", "Unique answer 1"],
  "questions": [
    ["What is the cerebrum?", 0, "brain anatomy"]
  ],
  "greetings": [
    [["hi", "hello"], "Hello! ..."]
  ]
}
```

## 3. IndexedDB Schema (`neurobuddyy_offline_db`, version `2`)
| Object Store | Key / KeyPath | Record Shape | Purpose |
|---|---|---|---|
| `qa_pack` | out-of-line key `'active_pack'` | `{ version, answers, questions, greetings, cachedAt }` | Cached deduplicated Q&A dataset |
| `meta` | out-of-line key `'pack_meta'` | `{ version, count, updated_at, synced_at, quota_estimate }` | Hash-check metadata (`offline_pack_meta.json`) |
| `pending_sync_logs` | `keyPath: 'id'`, `autoIncrement: true` | `{ id?, type, query, source, triage_level, timestamp, synced }` | Offline chat & triage telemetry queue flushed on `online` |

## 4. Endpoint Parity Contracts

### 4.1 `/api/get-suggestions` vs `OfflineEngine.getSuggestions(text)` / `OfflineEngine.suggest(text)`
**Request**: `{ "text": "bukhar hai" }`  
**Response**:
```json
{
  "suggestions": [
    "What causes a fever?",
    "When should I see a doctor for fever?"
  ],
  "source": "offline_engine",
  "offline": true,
  "elapsedMs": 3.4
}
```
Exact top-level field parity: `suggestions: string[]` (empty array for greetings or blank input).

### 4.2 `/api/get-answer` vs `OfflineEngine.getAnswer(question)`
**Request**: `{ "question": "What is the cerebrum?" }`  
**Success Response** (matches `backend/app.py` lines 1147–1219):
```json
{
  "answer": "The cerebrum is the largest part of the brain...",
  "suggestions": ["..."],
  "source": "offline_qa",
  "offline": true,
  "elapsedMs": 4.1
}
```
**Related Suggestions Fallback Response** (matches `backend/app.py` lines 1224–1228):
```json
{
  "error": true,
  "message": "I found some related topics about '...'. Did you mean one of these?",
  "suggestions": ["..."],
  "offline": true
}
```

### 4.3 `/api/chat` vs `OfflineEngine.answer(text)`
**Request**: `{ "text": "muh tedha ho gaya", "src_lang": "hi-IN" }`  
**Response** (matches `backend/app.py` lines 1849–1862):
```json
{
  "ok": true,
  "is_emergency": true,
  "triage_level": "critical",
  "label": "Critical / Emergency",
  "response": "🚨 CRITICAL: ...",
  "answer": "🚨 CRITICAL: ...",
  "english_response": "🚨 CRITICAL: ...",
  "selected_lang": "en",
  "symptom_key": "stroke_sign",
  "matched_phrase": "muh tedha ho gaya",
  "source": "offline_triage",
  "translation_meta": {
    "bypassed": false,
    "english_text": "face drooping stroke"
  },
  "suggestions": ["..."],
  "offline": true,
  "elapsedMs": 2.8
}
```
Allowed `triage_level` values: `"critical" | "moderate" | "mild" | "unknown" | "none"`.
