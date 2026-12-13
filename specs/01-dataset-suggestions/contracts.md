# API & Dataset Contracts: `01-dataset-suggestions`

## 1. Dataset JSON Schema (`category1_questions.json` – `category5_questions.json`)
Mirrored identically in `backend/data/` and `api/data/`:

```json
{
  "questions": [
    {
      "id": 1,
      "question": "What is the cerebrum?",
      "answer": "The cerebrum is the largest part of the brain...",
      "category": "brain anatomy"
    }
  ]
}
```

- Top-level key: `"questions"` (JSON array).
- Item keys (strict 4 keys):
  - `"id"`: unique integer
  - `"question"`: non-empty flat string
  - `"answer"`: non-empty string
  - `"category"`: non-empty lowercase string

## 2. `GET | POST /api/get-suggestions`

### Request
- `GET /api/get-suggestions?q=<query>&limit=6` (also accepts `?text=`)
- `POST /api/get-suggestions` with JSON `{"text": "<query>", "limit": 6}` (also accepts `{"q": "<query>"}`)

### Response (`200 OK`, UTF-8 JSON)
```json
{
  "query": "fewer hedache",
  "suggestions": [
    "why do I have a headache with fever",
    "I have mild fever and mild headache. What home care is safe?"
  ],
  "matches": [
    {
      "question": "why do I have a headache with fever",
      "category": "headache and migraine",
      "score": 8.421,
      "matched_terms": ["fever", "headache"]
    }
  ],
  "latency_ms": 2.41
}
```
- `suggestions`: array of up to `limit` (default `6`, max `10`) deduplicated distinct question strings.
- Greeting inputs or blank inputs return `{"query": "...", "suggestions": [], "matches": [], "latency_ms": ...}`.

## 3. `GET | POST /api/get-answer`

### Request
- `GET /api/get-answer?q=<question>` (also accepts `?question=`)
- `POST /api/get-answer` with JSON `{"question": "<question>", "src_lang": "auto|en|hi|as"}` (also accepts `{"q": "<question>"}`)

### Response (`200 OK`, UTF-8 JSON)
- **Exact or high-confidence KB / Greeting / Lexicon match:**
```json
{
  "answer": "A migraine can cause moderate to severe throbbing pain...",
  "english_answer": "A migraine can cause moderate to severe throbbing pain...",
  "matched_question": "what is a migraine",
  "category": "headache and migraine",
  "source": "knowledge_base",
  "suggestions": []
}
```
- **Ambiguous query returning suggestions (`error: true`):**
```json
{
  "error": true,
  "message": "I found some related topics about 'migraine'. Did you mean one of these?",
  "suggestions": ["what is a migraine", "what triggers frequent migraines"]
}
```
- **No match (`ai_fallback_adapter`):**
```json
{
  "answer": "...",
  "source": "ai_fallback",
  "is_fallback": true,
  "suggestions": []
}
```
