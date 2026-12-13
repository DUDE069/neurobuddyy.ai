# Plan 05 — Hospital Seeding & Consent Banner Architecture

## 1. Baseline Coordinate Verification & Seeding (`scripts/sync_hospital_coords.py`, `services/hospital_store.py`)
- **`scripts/sync_hospital_coords.py`**:
  - Define curated selection rules for Assam (all verified district centers including Goalpara, Guwahati GMCH, Jorhat, Dibrugarh, Silchar) + major Indian neurology apex centers (AIIMS Delhi, RML Delhi, Safdarjung Delhi, NIMHANS Bengaluru, KEM Mumbai, AIIMS Nagpur, AMRI Kolkata, Apollo Chennai) sourced from `hospitals_database` (no manual coordinate edits).
  - Validate every entry via `is_within_bounding_box(lat, lng, state=state)` and enrich URLs via `build_search_query` / `build_google_maps_url`.
  - Support `--seed-baseline` and `--export-baseline` to generate/verify `data/baseline_hospitals.json` and seed `data/hospital_locations.db` (`coord_source='manual_verified'`, `is_verified=1`, `confidence_score=90`).
  - When `run_sync` runs without `--query` and without `GOOGLE_PLACES_API_KEY` / `MAPPLS_ACCESS_TOKEN`, gracefully fall back to baseline seeding instead of failing or leaving `0` rows.
- **`services/hospital_store.py`**:
  - Add `seed_baseline_if_empty()` invoked during `HospitalStore.__init__` (when `seed_if_empty=True` and `SELECT COUNT(*) FROM hospitals == 0`).
  - Load `data/baseline_hospitals.json` (gracefully returning `0` if absent) and insert verified baseline rows atomically using `INSERT OR IGNORE` without touching existing rows.

## 2. DPDP Act 2023 / Local-Storage Consent Notice (`frontend/js/consent_banner.js`)
- Self-contained IIFE module (`window.nbConsentBanner`) with zero external dependencies and strict CSP safety (no inline `onclick`, pure `addEventListener`).
- Reads `localStorage.getItem('nb_dpdp_consent_v1')` on `DOMContentLoaded` (or immediately if DOM is ready). If a valid consent record exists, renders nothing.
- Otherwise, injects a fixed-position floating notice (`z-index: 9500`, strictly below `#officialPortalModal` at `999999` and auth modals at `10000`) so document layout is never shifted (`CLS = 0`).
- Provides:
  - **Privacy Policy** link calling `window.showOfficialModal('privacy')` (with fallback to `window.showPrivacyModal()` or `#tabBtn-privacy`).
  - **Accept & Continue** (`status: 'accepted'`) and **Essential Only** (`status: 'essential_only'`) buttons persisting `nb_dpdp_consent_v1` JSON with timestamp and `dpdp_act_2023: true`.
- Never writes `document.cookie`.
- Wired via `<script src="/js/consent_banner.js"></script>` in `frontend/index.html` and cached in `SHELL_ASSETS` in `frontend/sw.js` & `frontend/service-worker.js`.
