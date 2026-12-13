# Technical Plan: Hybrid Search & ARIA Autocomplete (`01-dataset-suggestions`)

## 1. Architecture Overview
1. **Shared Search Module (`services/qa_search.py`)**
   - **`QASearchEngine(questions, greetings)`** initialized once at app startup in both `api/index.py` and `backend/app.py`.
   - **Normalization & Synonym Expansion:**
     - Clean Unicode/ASCII punctuation, lowercase, collapse whitespace.
     - Multi-word phrase replacement/augmentation (`"sar dard"` -> `"headache"`, `"muh tedha"` -> `"face droop stroke"`, `"haath kaamp"` -> `"hand shaking tremor"`, `"jor lagise"` -> `"fever"`, `"bp high"` -> `"high blood pressure"`, `"sugar low"` -> `"low blood sugar"`).
     - Bidirectional token synonym map (`bukhar` <-> `fever`, `jor` <-> `fever`, `chakkar` <-> `dizziness vertigo`, `lakwa` <-> `stroke`, `mirgi` <-> `seizure`, `jhunjhuni` <-> `tingling`, `behosh` <-> `fainting`, `ulti` <-> `vomiting`, etc.).
   - **MiniSearch-Style Inverted Index + BM25:**
     - Precompute `doc_tokens`, `doc_len`, `avgdl`, `df`, `idf`, sorted `vocab` list for `bisect` prefix search (`len >= 3`), and `inverted_index[token] -> list[doc_id]`.
     - Score candidate documents using BM25 (`k1=1.2, b=0.75`) + exact-clean bonus + prefix-phrase bonus + multi-term coverage bonus + clinical red-flag boost (`+0.35`).
   - **SymSpell-Style Edit-Distance Index:**
     - Precompute `deletes_index[subseq] -> set[vocab_word]` up to `max_edit_distance=2` for words of length >= 3 (with `max_edit_distance=1` for length 3–4, `2` for length >= 5).
     - At query time, expand unknown query tokens in $O(1)$ hash lookups + Damerau-Levenshtein verification rather than scanning all 4,000+ vocab words linearly.
   - **Top-K Near-Duplicate Suppression:**
     - Iterate sorted candidates; skip candidate if its normalized `answer` text was already emitted in top-K OR token Jaccard similarity with an already-selected suggestion is `>= 0.78`, ensuring 6 diverse, actionable suggestions.

2. **Dataset Audit & Expansion (`scripts/audit_qa_dataset.py`, `scripts/expand_synonym_coverage.py`)**
   - Audit all 5 category JSON files in `backend/data/` and `api/data/`.
   - Append missing Assamese-Roman, Hinglish, and short-fragment emergency variations to `category5_questions.json` with sequential IDs continuing past `max_existing_id` and mirror to `api/data/category5_questions.json`.

3. **Backend Route Alignment (`api/index.py`, `backend/app.py`)**
   - Expose `GET|POST /api/get-suggestions` returning `suggestions`, `matches`, `query`, `latency_ms`.
   - Expose `GET|POST /api/get-answer` using `QASearchEngine.answer(question)` + `language_bridge.to_plain_english(...)` + `ai_fallback_adapter` fallback.

4. **Frontend Combobox UX (`frontend/index.html`)**
   - Resolve `BACKEND_URL` to `window.location.origin` on `127.0.0.1`/`localhost` and `https://neurobuddyy-ai.onrender.com` otherwise.
   - Debounce at `120 ms`; cancel prior fetch via `AbortController`; render up to 6 suggestions with safe DOM `<mark>` highlighting; support `ArrowDown`, `ArrowUp`, `Enter`, `Escape`, and tap/click-to-ask.
