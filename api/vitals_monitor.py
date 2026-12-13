"""
Real-time ESP vitals ingestion, authenticated device claiming, and
Firestore-backed persistence (`iotDevices/{deviceId}`) for stateless workers.

Falls back cleanly to pure in-memory storage when `FIREBASE_SERVICE_ACCOUNT_JSON`
is not configured (local development and unit tests), never relying on `/tmp`
flat JSON files across Render restarts.
"""

from collections import deque
from datetime import datetime, timezone
import hashlib
import hmac
import json
import math
import threading
import time
from typing import Any, Dict, Generator, Optional, Tuple

try:
    from api.firestore_rest import firestore_rest
except ImportError:
    try:
        from firestore_rest import firestore_rest
    except ImportError:
        firestore_rest = None  # type: ignore


def _parse_optional_float(value: Any) -> Optional[float]:
    if value is None or value == "" or value == "null":
        return None
    if isinstance(value, bool):
        raise ValueError("boolean is not a valid float")
    num = float(value)
    if math.isnan(num) or math.isinf(num):
        return None
    return num


def _hash_pairing_code(device_id: str, pairing_code: str) -> str:
    msg = f"nb-iot-v1:{device_id}:{pairing_code}".encode("utf-8")
    return hashlib.sha256(msg).hexdigest()


def _verify_pairing_code(expected_hash: Optional[str], device_id: str, candidate_code: str) -> bool:
    if not expected_hash or not candidate_code:
        return False
    candidate_hash = _hash_pairing_code(device_id, candidate_code)
    return hmac.compare_digest(str(expected_hash), candidate_hash)


class VitalsStreamStore:
    """Thread-safe store for live ESP sensor readings scoped by Device ID + Pairing Code."""

    def __init__(self, history_maxlen: int = 50, state_file: Optional[str] = None) -> None:
        self._lock = threading.Lock()
        self._seq = 0
        self._history_maxlen = history_maxlen
        self._latest_by_device: Dict[str, Dict[str, Any]] = {}
        self._history_by_device: Dict[str, deque] = {}
        self._device_hashes: Dict[str, str] = {}
        self._owner_by_device: Dict[str, str] = {}
        self._alert_cooldowns: Dict[Tuple[str, int], float] = {}
        # Optional explicit state_file is honored ONLY if explicitly passed by caller
        self._state_file = state_file

    @staticmethod
    def _firestore_available() -> bool:
        return bool(firestore_rest is not None and firestore_rest.is_configured())

    def _hydrate_from_firestore(self, device_id: str) -> None:
        if not self._firestore_available():
            return
        try:
            doc = firestore_rest.get_document("iotDevices", device_id)
            if not isinstance(doc, dict):
                return
            code_hash = doc.get("pairingCodeHash")
            owner_uid = doc.get("ownerUid")
            latest = doc.get("latestReading")
            doc_seq = doc.get("seq", 0)
            if isinstance(code_hash, str) and code_hash:
                self._device_hashes[device_id] = code_hash
            if isinstance(owner_uid, str) and owner_uid:
                self._owner_by_device[device_id] = owner_uid
            if isinstance(doc_seq, (int, float)):
                self._seq = max(self._seq, int(doc_seq))
            if isinstance(latest, dict):
                cur = self._latest_by_device.get(device_id)
                if cur is None or int(latest.get("seq", 0)) >= int(cur.get("seq", 0)):
                    self._latest_by_device[device_id] = latest
                    if device_id not in self._history_by_device:
                        self._history_by_device[device_id] = deque([latest], maxlen=self._history_maxlen)
        except Exception:
            pass

    def _persist_to_firestore(self, device_id: str, extra_fields: Dict[str, Any]) -> None:
        if not self._firestore_available():
            return
        try:
            payload: Dict[str, Any] = {
                "deviceId": device_id,
                "seq": self._seq,
                "updatedAt": datetime.now(timezone.utc).isoformat(),
            }
            payload.update(extra_fields)
            firestore_rest.set_document("iotDevices", device_id, payload, merge=True)
        except Exception:
            pass

    def claim_device(
        self,
        device_id: Any,
        pairing_code: Any,
        owner_uid: str,
    ) -> Tuple[Dict[str, Any], int]:
        """Claim ownership of an IoT device for an authenticated user (prevents hijacking)."""
        dev = str(device_id or "").strip().upper()[:64]
        code = str(pairing_code or "").strip()[:64]
        uid = str(owner_uid or "").strip()[:128]
        if not dev or not code or not uid:
            return {"success": False, "error": "deviceId, pairingCode, and authenticated uid are required"}, 400

        code_hash = _hash_pairing_code(dev, code)
        with self._lock:
            self._hydrate_from_firestore(dev)
            existing_owner = self._owner_by_device.get(dev)
            if existing_owner and existing_owner != uid:
                return {"success": False, "error": "This deviceId is already claimed by another account"}, 403

            existing_hash = self._device_hashes.get(dev)
            if existing_hash and existing_owner and not hmac.compare_digest(existing_hash, code_hash):
                return {"success": False, "error": "Invalid pairingCode for claimed device"}, 403

            self._owner_by_device[dev] = uid
            self._device_hashes[dev] = code_hash
            self._persist_to_firestore(
                dev,
                {"ownerUid": uid, "pairingCodeHash": code_hash},
            )

        return {
            "success": True,
            "deviceId": dev,
            "ownerUid": uid,
            "claimed": True,
        }, 200

    def record_reading(self, payload: Any) -> Tuple[Dict[str, Any], int]:
        if not isinstance(payload, dict):
            return {"success": False, "error": "Expected a JSON object payload"}, 400

        device_id = str(payload.get("deviceId") or "").strip().upper()[:64]
        pairing_code = str(payload.get("pairingCode") or payload.get("deviceKey") or "").strip()[:64]

        if not device_id or not pairing_code:
            return {
                "success": False,
                "error": "deviceId and pairingCode are required",
            }, 400

        try:
            temp_c = _parse_optional_float(payload.get("tempC"))
            temp_f = _parse_optional_float(payload.get("tempF"))
            raw_temp = _parse_optional_float(payload.get("temp"))
            if temp_c is None and temp_f is None and raw_temp is not None:
                if raw_temp > 45.0:
                    temp_f = raw_temp
                else:
                    temp_c = raw_temp
            if temp_c is None and temp_f is not None:
                temp_c = (temp_f - 32.0) * 5.0 / 9.0
            spo2 = _parse_optional_float(payload.get("spo2") if "spo2" in payload else payload.get("SpO2"))
            if spo2 is not None and not (0.0 < spo2 <= 100.0):
                spo2 = None
            humidity = _parse_optional_float(payload.get("humidity"))
            lat = _parse_optional_float(payload.get("lat"))
            lng = _parse_optional_float(payload.get("lng"))
            bpm_raw = payload.get("bpm", 0)
            bpm = int(round(float(bpm_raw))) if bpm_raw is not None else 0
        except (TypeError, ValueError) as exc:
            return {"success": False, "error": f"Invalid numeric field: {exc}"}, 400

        if temp_c is not None and not (-20.0 <= temp_c <= 70.0):
            temp_c = None
        if humidity is not None and not (0.0 <= humidity <= 100.0):
            humidity = None
        bpm = max(0, min(260, bpm))

        finger = bool(payload.get("finger", False))
        gps_fix = bool(payload.get("gpsFix", False))

        if gps_fix:
            if lat is None or lng is None or not (-90.0 <= lat <= 90.0) or not (-180.0 <= lng <= 180.0):
                gps_fix = False
                lat = None
                lng = None
        else:
            lat = None
            lng = None

        with self._lock:
            self._hydrate_from_firestore(device_id)
            existing_hash = self._device_hashes.get(device_id)
            if existing_hash is not None and not _verify_pairing_code(existing_hash, device_id, pairing_code):
                return {"success": False, "error": "Invalid pairingCode for deviceId"}, 403

            code_hash = existing_hash or _hash_pairing_code(device_id, pairing_code)
            self._device_hashes[device_id] = code_hash

            self._seq += 1
            reading: Dict[str, Any] = {
                "seq": self._seq,
                "deviceId": device_id,
                "tempC": round(temp_c, 2) if temp_c is not None else None,
                "tempF": round((temp_c * 9.0 / 5.0) + 32.0, 1) if temp_c is not None else None,
                "humidity": round(humidity, 2) if humidity is not None else None,
                "bpm": max(0, bpm),
                "spo2": round(spo2, 1) if spo2 is not None else None,
                "finger": finger,
                "gpsFix": gps_fix,
                "lat": round(lat, 6) if lat is not None else None,
                "lng": round(lng, 6) if lng is not None else None,
                "receivedAt": datetime.now(timezone.utc).isoformat(),
                "receivedAtMs": int(time.time() * 1000),
            }
            self._latest_by_device[device_id] = reading
            if device_id not in self._history_by_device:
                self._history_by_device[device_id] = deque(maxlen=self._history_maxlen)
            self._history_by_device[device_id].append(reading)

            firestore_patch: Dict[str, Any] = {
                "pairingCodeHash": code_hash,
                "latestReading": reading,
            }
            if device_id in self._owner_by_device:
                firestore_patch["ownerUid"] = self._owner_by_device[device_id]
            self._persist_to_firestore(device_id, firestore_patch)

        return {"success": True, "reading": reading}, 200

    def get_latest(
        self,
        device_id: Optional[str] = None,
        pairing_code: Optional[str] = None,
    ) -> Tuple[Dict[str, Any], int]:
        dev = (device_id or "").strip().upper()[:64]
        code = (pairing_code or "").strip()[:64]
        if not dev or not code:
            return {
                "success": False,
                "linked": False,
                "deviceRegistered": False,
                "reading": None,
                "history": [],
                "error": "deviceId and pairingCode are required to view vitals",
            }, 403

        with self._lock:
            self._hydrate_from_firestore(dev)
            expected_hash = self._device_hashes.get(dev)
            if expected_hash is None:
                return {
                    "success": True,
                    "linked": True,
                    "deviceRegistered": False,
                    "waitingForDevice": True,
                    "reading": None,
                    "history": [],
                    "serverTimeMs": int(time.time() * 1000),
                }, 200

            if not _verify_pairing_code(expected_hash, dev, code):
                return {
                    "success": False,
                    "linked": False,
                    "deviceRegistered": True,
                    "reading": None,
                    "history": [],
                    "error": "Invalid pairingCode for this deviceId",
                }, 403

            reading = self._latest_by_device.get(dev)
            history = list(self._history_by_device.get(dev, ()))

        return {
            "success": True,
            "linked": True,
            "deviceRegistered": True,
            "waitingForDevice": reading is None,
            "reading": reading,
            "history": history,
            "serverTimeMs": int(time.time() * 1000),
        }, 200

    def stream_snapshot_sse(
        self,
        device_id: Optional[str] = None,
        pairing_code: Optional[str] = None,
    ) -> Tuple[Generator[str, None, None], int]:
        """Return a single non-blocking SSE snapshot (never pins sync Gunicorn workers)."""
        payload, status = self.get_latest(device_id=device_id, pairing_code=pairing_code)
        if status != 200:
            def err_gen() -> Generator[str, None, None]:
                yield f"event: error\ndata: {json.dumps(payload)}\n\n"
            return err_gen(), status

        def snap_gen() -> Generator[str, None, None]:
            yield "retry: 3000\n\n"
            if payload.get("reading"):
                yield f"event: vitals\ndata: {json.dumps(payload['reading'])}\n\n"
        return snap_gen(), 200

    def check_and_mark_alert_cooldown(
        self,
        device_id: Optional[str],
        level: int,
        cooldown_seconds: int = 300,
        now_ts: Optional[float] = None,
    ) -> Tuple[bool, int]:
        """Enforce per-device + per-level cooldown to prevent SMTP email flooding."""
        dev = (device_id or "default").strip().upper()[:64] or "DEFAULT"
        lvl = int(level)
        now = float(now_ts if now_ts is not None else time.time())
        key = (dev, lvl)
        with self._lock:
            last_ts = self._alert_cooldowns.get(key)
            if last_ts is not None and (now - last_ts) < cooldown_seconds:
                remaining = max(1, int(math.ceil(cooldown_seconds - (now - last_ts))))
                return False, remaining
            self._alert_cooldowns[key] = now
            return True, 0


vitals_store = VitalsStreamStore()
