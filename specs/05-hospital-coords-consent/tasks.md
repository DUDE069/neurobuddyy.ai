# Tasks 05 — Implementation & Verification Checklist

- [x] **T1 — Baseline Seeding Pipeline**: Update `scripts/sync_hospital_coords.py` to generate/verify `data/baseline_hospitals.json` and seed `data/hospital_locations.db` when external API keys aren't configured.
- [x] **T2 — `HospitalStore` Auto-Seed on Empty DB**: Update `services/hospital_store.py` to call `seed_baseline_if_empty()` when `hospitals` table has `0` rows, ensuring Goalpara, Guwahati GMCH, Jorhat, Dibrugarh, Silchar, AIIMS Delhi, and NIMHANS Bengaluru are always available.
- [x] **T3 — Consent Banner Module**: Create `frontend/js/consent_banner.js` implementing `nb_dpdp_consent_v1`, Official Portal Privacy tab link, `0` pre-consent cookies, and `0` layout shift; wire into `frontend/index.html`, `frontend/sw.js`, and `frontend/service-worker.js`.
- [x] **T4 — Automated Unit & Headless Chrome E2E Verification**: Extend tests for empty-DB baseline seeding and run full Python unit suite + Headless Chrome CDP E2E (`0` console errors, `0` cookies pre-consent, `0` CLS, Privacy tab & consent persistence verified).
- [ ] **T5 — Rebase, Push & Live Render Probe**: Rebase cleanly onto `origin/main`, push via `git push origin HEAD:main`, and verify `https://neurobuddyy-ai.onrender.com/healthz` and `/api/health`.
