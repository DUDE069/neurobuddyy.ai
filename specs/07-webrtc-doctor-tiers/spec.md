# Spec 07: 3-Tier RMP Teleconsultation Directory, Pre-Call Patient Brief & Adaptive WebRTC Quality

## 1. Overview
Upgrade NEUROBUDDYY.AI's teleconsultation workflow into a MoHFW Telemedicine Practice Guidelines (2020) and C-DAC eSanjeevani-aligned 3-tier Hub-and-Spoke consultation system with explicit patient consent/identification, automated Pre-Call Patient Brief transmission (`NB_PATIENT_BRIEF` over PeerJS DataChannel + Firestore fallback), dual ICE config (`/api/webrtc-config` & `/api/rtc-config`), and an `RTCPeerConnection.getStats()`-driven adaptive bitrate/audio-only degradation engine resilient to rural Indian mobile networks.

## 2. Parallel Ownership Boundary (Strict)
- **Owned**:
  - `specs/07-webrtc-doctor-tiers/*` (`spec.md`, `plan.md`, `tasks.md`, `contracts.md`)
  - `frontend/js/teleconsult_upgrade.js`
  - Minimal `<script src="/js/teleconsult_upgrade.js">` + doctor hub/call UI mounts in `frontend/index.html`
  - `/api/webrtc-config` route alias in `api/index.py` (pointing to `get_rtc_config()`)
  - `SHELL_ASSETS` sync + cache patch bump in `frontend/sw.js` and `frontend/service-worker.js`
  - `tests/test_webrtc_rmp_tiers.py`
- **Read-Only Integrations**:
  - `localStorage.getItem('latestNeuroScore')`
  - `localStorage.getItem('nb_neuroscore_history')`
  - `window.nbLatestVitalsSnapshot`
- **Untouched**:
  - `api/data/`, `backend/data/`, `services/qa_store.py`, `services/qa_search.py`, `frontend/offline_engine.js`, `frontend/neuroscore_assessment.html`, `health_monitor/`, `backend/app.py`.

## 3. MoHFW 2020 & eSanjeevani 3-Tier RMP Directory
Aligned with the MoHFW Telemedicine Practice Guidelines (2020) & C-DAC eSanjeevani 3-Tier Hub-and-Spoke architecture:
1. **Tier 1 — Free (₹0) (`tier1`)**: *Government / PHC / Community Volunteer RMPs* — primary triage, basic neurological red-flag screening, and referral guidance.
2. **Tier 2 — Low-Cost (₹49–₹149) (`tier2`)**: *Verified Junior MBBS / General RMPs* — general follow-ups, prescription review, and routine neurology screening.
3. **Tier 3 — Specialist (₹299–₹499) (`tier3`)**: *Verified Neurologists (MD/DM Hub)* — escalated NeuroScore assessments and complex neurological cases.

### Compliance & Verification Rules
- **Terminology**: Clinical directory labels and seed profiles adhere strictly to MoHFW Registered Medical Practitioner (RMP) designations.
- **Verification Badges**:
  - `verified === true` -> `Verified RMP` (green badge) + optional registration reference.
  - `verified !== true` -> `Demo / Test Clinician` (amber badge, plus `Demo Test Account — Not Clinically Verified` disclosure).
- **Filter Pills**: `All`, `Free Govt/PHC RMP`, `Low-Cost ₹49–₹149 MBBS RMP`, `Neurologist Specialist`.
- **MoHFW Explicit Patient Consent & Identification Check**:
  - Before initiating any consultation connection, capture and validate:
    - Patient Full Name
    - Patient Age (1–120)
    - Consultation Type (`First Consultation` | `Follow-up Consultation`)
    - Explicit consent checkbox: *"I consent to avail teleconsultation with a Registered Medical Practitioner"* (`consentGiven === true` + ISO-8601 `consentTimestamp`).

## 4. Pre-Call Patient Brief (`NB_PATIENT_BRIEF`)
When a patient connects with a clinician:
1. Assemble a compact `NB_PATIENT_BRIEF` JSON object strictly read-only from:
   - `latestNeuroScore` + `nb_neuroscore_history` (computes trend badge such as `Improving`, `Declining`, `Stable`, or `Single Reading` when present).
   - `window.nbLatestVitalsSnapshot` (pulse `bpm`, `tempF`/`tempC`, `spo2`, `finger`).
   - Recent chat chief complaint (latest patient message in `#chatWindow`, truncated cleanly).
   - MoHFW consent & identification metadata.
2. **Dual Delivery**:
   - **Primary**: PeerJS DataChannel (`peer.connect(...)`) sending `{ type: 'NB_PATIENT_BRIEF', payload }`.
   - **Fallback**: Persisted inside `patientRequests.patientBrief` in Firestore so the doctor sees it immediately upon accepting even before WebRTC media starts.
3. **Doctor UI**: Renders a collapsible **"Patient Clinical Brief"** side card in the doctor's consultation / active call view.

## 5. Adaptive Call Quality State Machine (`getStats()` + `setParameters()`)
Driven by `RTCPeerConnection.getStats()` polled every **2,000 ms** during active calls:
- **States**: `HD Video` (`HD_VIDEO`) -> `Low-Bitrate Video` (`LOW_BITRATE_VIDEO`) -> `Audio-Only Low Data` (`AUDIO_ONLY_LOW_DATA`).
- **Delta & Counter Reset Guards**:
  - Tracks previous `(packetsLost, packetsReceived, ssrc)` per stats stream.
  - Negative `packetsLost` deltas (duplicate packets) are clamped to `0`.
  - SSRC changes or counter resets (`packetsReceived < prev.packetsReceived` or `packetsLost < prev.packetsLost`) reset the delta baseline cleanly without reporting artificial packet loss spikes.
- **Degradation Rules**:
  - **Moderate Loss / High RTT** (`packetLossPct > 5%` OR `rttMs > 350`) for **2 consecutive 2s windows**:
    - Throttle outbound video sender via `RTCRtpSender.getParameters()` -> `encodings[0].maxBitrate = 180000`, `encodings[0].scaleResolutionDownBy = 2`, `degradationPreference = 'maintain-framerate'` -> `sender.setParameters(params)`.
    - State transitions to `Low-Bitrate Video`.
  - **Severe Loss / Weak Rural 4G** (`packetLossPct > 10%` OR `rttMs > 550`) for **2 consecutive 2s windows**:
    - Disable outbound video track (`videoTrack.enabled = false`), keep Opus audio track active, transition to `Audio-Only Low Data`, and display banner: *"Weak mobile network detected — switched to Audio-Only Mode to keep voice crystal clear [Restore Video]"*.
  - **Manual 1-Tap Audio-Only Mode (Low Data)**:
    - Toggleable both pre-call (in the connection modal) and in-call (inside `#activeCallModal`).
