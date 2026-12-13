"""
Canonical backend consolidation wrapper (`backend/app.py`).

Production (`gunicorn api.index:app`) and local dev (`python backend/app.py`)
both resolve to the single maintained Flask application in `api/index.py` so
routes, NeuroScore calculations, security headers, and hospital datasets
cannot drift out of sync.
"""

import os
import sys

_BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
_REPO_ROOT = os.path.dirname(_BACKEND_DIR)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from api.index import *  # noqa: F401, F403
from api.index import (  # noqa: F401
    ALLOWED_ORIGINS,
    CONTENT_SECURITY_POLICY,
    ai_fallback_adapter,
    app,
    calculate_neuroscore,
    default_hospital_store,
    default_location_resolver,
    greetings_database,
    hospitals_database,
    language_bridge,
    qa_search_engine,
    qa_store,
    questions_database,
    send_emergency_email,
    send_emergency_sms,
    vitals_store,
)

if __name__ == "__main__":
    debug_mode = os.getenv("DEBUG", "False").lower() == "true"
    app.run(debug=debug_mode, port=int(os.getenv("PORT", "5000")), host="127.0.0.1")
