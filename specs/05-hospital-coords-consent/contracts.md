# Contracts 05 — Data & UI Contracts

## 1. `HospitalStore` & `data/hospital_locations.db` Contract
- On `HospitalStore(db_path=...)` initialization (with `seed_if_empty=True`), if `SELECT COUNT(*) FROM hospitals` equals `0`:
  - Seeds verified baseline entries including:
    - Goalpara (`Goalpara Civil Hospital - Neurology Department`)
    - Guwahati (`Gauhati Medical College Hospital - Neurology Department`)
    - Jorhat (`Jorhat Medical College - Neurology Department`)
    - Dibrugarh (`Assam Medical College - Neurology Department`)
    - Silchar (`Silchar Medical College - Neurology Department`)
    - AIIMS Delhi (`AIIMS Delhi - Neurosciences Centre`)
    - NIMHANS Bengaluru (`NIMHANS - Neurosciences Centre`)
  - Each seeded row satisfies `is_verified = 1`, `needs_review = 0`, `coord_source = 'manual_verified'`, `confidence_score >= 85`, and `is_within_bounding_box(latitude, longitude, state=state) == (True, None)`.
  - If `hospitals` already has `> 0` rows, `seed_baseline_if_empty()` performs `0` writes and returns `0`.

## 2. `frontend/js/consent_banner.js` & `nb_dpdp_consent_v1` Contract
- `localStorage` key: `nb_dpdp_consent_v1`
- Schema stored on explicit user consent:
  ```json
  {
    "version": 1,
    "status": "accepted",
    "essential": true,
    "preferences": true,
    "dpdp_act_2023": true,
    "gdpr_notice": true,
    "timestamp": "<ISO-8601 UTC>"
  }
  ```
- Pre-consent invariants:
  - `document.cookie === ""` (0 cookies set).
  - `localStorage.getItem("nb_dpdp_consent_v1") === null` until user clicks an explicit action button.
  - Banner uses `position: fixed` so document flow and CLS remain `0`.
  - Privacy Policy link triggers `showOfficialModal('privacy')`, bringing `#officialPortalModal` above the banner (`z-index: 999999` vs `9500`).
