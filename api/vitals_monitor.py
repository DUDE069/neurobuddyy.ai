"""
Real-time ESP vitals ingestion and per-device pairing-code access control.
"""

from collections import deque
from datetime import datetime, timezone
import hmac
import json
import math
import os
import tempfile
import threading
import time
from typing import Any, Dict, Generator, Optional, Tuple


def _parse_optional_float(value: Any) -> Optional[float]:
    if value is None or value == "" or value == "null":
        return None
    if isinstance(value, bool):
        raise ValueError("boolean is not a valid float")
    num = float(value)
    if math.isnan(num) or math.isinf(num):
        return None
    return num


class VitalsStreamStore:
    """Thread-safe store for live ESP sensor readings scoped by Device ID + Pairing Code."""

    def __init__(self, history_maxlen: int = 50, state_file: Optional[str] = None) -> None:
        self._lock = threading.Lock()
        self._seq = 0
        self._history_maxlen = history_maxlen
        self._latest_by_device: Dict[str, Dict[str, Any]] = {}
        self._history_by_device: Dict[str, deque] = {}
        self._device_keys: Dict[str, str] = {}
        self._state_file = state_file or os.getenv("VITALS_STATE_FILE") or os.path.join(
            tempfile.gettempdir(), "neurobuddy_vitals_state.json"
        )
        self._last_loaded_mtime_ns: int = -1
        self._sync_from_disk()

    def _sync_from_disk(self) -> None:
        if not self._state_file:
            return
        try:
            st = os.stat(self._state_file)
            if st.st_mtime_ns == self._last_loaded_mtime_ns:
                return
            with open(self._state_file, "r", encoding="utf-8") as fp:
                data = json.load(fp)
            if not isinstance(data, dict):
                return
            self._seq = max(self._seq, int(data.get("seq", 0)))
            keys = data.get("deviceKeys") or {}
            latest = data.get("latestByDevice") or {}
            history = data.get("historyByDevice") or {}
            if isinstance(keys, dict):
                for k, v in keys.items():
                    if isinstance(k, str) and isinstance(v, str):
                        self._device_keys[k] = v
            if isinstance(latest, dict):
                for k, v in latest.items():
                    if isinstance(k, str) and isinstance(v, dict):
                        cur = self._latest_by_device.get(k)
                        if cur is None or int(v.get("seq", 0)) >= int(cur.get("seq", 0)):
                            self._latest_by_device[k] = v
            if isinstance(history, dict):
                for k, items in history.items():
                    if isinstance(k, str) and isinstance(items, list):
                        self._history_by_device[k] = deque(items[-self._history_maxlen:], maxlen=self._history_maxlen)
            self._last_loaded_mtime_ns = st.st_mtime_ns
        except Exception:
            pass

    def _persist_to_disk(self) -> None:
        if not self._state_file:
            return
        try:
            parent = os.path.dirname(self._state_file)
            if parent:
                os.makedirs(parent, exist_ok=True)
            snapshot = {
                "seq": self._seq,
                "deviceKeys": self._device_keys,
                "latestByDevice": self._latest_by_device,
                "historyByDevice": {k: list(v) for k, v in self._history_by_device.items()},
            }
            fd, tmp_path = tempfile.mkstemp(prefix=".vitals_", suffix=".tmp", dir=parent or None)
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as fp:
                    json.dump(snapshot, fp)
                os.replace(tmp_path, self._state_file)
                self._last_loaded_mtime_ns = os.stat(self._state_file).st_mtime_ns
            except Exception:
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass
        except Exception:
            pass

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
            humidity = _parse_optional_float(payload.get("humidity"))
            lat = _parse_optional_float(payload.get("lat"))
            lng = _parse_optional_float(payload.get("lng"))
            bpm_raw = payload.get("bpm", 0)
            bpm = int(round(float(bpm_raw))) if bpm_raw is not None else 0
        except (TypeError, ValueError) as exc:
            return {"success": False, "error": f"Invalid numeric field: {exc}"}, 400

        # Discard physically implausible DHT11 / pulse spikes so sensor noise cannot trigger false alerts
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
            self._sync_from_disk()
            existing_key = self._device_keys.get(device_id)
            if existing_key is not None and not hmac.compare_digest(existing_key, pairing_code):
                return {"success": False, "error": "Invalid pairingCode for deviceId"}, 403
            self._device_keys[device_id] = pairing_code

            self._seq += 1
            reading: Dict[str, Any] = {
                "seq": self._seq,
                "deviceId": device_id,
                "tempC": round(temp_c, 2) if temp_c is not None else None,
                "humidity": round(humidity, 2) if humidity is not None else None,
                "bpm": max(0, bpm),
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
            self._persist_to_disk()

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
            self._sync_from_disk()
            expected_key = self._device_keys.get(dev)
            if expected_key is None:
                return {
                    "success": True,
                    "linked": True,
                    "deviceRegistered": False,
                    "waitingForDevice": True,
                    "reading": None,
                    "history": [],
                    "serverTimeMs": int(time.time() * 1000),
                }, 200

            if not hmac.compare_digest(expected_key, code):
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


vitals_store = VitalsStreamStore()
