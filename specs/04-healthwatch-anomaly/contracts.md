# Contracts 04: Telemetry, CustomEvent & Emergency API Contracts

## 1. ESP8266 / Wearable Telemetry Payload (`POST /api/vitals`)
```json
{
  "deviceId": "NB-MODEL-01",
  "pairingCode": "749215",
  "tempC": 38.5,
  "tempF": 101.3,
  "temp": 38.5,
  "humidity": 62.0,
  "bpm": 110,
  "spo2": 93.0,
  "finger": true,
  "gpsFix": true,
  "lat": 26.1445,
  "lng": 91.7362
}
```
### Unit Normalization Rules
- If `tempC` is provided -> `tempF = round(tempC * 9 / 5 + 32, 1)`.
- If only `tempF` is provided -> `tempC = round((tempF - 32) * 5 / 9, 2)`.
- If unitless `temp` is provided (`tempC` and `tempF` absent):
  - `temp > 45.0` -> interpreted as °F (`tempF = temp`, `tempC = (temp - 32) * 5 / 9`).
  - `temp <= 45.0` -> interpreted as °C (`tempC = temp`, `tempF = temp * 9 / 5 + 32`).
- `spo2` / `SpO2` is optional; valid range `0.0 <= spo2 <= 100.0` (values `<= 0` or out of range treated as `null` / sensor absent).

## 2. Browser `CustomEvent` Contract (`window` -> `'healthwatch:anomaly'`)
Dispatched whenever a clinical anomaly (`level` `1`, `2`, or `3`) passes the 3-sample median filter, 2-reading debounce, and 5-minute per-level cooldown:
```ts
interface HealthwatchAnomalyDetail {
  level: 1 | 2 | 3;
  reason: string;
  vitals: {
    bpm: number;
    finger: boolean;
    tempC: number | null;
    tempF: number | null;
    spo2: number | null;
    humidity: number | null;
    deviceId: string | null;
    seq: number | string | null;
  };
  gps: {
    gpsFix: boolean;
    lat: number;
    lng: number;
    source: 'hardware_gps' | 'browser_geolocation' | 'fallback_coords';
    label: string;
  };
  timestamp: string; // ISO-8601 UTC timestamp
  demoMode: boolean;
}
```

## 3. Emergency & Family Alert Endpoints
### `POST /api/vitals/family-alert`
Used for silent Level 1 family Gmail notification (when `familyEmail` is configured) or Level 2 family urgent notification:
- Request:
  ```json
  {
    "deviceId": "NB-MODEL-01",
    "level": 1,
    "reason": "Moderate Fever (101.8°F)",
    "familyEmail": "family@example.com",
    "familyPhone": "+919876543210",
    "patientName": "Patient",
    "vitals": { "bpm": 98, "tempF": 101.8, "tempC": 38.78, "spo2": 97 },
    "gps": { "lat": 26.1445, "lng": 91.7362, "gpsFix": true },
    "demoMode": false
  }
  ```
- Response (`200 OK`):
  `{ "success": true, "level": 1, "email_status": "sent" | "skipped_no_email" | "cooldown_active" | "demo_simulated" | "failed", "cooldown_remaining_s": 0 }`

### `POST /api/emergency` (and `/api/emergency-alert`)
- Legacy contract preserved: `{}` -> `404`, valid `{ state, district, area }` -> `200`.
- Extended optional fields: `anomalyLevel` (`2` or `3`), `reason`, `vitals`, `gps`, `familyEmail`, `familyPhone`, `demoMode` (`boolean`).
- When `demoMode: true`, returns `200` with `demo_mode: true`, `email_status: "demo_simulated"`, `sms_status: "demo_simulated"` without sending real hospital/family emails or SMS.
