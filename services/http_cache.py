"""
HTTP gzip compression, ETag validation, and Cache-Control middleware for low-bandwidth clients.

Pure Python stdlib (gzip, zlib) — zero extra runtime dependencies or idle memory overhead.
"""

from __future__ import annotations

import gzip
import os
from typing import Optional
import zlib

from flask import Flask, Response, jsonify, request, send_file


_COMPRESSIBLE_MIMETYPES = frozenset({
    "application/json",
    "application/manifest+json",
    "application/javascript",
    "text/javascript",
    "text/html",
    "text/css",
    "text/plain",
    "text/xml",
    "application/xml",
    "image/svg+xml",
})

_STATIC_CACHE_EXTENSIONS = (
    ".json",
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".gif",
    ".svg",
    ".ico",
    ".css",
    ".js",
    ".woff",
    ".woff2",
    ".ttf",
    ".webmanifest",
)

_MIN_COMPRESS_BYTES = 512


def find_static_pack(repo_root: str, filename: str) -> Optional[str]:
    """Locate a static pack JSON (e.g. offline_qa_pack.json, offline_pack_meta.json)."""
    candidates = (
        os.path.join(repo_root, "frontend", filename),
        os.path.join(repo_root, "backend", "data", filename),
        os.path.join(repo_root, "api", "data", filename),
        os.path.join(repo_root, filename),
    )
    for path in candidates:
        if os.path.isfile(path):
            return path
    return None


def find_offline_qa_pack(repo_root: str) -> Optional[str]:
    """Locate offline_qa_pack.json across frontend and data directories."""
    return find_static_pack(repo_root, "offline_qa_pack.json")


def find_offline_pack_meta(repo_root: str) -> Optional[str]:
    """Locate offline_pack_meta.json across frontend and data directories."""
    return find_static_pack(repo_root, "offline_pack_meta.json")


def _base_mimetype(response) -> str:
    ctype = (response.mimetype or response.headers.get("Content-Type", "")).split(";", 1)[0]
    return ctype.strip().lower()


_NO_CACHE_REVALIDATE = "no-cache, max-age=0, must-revalidate"
_STATIC_PACK_CACHE_CONTROL = "public, max-age=86400, stale-while-revalidate=604800"


def _apply_cache_control(response, path: str, mimetype: str) -> None:
    if "Cache-Control" in response.headers:
        return
    if response.status_code < 200 or response.status_code >= 300:
        return

    lower_path = path.lower()
    if lower_path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
        return

    if lower_path == "/healthz" or (lower_path == "/" and mimetype == "application/json"):
        response.headers["Cache-Control"] = "no-store"
        return

    # Match by URL filename suffix so rules hold whether served from / or /static/data/
    if lower_path in ("service-worker.js", "sw.js") or lower_path.endswith(("/service-worker.js", "/sw.js")):
        response.headers["Cache-Control"] = _NO_CACHE_REVALIDATE
        return

    if lower_path == "offline_pack_meta.json" or lower_path.endswith("/offline_pack_meta.json"):
        response.headers["Cache-Control"] = _NO_CACHE_REVALIDATE
        return

    if lower_path == "offline_qa_pack.json" or lower_path.endswith("/offline_qa_pack.json"):
        response.headers["Cache-Control"] = _STATIC_PACK_CACHE_CONTROL
        return

    if mimetype == "text/html":
        response.headers["Cache-Control"] = "public, max-age=300, stale-while-revalidate=3600"
        return

    if lower_path.endswith(_STATIC_CACHE_EXTENSIONS) or mimetype in _COMPRESSIBLE_MIMETYPES:
        response.headers["Cache-Control"] = _STATIC_PACK_CACHE_CONTROL


def _add_vary_accept_encoding(response) -> None:
    existing = response.headers.get("Vary", "")
    tokens = [t.strip() for t in existing.split(",") if t.strip()]
    if not any(t.lower() == "accept-encoding" for t in tokens):
        tokens.append("Accept-Encoding")
        response.headers["Vary"] = ", ".join(tokens)


def _compute_weak_etag(raw_data: bytes) -> str:
    return f'W/"{len(raw_data):x}-{zlib.crc32(raw_data):08x}"'


def _etag_matches(if_none_match: str, etag: str) -> bool:
    if not if_none_match:
        return False
    norm_target = etag.lstrip("W/").strip()
    for tag in if_none_match.split(","):
        t = tag.strip()
        if t == "*" or t == etag or t.lstrip("W/").strip() == norm_target:
            return True
    return False


def _serve_pack_file(pack_path: Optional[str], missing_name: str, cache_control: str) -> Response:
    if not pack_path:
        return jsonify({"error": True, "message": f"{missing_name} not found"}), 404

    st = os.stat(pack_path)
    stat_etag = f'W/"{st.st_size:x}-{st.st_mtime_ns:x}"'
    inm = request.headers.get("If-None-Match", "")
    if _etag_matches(inm, stat_etag):
        resp = Response(status=304)
        resp.headers["ETag"] = stat_etag
        resp.headers["Cache-Control"] = cache_control
        return resp

    resp = send_file(pack_path, mimetype="application/json")
    resp.headers["ETag"] = stat_etag
    resp.headers["Cache-Control"] = cache_control
    return resp


def register_http_optimizations(app: Flask, repo_root: str) -> None:
    """Attach gzip compression, ETag/Cache-Control headers, and static pack routes."""

    @app.after_request
    def compress_and_cache_response(response):
        mimetype = _base_mimetype(response)
        _apply_cache_control(response, request.path, mimetype)

        if request.method == "HEAD":
            return response
        if response.status_code < 200 or response.status_code >= 300:
            return response
        if "Content-Encoding" in response.headers:
            return response
        if mimetype == "text/event-stream" or mimetype not in _COMPRESSIBLE_MIMETYPES:
            return response

        is_static_or_pack = (
            not request.path.lower().startswith("/api/")
            and request.path.lower() != "/healthz"
        )

        accept_encoding = request.headers.get("Accept-Encoding", "").lower()
        wants_gzip = "gzip" in accept_encoding

        # Only buffer body if client wants gzip or we need an ETag on a static response
        if not wants_gzip and not (is_static_or_pack and "ETag" not in response.headers):
            return response

        response.direct_passthrough = False
        old_iter = response.response
        raw_data = response.get_data()

        if is_static_or_pack:
            etag = response.headers.get("ETag")
            if not etag:
                etag = _compute_weak_etag(raw_data)
            elif not etag.startswith("W/"):
                etag = f"W/{etag}"
            response.headers["ETag"] = etag

            inm = request.headers.get("If-None-Match", "")
            if _etag_matches(inm, etag):
                if hasattr(old_iter, "close"):
                    try:
                        old_iter.close()
                    except Exception:
                        pass
                response.status_code = 304
                response.set_data(b"")
                response.headers.pop("Content-Length", None)
                return response

        if not wants_gzip or not raw_data or len(raw_data) < _MIN_COMPRESS_BYTES:
            return response

        compressed = gzip.compress(raw_data, compresslevel=6)
        if len(compressed) >= len(raw_data):
            return response

        if hasattr(old_iter, "close"):
            try:
                old_iter.close()
            except Exception:
                pass
        response.set_data(compressed)
        response.headers["Content-Encoding"] = "gzip"
        response.headers["Content-Length"] = str(len(compressed))
        _add_vary_accept_encoding(response)
        return response

    if "serve_offline_qa_pack" not in app.view_functions:
        @app.route("/offline_qa_pack.json", methods=["GET"])
        def serve_offline_qa_pack():
            return _serve_pack_file(
                find_offline_qa_pack(repo_root),
                "offline_qa_pack.json",
                _STATIC_PACK_CACHE_CONTROL,
            )

    if "serve_offline_pack_meta" not in app.view_functions:
        @app.route("/offline_pack_meta.json", methods=["GET"])
        def serve_offline_pack_meta():
            return _serve_pack_file(
                find_offline_pack_meta(repo_root),
                "offline_pack_meta.json",
                _NO_CACHE_REVALIDATE,
            )
