"""
Official Google Maps `api=1` URL builders for backend & API responses.
Never constructs `/@lat,lng` viewport URLs.
"""

from typing import Any, Mapping, Optional
from urllib.parse import quote


def _get_field(hospital: Any, key: str) -> Optional[Any]:
    if isinstance(hospital, Mapping):
        return hospital.get(key)
    return getattr(hospital, key, None)


def _extract_coords(hospital: Any) -> tuple[Optional[float], Optional[float]]:
    lat = _get_field(hospital, "latitude")
    lng = _get_field(hospital, "longitude")
    if lat is None or lng is None:
        coords = _get_field(hospital, "coordinates")
        if isinstance(coords, Mapping):
            lat = coords.get("lat")
            lng = coords.get("lng")
    try:
        if lat is not None and lng is not None:
            return float(lat), float(lng)
    except (TypeError, ValueError):
        pass
    return None, None


def build_google_maps_url(hospital: Any) -> str:
    """
    Generate the official Google Maps `api=1` search URL for a hospital record.

    Priority:
      1. `place_id` available -> search with `query` + `query_place_id`
      2. `google_maps_uri` available without `place_id` -> direct `google_maps_uri`
      3. Verified coordinates fallback -> `api=1&query=lat,lng`
    """
    name = str(_get_field(hospital, "name") or _get_field(hospital, "hospital") or "").strip()
    formatted_address = str(_get_field(hospital, "formatted_address") or "").strip()
    place_id = str(_get_field(hospital, "place_id") or "").strip()
    google_maps_uri = str(_get_field(hospital, "google_maps_uri") or "").strip()
    lat, lng = _extract_coords(hospital)

    if place_id:
        query_parts = [p for p in (name, formatted_address) if p]
        query_str = ", ".join(query_parts) if query_parts else place_id
        return (
            "https://www.google.com/maps/search/?api=1"
            f"&query={quote(query_str, safe='')}"
            f"&query_place_id={quote(place_id, safe='')}"
        )

    if google_maps_uri:
        return google_maps_uri

    if lat is not None and lng is not None:
        return f"https://www.google.com/maps/search/?api=1&query={lat},{lng}"

    if name:
        return f"https://www.google.com/maps/search/?api=1&query={quote(name, safe='')}"

    return "#"


def build_directions_url(hospital: Any, travel_mode: str = "driving") -> str:
    """
    Generate the official Google Maps `api=1` driving directions URL.
    Uses `destination_place_id` when available, falling back to `lat,lng`.
    """
    name = str(_get_field(hospital, "name") or _get_field(hospital, "hospital") or "").strip()
    place_id = str(_get_field(hospital, "place_id") or "").strip()
    lat, lng = _extract_coords(hospital)
    mode = quote(travel_mode or "driving", safe="")

    if place_id:
        dest_label = name or place_id
        return (
            "https://www.google.com/maps/dir/?api=1"
            f"&destination={quote(dest_label, safe='')}"
            f"&destination_place_id={quote(place_id, safe='')}"
            f"&travelmode={mode}"
        )

    if lat is not None and lng is not None:
        return f"https://www.google.com/maps/dir/?api=1&destination={lat},{lng}&travelmode={mode}"

    if name:
        return f"https://www.google.com/maps/dir/?api=1&destination={quote(name, safe='')}&travelmode={mode}"

    return "#"
