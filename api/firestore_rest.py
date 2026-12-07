"""
Lightweight Firestore REST API client (`api/firestore_rest.py`).

Uses `google-auth` + `requests` directly instead of `firebase-admin` / `grpcio`
so steady-state Python backend RAM stays strictly under Render's 512 MB limit.
Falls back cleanly to non-configured mode (`is_configured() == False`) during
local unittest runs when `FIREBASE_SERVICE_ACCOUNT_JSON` is not set.
"""

import json
import logging
import os
from typing import Any, Dict, List, Optional

logger = logging.getLogger("neurobuddyy.firestore_rest")

_FIRESTORE_SCOPE = "https://www.googleapis.com/auth/datastore"


def _encode_value(val: Any) -> Dict[str, Any]:
    if val is None:
        return {"nullValue": None}
    if isinstance(val, bool):
        return {"booleanValue": val}
    if isinstance(val, int):
        return {"integerValue": str(val)}
    if isinstance(val, float):
        return {"doubleValue": val}
    if isinstance(val, dict):
        return {"mapValue": {"fields": {str(k): _encode_value(v) for k, v in val.items()}}}
    if isinstance(val, (list, tuple)):
        return {"arrayValue": {"values": [_encode_value(item) for item in val]}}
    return {"stringValue": str(val)}


def _decode_value(wrapped: Any) -> Any:
    if not isinstance(wrapped, dict):
        return wrapped
    if "nullValue" in wrapped:
        return None
    if "booleanValue" in wrapped:
        return bool(wrapped["booleanValue"])
    if "integerValue" in wrapped:
        try:
            return int(wrapped["integerValue"])
        except (TypeError, ValueError):
            return wrapped["integerValue"]
    if "doubleValue" in wrapped:
        try:
            return float(wrapped["doubleValue"])
        except (TypeError, ValueError):
            return wrapped["doubleValue"]
    if "timestampValue" in wrapped:
        return wrapped["timestampValue"]
    if "stringValue" in wrapped:
        return wrapped["stringValue"]
    if "mapValue" in wrapped:
        fields = wrapped.get("mapValue", {}).get("fields", {}) or {}
        return {k: _decode_value(v) for k, v in fields.items()}
    if "arrayValue" in wrapped:
        vals = wrapped.get("arrayValue", {}).get("values", []) or []
        return [_decode_value(v) for v in vals]
    return wrapped


def decode_document(doc: Dict[str, Any]) -> Dict[str, Any]:
    """Convert a Firestore REST Document resource into a flat Python dictionary."""
    fields = doc.get("fields", {}) or {}
    out = {k: _decode_value(v) for k, v in fields.items()}
    name = doc.get("name", "")
    if name:
        out.setdefault("id", name.rsplit("/", 1)[-1])
    return out


class FirestoreRestClient:
    """Minimal lazy-initialized Firestore REST client driven by `FIREBASE_SERVICE_ACCOUNT_JSON`."""

    def __init__(self) -> None:
        self._session = None
        self._project_id: str = os.getenv("FIREBASE_PROJECT_ID", "neurobuddyy-ai-7f500")
        self._init_attempted = False

    def _ensure_session(self):
        if self._session is not None:
            return self._session
        if self._init_attempted:
            return None
        self._init_attempted = True

        raw_sa = (os.getenv("FIREBASE_SERVICE_ACCOUNT_JSON") or "").strip()
        if not raw_sa:
            return None

        try:
            from google.auth.transport.requests import AuthorizedSession
            from google.oauth2 import service_account

            if raw_sa.startswith("{"):
                info = json.loads(raw_sa)
            elif os.path.isfile(raw_sa):
                with open(raw_sa, "r", encoding="utf-8") as fp:
                    info = json.load(fp)
            else:
                logger.warning("FIREBASE_SERVICE_ACCOUNT_JSON is neither valid JSON nor an existing file path.")
                return None

            creds = service_account.Credentials.from_service_account_info(
                info,
                scopes=[_FIRESTORE_SCOPE],
            )
            self._project_id = info.get("project_id") or self._project_id
            self._session = AuthorizedSession(creds)
            return self._session
        except Exception as exc:
            logger.warning("Could not initialize Firestore REST credentials: %s", type(exc).__name__)
            self._session = None
            return None

    def is_configured(self) -> bool:
        return self._ensure_session() is not None

    def _base_url(self) -> str:
        return f"https://firestore.googleapis.com/v1/projects/{self._project_id}/databases/(default)/documents"

    def get_document(self, collection_name: str, doc_id: str) -> Optional[Dict[str, Any]]:
        session = self._ensure_session()
        if session is None:
            return None
        url = f"{self._base_url()}/{collection_name}/{doc_id}"
        resp = session.get(url, timeout=8)
        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        return decode_document(resp.json())

    def set_document(
        self,
        collection_name: str,
        doc_id: str,
        data: Dict[str, Any],
        merge: bool = True,
    ) -> bool:
        session = self._ensure_session()
        if session is None:
            return False
        url = f"{self._base_url()}/{collection_name}/{doc_id}"
        params: List[tuple] = []
        if merge:
            for k in data.keys():
                params.append(("updateMask.fieldPaths", str(k)))
        body = {"fields": {str(k): _encode_value(v) for k, v in data.items()}}
        resp = session.patch(url, params=params, json=body, timeout=8)
        resp.raise_for_status()
        return True

    def list_documents_by_field(
        self,
        collection_name: str,
        field_name: str,
        value: Any,
        limit: int = 25,
    ) -> List[Dict[str, Any]]:
        session = self._ensure_session()
        if session is None:
            return []
        url = f"{self._base_url()}:runQuery"
        structured_query = {
            "structuredQuery": {
                "from": [{"collectionId": collection_name}],
                "where": {
                    "fieldFilter": {
                        "field": {"fieldPath": field_name},
                        "op": "EQUAL",
                        "value": _encode_value(value),
                    }
                },
                "limit": int(limit),
            }
        }
        resp = session.post(url, json=structured_query, timeout=8)
        resp.raise_for_status()
        rows = resp.json() or []
        out: List[Dict[str, Any]] = []
        for item in rows:
            doc = item.get("document")
            if isinstance(doc, dict):
                out.append(decode_document(doc))
        return out


firestore_rest = FirestoreRestClient()
