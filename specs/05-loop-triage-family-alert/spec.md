# Spec 05: Loop Triage, NHS Pathways Safety Gate, Family Summary Alert & 4–6h Re-Check Loop

## 1. Overview
NEUROBUDDYY.AI Pillar 5 implements a deterministic, offline-capable clinical Loop Triage engine (`frontend/js/loop_triage.js`), minimal chat & toolbar mount (`frontend/index.html`), a family consultation summary endpoint (`POST /api/triage/family-summary` in `api/index.py`), and service worker shell synchronization (`frontend/sw.js` & `frontend/service-worker.js`).

## 2. Parallel Ownership Boundary (Strict)
- **Owned**:
  - `specs/05-loop-triage-family-alert/*`
  - `frontend/js/loop_triage.js`
  - Minimal `<script src="/js/loop_triage.js">` mount, chat toolbar hook (`End Consultation`, `Loop Triage`, `?demo=1` `Simulate 6h Follow-Up`), and `sendMessage` hook in `frontend/index.html`
  - `POST /api/triage/family-summary` + `send_triage_family_summary_email` + 5-min anti-spam guard in `api/index.py` (leaving `backend/app.py` untouched as the 40-line wrapper)
  - `SHELL_ASSETS` + cache patch bump in `frontend/sw.js` and `frontend/service-worker.js`
  - `tests/test_loop_triage.py`
- **Untouched**:
  - `api/data/`, `backend/data/`, `services/qa_store.py`, `services/qa_search.py`, `frontend/offline_engine.js`, `frontend/neuroscore_assessment.html`, WebRTC PeerJS functions, `health_monitor/`, and `backend/app.py`.

## 3. Reverse-Engineered Reference Architectures
### 3.1 NHS Pathways Two-Module Safety Architecture
1. **Module 0 — Immediate Red-Flag Short-Circuit ("If in doubt, shout")**:
   - Runs **first** on **every turn** (Turn 0, Turn 1, Turn 2, Turn 3) against both the current utterance and cumulative session context (e.g., `fever` on Turn 0 + `stiff neck` on Turn 2).
   - Screens for life-threatening neurological and systemic red flags (English + Hinglish + Assamese Romanized):
     - Loss of consciousness / unresponsive (`unconscious`, `passed out`, `fainted`, `behosh`)
     - Airway / breathing distress (`can't breathe`, `difficulty breathing`, `shortness of breath`, `blue lips`, `saas lene me dikkat`, `sah lobo pora nai`)
     - FAST stroke signs (`face drooping`, `one-sided weakness`, `arm weakness`, `slurred speech`, `muh tedha ho gaya`, `chehra latak`, `lakwa`)
     - Meningism (`stiff neck` + `fever` / `fever with stiff neck` / `meningitis`)
     - Seizure (`seizure > 5 min`, `convulsion`, `mirgi`, `miri`, `jhatkhe`)
     - Cardiac chest pain (`chest pain`, `chest pressure`, `seene me dard`, `bukut bikh`)
     - Thunderclap headache / head trauma bleeding (`thunderclap headache`, `worst headache`, `blood from ear`, `ear bleeding`)
   - **Action**: Immediately aborts any remaining probing questions, sets `disposition = 'severe'`, `state = 'ESCALATED_SOS'`, opens `#sosEmergencyModal` (`tel:108`), and dispatches an urgent family alert without waiting for consultation end.
2. **Module 1 — Structured Slot-Filling Probing**:
   - Activates when Module 0 is clear and an active symptom (`fever`, `headache`/`migraine`, `dizziness`/`vertigo`, `numbness`/`tingling`, `vomiting`, `post-fever weakness`) is detected (or started manually).
   - Guides the patient through 2–3 quick tappable chip / free-text turns:
     - **Turn 1 (`PROBING_SEVERITY`)**: Severity, measured temperature (°F/°C), and onset duration.
     - **Turn 2 (`PROBING_ASSOCIATED`)**: Associated neurological & red-flag check (stiff neck, confusion, vision changes, fainting, inability to keep fluids down).
     - **Turn 3 (`DISPOSITION_READY`)**: Synthesizes a structured **Clinical Disposition Card** (`mild`, `moderate`, or `severe`).

### 3.2 `dnspangler/openTriage` Local GDPR-Safe CDSS Pattern
- The entire FSM decision tree, slot parser, Module 0 red-flag classifier, and disposition calculator run 100% locally in `frontend/js/loop_triage.js`.
- Zero external LLM API dependency: multi-turn loop triage works identically in Airplane Mode / offline PWA mode.

## 4. Post-Conversation Risk Classifier, Family Summary & 4–6h Re-Check Loop
1. **End Consultation & 3-Minute Inactivity Auto-Evaluator**:
   - Chat action bar provides an **End Consultation** button (`#endConsultationBtn`) alongside a 3-minute (`180,000 ms`) inactivity auto-evaluator once a triage session reaches `DISPOSITION_READY`.
   - **`mild`**: Saved silently to `localStorage` (`nb_triage_sessions`). NEVER sends a family email.
   - **`moderate`**: Automatically `POST`s a calm, structured summary to `/api/triage/family-summary` (patient name, chief symptom, duration, severity, home monitoring steps, timestamp). Enforces per-session dedupe + 5-minute cooldown. If offline (`!navigator.onLine` or network failure), queues payload in `nb_pending_family_summaries` and flushes automatically on `window` `'online'`. If no family email is configured, displays a non-blocking banner prompting the user to add one.
   - **`severe`**: Escalates immediately to Emergency SOS (`#sosEmergencyModal` + `tel:108` + urgent family alert) without waiting for chat end.
2. **4–6 Hour Timed Re-Check Loop (`nb_pending_rechecks`)**:
   - Every finalized `moderate` session schedules a re-check at `now + 4 hours` (`14,400,000 ms`).
   - On page load when `now >= scheduledForMs`, or immediately when triggered via the `?demo=1` **"⏱️ Simulate 6h Follow-Up"** button, displays an in-app follow-up card: *"Earlier you reported [symptom]. How are you feeling now?"* with 3 actions:
     - **Better**: Marks the re-check resolved in `nb_pending_rechecks`.
     - **Same**: Advises scheduling a doctor consultation within 24h and sends an updated status summary if family email is configured.
     - **Worse**: Immediately upgrades risk to `severe`, dispatches an urgent family alert (`/api/triage/family-summary` with `urgency: "urgent"`), and prompts urgent doctor / `#sosEmergencyModal` (`108`) escalation.
3. **Passive Event Integration**:
   - Listens to `window` `'healthwatch:anomaly'` (live in `436d357`) and `'neuroscore:decline'` (future Pillar 6 contract) to surface or initiate contextual triage checks seamlessly.
