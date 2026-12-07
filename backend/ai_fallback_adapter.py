"""
Thin compatibility re-export for `api.ai_fallback_adapter`.
Keeps `backend` imports working while maintaining one canonical implementation in `api/`.
"""

from api.ai_fallback_adapter import *  # noqa: F401, F403
