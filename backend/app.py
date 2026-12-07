from flask import Flask, request, jsonify, Response
from flask_cors import CORS
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
import json
import random
import re
import logging
from datetime import datetime
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import requests
import os
import sys
from typing import Optional, Dict, Any, List
from dotenv import load_dotenv

# Ensure backend directory and repo root are in sys.path for Gunicorn/Render module resolution
_BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
_REPO_ROOT = os.path.dirname(_BACKEND_DIR)
if _BACKEND_DIR not in sys.path:
    sys.path.insert(0, _BACKEND_DIR)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

# ========================================
# LOAD ENVIRONMENT VARIABLES
# ========================================
# Reads from backend/.env locally; uses Render Dashboard env vars in production.
load_dotenv()

try:
    from backend.ai_fallback_adapter import ai_fallback_adapter, detect_red_flags
except ImportError:
    from ai_fallback_adapter import ai_fallback_adapter, detect_red_flags

try:
    from backend.language_bridge import language_bridge
except ImportError:
    from language_bridge import language_bridge

try:
    from api.chat_pipeline import (
        FAQSearchIndex,
        extract_active_symptom_from_history,
        is_vague_followup_query,
        is_personalized_query,
        build_health_context_note,
        build_targeted_followup_response,
        normalize_target_lang,
    )
except ImportError:
    from chat_pipeline import (
        FAQSearchIndex,
        extract_active_symptom_from_history,
        is_vague_followup_query,
        is_personalized_query,
        build_health_context_note,
        build_targeted_followup_response,
        normalize_target_lang,
    )

try:
    from backend.vitals_monitor import vitals_store
except ImportError:
    from vitals_monitor import vitals_store

try:
    from services.hospital_store import default_hospital_store
    from services.locationResolver import default_location_resolver
    from services.mapsUrl import build_directions_url, build_google_maps_url
except ImportError:
    default_hospital_store = None
    default_location_resolver = None
    build_directions_url = None
    build_google_maps_url = None


app = Flask(__name__)
app.config['JSON_AS_ASCII'] = False

@app.after_request
def enforce_utf8_charset(response):
    ctype = response.headers.get("Content-Type", "")
    if "charset" not in ctype.lower():
        if "application/json" in ctype or "text/html" in ctype:
            response.headers["Content-Type"] = f"{ctype}; charset=utf-8"
    return response


# Allowed origins for CORS
_ENV_ORIGINS = [o.strip() for o in os.getenv("ALLOWED_ORIGINS", "").split(",") if o.strip()]
ALLOWED_ORIGINS = _ENV_ORIGINS or [
    'https://neurobuddyy-ai.onrender.com',
    'http://localhost:3000',
    'http://127.0.0.1:3000',
    'http://localhost:5000',
    'http://127.0.0.1:5000',
    'http://localhost:8000',
    'http://127.0.0.1:8000',
    'http://localhost:5500',
    'http://127.0.0.1:5500'
]

CORS(app, resources={r"/*": {"origins": ALLOWED_ORIGINS}})

@app.after_request
def add_security_headers(response):
    """DevSecOps HTTP Security Headers"""
    origin = request.headers.get('Origin')
    if origin in ALLOWED_ORIGINS:
        response.headers['Access-Control-Allow-Origin'] = origin
    elif not origin:
        response.headers['Access-Control-Allow-Origin'] = ALLOWED_ORIGINS[0]

    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'SAMEORIGIN'
    response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
    response.headers['Permissions-Policy'] = 'camera=(self), microphone=(self), geolocation=(self)'
    response.headers['Strict-Transport-Security'] = 'max-age=31536000; includeSubDomains'
    return response

@app.errorhandler(404)
def handle_404(e):
    return jsonify({"error": True, "message": "Endpoint not found", "status": 404}), 404

@app.errorhandler(500)
def handle_500(e):
    return jsonify({"error": True, "message": "An internal server error occurred.", "status": 500}), 500

@app.errorhandler(429)
def handle_429(e):
    return jsonify({"error": True, "message": "Rate limit exceeded. Please try again shortly.", "status": 429}), 429

# ========================================
# RATE LIMITER (Prevents SOS spam / DDoS)
# Using in-memory storage (resets on dyno restart — acceptable for demo).
# ========================================
limiter = Limiter(
    key_func=get_remote_address,
    app=app,
    default_limits=["200 per day", "50 per hour"],
    storage_uri="memory://"
)


# ========================================
# EMAIL & SMS CONFIGURATION — FROM .ENV
# ========================================
GMAIL_SENDER       = os.getenv("GMAIL_SENDER", "")
GMAIL_APP_PASSWORD = os.getenv("GMAIL_APP_PASSWORD", "")
FAST2SMS_API_KEY   = os.getenv("FAST2SMS_API_KEY", "YOUR_API_KEY_HERE")
ENABLE_SMS         = os.getenv("ENABLE_SMS", "False").lower() == "true"

# ========================================
# INFERMEDICA API — TRIAGE INTEGRATION
# Get free keys at: https://developer.infermedica.com/
# ========================================
INFERMEDICA_APP_ID  = os.getenv("INFERMEDICA_APP_ID", "")
INFERMEDICA_APP_KEY = os.getenv("INFERMEDICA_APP_KEY", "")
INFERMEDICA_BASE    = "https://api.infermedica.com/v3"

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("neurobuddyy.triage")


# ========================================
# KEYWORD-SEVERITY FALLBACK TABLE
# Pure Python — zero extra dependencies.
# Used when Infermedica is unreachable / rate-limited.
# ========================================
_TRIAGE_FALLBACK = [
    # (level, advice, frozenset-of-keywords)
    (
        "EMERGENCY",
        "Call emergency services (112 / 108) immediately. Do NOT drive yourself. "
        "Keep the patient still, monitor breathing, and stay on the line with dispatch.",
        frozenset([
            "chest pain", "heart attack", "stroke", "unconscious", "unresponsive",
            "not breathing", "stopped breathing", "seizure", "convulsion",
            "severe bleeding", "heavy bleeding", "coughing blood", "vomiting blood",
            "severe headache", "worst headache", "sudden vision loss", "can't see",
            "can't speak", "slurred speech", "face drooping", "arm weakness",
            "anaphylaxis", "allergic reaction", "throat swelling", "can't breathe",
            "difficulty breathing", "shortness of breath", "blue lips", "suicide",
            "overdose", "poisoning", "drug overdose", "high fever", "104", "105",
            "meningitis", "sepsis", "diabetic coma", "low sugar", "hypoglycemia",
            "severe abdominal pain", "appendicitis", "electric shock", "burn",
            "fracture", "broken bone", "severe injury", "head injury", "trauma",
            "loss of consciousness", "passed out", "fainted", "drowning",
        ])
    ),
    (
        "CONSULTATION",
        "Schedule an appointment with your doctor within 24-48 hours. "
        "Monitor your symptoms and seek emergency care if they worsen significantly.",
        frozenset([
            "fever", "high temperature", "persistent cough", "cough",
            "sore throat", "ear pain", "earache", "pink eye", "eye infection",
            "skin rash", "rash", "diarrhea", "vomiting", "nausea",
            "urinary tract", "uti", "painful urination", "burning urination",
            "back pain", "joint pain", "muscle pain", "swelling", "inflammation",
            "headache", "migraine", "dizziness", "vertigo", "fatigue",
            "weakness", "numbness", "tingling", "confusion", "anxiety",
            "depression", "mood", "sleep problem", "insomnia", "blood pressure",
            "hypertension", "blood sugar", "diabetes", "cholesterol",
            "infection", "inflammation", "abdominal pain", "stomach pain",
            "constipation", "bloating", "acid reflux", "heartburn", "indigestion",
            "thyroid", "weight loss", "weight gain", "hair loss",
        ])
    ),
    (
        "SELF_CARE",
        "Rest, stay hydrated, and monitor your symptoms. "
        "Use over-the-counter remedies if appropriate. "
        "If symptoms persist for more than 48 hours or worsen, consult a doctor.",
        frozenset([
            "mild cold", "runny nose", "sneezing", "mild headache", "stuffy nose",
            "minor cut", "scrape", "bruise", "muscle soreness", "minor sprain",
            "mild stomach upset", "mild nausea", "mild fever", "low fever",
            "dry skin", "chapped lips", "sunburn", "mild allergy", "hay fever",
            "stress", "tired", "sleepy", "minor sore throat", "minor cough",
            "hiccups", "mild bloating", "gas", "minor toothache",
        ])
    ),
]


def _keyword_triage(text: str) -> dict:
    """
    Fast keyword-based triage fallback.
    Scans the text against _TRIAGE_FALLBACK in priority order
    (EMERGENCY checked first) and returns the first match.
    Returns a structured dict identical to the Infermedica path.
    """
    text_lower = text.lower()
    # Extract words for rough symptom list
    words = re.findall(r'[a-zA-Z]+', text_lower)
    detected: list[str] = []

    for level, advice, keywords in _TRIAGE_FALLBACK:
        for kw in keywords:
            if kw in text_lower:
                detected.append(kw.title())
                # First matching EMERGENCY keyword wins immediately
                if level == "EMERGENCY":
                    return {
                        "triage_level": level,
                        "label": "Critical / Emergency",
                        "advice": advice,
                        "symptoms_detected": list(set(detected)),
                        "source": "keyword_fallback"
                    }

    # Score each level
    best_level, best_advice, best_score = "SELF_CARE", _TRIAGE_FALLBACK[2][1], 0
    for level, advice, keywords in _TRIAGE_FALLBACK:
        score = sum(1 for kw in keywords if kw in text_lower)
        if score > best_score:
            best_score = score
            best_level = level
            best_advice = advice

    label_map = {
        "EMERGENCY": "Critical / Emergency",
        "CONSULTATION": "Consult a Doctor",
        "SELF_CARE": "Minor / Self-Care",
    }
    return {
        "triage_level": best_level,
        "label": label_map[best_level],
        "advice": best_advice,
        "symptoms_detected": list(set(detected)) or ["(no specific symptom matched)"],
        "source": "keyword_fallback"
    }


# ========================================
# HOSPITAL DATABASE (DEMO DATA)
# ========================================
hospitals_database = {
    "Delhi": {
        "South Delhi": [
            {
                "hospital": "AIIMS Delhi",
                "email": "demo.aiims@example.com",
                "phone": "+919999999991",
                "distance": "5 km"
            }
        ],
        "Central Delhi": [
            {
                "hospital": "Ram Manohar Lohia Hospital",
                "email": "demo.rml@example.com",
                "phone": "+919999999992",
                "distance": "3 km"
            }
        ]
    },
    "Maharashtra": {
        "Mumbai City": [
            {
                "hospital": "KEM Hospital Mumbai",
                "email": "demo.kem@example.com",
                "phone": "+919999999991",
                "distance": "5 km",
                "coordinates": {
                    "lat": 19.002473974696805,
                    "lng": 72.84148838080044
                }
            }
        ]
    },
    "Assam": {
        "Guwahati": [
            {
                "hospital": "Gauhati Medical College & Hospital",
                "email": "demo.gmch@example.com",
                "phone": "+919999999993",
                "distance": "3 km",
                "coordinates": {
                    "lat": 26.1445,
                    "lng": 91.7362
                }
            }
        ],
        "Goalpara": [
            {
                "hospital": "Goalpara Civil Hospital",
                "email": "demo.goalpara@example.com",
                "phone": "+919999999994",
                "distance": "2 km"
            }
        ]
    },
    "Karnataka": {
        "Bengaluru Urban": [
            {
                "hospital": "NIMHANS Bangalore",
                "email": "demo.nimhans@example.com",
                "phone": "+919999999995",
                "distance": "4 km",
                "coordinates": {
                    "lat": 12.9415,
                    "lng": 77.5952
                }
            }
        ]
    },
    "Tamil Nadu": {
        "Chennai": [
            {
                "hospital": "Rajiv Gandhi Government Hospital",
                "email": "demo.rajivgandhi@example.com",
                "phone": "+919999999996",
                "distance": "6 km"
            }
        ]
    },
    "West Bengal": {
        "Kolkata": [
            {
                "hospital": "SSKM Hospital Kolkata",
                "email": "demo.sskm@example.com",
                "phone": "+919999999997",
                "distance": "7 km"
            }
        ]
    },
    "Gujarat": {
        "Ahmedabad": [
            {
                "hospital": "Civil Hospital Ahmedabad",
                "email": "demo.civil@example.com",
                "phone": "+919999999998",
                "distance": "5 km"
            }
        ]
    },
    "Rajasthan": {
        "Jaipur": [
            {
                "hospital": "SMS Hospital Jaipur",
                "email": "demo.sms@example.com",
                "phone": "+919999999990",
                "distance": "4 km"
            }
        ]
    },
    "Uttar Pradesh": {
        "Lucknow": [
            {
                "hospital": "SGPGI Lucknow",
                "email": "demo.sgpgi@example.com",
                "phone": "+919999999989",
                "distance": "8 km"
            }
        ]
    }
}


# ========================================
# LEVENSHTEIN DISTANCE — Pure Python (no extra dependencies)
# Wagner-Fischer algorithm
# ========================================
def levenshtein_distance(s1: str, s2: str) -> int:
    """
    Computes the Levenshtein edit distance between two strings.
    Returns the number of single-character insertions, deletions, or
    substitutions needed to change s1 into s2.
    """
    if s1 == s2:
        return 0
    len1, len2 = len(s1), len(s2)
    if len1 == 0:
        return len2
    if len2 == 0:
        return len1

    # Use two arrays instead of a full matrix (space optimization)
    prev = list(range(len2 + 1))
    curr = [0] * (len2 + 1)

    for i in range(1, len1 + 1):
        curr[0] = i
        for j in range(1, len2 + 1):
            if s1[i - 1] == s2[j - 1]:
                cost = 0
            else:
                cost = 1
            curr[j] = min(
                prev[j] + 1,          # deletion
                curr[j - 1] + 1,      # insertion
                prev[j - 1] + cost    # substitution
            )
        prev, curr = curr, [0] * (len2 + 1)

    return prev[len2]


def fuzzy_word_match(search_word: str, question_lower: str, threshold: int = 2) -> bool:
    """
    Returns True if any word in question_lower is within
    Levenshtein distance `threshold` of search_word.
    Also returns True if search_word is a substring of any question word
    (preserves original exact-match behaviour).
    """
    # Exact substring check first (fast path)
    if search_word in question_lower:
        return True

    # Fuzzy check: split question into words and test each
    for q_word in question_lower.split():
        # Skip very short words to reduce false positives
        if len(search_word) < 3 or len(q_word) < 3:
            continue
        if levenshtein_distance(search_word, q_word) <= threshold:
            return True

    return False


# ========================================
# EMAIL SENDING FUNCTION
# ========================================
def send_emergency_email(hospital_email, hospital_name, patient_location):
    """Send emergency alert email using Gmail SMTP."""
    try:
        msg = MIMEMultipart('alternative')
        msg['From'] = GMAIL_SENDER
        msg['To'] = hospital_email
        msg['Subject'] = '🚨 [DEMO] NEURO EMERGENCY ALERT - NEUROBUDDYY.AI'

        html_body = f"""
        <html>
        <head>
            <style>
                body {{ font-family: Arial, sans-serif; }}
                .warning {{ background: #fff3cd; padding: 15px; border-left: 5px solid #ffc107; margin-bottom: 20px; }}
                .alert {{ background: #fee; padding: 20px; border-left: 5px solid #dc2626; }}
                .info {{ background: #f0f4f8; padding: 15px; border-radius: 8px; }}
            </style>
        </head>
        <body>
            <div class="warning">
                <h3>⚠️ DEMO PROJECT ALERT</h3>
                <p>This is an educational/college project by <strong>ZERO DAY CODERS</strong>.</p>
                <p>All hospital data and alerts are simulated for demonstration purposes.</p>
            </div>

            <div class="alert">
                <h2 style="color: #dc2626; margin-top: 0;">🚨 NEUROLOGICAL EMERGENCY ALERT</h2>

                <h3>Hospital:</h3>
                <p style="font-size: 1.1rem; color: #2563eb;"><strong>{hospital_name}</strong></p>

                <h3>📍 Patient Location:</h3>
                <div class="info">
                    <p><strong>State:</strong> {patient_location['state']}</p>
                    <p><strong>District:</strong> {patient_location['district']}</p>
                    <p><strong>Area:</strong> {patient_location['area']}</p>
                </div>

                <h3>🕒 Alert Time:</h3>
                <p>{datetime.now().strftime('%d %B %Y, %I:%M:%S %p')}</p>

                <h3>⚡ Action Required:</h3>
                <p style="color: #dc2626; font-weight: bold; font-size: 1.1rem;">
                    IMMEDIATE NEUROLOGICAL ASSISTANCE NEEDED
                </p>
            </div>

            <hr style="margin: 30px 0;">

            <p style="color: #666; font-size: 0.9rem;">
                <em>This is an automated alert from <strong>NEUROBUDDYY.AI Emergency System</strong></em><br>
                <em>Developed by: ZERO DAY CODERS</em><br>
                <em>Project Type: Educational/College Demo</em>
            </p>
        </body>
        </html>
        """

        msg.attach(MIMEText(html_body, 'html'))

        with smtplib.SMTP('smtp.gmail.com', 587) as server:
            server.starttls()
            server.login(GMAIL_SENDER, GMAIL_APP_PASSWORD)
            server.send_message(msg)

        print(f"  ✅ Email sent successfully to {hospital_email}")
        return {'status': 'success', 'message': 'Email sent successfully'}

    except Exception as e:
        print(f"  ❌ Email error: {str(e)}")
        return {'status': 'failed', 'error': str(e)}


# ========================================
# SMS SENDING FUNCTION (OPTIONAL)
# ========================================
def send_emergency_sms(phone_number, hospital_name, patient_location):
    """Send emergency SMS using Fast2SMS API (Optional)."""
    if not ENABLE_SMS or FAST2SMS_API_KEY == "YOUR_API_KEY_HERE":
        print(f"  ⏭️ SMS skipped (not configured)")
        return {'status': 'skipped', 'message': 'SMS not configured'}

    try:
        message = (
            f"🚨 DEMO ALERT: Patient at {patient_location['area']}, "
            f"{patient_location['district']}, {patient_location['state']}. "
            f"Neuro emergency. [NEUROBUDDYY.AI Demo Project]"
        )

        url = "https://www.fast2sms.com/dev/bulkV2"
        payload = {
            'sender_id': 'FSTSMS',
            'message': message,
            'route': 'q',
            'numbers': phone_number.replace('+91', '').replace('+', ''),
            'language': 'english'
        }
        headers = {
            'authorization': FAST2SMS_API_KEY,
            'Content-Type': "application/x-www-form-urlencoded",
            'Cache-Control': "no-cache"
        }

        response = requests.post(url, data=payload, headers=headers, timeout=10)
        result = response.json()

        if result.get('return'):
            print(f"  ✅ SMS sent successfully to {phone_number}")
            return {'status': 'success', 'response': result}
        else:
            print(f"  ❌ SMS failed: {result}")
            return {'status': 'failed', 'error': result}

    except Exception as e:
        print(f"  ❌ SMS error: {str(e)}")
        return {'status': 'failed', 'error': str(e)}


# ========================================
# SAVE USER LOCATION
# ========================================
def _enrich_hospitals_from_store(hospitals_list, district="", state=""):
    enriched = []
    for h in hospitals_list:
        item = dict(h) if isinstance(h, dict) else {"hospital": str(h)}
        name = item.get("hospital") or item.get("name") or ""
        if default_hospital_store is not None and name:
            rec = default_hospital_store.find_by_name_and_area(name, district=district or "", state=state or "")
            if rec and rec.get("latitude") is not None and rec.get("longitude") is not None:
                item.update({
                    "place_id": rec.get("place_id"),
                    "mappls_eloc": rec.get("mappls_eloc"),
                    "formatted_address": rec.get("formatted_address"),
                    "google_maps_uri": rec.get("google_maps_uri"),
                    "coord_source": rec.get("coord_source"),
                    "confidence_score": rec.get("confidence_score"),
                    "is_verified": rec.get("is_verified"),
                    "latitude": rec.get("latitude"),
                    "longitude": rec.get("longitude"),
                    "coordinates": {"lat": rec["latitude"], "lng": rec["longitude"]},
                })
        if build_google_maps_url is not None:
            item["maps_url"] = build_google_maps_url(item)
            item["directions_url"] = build_directions_url(item)
        enriched.append(item)
    return enriched


@app.route('/api/save-user-location', methods=['POST'])
def save_user_location():
    try:
        data = request.json
        state    = data.get('state')
        district = data.get('district')
        area     = data.get('area')

        hospitals = None
        if state in hospitals_database and district in hospitals_database[state]:
            hospitals = hospitals_database[state][district]
            if isinstance(hospitals, dict):
                hospitals = [hospitals]

        if not hospitals:
            return jsonify({
                "success": False,
                "message": "No hospital found for this location"
            }), 404

        enriched_hospitals = _enrich_hospitals_from_store(hospitals, district=district or "", state=state or "")

        print(f"\n✅ Location Saved:")
        print(f"   State: {state}")
        print(f"   District: {district}")
        print(f"   Area: {area}")
        print(f"   Total Hospitals: {len(enriched_hospitals)}")
        print(f"   Primary Hospital: {enriched_hospitals[0]['hospital']}")

        return jsonify({
            "success": True,
            "hospital": enriched_hospitals,
            "message": "Location saved successfully"
        })

    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route('/api/hospitals/resolve', methods=['GET', 'POST'])
def resolve_hospital_location():
    """DB-first hospital location resolver endpoint (never exposes API keys)."""
    if default_location_resolver is None:
        return jsonify({"success": False, "error": "Location resolver service unavailable"}), 503
    data = (request.get_json(silent=True) or {}) if request.method == 'POST' else request.args
    query_text = str(data.get('query') or '').strip()
    name = str(data.get('name') or '').strip()
    town = str(data.get('town') or '').strip()
    district = str(data.get('district') or '').strip()
    state = str(data.get('state') or '').strip()

    if not query_text and not name:
        return jsonify({"success": False, "error": "'query' or 'name' parameter is required"}), 400

    resolved = default_location_resolver.resolve_location(
        query_text=query_text,
        name=name,
        town=town,
        district=district,
        state=state,
    )
    return jsonify({"success": True, "hospital": resolved})


# ========================================
# LIVE ESP VITALS STREAM ENDPOINTS
# Exempt from default rate limiter (ESP posts every 3s)
# ========================================
@app.route('/api/vitals', methods=['POST'])
@limiter.exempt
def ingest_vitals():
    payload = request.get_json(silent=True)
    result, status = vitals_store.record_reading(payload)
    return jsonify(result), status


@app.route('/api/vitals/latest', methods=['GET'])
@limiter.exempt
def get_latest_vitals():
    device_id = request.args.get('deviceId')
    pairing_code = request.args.get('pairingCode') or request.headers.get('X-Device-Pairing-Code')
    result, status = vitals_store.get_latest(device_id=device_id, pairing_code=pairing_code)
    return jsonify(result), status


@app.route('/api/vitals/stream', methods=['GET'])
@limiter.exempt
def stream_vitals():
    device_id = request.args.get('deviceId')
    pairing_code = request.args.get('pairingCode') or request.headers.get('X-Device-Pairing-Code')
    headers = {
        'Cache-Control': 'no-cache',
        'X-Accel-Buffering': 'no',
    }
    gen, status = vitals_store.stream_snapshot_sse(device_id=device_id, pairing_code=pairing_code)
    return Response(
        gen,
        status=status,
        mimetype='text/event-stream',
        headers=headers,
    )


# ========================================
# EMERGENCY ALERT — RATE LIMITED
# Max 5 requests/minute and 10 requests/hour per IP.
# Prevents SOS spam and DDoS on the emergency endpoint.
# ========================================
@app.route('/api/emergency-alert', methods=['POST'])
@app.route('/api/emergency', methods=['POST'])
@limiter.limit("5 per minute;10 per hour")
def emergency_alert():
    try:
        data = request.json or {}
        location = data.get('location') if isinstance(data.get('location'), dict) else data

        state = location.get('state') or data.get('state')
        district = location.get('district') or data.get('district')
        area = location.get('area') or data.get('area')
        requested_hospital = data.get('hospital') or location.get('hospital')

        print(f"\n{'='*70}")
        print(f"🚨 EMERGENCY ALERT RECEIVED!")
        print(f"{'='*70}")
        print(f"User Location: {area}, {district}, {state}")

        if not state or not district or state not in hospitals_database or district not in hospitals_database[state]:
            return jsonify({
                "success": False,
                "message": f"No hospitals configured for {district or 'Unknown'}, {state or 'Unknown'}. Please call 108 / 112 directly."
            }), 404

        hospitals = hospitals_database[state][district]
        primary_hospital = hospitals[0]
        if requested_hospital:
            for h in hospitals:
                if h.get('hospital', '').lower() == str(requested_hospital).lower():
                    primary_hospital = h
                    break

        print(f"\n✅ SENDING ALERT TO PRIMARY HOSPITAL:")
        print(f"   Name: {primary_hospital['hospital']}")
        print(f"   Email: {primary_hospital['email']}")
        print(f"   Phone: {primary_hospital['phone']}")
        print(f"{'='*70}\n")

        reference_id = f"EMG{random.randint(10000, 99999)}"

        email_result = send_emergency_email(
            hospital_email=primary_hospital['email'],
            hospital_name=primary_hospital['hospital'],
            patient_location={'state': state, 'district': district, 'area': area}
        )

        sms_result = send_emergency_sms(
            phone_number=primary_hospital['phone'],
            hospital_name=primary_hospital['hospital'],
            patient_location={'state': state, 'district': district, 'area': area}
        )

        print(f"✅ ALERT SENT TO: {primary_hospital['hospital']}")

        return jsonify({
            "success": True,
            "reference_id": reference_id,
            "hospital_name": primary_hospital['hospital'],
            "hospital_phone": primary_hospital['phone'],
            "hospital_email": primary_hospital['email'],
            "message": "Emergency alert sent successfully",
            "email_status": email_result['status'],
            "sms_status": sms_result['status']
        })

    except Exception as e:
        print(f"❌ Emergency Alert Error: {str(e)}")
        return jsonify({"success": False, "error": str(e)}), 500


# ========================================
# LOAD QUESTIONS FROM JSON FILES (Robust path resolution)
# ========================================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

def _resolve_data_path(filename):
    for candidate in [
        os.path.join(BASE_DIR, 'data', filename),
        os.path.join('data', filename),
        os.path.join('backend', 'data', filename),
        os.path.join(BASE_DIR, '..', 'backend', 'data', filename)
    ]:
        if os.path.exists(candidate):
            return candidate
    return os.path.join(BASE_DIR, 'data', filename)

def load_greetings():
    try:
        path = _resolve_data_path('greetings.json')
        with open(path, 'r', encoding='utf-8') as f:
            data = json.load(f)
            return data['greetings']
    except Exception as e:
        print(f"✗ Error loading greetings.json: {e}")
        return []


def load_questions():
    all_questions = []
    files = [
        'category1_questions.json',
        'category2_questions.json',
        'category3_questions.json',
        'category4_questions.json'
    ]

    for file in files:
        try:
            path = _resolve_data_path(file)
            with open(path, 'r', encoding='utf-8') as f:
                data = json.load(f)
                all_questions.extend(data['questions'])
            print(f"✓ Loaded {file}")
        except Exception as e:
            print(f"✗ Error loading {file}: {e}")

    return all_questions


greetings_database = load_greetings()
questions_database = load_questions()

print(f"\n🎉 Total {len(questions_database)} questions loaded successfully!")
print(f"💬 Total {len(greetings_database)} greeting groups loaded!\n")

import re
import time

print("⚙️ Precomputing vocabulary for high-speed search...")
start_time = time.time()
unique_words = set()
questions_cleaned = []
for q in questions_database:
    db_question = q.get('question', '').lower().strip()
    db_clean = re.sub(r'[^\w\s]', '', db_question)
    q_words = db_clean.split()
    unique_words.update(q_words)
    questions_cleaned.append({
        'orig': q,
        'clean': db_clean,
        'words_set': set(q_words)
    })
unique_words = list(unique_words)
print(f"⚡ Precomputed {len(unique_words)} unique words in {time.time() - start_time:.4f}s.")
faq_fts_index = FAQSearchIndex(questions_database)


def check_greeting(user_input):
    if not greetings_database:
        return None
    user_input_clean = (
        user_input.lower().strip()
        .replace('?', '').replace('!', '').replace('.', '').replace(',', '')
    )
    if not user_input_clean:
        return None

    # Never treat clinical symptom keywords as greetings
    medical_exclusion = {"fever", "headache", "head", "pain", "seizure", "stroke", "bleed", "dizziness", "chest", "cough", "nausea", "vomit", "emergency"}
    input_words = set(re.findall(r'[a-zA-Z0-9]+', user_input_clean))
    if input_words & medical_exclusion:
        return None

    # Only match if input is short (up to 5 words)
    if len(input_words) > 5:
        return None

    for greeting in greetings_database:
        for pattern in greeting.get('patterns', []):
            pattern_clean = pattern.lower().strip()
            # 1. Exact match
            if user_input_clean == pattern_clean:
                return greeting['response']
            # 2. Whole word boundary match (only if pattern is >= 2 letters and matched as standalone word)
            if len(pattern_clean) >= 2 and re.search(r'\b' + re.escape(pattern_clean) + r'\b', user_input_clean):
                if len(user_input_clean) <= len(pattern_clean) + 12:
                    return greeting['response']
    return None


# ========================================
# NLP SYMPTOM EXTRACTION — EXTRACTION-FIRST PIPELINE
# Step 1: Try Infermedica /parse for clinical-grade extraction.
# Step 2: Fallback: strip conversational fillers + match medical terms.
# Returns a list of clean symptom keywords, e.g. ['fever', 'headache']
# ========================================

# Common English filler words that are NOT medical terms
_FILLER_WORDS = frozenset([
    "i", "am", "feel", "feeling", "having", "have", "got", "getting",
    "suffer", "suffering", "experiencing", "noticed", "notice",
    "seems", "seem", "look", "looks", "think", "thought",
    "today", "yesterday", "lately", "recently", "since", "for",
    "a", "an", "the", "and", "or", "but", "very", "really", "quite",
    "bit", "little", "some", "any", "my", "me", "myself",
    "it", "in", "on", "at", "of", "with", "from", "to",
    "is", "are", "was", "were", "be", "been",
    "bad", "worse", "horrible", "terrible", "awful", "bit",
    "so", "too", "much", "lot", "lots", "little",
    "please", "help", "can", "could", "would", "should",
    "what", "when", "why", "how", "who", "where",
    "do", "does", "did", "has", "had", "will", "may",
    "body", "myself", "self", "person", "something", "nothing",
    "thing", "going", "happen", "happened", "happening",
])

# High-value medical bigrams (checked before single-word pass)
_MEDICAL_BIGRAMS = [
    "chest pain", "chest tightness", "shortness of breath", "difficulty breathing",
    "high fever", "low fever", "sore throat", "runny nose", "stuffy nose",
    "back pain", "joint pain", "muscle pain", "muscle weakness", "muscle cramps",
    "stomach pain", "abdominal pain", "pelvic pain", "chest pressure",
    "head pain", "neck pain", "knee pain", "ear pain", "eye pain",
    "loss of appetite", "loss of consciousness", "blurred vision", "double vision",
    "night sweats", "cold sweats", "skin rash", "hair loss", "weight gain",
    "weight loss", "mood swings", "memory loss", "brain fog", "panic attack",
    "allergic reaction", "blood pressure", "blood sugar", "heart palpitations",
    "irregular heartbeat", "rapid heartbeat", "urinary tract", "burning urination",
    "painful urination", "frequent urination", "acid reflux", "sleep apnea",
]

# Core medical vocabulary for single-word extraction
_MEDICAL_TERMS = frozenset([
    # symptoms
    "fever", "headache", "cough", "cold", "flu", "nausea", "vomiting", "diarrhea",
    "fatigue", "weakness", "dizziness", "vertigo", "fainting", "sweating",
    "chills", "tremor", "numbness", "tingling", "paralysis", "seizure",
    "convulsion", "cramp", "spasm", "bloating", "constipation", "indigestion",
    "heartburn", "reflux", "jaundice", "swelling", "inflammation", "bleeding",
    "bruising", "itching", "rash", "hives", "acne", "eczema", "psoriasis",
    "pain", "ache", "sore", "stiffness", "tenderness",
    # body parts (context carriers)
    "head", "neck", "throat", "chest", "back", "stomach", "abdomen",
    "shoulder", "arm", "elbow", "wrist", "hand", "finger", "leg", "knee",
    "ankle", "foot", "toe", "ear", "eye", "nose", "mouth", "tongue", "skin",
    "joint", "muscle", "bone", "nerve", "spine", "hip", "pelvis",
    # conditions
    "migraine", "anxiety", "depression", "insomnia", "stress", "trauma",
    "infection", "inflammation", "allergy", "asthma", "diabetes", "hypertension",
    "cholesterol", "thyroid", "anemia", "arthritis", "bronchitis", "pneumonia",
    "tuberculosis", "malaria", "dengue", "typhoid", "covid", "flu", "cold",
    "stroke", "seizure", "epilepsy", "parkinson", "alzheimer", "dementia",
    "cancer", "tumor", "cyst", "ulcer", "hernia", "appendicitis", "sepsis",
    "overdose", "poisoning", "fracture",
    # subjective states that map to conditions
    "hot", "cold", "shivering", "sweaty", "dizzy", "nauseous", "tired",
    "breathless", "breathe", "breathing", "unconscious", "bleed",
    "vomit", "sneeze", "sneezing",
])

# Map colloquial words → clinical equivalents for better DB matching
_COLLOQUIAL_MAP = {
    "hot":        "fever",
    "burning up": "fever",
    "feverish":   "fever",
    "throwing up": "vomiting",
    "sick":       "nausea",
    "dizzy":      "dizziness",
    "breathless": "shortness of breath",
    "breathe":    "shortness of breath",
    "breathing":  "difficulty breathing",
    "unconscious": "loss of consciousness",
    "bleed":      "bleeding",
    "sneeze":     "sneezing",
    "tired":      "fatigue",
    "shivering":  "chills",
    "sweaty":     "sweating",
    "nauseous":   "nausea",
    "vomit":      "vomiting",
}


def extract_medical_keywords(raw_text: str) -> list[str]:
    """
    Extracts a list of clean medical symptom keywords from conversational text.

    Pipeline:
      1. Try Infermedica /parse (if keys configured) — returns clinical terms.
      2. Fallback: regex tokenisation → filler removal → colloquial mapping
         → medical vocabulary matching + bigram detection.

    Returns: list of lowercase symptom strings, deduplicated.
             Empty list means no medical content was found.
    """
    text_lower = raw_text.strip().lower()
    extracted: list[str] = []

    # ── Step 1: Try Infermedica /parse ──────────────────────────────────────
    if INFERMEDICA_APP_ID and INFERMEDICA_APP_KEY:
        try:
            headers = {
                "App-Id":       INFERMEDICA_APP_ID,
                "App-Key":      INFERMEDICA_APP_KEY,
                "Content-Type": "application/json"
            }
            resp = requests.post(
                f"{INFERMEDICA_BASE}/parse",
                json={"text": raw_text, "context": []},
                headers=headers,
                timeout=4
            )
            resp.raise_for_status()
            mentions = resp.json().get("mentions", [])
            for m in mentions:
                if m.get("type") == "symptom" and m.get("name"):
                    extracted.append(m["name"].lower())
            if extracted:
                logger.info("[NLP] Infermedica extracted: %s", extracted)
                return list(dict.fromkeys(extracted))  # deduplicate preserving order
        except Exception as e:
            logger.warning("[NLP] Infermedica /parse failed (%s), using local fallback.", e)

    # ── Step 2: Local keyword fallback ──────────────────────────────────────
    # 2a. Bigram detection (multi-word medical phrases)
    for bigram in _MEDICAL_BIGRAMS:
        if bigram in text_lower:
            extracted.append(bigram)

    # 2b. Tokenise and filter
    tokens = re.findall(r'[a-zA-Z]+', text_lower)
    for token in tokens:
        # Map colloquial → clinical
        mapped = _COLLOQUIAL_MAP.get(token)
        if mapped:
            extracted.append(mapped)
            continue
        # Skip fillers and very short words
        if token in _FILLER_WORDS or len(token) < 3:
            continue
        # Match against medical vocabulary
        if token in _MEDICAL_TERMS:
            extracted.append(token)

    # Deduplicate, preserve order
    seen = set()
    result = []
    for kw in extracted:
        if kw not in seen:
            seen.add(kw)
            result.append(kw)

    logger.info("[NLP] Local fallback extracted: %s", result)
    return result


# ========================================
# GET SUGGESTIONS — WITH NLP EXTRACTION + FUZZY SEARCH
# ========================================
@app.route('/api/get-suggestions', methods=['POST'])
@limiter.limit("30 per minute")
def get_suggestions():
    try:
        import difflib
        raw_input   = (request.json.get('text') or '').strip()
        user_input  = raw_input.lower()
        user_input_clean = re.sub(r'[^\w\s]', '', user_input)

        if not user_input_clean:
            return jsonify({'suggestions': []})

        # Greeting check — no suggestions for greetings
        greeting_response = check_greeting(user_input)
        if greeting_response:
            return jsonify({'suggestions': []})

        # ── NLP EXTRACTION: strip conversational filler first ──────────────
        extracted_keywords = extract_medical_keywords(raw_input)
        logger.info("[Suggestions] raw='%s' → keywords=%s", raw_input[:80], extracted_keywords)

        if extracted_keywords:
            # Use extracted keywords as the effective search string
            search_text = ' '.join(extracted_keywords)
        else:
            # No medical content detected — fall through to raw input
            # (handles cases like 'epilepsy treatment' where DB words dominate)
            search_text = user_input_clean

        search_clean = re.sub(r'[^\w\s]', '', search_text.lower())
        search_words = search_clean.split()

        if not search_words:
            return jsonify({'suggestions': []})

        # Precompute typo corrections for the query
        corrected_words = set()
        for w in search_words:
            if w in unique_words:
                corrected_words.add(w)
            else:
                best = difflib.get_close_matches(w, unique_words, n=1, cutoff=0.7)
                if best:
                    corrected_words.add(best[0])
                    
        if not corrected_words:
            return jsonify({'suggestions': []})

        fuzzy_matches = []
        for q_dict in questions_cleaned:
            q_orig = q_dict['orig']
            q_clean = q_dict['clean']
            q_words_set = q_dict['words_set']
            
            if search_clean in q_clean:
                fuzzy_matches.append((q_orig['question'], 100.0))
                continue
                
            common = corrected_words.intersection(q_words_set)
            if common:
                normalized_score = len(common) / max(len(search_words), 1)
                ratio = difflib.SequenceMatcher(None, search_clean, q_clean).ratio()
                fuzzy_matches.append((q_orig['question'], normalized_score + (ratio * 0.1)))

        # Sort: highest score first
        fuzzy_matches.sort(key=lambda x: x[1], reverse=True)
        top_10 = [q for q, _ in fuzzy_matches[:10]]

        logger.info(
            "[Suggestions] '%s' → extracted=%s | matches=%d",
            raw_input[:60], extracted_keywords, len(fuzzy_matches)
        )

        return jsonify({'suggestions': top_10})

    except Exception as e:
        print(f"Error in get-suggestions: {e}")
        return jsonify({'suggestions': []})


# ========================================
# GET ANSWER
# ========================================
@app.route('/api/get-answer', methods=['POST'])
def get_answer():
    try:
        raw_question = (request.json.get('question') or '').strip()
        forced_lang  = request.json.get('src_lang')

        # ── Language Bridge Translation (Assamese/Indic -> Plain English) ──
        bridge_res = language_bridge.translate_to_english(raw_question, forced_lang=forced_lang)
        selected_question = bridge_res.get('english_text') or raw_question

        # ── Greeting check ──────────────────────────────────────────────────
        greeting_response = check_greeting(selected_question)
        if greeting_response:
            logger.info("[Answer] Greeting: %s", selected_question)
            return jsonify({
                'answer': greeting_response,
                'translation_meta': bridge_res
            })

        # ── Exact match in DB ───────────────────────────────────────────────
        for q in questions_database:
            if q['question'] == selected_question:
                logger.info("[Answer] Exact match: %s", selected_question)
                return jsonify({
                    'answer': q['answer'],
                    'translation_meta': bridge_res
                })

        # ── NLP EXTRACTION: resolve conversational sentences ────────────────
        extracted_keywords = extract_medical_keywords(selected_question)
        logger.info("[Answer] No exact match. Extracted keywords: %s", extracted_keywords)

        # Graceful fallback: 0 medical keywords detected -> Hybrid AI Fallback Layer
        if not extracted_keywords:
            logger.warning("[Answer] Zero medical keywords found for: '%s'", selected_question)
            ai_result = ai_fallback_adapter.route_query(selected_question)
            return jsonify({
                'answer': ai_result.get('response', ''),
                'source': ai_result.get('source', 'ai_fallback'),
                'is_fallback': True,
                'suggestions': ai_result.get('suggestions', [])
            })

        # Build effective search string from extracted keywords
        import difflib
        search_text  = ' '.join(extracted_keywords)
        search_clean = re.sub(r'[^\w\s]', '', search_text.lower())
        search_words = search_clean.split()
        # Human-readable label for the extracted topic (used in error messages)
        symptom_label = ', '.join(extracted_keywords[:3])

        logger.info("[Answer] Fuzzy search on: '%s'", search_clean)

        # ── Fuzzy / Levenshtein search on extracted keywords ─────────────────
        corrected_words = set()
        for w in search_words:
            if w in unique_words:
                corrected_words.add(w)
            else:
                best = difflib.get_close_matches(w, unique_words, n=1, cutoff=0.7)
                if best:
                    corrected_words.add(best[0])

        fuzzy_matches = []
        if corrected_words:
            for q_dict in questions_cleaned:
                q_orig      = q_dict['orig']
                q_clean     = q_dict['clean']
                q_words_set = q_dict['words_set']

                if search_clean in q_clean:
                    fuzzy_matches.append((q_orig['question'], 100.0, q_orig['answer']))
                    continue

                common = corrected_words.intersection(q_words_set)
                if common:
                    normalized_score = len(common) / max(len(search_words), 1)
                    ratio = difflib.SequenceMatcher(None, search_clean, q_clean).ratio()
                    fuzzy_matches.append((q_orig['question'], normalized_score + (ratio * 0.1), q_orig['answer']))

        fuzzy_matches.sort(key=lambda x: x[1], reverse=True)

        # If top match is very high confidence, return the answer directly
        if fuzzy_matches and fuzzy_matches[0][1] >= 1.0:
            logger.info("[Answer] High-confidence fuzzy match: %s", fuzzy_matches[0][0])
            return jsonify({'answer': fuzzy_matches[0][2]})

        top_suggestions = [q for q, _, _ in fuzzy_matches[:5]]

        if top_suggestions:
            logger.info("[Answer] Returning %d suggestions for '%s'", len(top_suggestions), symptom_label)
            return jsonify({
                'error': True,
                'message': f"I found some related topics about '{symptom_label}'. Did you mean one of these?",
                'suggestions': top_suggestions
            })
        else:
            logger.warning("[Answer] No matches found for extracted keywords: %s", extracted_keywords)
            ai_result = ai_fallback_adapter.route_query(selected_question)
            return jsonify({
                'answer': ai_result.get('response', ''),
                'source': ai_result.get('source', 'ai_fallback'),
                'is_fallback': True,
                'suggestions': ai_result.get('suggestions', [])
            })

    except Exception as e:
        logger.error("[Answer] Error: %s", e, exc_info=True)
        return jsonify({'answer': 'Error processing request', 'error': True, 'message': 'Internal Server Error'})



# ========================================
# HEALTH CHECK
# ========================================
@app.route('/', methods=['GET'])
@app.route('/api/health', methods=['GET'])
@app.route('/api/health-check', methods=['GET'])
def health_check():
    total_patterns = sum(len(g['patterns']) for g in greetings_database)
    ai_status = ai_fallback_adapter.get_status()
    return jsonify({
        'status': 'Backend is working!',
        'total_questions': len(questions_database),
        'greeting_groups': len(greetings_database),
        'total_greeting_patterns': total_patterns,
        'developer': 'ZERO DAY CODERS',
        'project': 'NEUROBUDDYY.AI',
        'emergency_system': 'Active',
        'rate_limiting': 'Active (5/min on /api/emergency-alert)',
        'fuzzy_search': 'Active (Levenshtein threshold=2)',
        'email_configured': bool(GMAIL_SENDER and GMAIL_APP_PASSWORD),
        'sms_enabled': ENABLE_SMS,
        'triage_system': 'Active',
        'infermedica_configured': bool(INFERMEDICA_APP_ID and INFERMEDICA_APP_KEY),
        'triage_fallback': 'Keyword-Severity (built-in, always available)',
        'ai_provider_configured': ai_status['ai_provider_configured'],
        'ai_model': ai_status['ai_model'],
        'last_ai_error_code': ai_status['last_ai_error_code'],
        'ai_fallback_status': ai_status
    })


# ========================================
# TRIAGE ROUTE — POST /api/triage
# ========================================
@app.route('/api/triage', methods=['POST'])
@limiter.limit("30 per minute")
def triage():
    """
    Analyses free-text user input and returns a triage classification.

    Request JSON:
        { "text": "I have chest pain and shortness of breath" }

    Response JSON (success):
        {
            "ok": true,
            "triage_level":      "EMERGENCY" | "CONSULTATION" | "SELF_CARE",
            "label":             "Critical / Emergency" | "Consult a Doctor" | "Minor / Self-Care",
            "advice":            "<actionable string>",
            "symptoms_detected": ["Chest Pain", ...],
            "source":            "infermedica" | "keyword_fallback"
        }
    """
    data = request.get_json(silent=True) or {}
    text = (data.get("text") or "").strip()

    if not text:
        return jsonify({"ok": False, "error": "'text' field is required"}), 400

    logger.info("[Triage] Input: %s", text[:120])

    # ── PATH A: Infermedica API ──────────────────────────────────────────────
    if INFERMEDICA_APP_ID and INFERMEDICA_APP_KEY:
        headers = {
            "App-Id":       INFERMEDICA_APP_ID,
            "App-Key":      INFERMEDICA_APP_KEY,
            "Content-Type": "application/json"
        }
        try:
            # Step 1 — /parse: extract symptoms from free text
            parse_payload = {
                "text":     text,
                "context":  [],
                "include_tokens": True
            }
            logger.info("[Triage] Calling Infermedica /parse...")
            parse_resp = requests.post(
                f"{INFERMEDICA_BASE}/parse",
                json=parse_payload,
                headers=headers,
                timeout=6
            )
            parse_resp.raise_for_status()
            parse_data = parse_resp.json()
            logger.info("[Triage] /parse response: %s", parse_data)

            mentions = parse_data.get("mentions", [])
            symptoms_detected = [
                m.get("name", m.get("id", "")).title()
                for m in mentions
                if m.get("type") == "symptom"
            ]

            # Step 2 — /triage: classify severity
            # Build evidence list from parsed mentions
            evidence = [
                {
                    "id":     m["id"],
                    "choice_id": "present" if m.get("choice_id") != "absent" else "absent"
                }
                for m in mentions
                if "id" in m
            ]

            if not evidence:
                logger.warning("[Triage] No symptoms extracted by Infermedica; falling back.")
                raise ValueError("No evidence extracted")

            triage_payload = {
                "sex":      data.get("sex", "male"),
                "age":      {"value": int(data.get("age", 30))},
                "evidence": evidence
            }
            logger.info("[Triage] Calling Infermedica /triage...")
            triage_resp = requests.post(
                f"{INFERMEDICA_BASE}/triage",
                json=triage_payload,
                headers=headers,
                timeout=6
            )
            triage_resp.raise_for_status()
            triage_data = triage_resp.json()
            logger.info("[Triage] /triage response: %s", triage_data)

            # Map Infermedica triage_level to our standard levels
            level_raw = triage_data.get("triage_level", "self_care").upper()
            level_map = {
                "EMERGENCY_AMBULANCE": "EMERGENCY",
                "EMERGENCY":           "EMERGENCY",
                "CONSULTATION_24":     "CONSULTATION",
                "CONSULTATION":        "CONSULTATION",
                "SELF_CARE":           "SELF_CARE",
            }
            label_map = {
                "EMERGENCY":    "Critical / Emergency",
                "CONSULTATION": "Consult a Doctor",
                "SELF_CARE":    "Minor / Self-Care",
            }
            advice_map = {
                "EMERGENCY":    (
                    "Call emergency services (112 / 108) immediately. "
                    "Do NOT drive yourself. Monitor breathing and stay calm."
                ),
                "CONSULTATION": (
                    "Schedule a doctor's appointment within 24-48 hours. "
                    "Monitor symptoms and go to A&E if they worsen suddenly."
                ),
                "SELF_CARE":    (
                    "Rest, stay hydrated, and use OTC remedies where appropriate. "
                    "If symptoms persist beyond 48 hours, consult a doctor."
                ),
            }

            level     = level_map.get(level_raw, "CONSULTATION")
            label     = label_map[level]
            advice    = triage_data.get("serious") or advice_map[level]
            if isinstance(advice, list):          # some responses return a list
                advice = advice[0] if advice else advice_map[level]

            return jsonify({
                "ok":                True,
                "triage_level":      level,
                "label":             label,
                "advice":            advice_map[level],  # always use our plain-English string
                "symptoms_detected": symptoms_detected or ["(see extracted mentions)"],
                "raw_infermedica":   {
                    "triage_level": triage_data.get("triage_level"),
                    "serious":      triage_data.get("serious"),
                    "teleconsultation_applicable": triage_data.get("teleconsultation_applicable")
                },
                "source": "infermedica"
            })

        except requests.exceptions.Timeout:
            logger.warning("[Triage] Infermedica timed out — using keyword fallback.")
        except requests.exceptions.HTTPError as e:
            status = e.response.status_code if e.response else 0
            logger.warning("[Triage] Infermedica HTTP %s — using keyword fallback.", status)
        except ValueError as e:
            logger.warning("[Triage] Infermedica parse issue (%s) — using keyword fallback.", e)
        except Exception as e:
            logger.error("[Triage] Unexpected Infermedica error: %s", e, exc_info=True)

    else:
        logger.info("[Triage] No Infermedica keys configured — using keyword fallback.")

    # ── PATH B: Keyword Fallback (always available) ──────────────────────────
    result = _keyword_triage(text)
    logger.info("[Triage] Fallback result: %s", result["triage_level"])
    return jsonify({"ok": True, **result})


# ============================================================
# /api/chat  —  The Hardcoded "AI Engine"
# ============================================================
# WHY THIS ROUTE EXISTS:
#   The existing /api/get-answer route searches a JSON question
#   database by exact/fuzzy match.  This route is the *triage layer*:
#   it maps any conversational English sentence onto a canonical
#   symptom, classifies severity, and returns a structured JSON
#   payload that the JS frontend can act on (including triggering
#   the SOS modal when is_emergency=True).
#
# KNOWLEDGE BASE DESIGN:
#   _SYNONYM_MAP  : raw phrase → canonical symptom key
#   _SYMPTOM_INFO : canonical key → (triage_level, response text)
#
#   Severity levels used:
#     "critical"  → is_emergency=True  (SOS modal fires)
#     "moderate"  → see a doctor within 24 h
#     "mild"      → self-care advice
#
# HOW TO EXTEND:
#   1. Add a new phrase to _SYNONYM_MAP → map it to a key.
#   2. Add the key to _SYMPTOM_INFO with its severity + response.
#   3. If critical, add the key to _CRITICAL_SYMPTOMS.
# ============================================================

# ── Synonym → canonical symptom key ────────────────────────────────────────
_SYNONYM_MAP: dict[str, str] = {
    # Head / Neuro
    "head hurts":          "headache",
    "head pain":           "headache",
    "my head is paining":  "headache",
    "sir dard":            "headache",
    "headache":            "headache",
    "worst headache":      "thunderclap_headache",
    "thunderclap headache":"thunderclap_headache",
    "sudden severe headache":"thunderclap_headache",
    "brain ache":          "headache",

    # Stroke / neurological emergency
    "face drooping":       "stroke_sign",
    "mouth drooping":      "stroke_sign",
    "face twisted":        "stroke_sign",
    "arm weakness":        "stroke_sign",
    "arm numb":            "stroke_sign",
    "sudden weakness":     "stroke_sign",
    "can't speak":         "stroke_sign",
    "speech problem":      "stroke_sign",
    "slurred speech":      "stroke_sign",
    "confusion sudden":    "stroke_sign",
    "sudden confusion":    "stroke_sign",

    # Bleeding / trauma
    "blood from ear":      "ear_bleeding",
    "ear bleeding":        "ear_bleeding",
    "bleeding ear":        "ear_bleeding",
    "blood in ear":        "ear_bleeding",
    "bleeding from head":  "head_trauma_bleed",
    "head is bleeding":    "head_trauma_bleed",
    "head wound":          "head_trauma_bleed",
    "blood from nose":     "nosebleed",
    "nose bleed":          "nosebleed",
    "nosebleed":           "nosebleed",

    # Seizure
    "seizure":             "seizure",
    "convulsion":          "seizure",
    "fit":                 "seizure",
    "miri":                "seizure",   # Assamese colloquial
    "jhatkhe aana":        "seizure",   # Hindi colloquial
    "shaking uncontrollably": "seizure",
    "body shaking":        "seizure",

    # Loss of consciousness
    "unconscious":         "loss_of_consciousness",
    "passed out":          "loss_of_consciousness",
    "fainted":             "loss_of_consciousness",
    "not responding":      "loss_of_consciousness",
    "unresponsive":        "loss_of_consciousness",

    # Chest / cardiac
    "chest pain":          "chest_pain",
    "chest tightness":     "chest_pain",
    "heart pain":          "chest_pain",
    "chest pressure":      "chest_pain",
    "heart attack":        "chest_pain",

    # Breathing
    "can't breathe":       "breathing_difficulty",
    "shortness of breath": "breathing_difficulty",
    "difficulty breathing":"breathing_difficulty",
    "breathless":          "breathing_difficulty",
    "not breathing":       "not_breathing",
    "stopped breathing":   "not_breathing",
    "no breath":           "not_breathing",

    # Fever / temperature
    "feeling hot":         "fever",
    "body hot":            "fever",
    "running temperature": "fever",
    "high temperature":    "fever",
    "fever":               "fever",
    "bukhar":              "fever",     # Hindi
    "jor":                 "fever",     # Assamese

    # Nausea / vomiting
    "vomiting":            "vomiting",
    "throwing up":         "vomiting",
    "nausea":              "nausea",
    "feel sick":           "nausea",
    "ulti":                "vomiting",  # Hindi

    # Dizziness
    "dizzy":               "dizziness",
    "dizziness":           "dizziness",
    "spinning":            "dizziness",
    "vertigo":             "dizziness",

    # General
    "fatigue":             "fatigue",
    "tired":               "fatigue",
    "weakness":            "weakness",
    "cough":               "cough",
    "cold":                "cold",
    "runny nose":          "cold",
    "sore throat":         "sore_throat",
    "throat pain":         "sore_throat",
    "eye pain":            "eye_pain",
    "eye redness":         "eye_pain",
    "back pain":           "back_pain",
    "joint pain":          "joint_pain",
    "body pain":           "body_pain",
    "skin rash":           "skin_rash",
    "rash":                "skin_rash",
    "itching":             "skin_rash",
    "stomach pain":        "abdominal_pain",
    "abdominal pain":      "abdominal_pain",
    "diarrhea":            "diarrhea",
    "loose motions":       "diarrhea",
    "constipation":        "constipation",
}

# ── Canonical symptom → (severity, response) ───────────────────────────────
_SYMPTOM_INFO: dict[str, tuple[str, str]] = {
    # ── CRITICAL ────────────────────────────────────────────────────────────
    "stroke_sign": (
        "critical",
        "🚨 CRITICAL: The symptoms you described (face drooping, arm weakness, slurred speech) "
        "are classic warning signs of a STROKE. This is a medical emergency. "
        "Call 108 immediately. Do not drive. Note the exact time symptoms started."
    ),
    "thunderclap_headache": (
        "critical",
        "🚨 CRITICAL: A sudden, extremely severe headache (called a 'thunderclap headache') can "
        "indicate a brain bleed or aneurysm. This requires IMMEDIATE emergency care. "
        "Call 108 right now. Do not take pain relievers and wait."
    ),
    "ear_bleeding": (
        "critical",
        "🚨 CRITICAL: Bleeding from the ear after a head injury can indicate a skull fracture "
        "or serious brain trauma. This is a neurological emergency. "
        "Keep the patient still, do NOT insert anything in the ear, and call 108 immediately."
    ),
    "head_trauma_bleed": (
        "critical",
        "🚨 CRITICAL: Bleeding from the head indicates trauma that may involve internal injury. "
        "Apply gentle pressure to the wound with a clean cloth. "
        "Keep the patient calm and still. Call 108 immediately."
    ),
    "seizure": (
        "critical",
        "🚨 CRITICAL: Seizure detected. Place the person on their side to prevent choking. "
        "Clear the area of hard objects. Do NOT put anything in their mouth. "
        "Time the seizure. If it lasts more than 5 minutes, call 108 immediately."
    ),
    "loss_of_consciousness": (
        "critical",
        "🚨 CRITICAL: The patient is unconscious or unresponsive. Check breathing immediately. "
        "If not breathing, begin CPR if trained. Call 108 immediately and stay on the line."
    ),
    "not_breathing": (
        "critical",
        "🚨 CRITICAL: The patient is not breathing. Begin CPR immediately if trained: "
        "30 chest compressions + 2 rescue breaths. Call 108 NOW — keep the line open."
    ),
    "chest_pain": (
        "critical",
        "🚨 CRITICAL: Chest pain can indicate a heart attack or other life-threatening condition. "
        "Have the person sit or lie down in a comfortable position. "
        "If prescribed, give aspirin (325mg) to chew. Call 108 immediately."
    ),
    "breathing_difficulty": (
        "critical",
        "🚨 CRITICAL: Severe difficulty breathing requires immediate attention. "
        "Sit the person upright to ease breathing. Loosen tight clothing. "
        "Call 108 immediately if the condition does not improve within 1-2 minutes."
    ),

    # ── MODERATE ────────────────────────────────────────────────────────────
    "headache": (
        "moderate",
        "⚠️ MODERATE: You have a headache. Rest in a quiet, dark room and drink plenty of water. "
        "You may take paracetamol (as directed on the label). "
        "If the headache is very severe, worsens rapidly, or you have a fever/stiff neck, "
        "please see a doctor within 24 hours."
    ),
    "fever": (
        "moderate",
        "⚠️ MODERATE: You appear to have a fever. Rest and drink plenty of fluids. "
        "Take paracetamol to reduce temperature. Sponge with lukewarm water if needed. "
        "If the temperature exceeds 103°F (39.4°C) or persists beyond 3 days, consult a doctor."
    ),
    "vomiting": (
        "moderate",
        "⚠️ MODERATE: Vomiting can lead to dehydration. Sip small amounts of water or ORS frequently. "
        "Avoid solid food for a few hours. If vomiting is blood-stained or lasts over 24 hours, "
        "see a doctor promptly."
    ),
    "dizziness": (
        "moderate",
        "⚠️ MODERATE: Dizziness can be caused by dehydration, inner-ear issues, or low blood pressure. "
        "Sit or lie down immediately to prevent a fall. Drink water. "
        "If dizziness is severe, sudden, or accompanied by chest pain or speech difficulty, "
        "seek emergency care immediately."
    ),
    "abdominal_pain": (
        "moderate",
        "⚠️ MODERATE: Abdominal pain can have many causes. Avoid eating for 1-2 hours and sip water. "
        "Apply a warm compress gently on the abdomen. "
        "If pain is severe, concentrated on the right side, or accompanied by fever, see a doctor today."
    ),
    "sore_throat": (
        "moderate",
        "⚠️ MODERATE: A sore throat is often viral. Gargle with warm salt water 3x daily. "
        "Drink warm fluids and rest your voice. "
        "If you cannot swallow, have a high fever, or white patches in the throat, see a doctor."
    ),
    "nausea": (
        "moderate",
        "⚠️ MODERATE: Nausea can be caused by many factors. Sit upright or lie propped up. "
        "Sip ginger tea or cold water. Avoid strong smells and fatty foods. "
        "If persistent, consult a doctor."
    ),

    # ── MILD ────────────────────────────────────────────────────────────────
    "nosebleed": (
        "mild",
        "ℹ️ MILD: For a nosebleed, sit upright and tilt your head slightly forward (NOT backward). "
        "Pinch the soft part of your nose firmly for 10-15 minutes. "
        "Apply a cold compress to the bridge of the nose. "
        "If bleeding does not stop after 20 minutes, seek medical care."
    ),
    "fatigue": (
        "mild",
        "ℹ️ MILD: Fatigue often results from lack of sleep, dehydration, or stress. "
        "Get 7-9 hours of sleep, drink 2-3 litres of water daily, and eat a balanced diet. "
        "If fatigue persists more than 2 weeks or is sudden and severe, consult a doctor."
    ),
    "weakness": (
        "mild",
        "ℹ️ MILD: General weakness may be due to dehydration, poor nutrition, or lack of rest. "
        "Rest, eat nutritious food, and drink plenty of water. "
        "If weakness affects one side of the body or is sudden, seek emergency care immediately."
    ),
    "cold": (
        "mild",
        "ℹ️ MILD: A common cold typically resolves in 7-10 days. Rest, stay hydrated, and use "
        "saline nasal drops to relieve congestion. Honey and lemon in warm water can help soothe symptoms. "
        "See a doctor if symptoms worsen or you develop a high fever."
    ),
    "cough": (
        "mild",
        "ℹ️ MILD: For a cough, stay hydrated and breathe steam to loosen mucus. "
        "Honey (for adults) can help soothe the throat. Avoid cold drinks and dusty environments. "
        "See a doctor if the cough persists over 2 weeks or produces blood-tinged sputum."
    ),
    "eye_pain": (
        "mild",
        "ℹ️ MILD: Eye pain or redness may indicate irritation, infection, or strain. "
        "Wash your eye gently with clean water. Avoid rubbing. "
        "If pain is severe, vision is affected, or there is discharge, see a doctor or eye specialist today."
    ),
    "back_pain": (
        "mild",
        "ℹ️ MILD: Most back pain improves with rest and gentle movement. "
        "Apply a warm compress and try gentle stretches. Avoid heavy lifting. "
        "If pain radiates down the leg, is very severe, or follows an injury, see a doctor."
    ),
    "joint_pain": (
        "mild",
        "ℹ️ MILD: Joint pain may be caused by inflammation, injury, or arthritis. "
        "Rest the affected joint and apply ice for 20 minutes. "
        "If swelling, redness, or fever accompanies the pain, consult a doctor."
    ),
    "body_pain": (
        "mild",
        "ℹ️ MILD: Generalised body aches are often associated with viral illness or exertion. "
        "Rest, drink fluids, and take paracetamol as directed. "
        "If body pain is severe or accompanied by high fever, consult a doctor."
    ),
    "skin_rash": (
        "mild",
        "ℹ️ MILD: Avoid scratching the rash. Apply a fragrance-free moisturiser or calamine lotion. "
        "If the rash is spreading rapidly, blistering, or accompanied by facial swelling or difficulty breathing, "
        "seek emergency care immediately as it may indicate a severe allergic reaction."
    ),
    "diarrhea": (
        "mild",
        "ℹ️ MILD: Drink plenty of ORS (oral rehydration solution) or electrolyte fluids to prevent dehydration. "
        "Eat bland foods (rice, bananas, toast). Avoid dairy and fatty foods. "
        "See a doctor if diarrhea contains blood, lasts over 48 hours, or is accompanied by high fever."
    ),
    "constipation": (
        "mild",
        "ℹ️ MILD: Increase water intake (8-10 glasses/day), eat more fibre-rich foods (fruits, vegetables, whole grains), "
        "and exercise regularly. Prune juice may help. "
        "See a doctor if constipation lasts more than 2 weeks or is accompanied by severe pain or bleeding."
    ),
}

# Keywords that always trigger emergency, regardless of extracted canonical key
_CRITICAL_SYMPTOMS: frozenset[str] = frozenset([
    "stroke_sign", "thunderclap_headache", "ear_bleeding", "head_trauma_bleed",
    "seizure", "loss_of_consciousness", "not_breathing", "chest_pain", "breathing_difficulty"
])


def _extract_symptom_from_text(text: str) -> tuple[str | None, str | None]:
    """
    Scans the cleaned English text for known synonym phrases and
    returns (canonical_key, matched_phrase) for the highest-priority
    (longest) match, or (None, None) if nothing found.
    Longer phrases are checked first to prefer specific matches
    (e.g. "worst headache" over "headache").
    """
    text_lower = text.lower().strip()
    # Sort by phrase length descending so multi-word phrases win
    sorted_synonyms = sorted(_SYNONYM_MAP.keys(), key=len, reverse=True)
    for phrase in sorted_synonyms:
        if phrase in text_lower:
            return _SYNONYM_MAP[phrase], phrase
    return None, None


@app.route('/api/chat', methods=['POST'])
@limiter.limit("60 per minute")
def chat():
    data = request.get_json(silent=True) or {}
    raw_text = (data.get("text") or "").strip()
    forced_lang = data.get("src_lang")
    history = data.get("history") if isinstance(data.get("history"), list) else []
    neuroscore = data.get("neuroscore") if isinstance(data.get("neuroscore"), dict) else None
    vitals = data.get("vitals") if isinstance(data.get("vitals"), dict) else None
    device_id = (data.get("deviceId") or "").strip()
    pairing_code = (data.get("pairingCode") or "").strip()

    if not raw_text:
        return jsonify({"ok": False, "error": "'text' field is required"}), 400

    logger.info("[Chat] Input: %s", raw_text[:120])

    if vitals is None and device_id and pairing_code:
        v_payload, v_status = vitals_store.get_latest(device_id=device_id, pairing_code=pairing_code)
        if v_status == 200 and isinstance(v_payload.get("reading"), dict):
            vitals = v_payload["reading"]

    health_context_note = build_health_context_note(neuroscore, vitals)

    label_map = {
        "critical": "Critical / Emergency",
        "moderate": "Consult a Doctor",
        "mild":     "Minor / Self-Care",
        "unknown":  "Follow-Up Needed",
        "none":     "Information"
    }
    severity_code_map = {
        "critical": "EMERGENCY",
        "moderate": "MODERATE",
        "mild":     "MILD",
        "unknown":  "INFO",
        "none":     "INFO",
    }

    # ── PRIORITY 1A: Typo-tolerant Emergency Red-Flag Detection ──
    raw_red_flag = detect_red_flags(raw_text)
    if raw_red_flag is not None:
        prelim_mode, prelim_script = language_bridge.detect_mode_and_script(raw_text, forced_lang=forced_lang)
        rf_target_lang = normalize_target_lang(forced_lang, prelim_mode)
        rf_key = raw_red_flag["symptom_key"]
        rf_en = raw_red_flag["response"]
        rf_local = language_bridge.to_target_language(rf_en, target_lang=rf_target_lang, symptom_key=rf_key)
        return jsonify({
            "ok":               True,
            "is_emergency":     True,
            "severity":         "EMERGENCY",
            "triage_level":     "critical",
            "label":            "Critical / Emergency",
            "response":         rf_local,
            "english_response": rf_en,
            "selected_lang":    rf_target_lang,
            "symptom_key":      rf_key,
            "matched_phrase":   raw_red_flag.get("matched_term"),
            "source":           "red_flag_detector",
            "translation_meta": {
                "ok": True,
                "original_text": raw_text,
                "english_text": raw_text,
                "detected_mode": prelim_mode,
                "detected_lang": prelim_script,
                "bypassed": prelim_mode == "eng_Latn",
                "symptom_key": rf_key,
            },
            "suggestions":      [],
        })

    # ── Step 0: Language Bridge Inbound Translation ──
    bridge_res = language_bridge.to_plain_english(raw_text, selected_lang=forced_lang)
    text = bridge_res.get("english_text") or raw_text
    lex_key = bridge_res.get("symptom_key")
    lex_keys = bridge_res.get("symptom_keys") or ([lex_key] if lex_key else [])
    logger.info("[Chat] Transformed input for NLP: '%s' (mode=%s, lex_key=%s)",
                text[:120], bridge_res.get("detected_mode"), lex_key)

    target_lang = normalize_target_lang(forced_lang, bridge_res.get("detected_mode"))

    def _format_reply(
        response_en: str,
        triage_level: str = "none",
        is_emergency: bool = False,
        label: Optional[str] = None,
        symptom_key: Optional[str] = None,
        symptom_keys: Optional[List[str]] = None,
        matched_phrase: Optional[str] = None,
        source: str = "knowledge_base",
        severity: Optional[str] = None,
    ):
        localized_response = language_bridge.to_target_language(
            response_en,
            target_lang=target_lang,
            symptom_key=symptom_key,
            symptom_keys=symptom_keys,
        )
        full_en = response_en
        full_local = localized_response
        if health_context_note and not is_emergency and source not in ("ai_fallback", "greeting"):
            full_en = f"{response_en}\n\n{health_context_note}"
            full_local = f"{localized_response}\n\n{health_context_note}"

        resolved_sev = severity or ("EMERGENCY" if is_emergency else severity_code_map.get(triage_level, "INFO"))
        resolved_label = label or label_map.get(triage_level, "Information")
        payload = {
            "ok":               True,
            "is_emergency":     is_emergency,
            "severity":         resolved_sev,
            "triage_level":     triage_level,
            "label":            resolved_label,
            "response":         full_local,
            "english_response": full_en,
            "selected_lang":    target_lang,
            "symptom_key":      symptom_key,
            "matched_phrase":   matched_phrase,
            "source":           source,
            "translation_meta": bridge_res,
            "suggestions":      bridge_res.get("did_you_mean", [])
        }
        if neuroscore or vitals:
            payload["health_context"] = {"neuroscore": neuroscore, "vitals": vitals}
        return jsonify(payload)

    # ── PRIORITY 1B: Red-Flag Check on Translated Text ──
    translated_red_flag = detect_red_flags(text)
    if translated_red_flag is not None:
        return _format_reply(
            translated_red_flag["response"],
            triage_level="critical",
            is_emergency=True,
            severity="EMERGENCY",
            label="Critical / Emergency",
            symptom_key=translated_red_flag["symptom_key"],
            matched_phrase=translated_red_flag.get("matched_term"),
            source="red_flag_detector",
        )

    history_sym_key, history_sym_phrase = extract_active_symptom_from_history(
        history, _extract_symptom_from_text, extract_medical_keywords
    )
    direct_symptom_key, direct_matched_phrase = _extract_symptom_from_text(text)
    personalized = is_personalized_query(text, neuroscore=neuroscore, vitals=vitals)
    vague_followup = is_vague_followup_query(text, direct_symptom_key or lex_key)
    active_symptom_phrase = history_sym_phrase or (
        (direct_matched_phrase or direct_symptom_key.replace("_", " ")) if direct_symptom_key else None
    )

    # ── Step 0: Greeting passthrough ────────────────────────────────────────
    if not personalized and not vague_followup:
        if lex_key == "greeting":
            greeting_resp = check_greeting("hello") or "👋 Hello! I am NeuroBuddyy.AI. Please describe your health symptoms or ask a medical question!"
            return _format_reply(greeting_resp, label="Greeting", source="greeting", symptom_key="greeting")

        greeting_resp = check_greeting(text.lower())
        if greeting_resp:
            return _format_reply(greeting_resp, label="Greeting", source="greeting", symptom_key="greeting")

    # ── Step 0A: Route Personalized / Follow-up Queries to Active LLM First ──
    if ai_fallback_adapter.is_active() and (personalized or (vague_followup and (history or neuroscore or vitals))):
        llm_res = ai_fallback_adapter.route_query(
            text,
            context={
                "history": history,
                "neuroscore": neuroscore,
                "vitals": vitals,
                "active_symptom": active_symptom_phrase,
            },
        )
        if llm_res.get("ok") and llm_res.get("source") == "ai_fallback":
            return _format_reply(
                llm_res.get("response", ""),
                triage_level="mild",
                label="AI Health Assistant",
                symptom_key=history_sym_key or direct_symptom_key,
                source="ai_fallback",
            )

    # ── Step 0B: Lexicon direct symptom match ───────────────────────────────
    valid_lex_keys = [k for k in lex_keys if k in _SYMPTOM_INFO]
    if valid_lex_keys:
        sev_rank = {"critical": 3, "moderate": 2, "mild": 1}
        best_sev = max((_SYMPTOM_INFO[k][0] for k in valid_lex_keys), key=lambda s: sev_rank.get(s, 0))
        combined_resp = "\n\n".join(_SYMPTOM_INFO[k][1] for k in dict.fromkeys(valid_lex_keys))
        emer = any(k in _CRITICAL_SYMPTOMS for k in valid_lex_keys)
        return _format_reply(
            combined_resp,
            triage_level=best_sev,
            is_emergency=emer,
            label=label_map.get(best_sev, best_sev.title()),
            symptom_key=valid_lex_keys[0],
            symptom_keys=valid_lex_keys,
            matched_phrase=bridge_res.get("original_text"),
            source="phonetic_lexicon"
        )

    # ── Step 1: Synonym → canonical key extraction ──────────────────────────
    if direct_symptom_key and direct_symptom_key in _SYMPTOM_INFO:
        severity, response_text = _SYMPTOM_INFO[direct_symptom_key]
        is_emergency = direct_symptom_key in _CRITICAL_SYMPTOMS
        return _format_reply(
            response_text,
            triage_level=severity,
            is_emergency=is_emergency,
            label=label_map.get(severity, severity.title()),
            symptom_key=direct_symptom_key,
            matched_phrase=direct_matched_phrase,
            source="knowledge_base"
        )

    # ── Step 1.5: Context-Aware FTS5 + RapidFuzz FAQ Lookup ─────────────────
    fts_query = f"{history_sym_phrase} {text}".strip() if (vague_followup and history_sym_phrase) else text
    fts_hit = faq_fts_index.search(
        fts_query,
        active_symptom=history_sym_phrase if vague_followup else None,
        min_score=70.0,
    )
    if fts_hit and fts_hit.get("answer"):
        return _format_reply(
            fts_hit["answer"],
            triage_level="none",
            is_emergency=False,
            label="Information",
            symptom_key=history_sym_key,
            source="general_knowledge",
        )

    if vague_followup or (personalized and (neuroscore or vitals)):
        followup_text, followup_triage, followup_label = build_targeted_followup_response(
            history_sym_phrase, neuroscore=neuroscore, vitals=vitals
        )
        return _format_reply(
            followup_text,
            triage_level=followup_triage,
            is_emergency=False,
            label=followup_label,
            symptom_key=history_sym_key,
            source="targeted_followup",
        )

    # ── Step 2: NLP keyword extraction → triage fallback ────────────────────
    extracted_kws = extract_medical_keywords(text)
    logger.info("[Chat] NLP keywords: %s", extracted_kws)

    if extracted_kws:
        for kw in extracted_kws:
            sym_key, phrase = _extract_symptom_from_text(kw)
            if sym_key and sym_key in _SYMPTOM_INFO:
                severity, response_text = _SYMPTOM_INFO[sym_key]
                is_emergency = sym_key in _CRITICAL_SYMPTOMS
                return _format_reply(
                    response_text,
                    triage_level=severity,
                    is_emergency=is_emergency,
                    label=label_map.get(severity, severity.title()),
                    symptom_key=sym_key,
                    matched_phrase=phrase,
                    source="knowledge_base"
                )

        triage = _keyword_triage(text)
        level_to_triage = {
            "EMERGENCY":    ("critical", True,  "Critical / Emergency"),
            "CONSULTATION": ("moderate", False, "Consult a Doctor"),
            "SELF_CARE":    ("mild",     False, "Minor / Self-Care"),
        }
        sev, emer, lbl = level_to_triage.get(triage["triage_level"], ("mild", False, "Minor / Self-Care"))
        return _format_reply(
            triage["advice"],
            triage_level=sev,
            is_emergency=emer,
            label=lbl,
            source="triage_fallback"
        )

    # ── Step 3: Hybrid Routing Layer (AI Fallback Hook) ─────────────────────
    logger.info("[Chat] Unmatched query routed to AI Fallback Layer: '%s'", text[:80])
    ai_result = ai_fallback_adapter.route_query(
        text,
        context={
            "history": history,
            "neuroscore": neuroscore,
            "vitals": vitals,
            "active_symptom": active_symptom_phrase,
        },
    )
    ai_resp = ai_result.get("response", "")
    return _format_reply(ai_resp, label="AI Assistance", source=ai_result.get("source", "ai_fallback"))


# =========================================================================
# LANGUAGE BRIDGE TRANSLATION APIS
# =========================================================================
@app.route('/api/translate', methods=['POST'])
def api_translate():
    """
    Bidirectional translation endpoint:
    - To English: {"text": "...", "src_lang": "as" (optional)}
    - To Target Lang: {"text": "...", "tgt_lang": "as", "symptom_key": "fever"}
    """
    data = request.get_json(silent=True) or {}
    raw_text = (data.get("text") or "").strip()
    src_lang = data.get("src_lang")
    tgt_lang = data.get("tgt_lang", "en")
    symptom_key = data.get("symptom_key")

    if not raw_text:
        return jsonify({"ok": False, "error": "'text' field is required"}), 400

    if tgt_lang in ("en", "eng_Latn", "english"):
        result = language_bridge.to_plain_english(raw_text, selected_lang=src_lang)
        return jsonify(result)
    else:
        out = language_bridge.to_target_language(raw_text, target_lang=tgt_lang, symptom_key=symptom_key)
        return jsonify({
            "ok": True,
            "original_text": raw_text,
            "translated_text": out,
            "target_lang": tgt_lang
        })



@app.route('/api/translate-status', methods=['GET'])
def api_translate_status():
    """
    Returns hardware safety, telemetry, and runtime configuration of the bridge + AI diagnostics.
    """
    status = language_bridge.get_status()
    ai_status = ai_fallback_adapter.get_status()
    status.update({
        "ai_provider_configured": ai_status["ai_provider_configured"],
        "ai_model": ai_status["ai_model"],
        "last_ai_error_code": ai_status["last_ai_error_code"],
    })
    return jsonify(status)


if __name__ == '__main__':
    print("\n" + "="*70)
    print("🚀 NEUROBUDDYY.AI BACKEND SERVER - ZERO DAY CODERS")
    print("="*70)
    print("📍 Server: http://127.0.0.1:5000")
    print("🤖 Chatbot: Active (Fuzzy Search ON)")
    print("🚨 Emergency System: Active (Rate Limited)")
    print(f"📧 Email: {'Configured ✅' if GMAIL_SENDER else 'Not Configured ⚠️'}")
    print(f"📱 SMS: {'Enabled ✅' if ENABLE_SMS else 'Disabled (Optional)'}")
    print(f"🔐 Env Vars: Loaded from .env ✅")
    print("="*70 + "\n")
    app.run(debug=True, port=5000, host='127.0.0.1')
