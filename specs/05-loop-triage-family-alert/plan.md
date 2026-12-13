# Plan 05: Loop Triage, Family Summary Alert & 4–6h Follow-Up Implementation

## Architecture Decisions
1. **Modular Local CDSS Engine (`frontend/js/loop_triage.js`)**
   - Export UMD module (`window.LoopTriageEngine` in browser, `module.exports` in Node) with pure deterministic FSM functions so Node unit tests and Headless Chrome execute the exact same decision tree.
   - Expose UI controller (`window.LoopTriage`) that binds to `#chatWindow`, `#userInput`, toolbar controls (`#loopTriageStartBtn`, `#endConsultationBtn`, `#demoSimulateRecheckBtn`), `window` `'online'`, `'healthwatch:anomaly'`, and `'neuroscore:decline'`.
   - Store all local state in `localStorage` under `nb_triage_sessions`, `nb_pending_family_summaries`, and `nb_pending_rechecks`. Read family contact from `nb_family_emergency_contact` (or fallback `emergencyContact`).

2. **Chat Integration & Toolbar Hook (`frontend/index.html`)**
   - Mount `<script src="/js/loop_triage.js"></script>` cleanly alongside existing `/js/*.js` scripts.
   - Add minimal toolbar buttons in the chat controls (`Loop Triage`, `End Consultation`, and `?demo=1`-gated `Simulate 6h Follow-Up`).
   - Hook `sendMessage()` so active Loop Triage sessions, Module 0 red flags, and active symptom Turn 0 openings route deterministically through `LoopTriage.onChatSubmit(userText)` before falling through to standard Q&A.

3. **Backend Family Summary Endpoint (`api/index.py`)**
   - Add `POST /api/triage/family-summary` protected with `@limiter.limit("20 per minute")` and `@optional_firebase_auth`.
   - Re-use existing `GMAIL_SENDER` / `GMAIL_APP_PASSWORD` SMTP pattern (`send_triage_family_summary_email`) with strict `_html.escape` sanitization.
   - Enforce defense-in-depth guards: `mild` never emails, `demoMode` simulates without SMTP, per-session dedupe (`sessionId`), and a thread-safe 5-minute (`300s`) cooldown per `(familyEmail, urgency)` bucket so `urgent` escalations (from `"Worse"` or Module 0) are never blocked by an earlier `routine` summary.

4. **Offline PWA Service Worker Sync (`frontend/sw.js` & `frontend/service-worker.js`)**
   - Append `'/js/loop_triage.js'` to `SHELL_ASSETS` and bump `CACHE_VERSION` from `'3.1.2'` to `'3.1.3'` in both `sw.js` and `service-worker.js` (keeping parity).

5. **Verification Plan**
   - `tests/test_loop_triage.py`: Python Flask unit tests + Node VM harness covering Module 0 short-circuit, mild silence, moderate End Consultation + cooldown + offline queue flush, and 4–6h re-check (`Better`, `Same`, `Worse`).
   - Run all existing 10+ unittest suites + `py_compile` for 0 regressions.
   - Live Headless Chrome CDP E2E against `api.index` verifying multi-turn fever triage, End Consultation summary trigger, `?demo=1` 6h re-check escalation, 0 JS console errors, and 0 failed same-origin requests.
