# Feature Specification: Dataset Quality Audit & Hybrid Live Autocomplete Search

**Feature Branch / Spec ID:** `01-dataset-suggestions`  
**Owner Scope:** `backend/data/`, `api/data/`, `scripts/merge_qa_datasets.py`, `services/qa_search.py`, `/api/get-suggestions`, `/api/get-answer`, and frontend autocomplete combobox UX in `frontend/index.html`.

## 1. Problem Statement
NEUROBUDDYY.AI holds 10,603 Q&A entries across `category1_questions.json`–`category5_questions.json`. The previous suggestion and answer lookup in `api/index.py` and `backend/app.py`:
- Uses a linear $O(N)$ scan over all 10,603 entries with `difflib.SequenceMatcher` and `difflib.get_close_matches` (~80 ms per query).
- Lacks prefix matching (`"migr"`, `"bukh"`, `"muh ted"`), fast 1–2 edit-distance typo correction (`"fewer"`, `"strok"`, `"hedache"`, `"chakkr"`), Hinglish / Assamese-Roman synonym expansion (`"bukhar"`, `"sar dard"`, `"jor"`, `"lakwa"`, `"mirgi"`), BM25 IDF weighting, and clinical red-flag priority boosting.
- Can return near-duplicate phrasings in the suggestion dropdown instead of distinct helpful questions.
- Frontend autocomplete uses a 300 ms debounce without `AbortController`, ARIA combobox semantics, keyboard navigation, matched-term highlighting, or click-to-ask.

## 2. Functional Requirements
- **FR-1 (Dataset Integrity & Mirroring):** Audit all entries in `category1_questions.json`–`category5_questions.json` for empty fields, mojibake/encoding errors, duplicate normalized questions, and non-unique IDs. Mirror `backend/data/` and `api/data/` identically.
- **FR-2 (Targeted Coverage Expansion):** Append missing high-value Indian clinical/emergency variations (Assamese-Roman such as `jor`, `jor lagise`, `mur bikhai`, `mur bikh korise`, Hinglish such as `muh tedha ho gaya`, `haath kaamp raha`, `bp high`, `sugar low`, `seene mein dard`, `saans phool rahi`, `behosh ho gaya`) to `category5_questions.json` (mirrored to `backend/data/` and `api/data/`) without deleting or altering any existing entry.
- **FR-3 (Hybrid Search Engine):** Implement `services/qa_search.py` shared by `api/index.py` and `backend/app.py`, combining:
  1. MiniSearch-style prefix-aware inverted index + BM25 TF-IDF + short-query/prefix boost.
  2. SymSpell-style 1–2 edit-distance deletion index for sub-millisecond typo correction (zero heavy ML libraries, low RAM).
  3. Clinical Synonym & Hinglish/Assamese-Roman normalization table applied during indexing and query expansion.
  4. Subtle clinical red-flag priority boost (`108`, `stroke`, `seizure`, `unconscious`, `chest pain`, `stiff neck`).
  5. Near-duplicate suppression in top-6 dropdown results so returned suggestions represent distinct clinical intents/phrasings.
- **FR-4 (API Parity):** Both `api/index.py` and `backend/app.py` must route `/api/get-suggestions` (`GET`/`POST`) and `/api/get-answer` (`GET`/`POST`) through `services/qa_search.py` and fix the pre-existing `language_bridge.translate_to_english(..., forced_lang=...)` mismatch in `backend/app.py`.
- **FR-5 (W3C ARIA Combobox Frontend UX):** Upgrade `#userInput` + `#suggestionsBox` in `frontend/index.html` with 120 ms debounce, `AbortController` to cancel stale fetches, W3C ARIA combobox attributes (`role="combobox"`, `aria-expanded`, `aria-controls`, `aria-activedescendant`, `role="listbox"`, `role="option"`), ArrowUp/ArrowDown/Enter/Escape keyboard navigation, safe DOM-based matched-term bolding, >=44px mobile touch targets, and instant click/tap-to-ask.

## 3. Non-Functional & Measurable Acceptance Targets
- **Latency:** `p95` suggestion latency `< 25 ms` across a >=40-query benchmark suite (`tests/test_suggestion_accuracy.py`).
- **Accuracy:** `Top-3` relevance hit rate `>= 95%` across English, 2-word/prefix fragments, heavy typos (`"fewer hedache"`), Hinglish (`"muh tedha ho gaya"`, `"haath kaamp raha"`), and Assamese-Roman (`"jor lagise"`).
- **Memory Ceiling:** Keep process memory well within Render's `512 MB` ceiling (zero heavy ML/embedding dependencies).
- **UI & Console Quality:** Zero browser console errors, zero 404/500 responses during live autocomplete and answer selection.
