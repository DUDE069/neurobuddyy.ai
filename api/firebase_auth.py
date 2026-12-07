"""
Lightweight Firebase ID token verification and shared HTTP security policy
for NEUROBUDDYY.AI (Free-Tier Render compatible — uses `google-auth`, no grpcio).
"""

import logging
import os
from functools import wraps
from typing import Any, Dict, Optional

from flask import g, jsonify, make_response, request
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token

logger = logging.getLogger("neurobuddyy.auth")

FIREBASE_PROJECT_ID = os.getenv("FIREBASE_PROJECT_ID", "neurobuddyy-ai-7f500")

_ENV_ORIGINS = [
    o.strip() for o in os.getenv("ALLOWED_ORIGINS", "").split(",") if o.strip()
]
ALLOWED_ORIGINS = _ENV_ORIGINS or [
    "https://neurobuddyy-ai.onrender.com",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:5000",
    "http://127.0.0.1:5000",
    "http://localhost:8000",
    "http://127.0.0.1:8000",
    "http://localhost:5500",
    "http://127.0.0.1:5500",
]

CONTENT_SECURITY_POLICY = (
    "default-src 'self'; "
    "script-src 'self' 'unsafe-inline' 'wasm-unsafe-eval' "
    "https://www.gstatic.com https://unpkg.com https://cdn.jsdelivr.net https://apis.google.com; "
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
    "font-src 'self' https://fonts.gstatic.com data:; "
    "img-src 'self' data: blob: https://images.unsplash.com https://cdn-icons-png.flaticon.com "
    "https://lh3.googleusercontent.com https://www.gstatic.com; "
    "media-src 'self' blob: https://assets.mixkit.co; "
    "connect-src 'self' http://127.0.0.1:5000 http://localhost:5000 https://neurobuddyy-ai.onrender.com "
    "https://firestore.googleapis.com https://identitytoolkit.googleapis.com "
    "https://securetoken.googleapis.com https://firebaseinstallations.googleapis.com "
    "https://www.googleapis.com https://apis.google.com https://*.firebaseio.com wss://*.firebaseio.com "
    "https://0.peerjs.com wss://0.peerjs.com https://unpkg.com https://cdn.jsdelivr.net "
    "https://tessdata.projectnaptha.com https://www.gstatic.com; "
    "worker-src 'self' blob:; "
    "frame-src 'self' https://neurobuddyy-ai-7f500.firebaseapp.com https://accounts.google.com https://*.google.com; "
    "object-src 'none'; "
    "base-uri 'self'; "
    "frame-ancestors 'self';"
)

_HTTP_REQUEST_ADAPTER: Optional[google_requests.Request] = None


def _get_request_adapter() -> google_requests.Request:
    global _HTTP_REQUEST_ADAPTER
    if _HTTP_REQUEST_ADAPTER is None:
        _HTTP_REQUEST_ADAPTER = google_requests.Request()
    return _HTTP_REQUEST_ADAPTER


def verify_firebase_token(token_str: str) -> Dict[str, Any]:
    """
    Verify a Firebase Authentication JWT ID token against Google's public certs.
    Returns normalized claims including `uid`, `email`, and `name`.
    Raises ValueError when invalid, expired, or mismatched audience/project.
    """
    if not token_str or not isinstance(token_str, str):
        raise ValueError("Missing Firebase ID token")

    claims = id_token.verify_firebase_token(
        token_str.strip(),
        _get_request_adapter(),
        audience=FIREBASE_PROJECT_ID,
        clock_skew_in_seconds=10,
    )
    if not isinstance(claims, dict):
        raise ValueError("Invalid token payload")

    uid = claims.get("uid") or claims.get("sub") or claims.get("user_id")
    if not uid:
        raise ValueError("Token missing uid claim")

    normalized = dict(claims)
    normalized["uid"] = str(uid)
    return normalized


def _extract_bearer_token() -> Optional[str]:
    auth_header = request.headers.get("Authorization")
    if not auth_header:
        return None
    parts = auth_header.strip().split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        raise ValueError("Malformed Authorization header")
    return parts[1].strip()


def require_firebase_auth(fn):
    """Enforce a valid Firebase Bearer token on protected endpoints."""

    @wraps(fn)
    def wrapper(*args, **kwargs):
        if request.method == "OPTIONS":
            return make_response("", 204)
        try:
            token = _extract_bearer_token()
            if not token:
                return (
                    jsonify(
                        {
                            "error": True,
                            "success": False,
                            "message": "Authentication required.",
                        }
                    ),
                    401,
                )
            g.firebase_user = verify_firebase_token(token)
        except Exception as exc:
            logger.warning("Rejected unauthenticated request to %s: %s", request.path, type(exc).__name__)
            return (
                jsonify(
                    {
                        "error": True,
                        "success": False,
                        "message": "Invalid or expired authentication token.",
                    }
                ),
                401,
            )
        return fn(*args, **kwargs)

    return wrapper


def optional_firebase_auth(fn):
    """
    Preserve Guest mode when no Authorization header is sent;
    still reject invalid or forged Bearer tokens with 401 when one is supplied.
    """

    @wraps(fn)
    def wrapper(*args, **kwargs):
        if request.method == "OPTIONS":
            return make_response("", 204)
        g.firebase_user = None
        if request.headers.get("Authorization"):
            try:
                token = _extract_bearer_token()
                if not token:
                    raise ValueError("Empty bearer token")
                g.firebase_user = verify_firebase_token(token)
            except Exception as exc:
                logger.warning("Rejected invalid optional Bearer token on %s: %s", request.path, type(exc).__name__)
                return (
                    jsonify(
                        {
                            "error": True,
                            "success": False,
                            "message": "Invalid or expired authentication token.",
                        }
                    ),
                    401,
                )
        return fn(*args, **kwargs)

    return wrapper
