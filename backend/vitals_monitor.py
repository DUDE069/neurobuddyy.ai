"""
Thin compatibility re-export for `api.vitals_monitor`.
Keeps `backend` imports working while maintaining one canonical implementation in `api/`.
"""

from api.vitals_monitor import *  # noqa: F401, F403
