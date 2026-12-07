"""
Thin compatibility re-export for `api.language_bridge`.
Keeps `backend` imports working while maintaining one canonical implementation in `api/`.
"""

from api.language_bridge import *  # noqa: F401, F403
