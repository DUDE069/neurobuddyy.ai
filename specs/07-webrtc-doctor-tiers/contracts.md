# Contracts 07: WebRTC ICE Config, 3-Tier RMP Schema, Patient Brief & Adaptive Stats

## 1. Dual ICE Configuration Endpoints
### `GET /api/webrtc-config` & `GET /api/rtc-config`
- **Authentication**: Optional Firebase Auth (`@optional_firebase_auth`). Never fails when `TURN_*` environment variables are unset.
- **Response (`200 OK`) without TURN env vars**:
  ```json
  {
    "success": true,
    "iceServers": [
      { "urls": "stun:stun.l.google.com:19302" },
      { "urls": "stun:stun1.l.google.com:19302" },
      { "urls": "stun:stun2.l.google.com:19302" }
    ]
  }
  ```
- **Response (`200 OK`) when `TURN_URL`, `TURN_USERNAME`, `TURN_CREDENTIAL` are set**:
  ```json
  {
    "success": true,
    "iceServers": [
      { "urls": "stun:stun.l.google.com:19302" },
      { "urls": "stun:stun1.l.google.com:19302" },
      { "urls": "stun:stun2.l.google.com:19302" },
      {
        "urls": "turn:relay.example.org:3478",
        "username": "turn-user",
        "credential": "turn-secret"
      }
    ]
  }
  ```

## 2. 3-Tier RMP Doctor Directory Schema
```ts
type RmpTierId = 'tier1' | 'tier2' | 'tier3';

interface RmpDoctorRecord {
  id: string;
  name: string;
  specialty: string;
  tier: RmpTierId;
  tierLabel: string;
  feeInr: number;
  feeLabel: string;             // "Free (₹0)" | "₹49–₹149" | "₹299–₹499"
  qualification: string;        // e.g. "MBBS (PHC RMP)" | "MBBS, General RMP" | "MD, DM (Neurology)"
  rmpRegistrationNo: string;    // NMC / State Medical Council registration reference
  status: 'available' | 'engaged' | 'offline';
  verified: boolean;
  verificationBadge: 'Verified RMP' | 'Demo / Test Clinician';
  isDemoSeed?: boolean;
  languages?: string[];
}
```

## 3. MoHFW Patient Consent & Identification Check
```ts
interface MoHFWConsentPayload {
  patientName: string;          // non-empty
  age: number;                  // integer 1..120
  consultationType: 'first' | 'followup';
  consentGiven: boolean;        // must be true before initiating request/call
  consentText: 'I consent to avail teleconsultation with a Registered Medical Practitioner';
  consentTimestamp: string;     // ISO-8601 UTC timestamp
}
```

## 4. Pre-Call Patient Brief (`NB_PATIENT_BRIEF`)
Sent over PeerJS DataChannel (`peer.connect(...)`) AND stored in Firestore `patientRequests.patientBrief`:
```ts
interface NBPatientBriefMessage {
  type: 'NB_PATIENT_BRIEF';
  payload: {
    type: 'NB_PATIENT_BRIEF';
    version: '1.0';
    generatedAt: string;
    patient: {
      name: string;
      age: number | null;
      consultationType: 'first' | 'followup';
    };
    consent: {
      given: boolean;
      timestamp: string;
      guideline: 'MoHFW Telemedicine Practice Guidelines 2020';
    };
    neuroScore: {
      score: number;
      category: string;
      trend: 'Improving' | 'Declining' | 'Stable' | 'Single Reading';
      takenAt: string | null;
      riskFlags: string[];
    } | null;
    vitals: {
      bpm: number | null;
      tempF: number | null;
      tempC: number | null;
      spo2: number | null;
      finger: boolean | null;
      capturedAt: string | null;
    } | null;
    chiefComplaint: string | null;
  };
}
```

## 5. Adaptive Call Quality State Machine (`getStats()`)
```ts
type CallQualityState = 'HD_VIDEO' | 'LOW_BITRATE_VIDEO' | 'AUDIO_ONLY_LOW_DATA';

interface StatsAnalysisResult {
  packetLossPct: number;        // clamped >= 0 (negative deltas treated as 0)
  rttMs: number | null;
  jitterMs: number | null;
  ssrcReset: boolean;
  nextSnapshot: {
    ssrc: string | number | null;
    packetsLost: number;
    packetsReceived: number;
    timestamp: number;
  };
}
```
- **Moderate Degradation Trigger**: `(packetLossPct > 5 || (rttMs !== null && rttMs > 350))` for 2 consecutive 2,000 ms polls -> `RTCRtpSender.setParameters` (`maxBitrate: 180000`, `scaleResolutionDownBy: 2`, `degradationPreference: 'maintain-framerate'`), state `LOW_BITRATE_VIDEO`.
- **Severe Degradation Trigger**: `(packetLossPct > 10 || (rttMs !== null && rttMs > 550))` for 2 consecutive 2,000 ms polls -> `videoTrack.enabled = false`, keep Opus audio active, state `AUDIO_ONLY_LOW_DATA`, render restoration banner with `[Restore Video]`.
