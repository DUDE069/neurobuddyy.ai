"""
Dual-Provider Hospital Location & Coordinate Verification Service (`services/locationResolver.py`).

Providers:
  - Provider A (Primary): Google Places API (New) Text Search (`places:searchText`)
  - Provider B (Secondary Verifier & Rural Fallback): Mappls (MapmyIndia) Geocode API

Never exposes API keys to the frontend and never fabricates manual coordinates.
"""

from datetime import datetime, timezone
import logging
import math
import os
import re
import time
from typing import Any, Dict, List, Optional, Tuple

import requests

from services.hospital_store import (
    HospitalStore,
    build_search_query,
    default_hospital_store,
    normalize_query,
)
from services.mapsUrl import build_directions_url, build_google_maps_url

logger = logging.getLogger("neurobuddyy.location_resolver")

GOOGLE_PLACES_TEXT_SEARCH_URL = "https://places.googleapis.com/v1/places:searchText"
GOOGLE_PLACES_DETAILS_BASE_URL = "https://places.googleapis.com/v1/places"
MAPPLS_GEOCODE_URL = "https://search.mappls.com/search/address/geocode"
OSM_NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"

# Strict SKU-conscious FieldMask (no Enterprise fields)
GOOGLE_PLACES_FIELD_MASK = (
    "places.id,places.displayName,places.formattedAddress,"
    "places.location,places.googleMapsUri,places.primaryType,places.businessStatus"
)

# Validation bounding boxes (lat_min, lat_max, lng_min, lng_max)
INDIA_BBOX = (6.5, 37.6, 68.0, 97.5)
STATE_BBOXES: Dict[str, Tuple[float, float, float, float]] = {
    "assam": (24.0, 28.0, 89.5, 96.1),
    "delhi": (28.4, 28.9, 76.8, 77.4),
    "maharashtra": (15.6, 22.1, 72.6, 80.9),
    "karnataka": (11.5, 18.5, 74.0, 78.6),
    "tamil nadu": (8.0, 13.6, 76.2, 80.4),
    "west bengal": (21.5, 27.3, 85.8, 89.9),
    "gujarat": (20.1, 24.7, 68.1, 74.5),
    "rajasthan": (23.0, 30.2, 69.5, 78.3),
    "uttar pradesh": (23.8, 30.4, 77.0, 84.7),
}

HAVERSINE_AGREEMENT_KM = 1.5
MAX_BIAS_RADIUS_METERS = 50000.0

_HEALTHCARE_PRIMARY_TYPES = frozenset({
    "hospital",
    "medical_clinic",
    "clinic",
    "doctor",
    "health",
    "medical_center",
    "emergency_room",
    "pharmacy",
    "physiotherapist",
    "dental_clinic",
})

_GENERIC_AREA_TYPES = frozenset({
    "locality",
    "sublocality",
    "sublocality_level_1",
    "administrative_area_level_1",
    "administrative_area_level_2",
    "administrative_area_level_3",
    "political",
    "postal_code",
    "country",
})

_HEALTHCARE_NAME_KEYWORDS = (
    "hospital",
    "clinic",
    "medical",
    "health",
    "phc",
    "chc",
    "nursing",
    "trauma",
    "neuro",
    "institute",
    "aiims",
    "care",
    "dispensary",
    "icu",
)


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Compute great-circle distance in kilometers between two WGS-84 points."""
    r = 6371.0
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return r * 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def is_within_bounding_box(
    lat: Optional[float],
    lng: Optional[float],
    state: Optional[str] = None,
) -> Tuple[bool, Optional[str]]:
    """Validate WGS-84 coordinates against India bounds and optional target state bounds."""
    if lat is None or lng is None:
        return False, "Missing coordinates"
    try:
        lat_f = float(lat)
        lng_f = float(lng)
    except (TypeError, ValueError):
        return False, "Non-numeric coordinates"

    if math.isnan(lat_f) or math.isnan(lng_f):
        return False, "NaN coordinates"

    lat_min, lat_max, lng_min, lng_max = INDIA_BBOX
    if not (lat_min <= lat_f <= lat_max and lng_min <= lng_f <= lng_max):
        return False, f"Coordinates ({lat_f:.6f}, {lng_f:.6f}) fall outside India bounding box"

    norm_state = normalize_query(state or "")
    if norm_state and norm_state in STATE_BBOXES:
        s_lat_min, s_lat_max, s_lng_min, s_lng_max = STATE_BBOXES[norm_state]
        if not (s_lat_min <= lat_f <= s_lat_max and s_lng_min <= lng_f <= s_lng_max):
            return False, (
                f"Coordinates ({lat_f:.6f}, {lng_f:.6f}) fall outside {state} bounding box "
                f"[{s_lat_min}..{s_lat_max}, {s_lng_min}..{s_lng_max}]"
            )

    return True, None


def _is_healthcare_candidate(place: Dict[str, Any]) -> Tuple[bool, Optional[str]]:
    """Validate business status and healthcare type/name sanity."""
    status = str(place.get("businessStatus") or "").upper()
    if status == "CLOSED_PERMANENTLY":
        return False, "Google Places reports CLOSED_PERMANENTLY"

    primary_type = str(place.get("primaryType") or "").lower().strip()
    display_name = ""
    dn = place.get("displayName")
    if isinstance(dn, dict):
        display_name = str(dn.get("text") or "")
    elif dn is not None:
        display_name = str(dn)
    name_lower = display_name.lower()

    has_health_kw = any(kw in name_lower for kw in _HEALTHCARE_NAME_KEYWORDS)

    if primary_type in _GENERIC_AREA_TYPES:
        return False, f"Generic geographic centroid returned (primaryType={primary_type})"

    if primary_type and primary_type not in _HEALTHCARE_PRIMARY_TYPES and not has_health_kw:
        return False, f"Result is not a healthcare facility (primaryType={primary_type}, name='{display_name}')"

    return True, None


def _score_google_candidate(place: Dict[str, Any], target_name: str) -> int:
    score = 0
    primary_type = str(place.get("primaryType") or "").lower().strip()
    if primary_type in _HEALTHCARE_PRIMARY_TYPES:
        score += 50
    elif primary_type in _GENERIC_AREA_TYPES:
        score -= 40

    dn = place.get("displayName")
    disp = str(dn.get("text") if isinstance(dn, dict) else (dn or "")).lower()
    if any(kw in disp for kw in _HEALTHCARE_NAME_KEYWORDS):
        score += 20

    target_tokens = {t for t in re.findall(r"[a-z0-9]+", (target_name or "").lower()) if len(t) > 2}
    disp_tokens = set(re.findall(r"[a-z0-9]+", disp))
    if target_tokens and disp_tokens:
        score += len(target_tokens & disp_tokens) * 10

    if str(place.get("businessStatus") or "").upper() == "OPERATIONAL":
        score += 10
    elif str(place.get("businessStatus") or "").upper() == "CLOSED_PERMANENTLY":
        score -= 60
    return score


class LocationResolver:
    """
    Fault-tolerant dual-provider geocoding & verification resolver with DB-first caching.
    """

    def __init__(
        self,
        store: Optional[HospitalStore] = None,
        timeout_seconds: float = 10.0,
        max_retries: int = 3,
        delay_ms: int = 250,
        cache_ttl_seconds: Optional[int] = None,
    ) -> None:
        self.store = store or default_hospital_store
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.delay_ms = delay_ms
        self.cache_ttl_seconds = cache_ttl_seconds
        self._mem_cache: Dict[str, Tuple[float, Dict[str, Any]]] = {}
        self._last_api_call_ts = 0.0

    @staticmethod
    def _google_api_key() -> str:
        return os.getenv("GOOGLE_PLACES_API_KEY", "").strip()

    @staticmethod
    def _mappls_token() -> str:
        return os.getenv("MAPPLS_ACCESS_TOKEN", "").strip()

    def _throttle(self) -> None:
        if self.delay_ms <= 0:
            return
        elapsed_ms = (time.monotonic() - self._last_api_call_ts) * 1000.0
        if elapsed_ms < self.delay_ms:
            time.sleep((self.delay_ms - elapsed_ms) / 1000.0)
        self._last_api_call_ts = time.monotonic()

    def _request_with_backoff(self, method: str, url: str, **kwargs: Any) -> Optional[requests.Response]:
        self._throttle()
        for attempt in range(self.max_retries):
            try:
                resp = requests.request(method, url, timeout=self.timeout_seconds, **kwargs)
                if resp.status_code == 429 or resp.status_code >= 500:
                    wait_s = 0.5 * (2 ** attempt)
                    logger.warning("HTTP %s from %s; retrying in %.1fs", resp.status_code, url, wait_s)
                    time.sleep(wait_s)
                    continue
                return resp
            except requests.RequestException as exc:
                wait_s = 0.5 * (2 ** attempt)
                logger.warning("Request error (%s) for %s; retry %d/%d", exc, url, attempt + 1, self.max_retries)
                if attempt + 1 < self.max_retries:
                    time.sleep(wait_s)
        return None

    def query_google_places(
        self,
        text_query: str,
        target_name: str = "",
        location_bias: Optional[Dict[str, float]] = None,
    ) -> Optional[Dict[str, Any]]:
        """Provider A: Google Places API (New) Text Search."""
        api_key = self._google_api_key()
        if not api_key:
            logger.info("GOOGLE_PLACES_API_KEY not configured; skipping Google Places.")
            return None

        headers = {
            "Content-Type": "application/json",
            "X-Goog-Api-Key": api_key,
            "X-Goog-FieldMask": GOOGLE_PLACES_FIELD_MASK,
        }
        body: Dict[str, Any] = {
            "textQuery": text_query,
            "maxResultCount": 3,
        }
        if isinstance(location_bias, dict) and location_bias.get("latitude") is not None and location_bias.get("longitude") is not None:
            radius = min(float(location_bias.get("radius", MAX_BIAS_RADIUS_METERS)), MAX_BIAS_RADIUS_METERS)
            body["locationBias"] = {
                "circle": {
                    "center": {
                        "latitude": float(location_bias["latitude"]),
                        "longitude": float(location_bias["longitude"]),
                    },
                    "radius": radius,
                }
            }

        resp = self._request_with_backoff("POST", GOOGLE_PLACES_TEXT_SEARCH_URL, headers=headers, json=body)
        if resp is None or resp.status_code != 200:
            if resp is not None:
                logger.warning("Google Places error HTTP %d: %s", resp.status_code, resp.text[:200])
            return None

        data = resp.json() if resp.content else {}
        places: List[Dict[str, Any]] = data.get("places") or []
        if not places:
            return None

        ranked = sorted(places, key=lambda p: _score_google_candidate(p, target_name or text_query), reverse=True)
        best = ranked[0]
        loc = best.get("location") or {}
        dn = best.get("displayName")
        disp_name = dn.get("text") if isinstance(dn, dict) else dn
        sanity_ok, sanity_reason = _is_healthcare_candidate(best)

        return {
            "place_id": best.get("id"),
            "name": str(disp_name or target_name or "").strip(),
            "formatted_address": best.get("formattedAddress"),
            "latitude": loc.get("latitude"),
            "longitude": loc.get("longitude"),
            "google_maps_uri": best.get("googleMapsUri"),
            "primary_type": best.get("primaryType"),
            "business_status": best.get("businessStatus"),
            "sanity_ok": sanity_ok,
            "sanity_reason": sanity_reason,
        }

    def query_mappls_geocode(self, address: str) -> Optional[Dict[str, Any]]:
        """Provider B: Mappls (MapmyIndia) Geocode API."""
        token = self._mappls_token()
        if not token:
            logger.info("MAPPLS_ACCESS_TOKEN not configured; skipping Mappls.")
            return None

        params = {
            "address": address,
            "access_token": token,
        }
        resp = self._request_with_backoff("GET", MAPPLS_GEOCODE_URL, params=params)
        if resp is None or resp.status_code != 200:
            if resp is not None:
                logger.warning("Mappls error HTTP %d: %s", resp.status_code, resp.text[:200])
            return None

        data = resp.json() if resp.content else {}
        cop = data.get("copResults")
        if isinstance(cop, list):
            cop = cop[0] if cop else None
        if not isinstance(cop, dict) or not cop:
            return None

        lat = cop.get("latitude") if cop.get("latitude") is not None else cop.get("lat")
        lng = cop.get("longitude") if cop.get("longitude") is not None else cop.get("lng")
        try:
            lat_f = float(lat) if lat is not None else None
            lng_f = float(lng) if lng is not None else None
        except (TypeError, ValueError):
            lat_f, lng_f = None, None

        return {
            "mappls_eloc": cop.get("eLoc") or cop.get("eloc"),
            "formatted_address": cop.get("formattedAddress") or cop.get("address"),
            "latitude": lat_f,
            "longitude": lng_f,
        }

    def query_osm_nominatim(
        self,
        query_text: str,
        district: str = "",
        state: str = "",
    ) -> Optional[Dict[str, Any]]:
        """Free OpenStreetMap Nominatim fallback when Google/Mappls keys are absent."""
        candidates = self.search_hospitals_osm(query_text=query_text, district=district, state=state, limit=1)
        return candidates[0] if candidates else None

    def search_hospitals_osm(
        self,
        query_text: str = "",
        district: str = "",
        state: str = "",
        limit: int = 4,
    ) -> List[Dict[str, Any]]:
        """Query free OpenStreetMap Nominatim for hospitals near an area without API keys."""
        q = (query_text or "").strip() or build_search_query("hospital", district=district, state=state)
        resp = self._request_with_backoff(
            "GET",
            OSM_NOMINATIM_URL,
            params={
                "q": q,
                "format": "json",
                "limit": max(5, limit * 2),
                "countrycodes": "in",
                "addressdetails": 1,
            },
            headers={"User-Agent": "NeuroBuddyyAI/2.0 (educational-prototype)"},
        )
        if resp is None or resp.status_code != 200:
            return []
        try:
            data = resp.json() if resp.content else []
        except Exception:
            return []
        if not isinstance(data, list):
            return []

        results: List[Dict[str, Any]] = []
        seen_names = set()
        for item in data:
            if not isinstance(item, dict):
                continue
            lat = item.get("lat")
            lng = item.get("lon")
            ok_bbox, _ = is_within_bounding_box(lat, lng, state=state)
            if not ok_bbox:
                continue
            disp_full = str(item.get("display_name") or "").strip()
            short_name = str(item.get("name") or disp_full.split(",")[0] or "").strip()
            item_class = str(item.get("class") or "").lower()
            item_type = str(item.get("type") or "").lower()
            is_health = (
                item_class in ("amenity", "healthcare")
                or item_type in ("hospital", "clinic", "doctors")
                or any(kw in disp_full.lower() for kw in _HEALTHCARE_NAME_KEYWORDS)
            )
            if not is_health or not short_name:
                continue
            key = short_name.lower()
            if key in seen_names:
                continue
            seen_names.add(key)
            lat_f, lng_f = float(lat), float(lng)
            rec = {
                "name": short_name,
                "hospital": short_name,
                "formatted_address": disp_full,
                "latitude": lat_f,
                "longitude": lng_f,
                "place_id": None,
                "mappls_eloc": None,
                "google_maps_uri": None,
                "coord_source": "osm_nominatim_fallback",
                "confidence_score": 65,
                "is_verified": False,
                "phone": None,
                "email": None,
                "coordinates": {"lat": lat_f, "lng": lng_f},
            }
            rec["maps_url"] = build_google_maps_url(rec)
            rec["directions_url"] = build_directions_url(rec)
            results.append(rec)
            if len(results) >= limit:
                break
        return results

    def refresh_place_id(self, place_id: str) -> Optional[str]:
        """IDs-only Place Details lookup for annual Place ID refresh."""
        api_key = self._google_api_key()
        if not api_key or not place_id:
            return None
        url = f"{GOOGLE_PLACES_DETAILS_BASE_URL}/{place_id}"
        headers = {
            "X-Goog-Api-Key": api_key,
            "X-Goog-FieldMask": "id",
        }
        resp = self._request_with_backoff("GET", url, headers=headers)
        if resp is None or resp.status_code != 200:
            return None
        data = resp.json() if resp.content else {}
        return data.get("id")

    def resolve_and_validate(
        self,
        name: str,
        town: str = "",
        district: str = "",
        state: str = "",
        search_query: Optional[str] = None,
        location_bias: Optional[Dict[str, float]] = None,
        cross_verify_mappls: bool = True,
        allow_osm_fallback: bool = False,
    ) -> Dict[str, Any]:
        """
        Execute dual-provider geocoding and run the anti-drift validation pipeline
        (bounding box, Haversine <= 1.5 km cross-check, business/type sanity check).
        """
        full_query = search_query or build_search_query(name, town=town, district=district, state=state)
        now_iso = datetime.now(timezone.utc).isoformat()

        google_res = self.query_google_places(
            text_query=full_query,
            target_name=name,
            location_bias=location_bias,
        )

        g_valid_bbox = False
        g_bbox_err: Optional[str] = None
        if google_res:
            g_valid_bbox, g_bbox_err = is_within_bounding_box(
                google_res.get("latitude"),
                google_res.get("longitude"),
                state=state,
            )

        need_mappls = (
            cross_verify_mappls
            or google_res is None
            or not g_valid_bbox
            or not google_res.get("sanity_ok", False)
        )
        mappls_res = self.query_mappls_geocode(full_query) if need_mappls else None

        m_valid_bbox = False
        m_bbox_err: Optional[str] = None
        if mappls_res:
            m_valid_bbox, m_bbox_err = is_within_bounding_box(
                mappls_res.get("latitude"),
                mappls_res.get("longitude"),
                state=state,
            )

        review_reasons: List[str] = []
        if google_res and not g_valid_bbox and g_bbox_err:
            review_reasons.append(f"Google bbox rejected: {g_bbox_err}")
        if google_res and not google_res.get("sanity_ok", True) and google_res.get("sanity_reason"):
            review_reasons.append(str(google_res["sanity_reason"]))
        if mappls_res and not m_valid_bbox and m_bbox_err:
            review_reasons.append(f"Mappls bbox rejected: {m_bbox_err}")

        record: Dict[str, Any] = {
            "name": (google_res.get("name") if google_res and google_res.get("name") else name).strip() or full_query,
            "town": town.strip(),
            "district": district.strip(),
            "state": state.strip(),
            "search_query": full_query,
            "latitude": None,
            "longitude": None,
            "place_id": None,
            "mappls_eloc": mappls_res.get("mappls_eloc") if mappls_res else None,
            "formatted_address": None,
            "google_maps_uri": None,
            "coord_source": None,
            "confidence_score": 0,
            "is_verified": False,
            "needs_review": False,
            "review_reason": None,
            "last_verified_at": None,
            "haversine_km": None,
        }

        g_usable = bool(google_res and g_valid_bbox and google_res.get("sanity_ok"))
        m_usable = bool(mappls_res and m_valid_bbox)

        if g_usable and m_usable and google_res and mappls_res:
            dist = haversine_km(
                float(google_res["latitude"]),
                float(google_res["longitude"]),
                float(mappls_res["latitude"]),
                float(mappls_res["longitude"]),
            )
            record["haversine_km"] = round(dist, 3)

            if dist <= HAVERSINE_AGREEMENT_KM:
                record.update({
                    "latitude": float(google_res["latitude"]),
                    "longitude": float(google_res["longitude"]),
                    "place_id": google_res.get("place_id"),
                    "formatted_address": google_res.get("formatted_address"),
                    "google_maps_uri": google_res.get("google_maps_uri"),
                    "coord_source": "google_places_verified",
                    "confidence_score": max(85, min(100, int(round(100 - dist * 10)))),
                    "is_verified": True,
                    "needs_review": False,
                    "last_verified_at": now_iso,
                })
            else:
                # Divergence > 1.5 km -> quarantine for manual review
                record.update({
                    "latitude": float(google_res["latitude"]),
                    "longitude": float(google_res["longitude"]),
                    "place_id": google_res.get("place_id"),
                    "formatted_address": google_res.get("formatted_address"),
                    "google_maps_uri": google_res.get("google_maps_uri"),
                    "coord_source": "google_places_only",
                    "confidence_score": 40,
                    "is_verified": False,
                    "needs_review": True,
                    "review_reason": (
                        f"Provider divergence {dist:.2f} km (> {HAVERSINE_AGREEMENT_KM} km): "
                        f"Google=({google_res['latitude']:.6f}, {google_res['longitude']:.6f}) vs "
                        f"Mappls=({mappls_res['latitude']:.6f}, {mappls_res['longitude']:.6f})"
                    ),
                })

        elif g_usable and google_res:
            record.update({
                "latitude": float(google_res["latitude"]),
                "longitude": float(google_res["longitude"]),
                "place_id": google_res.get("place_id"),
                "formatted_address": google_res.get("formatted_address"),
                "google_maps_uri": google_res.get("google_maps_uri"),
                "coord_source": "google_places_only",
                "confidence_score": 78,
                "is_verified": False,
                "needs_review": bool(review_reasons),
                "review_reason": "; ".join(review_reasons) if review_reasons else None,
            })

        elif m_usable and mappls_res:
            record.update({
                "latitude": float(mappls_res["latitude"]),
                "longitude": float(mappls_res["longitude"]),
                "place_id": None,
                "mappls_eloc": mappls_res.get("mappls_eloc"),
                "formatted_address": mappls_res.get("formatted_address"),
                "google_maps_uri": None,
                "coord_source": "mappls_fallback",
                "confidence_score": 70,
                "is_verified": False,
                "needs_review": bool(review_reasons),
                "review_reason": "; ".join(review_reasons) if review_reasons else None,
            })

        else:
            osm_res = (
                self.query_osm_nominatim(full_query, district=district, state=state)
                if allow_osm_fallback
                else None
            )
            if osm_res:
                record.update({
                    "name": osm_res.get("name") or record["name"],
                    "latitude": osm_res["latitude"],
                    "longitude": osm_res["longitude"],
                    "formatted_address": osm_res.get("formatted_address"),
                    "coord_source": "osm_nominatim_fallback",
                    "confidence_score": 65,
                    "is_verified": False,
                    "needs_review": False,
                    "review_reason": None,
                })
            else:
                if not review_reasons:
                    review_reasons.append("No valid in-bounds results from Google Places or Mappls")
                record["needs_review"] = True
                record["review_reason"] = "; ".join(review_reasons)

        record["maps_url"] = build_google_maps_url(record)
        record["directions_url"] = build_directions_url(record)
        return record

    def resolve_location(
        self,
        query_text: str,
        name: str = "",
        town: str = "",
        district: str = "",
        state: str = "",
        bypass_cache: bool = False,
        persist: bool = True,
        allow_osm_fallback: bool = False,
    ) -> Dict[str, Any]:
        """
        DB-first resolution entrypoint for API endpoints.
        1. Normalize query & check in-memory + SQLite `query_cache`.
        2. Check existing `hospitals` table by normalized `search_query`.
        3. On cache miss, invoke live dual-provider resolver and store result.
        """
        full_query = (query_text or "").strip() or build_search_query(name, town=town, district=district, state=state)
        norm = normalize_query(full_query)
        ttl = DEFAULT_TTL = self.cache_ttl_seconds if self.cache_ttl_seconds is not None else 604800

        if not bypass_cache:
            mem_hit = self._mem_cache.get(norm)
            if mem_hit and (time.time() - mem_hit[0]) <= DEFAULT_TTL:
                return {**mem_hit[1], "cache_hit": "memory"}

            db_cached = self.store.get_cached_query(full_query, ttl_seconds=ttl)
            if db_cached:
                self._mem_cache[norm] = (time.time(), db_cached)
                return {**db_cached, "cache_hit": "db_query_cache"}

            existing_row = self.store.get_by_search_query(full_query)
            if existing_row and existing_row.get("latitude") is not None and existing_row.get("longitude") is not None:
                enriched = {
                    **existing_row,
                    "maps_url": build_google_maps_url(existing_row),
                    "directions_url": build_directions_url(existing_row),
                }
                self.store.set_cached_query(full_query, enriched, hospital_id=existing_row.get("id"))
                self._mem_cache[norm] = (time.time(), enriched)
                return {**enriched, "cache_hit": "db_hospital"}

        resolved = self.resolve_and_validate(
            name=name or full_query,
            town=town,
            district=district,
            state=state,
            search_query=full_query,
            allow_osm_fallback=allow_osm_fallback,
        )

        hospital_id = None
        if (
            persist
            and resolved.get("latitude") is not None
            and resolved.get("longitude") is not None
            and resolved.get("coord_source") != "osm_nominatim_fallback"
        ):
            save_res = self.store.save_resolved_hospital(resolved, force=False)
            if save_res.get("record"):
                resolved = {
                    **save_res["record"],
                    "maps_url": build_google_maps_url(save_res["record"]),
                    "directions_url": build_directions_url(save_res["record"]),
                    "haversine_km": resolved.get("haversine_km"),
                }
                hospital_id = save_res["record"].get("id")

        if resolved.get("latitude") is not None and resolved.get("longitude") is not None:
            self.store.set_cached_query(full_query, resolved, hospital_id=hospital_id)
            self._mem_cache[norm] = (time.time(), resolved)

        return {**resolved, "cache_hit": "live_api"}


default_location_resolver = LocationResolver()
