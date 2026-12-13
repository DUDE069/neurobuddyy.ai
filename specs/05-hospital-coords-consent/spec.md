# Spec 05 — Hospital Coordinates Seeding & DPDP Consent Notice

## Overview
Ensure NEUROBUDDYY.AI's Hospital Finder never boots with an empty `hospitals` table in `data/hospital_locations.db` when paid Places/Mappls API keys are absent, and provide a lightweight, non-blocking GDPR/DPDP Act 2023 pre-registration consent notice (`frontend/js/consent_banner.js`) with zero layout shift and zero pre-consent cookies.

## Ownership Boundary
- **Owned**: `scripts/sync_hospital_coords.py`, `services/hospital_store.py`, `data/baseline_hospitals.json` (generated via `scripts/sync_hospital_coords.py`), `frontend/js/consent_banner.js`, `<script>` wiring in `frontend/index.html`, PWA shell asset registration in `frontend/sw.js` & `frontend/service-worker.js`, and new unit/E2E verification tests.
- **Do Not Touch**: `services/qa_*`, `frontend/offline_engine.js`, `health_monitor/`, `backend/app.py`.

## Hard Acceptance Targets
1. **Non-Empty HospitalStore Boot**:
   - When `hospitals` table in SQLite has `0` rows, `HospitalStore` gracefully seeds verified baseline coordinates for Assam (including Goalpara, Guwahati GMCH, Jorhat, Dibrugarh, Silchar) and major Indian neurology centers (including AIIMS Delhi, NIMHANS Bengaluru) without requiring `GOOGLE_PLACES_API_KEY` or `MAPPLS_ACCESS_TOKEN`.
   - Seeding is idempotent (no duplicates, never overwrites existing `is_verified = 1` rows) and validates coordinates against `is_within_bounding_box`.
   - `scripts/sync_hospital_coords.py` owns verification and baseline seeding of `data/hospital_locations.db` (fallback static seed when external API keys aren't set).
2. **Non-Blocking DPDP / GDPR Consent Notice**:
   - `frontend/js/consent_banner.js` renders a fixed-position, non-blocking pre-registration notice (`CLS = 0`).
   - Sets `0` cookies before (and after) consent (`document.cookie` remains empty).
   - Persists explicit user choice under `localStorage` key `nb_dpdp_consent_v1` only after explicit user action (`Accept & Continue` or `Essential Only`).
   - Provides a direct link/button opening the existing Official Portal Privacy tab (`showOfficialModal('privacy')`).
3. **Verification & Live Health**:
   - All existing unit tests + new baseline-seed & consent-banner tests pass.
   - Headless Chrome E2E passes with `0` console errors, `0` uncaught page errors, `0` pre-consent cookies, and `0` layout shift.
   - Rebased cleanly onto `origin/main`, pushed to `origin/main`, and live Render `/healthz` + `/api/health` verified healthy.
