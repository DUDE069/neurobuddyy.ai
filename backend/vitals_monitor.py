"""
Real-time ESP vitals ingestion, SSE streaming, and coordinate-based hospital lookup.
"""

from collections import deque
from datetime import datetime, timezone
import json
import math
import queue
import threading
import time
from typing import Any, Dict, Generator, List, Optional, Tuple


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
    """Thread-safe in-memory store for live ESP sensor readings and SSE subscribers."""

    def __init__(self, history_maxlen: int = 50) -> None:
        self._lock = threading.Lock()
        self._seq = 0
        self._history_maxlen = history_maxlen
        self._latest_global: Optional[Dict[str, Any]] = None
        self._latest_by_device: Dict[str, Dict[str, Any]] = {}
        self._history_by_device: Dict[str, deque] = {}
        self._subscribers: List[queue.Queue] = []

    def record_reading(self, payload: Any) -> Tuple[Dict[str, Any], int]:
        if not isinstance(payload, dict):
            return {"success": False, "error": "Expected a JSON object payload"}, 400

        try:
            temp_c = _parse_optional_float(payload.get("tempC"))
            humidity = _parse_optional_float(payload.get("humidity"))
            lat = _parse_optional_float(payload.get("lat"))
            lng = _parse_optional_float(payload.get("lng"))
            bpm_raw = payload.get("bpm", 0)
            bpm = int(round(float(bpm_raw))) if bpm_raw is not None else 0
        except (TypeError, ValueError) as exc:
            return {"success": False, "error": f"Invalid numeric field: {exc}"}, 400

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

        device_id = str(payload.get("deviceId") or "esp-default").strip()[:64] or "esp-default"

        with self._lock:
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
            self._latest_global = reading
            self._latest_by_device[device_id] = reading
            if device_id not in self._history_by_device:
                self._history_by_device[device_id] = deque(maxlen=self._history_maxlen)
            self._history_by_device[device_id].append(reading)

            encoded = json.dumps(reading)
            dead_queues: List[queue.Queue] = []
            for sub_q in self._subscribers:
                try:
                    sub_q.put_nowait(encoded)
                except queue.Full:
                    try:
                        sub_q.get_nowait()
                        sub_q.put_nowait(encoded)
                    except Exception:
                        dead_queues.append(sub_q)
            for dead in dead_queues:
                if dead in self._subscribers:
                    self._subscribers.remove(dead)

        return {"success": True, "reading": reading}, 200

    def get_latest(self, device_id: Optional[str] = None) -> Dict[str, Any]:
        with self._lock:
            if device_id:
                reading = self._latest_by_device.get(device_id)
                history = list(self._history_by_device.get(device_id, ()))
            else:
                reading = self._latest_global
                dev = reading["deviceId"] if reading else "esp-default"
                history = list(self._history_by_device.get(dev, ()))

        return {
            "success": True,
            "reading": reading,
            "history": history,
            "serverTimeMs": int(time.time() * 1000),
        }

    def subscribe(self) -> queue.Queue:
        sub_q: queue.Queue = queue.Queue(maxsize=32)
        with self._lock:
            self._subscribers.append(sub_q)
        return sub_q

    def unsubscribe(self, sub_q: queue.Queue) -> None:
        with self._lock:
            if sub_q in self._subscribers:
                self._subscribers.remove(sub_q)

    def stream_events(self, device_id: Optional[str] = None) -> Generator[str, None, None]:
        sub_q = self.subscribe()
        try:
            yield "retry: 3000\n\n"
            snapshot = self.get_latest(device_id=device_id)
            if snapshot.get("reading"):
                yield f"event: vitals\ndata: {json.dumps(snapshot['reading'])}\n\n"

            while True:
                try:
                    encoded = sub_q.get(timeout=15.0)
                    if device_id:
                        parsed = json.loads(encoded)
                        if parsed.get("deviceId") != device_id:
                            continue
                    yield f"event: vitals\ndata: {encoded}\n\n"
                except queue.Empty:
                    yield ": keepalive\n\n"
        finally:
            self.unsubscribe(sub_q)


def _haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return r * 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def find_nearest_hospital(
    hospitals_db: Dict[str, Any],
    lat: float,
    lng: float,
) -> Optional[Tuple[str, str, Dict[str, Any], float]]:
    """Find the closest hospital entry with coordinates in hospitals_db."""
    best: Optional[Tuple[str, str, Dict[str, Any], float]] = None
    for state, districts in hospitals_db.items():
        if not isinstance(districts, dict):
            continue
        for district, entries in districts.items():
            items = entries if isinstance(entries, list) else [entries]
            for h in items:
                if not isinstance(h, dict):
                    continue
                coords = h.get("coordinates")
                if not isinstance(coords, dict):
                    continue
                try:
                    h_lat = float(coords["lat"])
                    h_lng = float(coords["lng"])
                except (KeyError, TypeError, ValueError):
                    continue
                dist = _haversine_km(lat, lng, h_lat, h_lng)
                if best is None or dist < best[3]:
                    best = (state, district, h, round(dist, 2))
    return best


vitals_store = VitalsStreamStore()
