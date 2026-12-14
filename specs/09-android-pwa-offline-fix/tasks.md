# Task Breakdown: Android PWA Offline Cold-Launch Fix

- [x] **T01** Create `fix/android-pwa-offline-cold-launch` cleanly off `origin/main` and audit all 19 assets on Flask & live Render.
- [x] **T02** Create SpecKit docs (`specs/09-android-pwa-offline-fix/{spec,plan,tasks,contracts}.md`).
- [x] **T03** Fix `frontend/sw.js` (`CACHE_VERSION = '3.2.0'`), remove `'onrender.com'` self-origin bypass bug, add fault-tolerant `Promise.allSettled` pre-cache with dual `'/'` + `'/index.html'` storage and `{ ignoreSearch: true }` navigate fallback, and mirror identically to `frontend/service-worker.js`.
- [x] **T04** Upgrade `/sw.js` registration (`{ scope: '/', updateViaCache: 'none' }`, mismatched-scope cleanup, `controllerchange`) and visible `Online · Offline Ready` / `Offline · 5,585 Ready` readiness state in `frontend/index.html`.
- [x] **T05** Extend `test_offline_chatbot_pwa.py` with HTTP 200 checks for every `SHELL_ASSETS` entry + `manifest.json` `start_url` + SW navigation fallback assertions.
- [x] **T06** Run all unittest suites, `py_compile`, `node --check`, and Headless Chrome CDP offline WebAPK cold-launch verification (`/`, `/?source=pwa`, `/?demo=1`, `/index.html`, `"bukhar hai"`).
- [x] **T07** Commit, rebase onto `origin/main`, push to GitHub, wait for Render rollout, and probe live `/sw.js` and all `SHELL_ASSETS` on `https://neurobuddyy-ai.onrender.com`.
