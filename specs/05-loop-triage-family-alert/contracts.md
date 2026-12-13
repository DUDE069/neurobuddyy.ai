# Contracts 05: Loop Triage FSM, Family Summary API & localStorage Schemas

## 1. Deterministic Finite-State Machine (FSM)
### States
- `IDLE`: No active symptom probing session.
- `PROBING_SEVERITY`: Turn 1 active — awaiting severity, temperature, and onset duration.
- `PROBING_ASSOCIATED`: Turn 2 active — awaiting associated neurological / red-flag symptoms.
- `DISPOSITION_READY`: Turn 3 complete — Clinical Disposition Card rendered (`mild` or `moderate`), 3-minute inactivity auto-evaluator armed.
- `ESCALATED_SOS`: Module 0 red flag or `severe` disposition fired — remaining probing aborted, `#sosEmergencyModal` (`tel:108`) + urgent family alert triggered.
- `CLOSED`: Consultation finalized (`nb_triage_sessions` persisted, summary dispatched/queued if `moderate`, 4h re-check scheduled if `moderate`).

### Clinical Symptom Slots
```ts
interface TriageSlots {
  chiefSymptom: 'fever' | 'headache' | 'dizziness' | 'numbness' | 'vomiting' | 'weakness' | 'neuro_decline' | 'vitals_anomaly' | string | null;
  severity: 'mild' | 'moderate' | 'severe' | null;
  temperatureF: number | null;
  duration: string | null;
  associatedFlags: string[]; // e.g. ['persistent_vomiting', 'confusion', 'vision_changes', 'stiff_neck', 'fainting']
}
```

### Transitions
1. **Any State -> `ESCALATED_SOS`** (Module 0 Short-Circuit):
   - Triggered if `screenModule0RedFlags(inputText, sessionContext)` matches any red flag (`loss_of_consciousness`, `airway_breathing`, `fast_stroke`, `meningism_stiff_neck_fever`, `seizure`, `chest_pain`, `thunderclap_headache`, `head_trauma_bleed`) on Turn 0, 1, 2, or 3.
   - Immediately sets `disposition = 'severe'`, skips any remaining Module 1 turns.
2. **`IDLE` -> `PROBING_SEVERITY`**:
   - Triggered when Module 0 is clear and an active symptom is detected (or manual Loop Triage started).
   - If the opening utterance already carries both severity/temp and duration, slots are pre-filled and FSM advances directly to `PROBING_ASSOCIATED` (or still confirms Turn 2 red-flag check).
3. **`PROBING_SEVERITY` -> `PROBING_ASSOCIATED`**:
   - Extracts `severity`, `temperatureF`, `duration`. If `temperatureF >= 103.0`, immediately upgrades to `ESCALATED_SOS` (`severe`).
4. **`PROBING_ASSOCIATED` -> `DISPOSITION_READY` | `ESCALATED_SOS`**:
   - Module 0 runs first (e.g. `stiff neck` + `fever` -> `ESCALATED_SOS`).
   - Neuro red flags (`confusion`, `vision_changes`, `fainting`, `stiff_neck`) -> `ESCALATED_SOS` (`severe`).
   - Otherwise classifies `mild` (mild severity, temp < 100.4°F, duration < 24h, no associated flags) vs `moderate` (moderate/high severity, temp 100.4–102.9°F, duration >= 1 day, or `persistent_vomiting`).
5. **`DISPOSITION_READY` -> `CLOSED`**:
   - Triggered via **End Consultation** button or 3-minute (`180,000 ms`) inactivity auto-evaluator.

---

## 2. Backend Endpoint: `POST /api/triage/family-summary`
### Request JSON
```json
{
  "sessionId": "triage_1765648200000_ab12",
  "patientName": "Patient",
  "familyEmail": "family@example.com",
  "familyPhone": "+919876543210",
  "chiefSymptom": "fever",
  "severity": "moderate",
  "duration": "1-3 days",
  "temperature": "101.5°F",
  "associatedFlags": [],
  "disposition": "moderate",
  "homeMonitoringSteps": [
    "Rest and stay hydrated with water or ORS.",
    "Check temperature every 4 hours and monitor for stiff neck or confusion."
  ],
  "recheckAt": "2026-12-14T03:30:00.000Z",
  "urgency": "routine",
  "timestamp": "2026-12-13T23:30:00.000Z",
  "demoMode": false
}
```
### Response JSON (`200 OK`)
```json
{
  "success": true,
  "sessionId": "triage_1765648200000_ab12",
  "disposition": "moderate",
  "urgency": "routine",
  "email_status": "sent" | "skipped_mild" | "skipped_no_email" | "skipped_smtp_unconfigured" | "deduped_session" | "cooldown_active" | "demo_simulated" | "failed",
  "cooldown_remaining_s": 0
}
```
### Anti-Spam & Safety Rules
- `disposition === 'mild'` (and `urgency !== 'urgent'`): NEVER sends SMTP email (`email_status: "skipped_mild"`).
- `demoMode === true`: Returns `demo_mode: true`, `email_status: "demo_simulated"` without sending SMTP.
- Per-session dedupe: Duplicate `routine` calls for the same `sessionId` return `email_status: "deduped_session"`.
- 5-minute (`300s`) cooldown: Keyed by `(familyEmail.lower(), urgency)`. Routine summaries within 300s return `email_status: "cooldown_active"` with `cooldown_remaining_s > 0`. Urgent escalations (`urgency: "urgent"`, e.g. Module 0 or 6h re-check `"Worse"`) use the independent `"urgent"` bucket so they are never blocked by an earlier `"routine"` summary.

---

## 3. `localStorage` Schemas
### `nb_triage_sessions` (JSON Array, max 50 entries)
```json
[
  {
    "sessionId": "triage_1765648200000_ab12",
    "chiefSymptom": "fever",
    "severity": "moderate",
    "temperatureF": 101.5,
    "duration": "1-3 days",
    "associatedFlags": [],
    "disposition": "moderate",
    "homeMonitoringSteps": ["..."],
    "familySummaryStatus": "sent",
    "createdAt": "2026-12-13T23:25:00.000Z",
    "updatedAt": "2026-12-13T23:26:00.000Z",
    "closedAt": "2026-12-13T23:27:00.000Z",
    "source": "loop_triage_fsm"
  }
]
```

### `nb_pending_family_summaries` (JSON Array)
```json
[
  {
    "sessionId": "triage_1765648200000_ab12",
    "payload": { "...": "POST /api/triage/family-summary body" },
    "queuedAt": "2026-12-13T23:27:00.000Z",
    "attempts": 1
  }
]
```

### `nb_pending_rechecks` (JSON Array)
```json
[
  {
    "id": "recheck_1765648200000_ab12",
    "sessionId": "triage_1765648200000_ab12",
    "chiefSymptom": "fever",
    "disposition": "moderate",
    "scheduledForMs": 1765662600000,
    "createdAt": "2026-12-13T23:27:00.000Z",
    "status": "pending",
    "resolvedAt": null,
    "outcome": null
  }
]
```
- `status`: `'pending' | 'better' | 'same' | 'worse'`
- Default scheduling window for `moderate` consultations: `now + 4 * 60 * 60 * 1000` (4 hours, within the 4–6 hour re-check window).
