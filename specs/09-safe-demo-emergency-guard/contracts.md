# Contracts 09: Safe-Demo Emergency Dispatch & Frontend Interceptor

## 1. Environment Latch Contract
- Variable: `EMERGENCY_LIVE_DISPATCH`
- Default when unset or empty: `"false"` (`is_live_emergency_dispatch_enabled() == False`)
- Truthy opt-in values (case-insensitive, stripped): `"1"`, `"true"`, `"yes"`
- All other values evaluate to `False` (fail-safe closed).

## 2. Backend Endpoint Contracts (`EMERGENCY_LIVE_DISPATCH=false`)
### `GET /api/health` (`200 OK`)
Adds boolean field without removing existing fields:
```json
{
  "status": "healthy",
  "emergency_live_dispatch": false
}
```

### `POST /api/emergency` & `POST /api/emergency-alert` (`200 OK` when valid location or contact provided; `404` when missing both and not `demoMode`)
Preserves all existing fields (`success`, `reference_id`, `tel_number`, `sms_uri`, `hospital_name`, `hospital_phone`, `hospital_email`, `emergency_contact_name`, `emergency_contact_phone`, `regulatory_notice`, `message`, `email_status`, `sms_status`) and includes:
```json
{
  "success": true,
  "simulated": true,
  "dispatch_mode": "demo_safe",
  "real_dispatch_blocked": true,
  "email_status": "simulated_demo_safe",
  "sms_status": "simulated_demo_safe",
  "target_hospital": {
    "name": "Gauhati Medical College",
    "phone": "...",
    "email": "..."
  },
  "gps": null,
  "notice": "Demonstration mode: official emergency email/SMS dispatch simulated safely."
}
```
*(When `demoMode: true` is passed in the request body, existing `demo_mode: true`, `email_status: "demo_simulated"`, and `sms_status: "demo_simulated"` remain intact alongside `simulated: true`, `dispatch_mode: "demo_safe"`, `real_dispatch_blocked: true`.)*

### `POST /api/vitals/family-alert` (`200 OK`)
- Preserves `demoMode` short-circuit, `skipped_no_email`, and 5-minute `cooldown_active` responses.
- When dispatch runs under `EMERGENCY_LIVE_DISPATCH=false`:
  - `send_family_vitals_email(...)` returns `{"status": "simulated_demo_safe"}` without opening `smtplib.SMTP`.
  - Response adds:
    ```json
    {
      "success": true,
      "simulated": true,
      "dispatch_mode": "demo_safe",
      "real_dispatch_blocked": true,
      "email_status": "simulated_demo_safe",
      "sms_status": "simulated_demo_safe",
      "gps": {},
      "notice": "Demonstration mode: official emergency email/SMS dispatch simulated safely."
    }
    ```

### `POST /api/triage/family-summary` (`200 OK`)
- Preserves `demoMode`, `skipped_mild`, `skipped_no_email`, `deduped_session`, and 5-minute `cooldown_active` responses.
- When dispatch runs under `EMERGENCY_LIVE_DISPATCH=false`:
  - `send_triage_family_summary_email(...)` returns `{"status": "simulated_demo_safe"}` without opening `smtplib.SMTP`.
  - Response adds `simulated: true`, `dispatch_mode: "demo_safe"`, `real_dispatch_blocked: true`, `sms_status: "simulated_demo_safe"`, `notice`.

## 3. Frontend Interceptor Contract (`window.NBEmergencyDemoGuard`)
Exposed on `window.NBEmergencyDemoGuard` (and CommonJS `module.exports`):
```ts
interface DemoDispatchAction {
  kind: 'call' | 'sms' | 'hospital_call' | 'family_call' | 'dispatch';
  uri?: string;           // e.g. "tel:108" or "sms:+91...?body=..."
  target?: string;        // e.g. "108", "+919876543210"
  label?: string;         // e.g. "108 National Ambulance", "Gauhati Medical College"
  body?: string;          // decoded SMS preview body if applicable
  source?: string;        // trigger component identifier
  hospitalName?: string;
  gps?: { lat?: number; lng?: number; label?: string } | null;
  vitals?: { tempF?: number; bpm?: number; spo2?: number } | null;
}

interface NBEmergencyDemoGuardAPI {
  readonly SAFE_DEMO_MODE: boolean;
  isSafeDemoActive(): boolean;
  setSafeDemoMode(enabled: boolean): boolean; // internal/test/server-sync use
  syncWithBackendHealth(baseUrl?: string): Promise<boolean>;
  parseEmergencyUri(uri: string): DemoDispatchAction | null;
  simulateAction(actionOrUri: DemoDispatchAction | string): {
    intercepted: true;
    simulated: true;
    dispatch_mode: 'demo_safe';
    action: DemoDispatchAction;
  };
  closeModal(): void;
  getSimulationHistory(): Array<DemoDispatchAction & { timestamp: string }>;
}
```
### Hard Invariants While `isSafeDemoActive() === true`:
1. Clicking ANY `<a href="tel:...">` or `<a href="sms:...">` calls `event.preventDefault()`, `event.stopPropagation()`, and opens `#nbDemoDispatchModal`.
2. Calling `window.open("tel:...")` or `window.open("sms:...")` intercepts the URI, opens `#nbDemoDispatchModal`, and returns `null`.
3. Calling `callAmbulanceNow()` (from `#sosEmergencyModal` button OR 10-second timer reaching 0) routes into `simulateAction({ kind: 'call', uri: 'tel:108', ... })` instead of `window.location.href = 'tel:108'`.
