from flask import Flask, request, jsonify, send_from_directory, send_file, Response, make_response, g
from flask_cors import CORS
from flask_limiter import Limiter
from werkzeug.security import generate_password_hash, check_password_hash
from dotenv import load_dotenv
import hmac
import html as _html
import json
import random
from datetime import datetime, timezone
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import requests
import os
import re
import sys
import threading
import time
import hashlib
import uuid
import logging
from typing import Optional, Dict, Any, List


from urllib.parse import quote_plus

try:
    from api.firestore_rest import firestore_rest
except ImportError:
    from firestore_rest import firestore_rest

# Ensure api directory and repo root are in sys.path for Gunicorn/Render module resolution
_API_DIR = os.path.dirname(os.path.abspath(__file__))
_REPO_ROOT = os.path.dirname(_API_DIR)
if _API_DIR not in sys.path:
    sys.path.insert(0, _API_DIR)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

try:
    from api.ai_fallback_adapter import ai_fallback_adapter, detect_red_flags, detect_red_flags_detailed
except ImportError:
    from ai_fallback_adapter import ai_fallback_adapter, detect_red_flags, detect_red_flags_detailed

try:
    from api.search_index import (
        extract_active_symptom_from_history,
        is_vague_followup_query,
        is_personalized_query,
        build_health_context_note,
        build_targeted_followup_response,
        normalize_target_lang,
    )
except ImportError:
    from search_index import (
        extract_active_symptom_from_history,
        is_vague_followup_query,
        is_personalized_query,
        build_health_context_note,
        build_targeted_followup_response,
        normalize_target_lang,
    )

from services.qa_store import QAStore, QuestionListView, discover_question_files, normalize_question_text
from services.http_cache import register_http_optimizations
from services.qa_search import QASearchEngine

try:
    from api.language_bridge import language_bridge
except ImportError:
    from language_bridge import language_bridge

try:
    from api.vitals_monitor import vitals_store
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


try:
    from api.firebase_auth import (
        ALLOWED_ORIGINS,
        CONTENT_SECURITY_POLICY,
        optional_firebase_auth,
        require_firebase_auth,
    )
except ImportError:
    from firebase_auth import (
        ALLOWED_ORIGINS,
        CONTENT_SECURITY_POLICY,
        optional_firebase_auth,
        require_firebase_auth,
    )

# Load environment variables
load_dotenv()

app = Flask(__name__, static_folder='../frontend', static_url_path='')
app.config['JSON_AS_ASCII'] = False

# ── Full-site i18n: Category-7 crisis reply + chat badge labels (en/hi/as) ──
_CAT7_CRISIS_LOCALIZED = {
    'hi': '🛑 संकट सहायता: यदि आप स्वयं को नुकसान पहुँचाने या आत्महत्या के विचार रखते हैं, तो कृपया जानें कि आपके जीवन का महत्व है और सहायता उपलब्ध है। आपको यह अकेले सहना नहीं है। तुरंत संपर्क करें: भारत — टेली-MANAS 14416 (24/7, मुफ़्त, English/Hindi/Assamese) या 1-800-891-4416, या आपातकालीन 112 / 108। असम और पूर्वोत्तर: टेली-MANAS 14416 असमिया का समर्थन करता है; आपातकाल 112 / 108। अंतरराष्ट्रीय: HOME लिखकर 741741 पर संदेश करें या 988 (US/Canada) कॉल करें। आप महत्वपूर्ण हैं, और लोग आपका समर्थन करना चाहते हैं। कृपया संकट हेल्पलाइन, किसी विश्वासपात्र व्यक्ति या निकटतम आपातकालीन कक्ष से संपर्क करें। आपका जीवन मायने रखता है।',
    'as': '🛑 সংকট সহায়: যদি আপুনি নিজকে ক্ষতি কৰা বা আত্মহত্যাৰ কথা ভাবি আছে, অনুগ্ৰহ কৰি জানক যে আপোনাৰ জীৱনৰ মূল্য আছে আৰু সহায় উপলব্ধ আছে। আপুনি এইটো অকলে বহন কৰিব নালাগে। তৎক্ষণাৎ যোগাযোগ কৰক: ভাৰত — Tele-MANAS 14416 (24/7, বিনামূলীয়া, English/Hindi/Assamese) বা 1-800-891-4416, বা জৰুৰীকালীন 112 / 108। অসম আৰু উত্তৰ-পূৰ্বাঞ্চল: Tele-MANAS 14416-য়ে অসমীয়া সমৰ্থন কৰে; জৰুৰীকালীন 112 / 108। আন্তঃৰাষ্ট্ৰীয়: HOME লিখি 741741-লৈ বাৰ্তা পঠাওক বা 988 (US/Canada) কল কৰক। আপুনি গুৰুত্বপূৰ্ণ, আৰু মানুহে আপোনাক সমৰ্থন কৰিব বিচাৰে। অনুগ্ৰহ কৰি সংকট হেল্পলাইন, বিশ্বাসযোগ্য ব্যক্তি বা ওচৰৰ জৰুৰীকালীন কোঠালৈ যোগাযোগ কৰক। আপোনাৰ জীৱন গুৰুত্বপূৰ্ণ।',
}
_CHAT_LABEL_LOCALIZED = {
    'hi': {
        'Critical / Emergency': 'गंभीर / आपातकालीन',
        'Consult a Doctor': 'डॉक्टर को दिखाएं',
        'Minor / Self-Care': 'मामूली / आत्म-देखभाल',
        'Follow-Up Needed': 'फ़ॉलो-अप आवश्यक',
        'Information': 'जानकारी',
        'Greeting': 'अभिवादन',
        'Symptom Clarification': 'लक्षण स्पष्टीकरण',
    },
    'as': {
        'Critical / Emergency': 'সংকটজনক / জৰুৰীকালীন',
        'Consult a Doctor': 'চিকিৎসকক দেখুৱাওক',
        'Minor / Self-Care': 'সামান্য / আত্ম-যত্ন',
        'Follow-Up Needed': 'ফ’লো-আপ প্ৰয়োজন',
        'Information': 'তথ্য',
        'Greeting': 'অভিবাদন',
        'Symptom Clarification': 'লক্ষণ স্পষ্টীকৰণ',
    },
}

def _localize_cat7_crisis(category, target_lang):
    """Return localized Category-7 crisis reply for hi/as, else None (keep bridge flow)."""
    if category == 'urgent_severe_hopelessness' and target_lang in _CAT7_CRISIS_LOCALIZED:
        return _CAT7_CRISIS_LOCALIZED[target_lang]
    return None

def _localize_chat_label(label, target_lang):
    """Localize chat badge labels for hi/as; English unchanged."""
    if not label or target_lang not in _CHAT_LABEL_LOCALIZED:
        return label
    return _CHAT_LABEL_LOCALIZED[target_lang].get(label, label)

def _client_ip():
    xff = request.headers.get("X-Forwarded-For", "")
    if xff:
        first = xff.split(",")[0].strip()
        if first:
            return first
    return request.remote_addr or "127.0.0.1"

limiter = Limiter(
    key_func=_client_ip,
    app=app,
    default_limits=["2000 per day", "500 per hour"],
    storage_uri=os.getenv("RATELIMIT_STORAGE_URI", "memory://"),
)

@app.after_request
def enforce_utf8_charset(response):
    ctype = response.headers.get("Content-Type", "")
    if "charset" not in ctype.lower():
        if "application/json" in ctype or "text/html" in ctype:
            response.headers["Content-Type"] = f"{ctype}; charset=utf-8"
    # Runs last in Flask LIFO after_request order: never leak ACAO for missing/null/untrusted Origin
    origin = request.headers.get("Origin")
    if not (origin and origin in ALLOWED_ORIGINS):
        response.headers.pop("Access-Control-Allow-Origin", None)
    return response


# ============================================
# ENHANCED CORS & SECURITY CONFIGURATION
# ============================================
# ALLOWED_ORIGINS and CONTENT_SECURITY_POLICY are imported from api/firebase_auth.py

# Layer 1: Flask-CORS (Primary method)
CORS(app, 
     resources={
         r"/*": {
             "origins": ALLOWED_ORIGINS,
             "methods": ["GET", "POST", "OPTIONS", "PUT", "DELETE", "PATCH"],
             "allow_headers": ["Content-Type", "Authorization", "Accept", "X-Requested-With", "X-Device-Pairing-Code"],
             "expose_headers": ["Content-Type"],
             "supports_credentials": False,
             "send_wildcard": False,
             "max_age": 3600
         }
     })

# Layer 2: Manual OPTIONS handler (BEFORE any route processing)
@app.before_request
def handle_options():
    """Handle OPTIONS preflight requests strictly via ALLOWED_ORIGINS."""
    if request.method == "OPTIONS":
        origin = request.headers.get('Origin')
        if origin and origin in ALLOWED_ORIGINS:
            response = make_response('', 204)
            response.headers['Access-Control-Allow-Origin'] = origin
            response.headers['Access-Control-Allow-Methods'] = 'GET, POST, PUT, DELETE, OPTIONS, PATCH'
            response.headers['Access-Control-Allow-Headers'] = 'Content-Type, Authorization, Accept, X-Requested-With, X-Device-Pairing-Code'
            response.headers['Access-Control-Max-Age'] = '3600'
            response.headers['Access-Control-Allow-Credentials'] = 'false'
            response.headers['Vary'] = 'Origin'
            return response
        return make_response('Forbidden', 403)

# Layer 3: Add CORS & Security Headers to ALL responses
@app.after_request
def add_cors_and_security_headers(response):
    """Add CORS and DevSecOps security headers to every response"""
    origin = request.headers.get('Origin')
    
    # Strictly echo Access-Control-Allow-Origin ONLY when request Origin is whitelisted
    if origin and origin in ALLOWED_ORIGINS:
        response.headers['Access-Control-Allow-Origin'] = origin
        response.headers['Access-Control-Allow-Methods'] = 'GET, POST, PUT, DELETE, OPTIONS, PATCH'
        response.headers['Access-Control-Allow-Headers'] = 'Content-Type, Authorization, Accept, X-Requested-With, X-Device-Pairing-Code'
        response.headers['Access-Control-Expose-Headers'] = 'Content-Type'
        response.headers['Vary'] = 'Origin'
    else:
        response.headers.pop('Access-Control-Allow-Origin', None)

    # Essential Production Security Headers
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'SAMEORIGIN'
    response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
    response.headers['Permissions-Policy'] = 'camera=(self), microphone=(self), geolocation=(self)'
    response.headers['Strict-Transport-Security'] = 'max-age=31536000; includeSubDomains'
    response.headers['Cross-Origin-Opener-Policy'] = 'same-origin-allow-popups'
    response.headers['Cross-Origin-Resource-Policy'] = 'same-site'
    response.headers['Content-Security-Policy'] = CONTENT_SECURITY_POLICY
    
    if request.path in ('/service-worker.js', '/sw.js'):
        response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
    return response


register_http_optimizations(app, _REPO_ROOT)
for _ep_name in ('serve_offline_qa_pack', 'serve_offline_pack_meta'):
    if _ep_name in app.view_functions:
        limiter.exempt(app.view_functions[_ep_name])

# Standardized Error Handlers (prevent stack trace leak)
def _load_frontend_html(filename):
    possible_paths = [
        f'/var/task/frontend/{filename}',
        f'frontend/{filename}',
        f'../frontend/{filename}',
        os.path.join(os.path.dirname(__file__), '..', 'frontend', filename),
        f'/var/task/src/frontend/{filename}',
        f'./frontend/{filename}',
    ]
    for file_path in possible_paths:
        try:
            if os.path.exists(file_path):
                with open(file_path, 'r', encoding='utf-8') as f:
                    return f.read()
        except Exception:
            continue
    return None


@app.errorhandler(404)
def handle_404(e):
    if request.path.startswith('/api/'):
        return jsonify({"error": True, "message": "Endpoint not found", "status": 404}), 404

    best_match = request.accept_mimetypes.best_match(['text/html', 'application/json'])
    if best_match == 'text/html' or request.accept_mimetypes.accept_html:
        html_404 = _load_frontend_html('404.html')
        if html_404:
            return Response(html_404, status=404, mimetype='text/html')

    return jsonify({"error": True, "message": "Endpoint not found", "status": 404}), 404

@app.errorhandler(500)
def handle_500(e):
    return jsonify({"error": True, "message": "An internal server error occurred.", "status": 500}), 500

@app.errorhandler(429)
def handle_429(e):
    return jsonify({"error": True, "message": "Too many requests. Please slow down.", "status": 429}), 429

# ============================================
# HEALTH CHECK ENDPOINT (for debugging)
# ============================================
@app.route('/api/health', methods=['GET', 'OPTIONS'])
@limiter.exempt
def health_check():
    """Simple health check to test CORS and expose safe AI diagnostics"""
    ai_status = ai_fallback_adapter.get_status()
    return jsonify({
        'status': 'healthy',
        'message': 'CORS is working!',
        'timestamp': datetime.now().isoformat(),
        'total_questions': len(qa_store),
        'unique_answers': len(qa_store.answer_pool),
        'ai_provider_configured': ai_status['ai_provider_configured'],
        'ai_model': ai_status['ai_model'],
        'last_ai_error_code': ai_status['last_ai_error_code'],
        'emergency_live_dispatch': is_live_emergency_dispatch_enabled(),
    }), 200


# ============================================================
# HEALTH CHECK ENDPOINT  —  /api/health-check
# ============================================================
import time as _time

_SERVER_START_TIME = _time.time()

@app.route('/api/health-check', methods=['GET'])
@limiter.exempt
def keep_alive_check():
    """
    Lightweight passive health probe.

    Returns a 200 OK with a tiny JSON body without touching the database
    or running NLP logic. Allows Render to sleep cleanly when idle.
    """
    return jsonify({
        'ok':       True,
        'status':   'awake',
        'uptime_s': round(_time.time() - _SERVER_START_TIME, 1),
        'project':  'NEUROBUDDYY.AI'
    }), 200


@app.route('/healthz', methods=['GET'])
@limiter.exempt
def healthz():
    """Lightweight Render readiness & RSS memory diagnostic probe."""
    import psutil
    rss_mb = round(psutil.Process(os.getpid()).memory_info().rss / (1024 * 1024), 2)
    q_count = len(qa_store)
    status_code = 200 if q_count > 0 else 503
    return jsonify({
        'ok': q_count > 0,
        'status': 'ready' if q_count > 0 else 'not_ready',
        'questions_loaded': q_count,
        'unique_answers': len(qa_store.answer_pool),
        'rss_mb': rss_mb,
        'uptime_s': round(_time.time() - _SERVER_START_TIME, 1),
        'project': 'NEUROBUDDYY.AI',
    }), status_code

# ================================
# NEUROSCORE ASSESSMENT ENDPOINT
# ================================

@app.route('/api/neuroscore/submit', methods=['POST', 'OPTIONS'])
@limiter.limit("60 per minute")
@require_firebase_auth
def submit_neuroscore():
    """Handle NeuroScore assessment submissions (authenticated users only)."""
    try:
        data = request.get_json(silent=True)
        
        if not data:
            return jsonify({
                'success': False,
                'message': 'No data received'
            }), 400
        
        user_id = g.firebase_user['uid']
        user_email = g.firebase_user.get('email') or data.get('user_email')
        user_role = data.get('user_role')
        responses = data.get('responses', {})
        timestamp = data.get('timestamp', datetime.now().isoformat())
        
        # Calculate the score
        score_result = calculate_neuroscore(responses)
        
        # Add authenticated user metadata
        score_result['user_id'] = user_id
        score_result['user_role'] = user_role
        score_result['submission_timestamp'] = timestamp
        score_result['success'] = True
        
        print(f"✅ NeuroScore calculated: {score_result['total_score']}/100 - {score_result['category']}")
        
        return jsonify(score_result), 200
        
    except Exception as e:
        logging.exception("Error in NeuroScore submission: %s", type(e).__name__)
        return jsonify({
            'success': False,
            'message': 'An internal error occurred while calculating NeuroScore.'
        }), 500



def calculate_neuroscore(responses):
    """
    Calculate NeuroScore Wellness Self-Check (0-100, non-diagnostic).
    5 balanced categories of up to 20 points each, minus optional family-history
    preventive risk adjustment, strictly clamped to 0..100.
    """
    breakdown = {
        'sleep': 0,
        'stress': 0,
        'focus': 0,
        'lifestyle': 0,
        'mental': 0
    }

    insights = []
    risk_flags = []
    recommendations = []

    def _to_bool(val):
        if isinstance(val, bool):
            return val
        return str(val or '').strip().lower() in ('true', '1', 'yes')

    def _to_int(val, default, lo, hi):
        try:
            return max(lo, min(hi, int(float(val))))
        except (TypeError, ValueError):
            return default

    # ==================
    # SLEEP SCORING (Max 20 points: 10 duration + 10 quality)
    # ==================
    try:
        sleep_hours = max(0.0, min(24.0, float(responses.get('sleep_hours', 7))))
    except (TypeError, ValueError):
        sleep_hours = 7.0
    sleep_quality = _to_int(responses.get('sleep_quality', 3), 3, 1, 5)

    if 7 <= sleep_hours <= 9:
        breakdown['sleep'] += 10
    elif (6 <= sleep_hours < 7) or (9 < sleep_hours <= 10):
        breakdown['sleep'] += 7
    elif (5 <= sleep_hours < 6) or (10 < sleep_hours <= 11):
        breakdown['sleep'] += 5
        insights.append(f"Sleep duration is {sleep_hours} hours - aim for 7-9 hours for optimal brain wellness")
    else:
        breakdown['sleep'] += 3
        risk_flags.append(f"Insufficient sleep detected ({sleep_hours} hours) - This can impair cognitive recovery")

    breakdown['sleep'] = min(20, breakdown['sleep'] + sleep_quality * 2)

    # ==================
    # STRESS SCORING (Max 20 points: 12 stress inverse + 4 breaks + 4 meditation)
    # ==================
    stress_level = _to_int(responses.get('stress_level', 3), 3, 1, 5)
    took_breaks = _to_bool(responses.get('took_breaks', False))
    meditation = _to_bool(responses.get('meditation_done', False))

    breakdown['stress'] += (5 - stress_level) * 3  # 1->12, 5->0
    if took_breaks:
        breakdown['stress'] += 4
    if meditation:
        breakdown['stress'] += 4
    breakdown['stress'] = max(0, min(20, breakdown['stress']))

    if stress_level >= 4:
        risk_flags.append("Elevated stress reported - Consider daily relaxation breaks or mindfulness")

    # ==================
    # FOCUS SCORING (Max 20 points: 10 concentration + 5 no fog + 5 no memory issues)
    # ==================
    concentration = _to_int(responses.get('concentration', 3), 3, 1, 5)
    brain_fog = _to_bool(responses.get('brain_fog', False))
    memory_issues = _to_bool(responses.get('memory_issues', False))

    breakdown['focus'] += concentration * 2
    if not brain_fog:
        breakdown['focus'] += 5
    else:
        risk_flags.append("Brain fog reported - May reflect fatigue, dehydration, or high stress")

    if not memory_issues:
        breakdown['focus'] += 5
    else:
        risk_flags.append("Memory difficulties noted - Monitor trends and consult a clinician if persistent")
    breakdown['focus'] = max(0, min(20, breakdown['focus']))

    # ==================
    # LIFESTYLE SCORING (Max 20 points: 6 exercise + 4 meals + 5 dietary_quality + 3 water + 2 screen)
    # ==================
    exercised = _to_bool(responses.get('exercised', False))
    exercise_duration = _to_int(responses.get('exercise_duration', 0), 0, 0, 600)
    meals_count = _to_int(responses.get('meals_count', 2), 2, 0, 10)
    water_intake = _to_int(responses.get('water_intake', 4), 4, 0, 30)
    screen_before_bed = _to_bool(responses.get('screen_before_bed', False))
    dietary_quality = _to_int(responses.get('dietary_quality', 2), 2, 1, 3)

    if exercised:
        breakdown['lifestyle'] += 6 if exercise_duration >= 30 else 4
    else:
        insights.append("No physical exercise logged today - Regular movement supports brain blood flow")

    breakdown['lifestyle'] += min(meals_count * 2, 4) if meals_count > 0 else 0
    diet_pts_map = {1: 1, 2: 3, 3: 5}
    breakdown['lifestyle'] += diet_pts_map.get(dietary_quality, 3)
    if dietary_quality == 1:
        insights.append("Diet relied mainly on processed foods - Whole greens, nuts, and omega-3s support cognition")

    if water_intake >= 8:
        breakdown['lifestyle'] += 3
    elif water_intake >= 5:
        breakdown['lifestyle'] += 2
        insights.append(f"Moderate hydration ({water_intake} glasses) - Aim for 8 glasses daily")
    elif water_intake >= 2:
        breakdown['lifestyle'] += 1
        insights.append(f"Low water intake ({water_intake} glasses) - Stay hydrated throughout the day")
    else:
        insights.append(f"Very low water intake ({water_intake} glasses) - Dehydration impairs focus")

    if not screen_before_bed:
        breakdown['lifestyle'] += 2
    else:
        insights.append("Screen exposure before bed can disrupt restorative sleep cycles")
    breakdown['lifestyle'] = max(0, min(20, breakdown['lifestyle']))

    # ==================
    # MENTAL WELLNESS (Max 20 points: 15 mood + 5 social interaction)
    # ==================
    mood_rating = _to_int(responses.get('mood_rating', 3), 3, 1, 5)
    social_interaction = _to_bool(responses.get('social_interaction', False))

    breakdown['mental'] += mood_rating * 3
    if social_interaction:
        breakdown['mental'] += 5
    else:
        insights.append("Social connection supports emotional resilience and cognitive wellness")
    breakdown['mental'] = max(0, min(20, breakdown['mental']))

    if mood_rating <= 2:
        risk_flags.append("Low mood noted - Consider speaking with trusted support contacts or a healthcare professional")

    # ==================
    # FAMILY HISTORY & TOTAL CLAMPING (0..100)
    # ==================
    family_history = _to_bool(responses.get('family_history', False))
    raw_total = sum(breakdown.values())
    if family_history:
        risk_flags.append("Family neurological history noted (preventive awareness factor, not a diagnosis)")
        insights.append("With family history noted, consistent sleep, exercise, and periodic clinician checkups are helpful")
        recommendations.append({
            "area": "Preventive Checkup",
            "tip": "Because family history is noted, track baseline sleep/BP trends and schedule periodic preventive wellness reviews."
        })
        raw_total -= 5

    total_score = max(0, min(100, int(round(raw_total))))

    if total_score >= 85:
        category = "Excellent Brain Wellness"
        risk_level = "low"
    elif total_score >= 70:
        category = "Good Brain Wellness"
        risk_level = "low"
    elif total_score >= 55:
        category = "Fair Brain Wellness"
        risk_level = "moderate"
    elif total_score >= 40:
        category = "Needs Attention"
        risk_level = "moderate"
    else:
        category = "Low Wellness — Consider Clinician Check-in"
        risk_level = "high"

    if breakdown['sleep'] < 15:
        recommendations.append({
            "area": "Sleep Quality",
            "tip": "Aim for 7-9 hours of quality sleep. Maintain a consistent sleep schedule and relaxing bedtime routine."
        })
    if breakdown['stress'] < 15:
        recommendations.append({
            "area": "Stress Management",
            "tip": "Practice daily deep breathing, meditation, or short movement breaks during focused work."
        })
    if breakdown['focus'] < 15:
        recommendations.append({
            "area": "Cognitive Focus",
            "tip": "Reduce multitasking, take restorative breaks every 50 minutes, and prioritize steady sleep."
        })
    if breakdown['lifestyle'] < 15:
        recommendations.append({
            "area": "Lifestyle Habits",
            "tip": "Target 30+ minutes of activity, nutritious meals, 8 glasses of water, and lower bedtime screen time."
        })
    if breakdown['mental'] < 15:
        recommendations.append({
            "area": "Mental Wellness",
            "tip": "Connect regularly with family or friends, engage in hobbies, and seek professional support when needed."
        })

    return {
        'total_score': total_score,
        'category': category,
        'risk_level': risk_level,
        'breakdown': breakdown,
        'insights': insights,
        'recommendations': recommendations,
        'risk_flags': risk_flags,
        'disclaimer': 'Educational self-check wellness index only; not a medical diagnosis.'
    }



GMAIL_SENDER       = os.getenv("GMAIL_SENDER", "")
GMAIL_APP_PASSWORD = os.getenv("GMAIL_APP_PASSWORD", "")
SUPPORT_RECEIVER_EMAIL = os.getenv("SUPPORT_RECEIVER_EMAIL", "neurobuddyyai17@gmail.com")
FAST2SMS_API_KEY   = os.getenv("FAST2SMS_API_KEY", "")
ENABLE_SMS         = os.getenv("ENABLE_SMS", "False").lower() == "true"

DEMO_SAFE_NOTICE = "Demonstration mode: official emergency email/SMS dispatch simulated safely."


def is_live_emergency_dispatch_enabled() -> bool:
    """
    Centralized dry-run safety latch for all outbound emergency channels.
    Strictly defaults to False unless EMERGENCY_LIVE_DISPATCH is 1/true/yes.
    """
    return os.getenv("EMERGENCY_LIVE_DISPATCH", "false").strip().lower() in ("1", "true", "yes")

def _find_frontend_asset(filename):
    candidates = [
        os.path.join(_REPO_ROOT, 'frontend', filename),
        f'/var/task/frontend/{filename}',
        f'frontend/{filename}',
        f'../frontend/{filename}',
    ]
    for p in candidates:
        if os.path.isfile(p):
            return p
    return None


@app.route('/')
@limiter.exempt
def home():
    html_content = _load_frontend_html('index.html')
    if html_content is not None:
        resp = Response(html_content, mimetype='text/html')
        resp.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
        return resp

    return Response("Frontend index.html not found.", status=404)


@app.route('/sw.js', methods=['GET'])
@limiter.exempt
def serve_sw_js():
    p = _find_frontend_asset('sw.js')
    if p:
        resp = send_file(p, mimetype='application/javascript')
        resp.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
        return resp
    return jsonify({'error': True, 'message': 'sw.js not found'}), 404


@app.route('/service-worker.js', methods=['GET'])
@limiter.exempt
def serve_service_worker_js():
    p = _find_frontend_asset('service-worker.js')
    if p:
        resp = send_file(p, mimetype='application/javascript')
        resp.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
        return resp
    return jsonify({'error': True, 'message': 'service-worker.js not found'}), 404


@app.route('/offline_engine.js', methods=['GET'])
@limiter.exempt
def serve_offline_engine_js():
    p = _find_frontend_asset('offline_engine.js')
    if p:
        return send_file(p, mimetype='application/javascript')
    return jsonify({'error': True, 'message': 'offline_engine.js not found'}), 404


@app.route('/manifest.json', methods=['GET'])
@limiter.exempt
def serve_manifest_json():
    p = _find_frontend_asset('manifest.json')
    if p:
        return send_file(p, mimetype='application/manifest+json')
    return jsonify({'error': True, 'message': 'manifest.json not found'}), 404


@app.route('/js/<path:filename>', methods=['GET'])
@limiter.exempt
def serve_js_asset(filename):
    _safe = os.path.normpath(filename)
    if _safe.startswith('..') or os.path.isabs(_safe):
        return jsonify({'error': True, 'message': 'invalid path'}), 400
    p = _find_frontend_asset(os.path.join('js', _safe))
    if p:
        return send_file(p, mimetype='application/javascript')
    return jsonify({'error': True, 'message': 'js asset not found'}), 404


@app.route('/assets/<path:filename>', methods=['GET'])
@limiter.exempt
def serve_frontend_asset(filename):
    # Explicit static route for symptom illustrations (frontend/assets/*).
    # Flask's built-in static handler already serves these, but an explicit
    # route guarantees HTTP 200 with image/svg+xml on Render regardless of
    # static_url_path behavior. Path-traversal segments are rejected.
    if '..' in filename.replace('\\', '/').split('/'):
        return jsonify({'error': True, 'message': 'asset not found'}), 404
    p = _find_frontend_asset(os.path.join('assets', filename))
    if p and os.path.isfile(p):
        ext = os.path.splitext(filename)[1].lower()
        mimetype = {
            '.svg': 'image/svg+xml',
            '.png': 'image/png',
            '.jpg': 'image/jpeg',
            '.jpeg': 'image/jpeg',
            '.webp': 'image/webp',
            '.gif': 'image/gif',
            '.ico': 'image/x-icon',
        }.get(ext)
        resp = send_file(p, mimetype=mimetype)
        resp.headers['Cache-Control'] = 'public, max-age=86400'
        return resp
    return jsonify({'error': True, 'message': 'asset not found'}), 404


def load_greetings():
    paths = [
        os.path.join(_REPO_ROOT, 'api', 'data', 'greetings.json'),
        os.path.join(_REPO_ROOT, 'backend', 'data', 'greetings.json'),
        'api/data/greetings.json',
        'data/greetings.json',
        '../data/greetings.json',
    ]
    for path in paths:
        try:
            if os.path.exists(path):
                with open(path, 'r', encoding='utf-8') as f:
                    return json.load(f).get('greetings', [])
        except Exception:
            continue
    print("⚠️ greetings.json not found")
    return []


qa_store = QAStore()


def load_questions():
    candidate_dirs = [
        os.path.join(_REPO_ROOT, 'backend', 'data'),
        os.path.join(_REPO_ROOT, 'api', 'data'),
        'backend/data/',
        'api/data/',
        'data/',
        '../data/',
        '/var/task/backend/data/',
        '/var/task/data/',
    ]
    files = discover_question_files(candidate_dirs)
    if not files:
        print("❌ WARNING: Could not locate any category*_questions.json files!")
        return QuestionListView(qa_store)

    qa_store.load_from_paths(
        files,
        on_file_loaded=lambda path, count: print(f"Loaded {count} questions from {os.path.basename(path)}"),
        on_file_error=lambda path, exc: print(f"⚠️ Error loading {path}: {exc}"),
    )
    print(f"📊 TOTAL: {len(qa_store)} questions loaded from all categories")
    return QuestionListView(qa_store)

# ========== DOCTOR AUTHENTICATION FUNCTIONS ==========

def load_doctors():
    """Load doctors database"""
    paths = ['backend/data/doctors.json', 'api/data/doctors.json', 'data/doctors.json', '../data/doctors.json']
    for path in paths:
        try:
            if os.path.exists(path):
                with open(path, 'r', encoding='utf-8') as f:
                    return json.load(f)
        except Exception as e:
            print(f"⚠️ Error loading {path}: {str(e)}")
            continue
    print("⚠️ doctors.json not found, creating new one")
    return {"doctors": []}

def save_doctors(data):
    """Save doctors database"""
    paths = ['backend/data/doctors.json', 'api/data/doctors.json', 'data/doctors.json']
    for path in paths:
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2)
            print(f"✅ Doctors database saved to {path}")
            return True
        except Exception as e:
            print(f"⚠️ Error saving to {path}: {str(e)}")
            continue
    return False

def hash_password(password):
    """Hash password with salted PBKDF2-SHA256."""
    return generate_password_hash(password)


def verify_password(stored_hash, password):
    """Verify salted password hash with constant-time legacy SHA-256 fallback."""
    if not stored_hash or not password:
        return False
    if stored_hash.startswith(("pbkdf2:", "scrypt:")):
        return check_password_hash(stored_hash, password)
    legacy = hashlib.sha256(password.encode()).hexdigest()
    return hmac.compare_digest(stored_hash, legacy)



greetings_database = load_greetings()
questions_database = load_questions()

_qa_stats = qa_store.memory_stats()
print(f"✓ Loaded {len(greetings_database)} greetings, {len(qa_store)} questions ({_qa_stats['unique_answers']} unique answers deduplicated)")

qa_search_engine = QASearchEngine(qa_store, greetings_database)
unique_words = qa_store.unique_words_set
print(f"🔎 Unified QASearchEngine indexed {len(qa_search_engine.docs)} unique docs ({len(unique_words)} interned words).")
def check_greeting(user_input):
    return qa_search_engine.check_greeting(user_input)

hospitals_database = {
    "Delhi": {
        "Central Delhi": [
            {"hospital": "Ram Manohar Lohia Hospital - Neurology", "email": None, "phone": None, "distance": "3 km", "coordinates": {"lat": 28.636251, "lng": 77.214447}},
            {"hospital": "Lady Hardinge Medical College - Neuro Dept", "email": None, "phone": None, "distance": "4 km", "coordinates": {"lat": 28.634589, "lng": 77.212834}},
            {"hospital": "Dr. Ram Manohar Lohia Hospital ICU", "email": None, "phone": None, "distance": "3.5 km", "coordinates": {"lat": 28.636789, "lng": 77.215123}},
            {"hospital": "Lok Nayak Hospital - Neurology Unit", "email": None, "phone": None, "distance": "5 km", "coordinates": {"lat": 28.647234, "lng": 77.233456}}
        ],
        "South Delhi": [
            {"hospital": "AIIMS Delhi - Neurosciences Centre", "email": None, "phone": None, "distance": "5 km", "coordinates": {"lat": 28.568235, "lng": 77.209657}},
            {"hospital": "Fortis Escorts Hospital - Neurology", "email": None, "phone": None, "distance": "7 km", "coordinates": {"lat": 28.569823, "lng": 77.243156}},
            {"hospital": "Max Super Speciality Hospital Saket", "email": None, "phone": None, "distance": "8 km", "coordinates": {"lat": 28.527234, "lng": 77.218945}},
            {"hospital": "Batra Hospital - Neurology Department", "email": None, "phone": None, "distance": "6 km", "coordinates": {"lat": 28.538967, "lng": 77.240123}}
        ],
        "North Delhi": [
            {"hospital": "Hindu Rao Hospital - Neurology", "email": None, "phone": None, "distance": "4 km", "coordinates": {"lat": 28.691234, "lng": 77.215678}},
            {"hospital": "Kasturba Hospital - Neuro Unit", "email": None, "phone": None, "distance": "5 km", "coordinates": {"lat": 28.694567, "lng": 77.219834}},
            {"hospital": "Civil Hospital - Neurology Dept", "email": None, "phone": None, "distance": "6 km", "coordinates": {"lat": 28.698234, "lng": 77.221945}},
            {"hospital": "Aruna Asaf Ali Hospital", "email": None, "phone": None, "distance": "5.5 km", "coordinates": {"lat": 28.693456, "lng": 77.218123}}
        ],
        "East Delhi": [
            {"hospital": "Guru Teg Bahadur Hospital - Neurology", "email": None, "phone": None, "distance": "6 km", "coordinates": {"lat": 28.661234, "lng": 77.305678}},
            {"hospital": "Lal Bahadur Shastri Hospital", "email": None, "phone": None, "distance": "7 km", "coordinates": {"lat": 28.647823, "lng": 77.298456}},
            {"hospital": "Hedgewar Hospital - Neuro Clinic", "email": None, "phone": None, "distance": "8 km", "coordinates": {"lat": 28.655234, "lng": 77.301234}},
            {"hospital": "Max Hospital Patparganj", "email": None, "phone": None, "distance": "9 km", "coordinates": {"lat": 28.635678, "lng": 77.295123}}
        ],
        "West Delhi": [
            {"hospital": "Acharya Shree Bhikshu Hospital", "email": None, "phone": None, "distance": "5 km", "coordinates": {"lat": 28.659234, "lng": 77.109567}},
            {"hospital": "Deen Dayal Upadhyay Hospital - Neurology", "email": None, "phone": None, "distance": "6 km", "coordinates": {"lat": 28.651823, "lng": 77.095234}},
            {"hospital": "Jaipur Golden Hospital - Neuro", "email": None, "phone": None, "distance": "7 km", "coordinates": {"lat": 28.667234, "lng": 77.113456}},
            {"hospital": "Sanjay Gandhi Memorial Hospital", "email": None, "phone": None, "distance": "8 km", "coordinates": {"lat": 28.643567, "lng": 77.089123}}
        ],
        "New Delhi": [
            {"hospital": "Safdarjung Hospital - Neurology", "email": None, "phone": None, "distance": "4 km", "coordinates": {"lat": 28.567234, "lng": 77.206789}},
            {"hospital": "Apollo Hospital New Delhi", "email": None, "phone": None, "distance": "5 km", "coordinates": {"lat": 28.573456, "lng": 77.201234}},
            {"hospital": "BLK Super Speciality Hospital", "email": None, "phone": None, "distance": "6 km", "coordinates": {"lat": 28.635234, "lng": 77.184567}},
            {"hospital": "Indraprastha Apollo Hospital", "email": None, "phone": None, "distance": "7 km", "coordinates": {"lat": 28.545678, "lng": 77.270123}}
        ],
        "North West Delhi": [
            {"hospital": "Babu Jagjivan Ram Hospital", "email": None, "phone": None, "distance": "5 km", "coordinates": {"lat": 28.723456, "lng": 77.135678}},
            {"hospital": "Sanjay Gandhi Memorial Hospital", "email": None, "phone": None, "distance": "6 km", "coordinates": {"lat": 28.719234, "lng": 77.128945}},
            {"hospital": "Rao Tula Ram Memorial Hospital", "email": None, "phone": None, "distance": "7 km", "coordinates": {"lat": 28.714567, "lng": 77.142123}},
            {"hospital": "Pitampura Hospital - Neurology", "email": None, "phone": None, "distance": "8 km", "coordinates": {"lat": 28.726789, "lng": 77.138456}}
        ],
        "South West Delhi": [
            {"hospital": "Fortis Flt. Lt. Rajan Dhall Hospital", "email": None, "phone": None, "distance": "6 km", "coordinates": {"lat": 28.591234, "lng": 77.067856}},
            {"hospital": "Vivekananda Polyclinic - Neurology", "email": None, "phone": None, "distance": "7 km", "coordinates": {"lat": 28.585678, "lng": 77.074123}},
            {"hospital": "Moolchand Hospital - Neuro Dept", "email": None, "phone": None, "distance": "8 km", "coordinates": {"lat": 28.578234, "lng": 77.081456}},
            {"hospital": "Manipal Hospital Dwarka", "email": None, "phone": None, "distance": "9 km", "coordinates": {"lat": 28.570456, "lng": 77.058789}}
        ],
        "South East Delhi": [
            {"hospital": "Moolchand Medcity - Neurology", "email": None, "phone": None, "distance": "5 km", "coordinates": {"lat": 28.547234, "lng": 77.248967}},
            {"hospital": "Pushpawati Singhania Hospital", "email": None, "phone": None, "distance": "6 km", "coordinates": {"lat": 28.539456, "lng": 77.255123}},
            {"hospital": "Max Smart Hospital Saket", "email": None, "phone": None, "distance": "7 km", "coordinates": {"lat": 28.532678, "lng": 77.261456}},
            {"hospital": "Apollo Spectra Hospital Nehru Place", "email": None, "phone": None, "distance": "8 km", "coordinates": {"lat": 28.550234, "lng": 77.246789}}
        ],
        "North East Delhi": [
            {"hospital": "Jag Pravesh Chandra Hospital", "email": None, "phone": None, "distance": "5 km", "coordinates": {"lat": 28.693234, "lng": 77.284567}},
            {"hospital": "Yashoda Super Speciality Hospital", "email": None, "phone": None, "distance": "6 km", "coordinates": {"lat": 28.686789, "lng": 77.291234}},
            {"hospital": "Shree Hospital - Neurology Unit", "email": None, "phone": None, "distance": "7 km", "coordinates": {"lat": 28.679456, "lng": 77.297856}},
            {"hospital": "Metro Hospital Preet Vihar", "email": None, "phone": None, "distance": "8 km", "coordinates": {"lat": 28.672123, "lng": 77.303945}}
        ],
        "Shahdara": [
            {"hospital": "Max Super Speciality Hospital Patparganj", "email": None, "phone": None, "distance": "6 km", "coordinates": {"lat": 28.638234, "lng": 77.307856}},
            {"hospital": "Fortis Hospital Noida Extension", "email": None, "phone": None, "distance": "7 km", "coordinates": {"lat": 28.630567, "lng": 77.314123}},
            {"hospital": "Kailash Hospital - Neurology", "email": None, "phone": None, "distance": "8 km", "coordinates": {"lat": 28.623789, "lng": 77.320456}},
            {"hospital": "Shanti Mukand Hospital", "email": None, "phone": None, "distance": "9 km", "coordinates": {"lat": 28.616234, "lng": 77.326789}}
        ]
    },

    # ========== MAHARASHTRA (Major Districts) ==========
    "Maharashtra": {
        "Mumbai City": [
            {"hospital": "KEM Hospital - Neurology Department", "email": None, "phone": None, "distance": "5 km", "coordinates": {"lat": 19.002474, "lng": 72.841480}},
            {"hospital": "Lilavati Hospital - Neurosciences", "email": None, "phone": None, "distance": "7 km", "coordinates": {"lat": 19.059600, "lng": 72.829500}},
            {"hospital": "Hinduja Hospital - Neurology", "email": None, "phone": None, "distance": "10 km", "coordinates": {"lat": 19.052200, "lng": 72.834600}},
            {"hospital": "Bombay Hospital - Neuro Unit", "email": None, "phone": None, "distance": "12 km", "coordinates": {"lat": 18.968234, "lng": 72.826789}}
        ],
        "Mumbai Suburban": [
            {"hospital": "Kokilaben Dhirubhai Ambani Hospital", "email": None, "phone": None, "distance": "8 km", "coordinates": {"lat": 19.173456, "lng": 72.836789}},
            {"hospital": "Nanavati Super Speciality Hospital", "email": None, "phone": None, "distance": "9 km", "coordinates": {"lat": 19.045234, "lng": 72.828967}},
            {"hospital": "Fortis Hospital Mulund", "email": None, "phone": None, "distance": "11 km", "coordinates": {"lat": 19.172789, "lng": 72.956123}},
            {"hospital": "Hiranandani Hospital Powai", "email": None, "phone": None, "distance": "13 km", "coordinates": {"lat": 19.120456, "lng": 72.907234}}
        ],
        "Pune": [
            {"hospital": "Ruby Hall Clinic - Neurology", "email": None, "phone": None, "distance": "5 km", "coordinates": {"lat": 18.518234, "lng": 73.866789}},
            {"hospital": "Jehangir Hospital - Neuro Department", "email": None, "phone": None, "distance": "6 km", "coordinates": {"lat": 18.526567, "lng": 73.855123}},
            {"hospital": "Deenanath Mangeshkar Hospital", "email": None, "phone": None, "distance": "7 km", "coordinates": {"lat": 18.476789, "lng": 73.871456}},
            {"hospital": "Sahyadri Super Speciality Hospital", "email": None, "phone": None, "distance": "8 km", "coordinates": {"lat": 18.534234, "lng": 73.844967}}
        ],
        "Thane": [
            {"hospital": "Jupiter Hospital - Neurology", "email": None, "phone": None, "distance": "6 km", "coordinates": {"lat": 19.184234, "lng": 72.970567}},
            {"hospital": "Bethany Hospital - Neuro Unit", "email": None, "phone": None, "distance": "7 km", "coordinates": {"lat": 19.190789, "lng": 72.963234}},
            {"hospital": "Oscar Hospital Thane", "email": None, "phone": None, "distance": "8 km", "coordinates": {"lat": 19.197456, "lng": 72.956789}},
            {"hospital": "Currae Hospital - Neurology", "email": None, "phone": None, "distance": "9 km", "coordinates": {"lat": 19.202123, "lng": 72.978945}}
        ],
        "Nagpur": [
            {"hospital": "AIIMS Nagpur - Neurosciences", "email": None, "phone": None, "distance": "5 km", "coordinates": {"lat": 21.145800, "lng": 79.088158}},
            {"hospital": "Wockhardt Hospital Nagpur", "email": None, "phone": None, "distance": "6 km", "coordinates": {"lat": 21.151234, "lng": 79.093456}},
            {"hospital": "Orange City Hospital - Neurology", "email": None, "phone": None, "distance": "7 km", "coordinates": {"lat": 21.138567, "lng": 79.081234}},
            {"hospital": "Meditrina Hospital - Neuro Dept", "email": None, "phone": None, "distance": "8 km", "coordinates": {"lat": 21.144789, "lng": 79.076789}}
        ],
        "Nashik": [
            {"hospital": "Wockhardt Hospital Nashik", "email": None, "phone": None, "distance": "5 km", "coordinates": {"lat": 19.998234, "lng": 73.791567}},
            {"hospital": "Ashoka Medicover Hospital", "email": None, "phone": None, "distance": "6 km", "coordinates": {"lat": 20.004789, "lng": 73.784234}},
            {"hospital": "Suyash Hospital - Neurology", "email": None, "phone": None, "distance": "7 km", "coordinates": {"lat": 19.991456, "lng": 73.798789}},
            {"hospital": "Lifeline Hospital Nashik", "email": None, "phone": None, "distance": "8 km", "coordinates": {"lat": 20.011123, "lng": 73.777945}}
        ]
    },

    # ========== KARNATAKA (Major Districts) ==========
    "Karnataka": {
        "Bangalore Urban": [
            {"hospital": "NIMHANS - Neurosciences Centre", "email": None, "phone": None, "distance": "6 km", "coordinates": {"lat": 12.943253, "lng": 77.596603}},
            {"hospital": "Manipal Hospital - Neurology", "email": None, "phone": None, "distance": "8 km", "coordinates": {"lat": 12.977234, "lng": 77.608456}},
            {"hospital": "Apollo Hospital Bangalore", "email": None, "phone": None, "distance": "10 km", "coordinates": {"lat": 12.956789, "lng": 77.638123}},
            {"hospital": "Fortis Hospital Bannerghatta Road", "email": None, "phone": None, "distance": "12 km", "coordinates": {"lat": 12.889456, "lng": 77.608967}}
        ],
        "Mysore": [
            {"hospital": "JSS Hospital - Neurology Department", "email": None, "phone": None, "distance": "5 km", "coordinates": {"lat": 12.307234, "lng": 76.639567}},
            {"hospital": "Apollo BGS Hospital Mysore", "email": None, "phone": None, "distance": "6 km", "coordinates": {"lat": 12.314789, "lng": 76.632234}},
            {"hospital": "Columbia Asia Hospital - Neuro", "email": None, "phone": None, "distance": "7 km", "coordinates": {"lat": 12.299456, "lng": 76.646789}},
            {"hospital": "Vikram Hospital Mysore", "email": None, "phone": None, "distance": "8 km", "coordinates": {"lat": 12.321123, "lng": 76.625945}}
        ],
        "Mangalore": [
            {"hospital": "KMC Hospital Mangalore - Neurology", "email": None, "phone": None, "distance": "5 km", "coordinates": {"lat": 12.917234, "lng": 74.856567}},
            {"hospital": "AJ Hospital - Neuro Department", "email": None, "phone": None, "distance": "6 km", "coordinates": {"lat": 12.924789, "lng": 74.849234}},
            {"hospital": "Yenepoya Hospital - Neurology", "email": None, "phone": None, "distance": "7 km", "coordinates": {"lat": 12.909456, "lng": 74.863789}},
            {"hospital": "Father Muller Medical College Hospital", "email": None, "phone": None, "distance": "8 km", "coordinates": {"lat": 12.931123, "lng": 74.842945}}
        ],
        "Hubli-Dharwad": [
            {"hospital": "SDM Hospital Dharwad - Neurology", "email": None, "phone": None, "distance": "5 km", "coordinates": {"lat": 15.457234, "lng": 75.007567}},
            {"hospital": "KIMS Hubli - Neuro Department", "email": None, "phone": None, "distance": "6 km", "coordinates": {"lat": 15.364789, "lng": 75.123234}},
            {"hospital": "Srinivas Hospital - Neurology", "email": None, "phone": None, "distance": "7 km", "coordinates": {"lat": 15.450456, "lng": 75.014789}},
            {"hospital": "Max Hospital Hubli", "email": None, "phone": None, "distance": "8 km", "coordinates": {"lat": 15.371123, "lng": 75.116945}}
        ]
    },

    # ========== WEST BENGAL (Major Districts) ==========
    "West Bengal": {
        "Kolkata": [
            {"hospital": "AMRI Hospital - Neurosciences", "email": None, "phone": None, "distance": "5 km", "coordinates": {"lat": 22.533234, "lng": 88.363567}},
            {"hospital": "Apollo Gleneagles Hospital", "email": None, "phone": None, "distance": "6 km", "coordinates": {"lat": 22.540789, "lng": 88.356234}},
            {"hospital": "Medica Superspecialty Hospital", "email": None, "phone": None, "distance": "7 km", "coordinates": {"lat": 22.526456, "lng": 88.370789}},
            {"hospital": "Rabindranath Tagore Hospital", "email": None, "phone": None, "distance": "8 km", "coordinates": {"lat": 22.547123, "lng": 88.349945}}
        ],
        "Howrah": [
            {"hospital": "Narayana Superspecialty Hospital", "email": None, "phone": None, "distance": "6 km", "coordinates": {"lat": 22.595234, "lng": 88.266567}},
            {"hospital": "CMRI Hospital Howrah", "email": None, "phone": None, "distance": "7 km", "coordinates": {"lat": 22.602789, "lng": 88.259234}},
            {"hospital": "Horizon Life Line Hospital", "email": None, "phone": None, "distance": "8 km", "coordinates": {"lat": 22.588456, "lng": 88.273789}},
            {"hospital": "Belle Vue Clinic - Neurology", "email": None, "phone": None, "distance": "9 km", "coordinates": {"lat": 22.609123, "lng": 88.252945}}
        ],
        "Darjeeling": [
            {"hospital": "North Bengal Medical College - Neurology", "email": None, "phone": None, "distance": "5 km", "coordinates": {"lat": 26.720234, "lng": 88.428567}},
            {"hospital": "Siliguri District Hospital - Neuro", "email": None, "phone": None, "distance": "6 km", "coordinates": {"lat": 26.727789, "lng": 88.421234}},
            {"hospital": "Neotia Getwel Hospital Siliguri", "email": None, "phone": None, "distance": "7 km", "coordinates": {"lat": 26.713456, "lng": 88.435789}},
            {"hospital": "District Hospital Darjeeling", "email": None, "phone": None, "distance": "8 km", "coordinates": {"lat": 27.041123, "lng": 88.262945}}
        ],
        "Durgapur": [
            {"hospital": "IQ City Medical College - Neurology", "email": None, "phone": None, "distance": "5 km", "coordinates": {"lat": 23.548234, "lng": 87.291567}},
            {"hospital": "Durgapur Steel Plant Hospital", "email": None, "phone": None, "distance": "6 km", "coordinates": {"lat": 23.555789, "lng": 87.284234}},
            {"hospital": "AMRI Hospital Durgapur", "email": None, "phone": None, "distance": "7 km", "coordinates": {"lat": 23.541456, "lng": 87.298789}},
            {"hospital": "Mission Hospital Durgapur", "email": None, "phone": None, "distance": "8 km", "coordinates": {"lat": 23.562123, "lng": 87.277945}}
        ]
    },

    # ========== TAMIL NADU (Major Districts) ==========
    "Tamil Nadu": {
        "Chennai": [
            {"hospital": "Apollo Hospitals - Neurosciences", "email": None, "phone": None, "distance": "6 km", "coordinates": {"lat": 13.035234, "lng": 80.248567}},
            {"hospital": "Fortis Malar Hospital - Neurology", "email": None, "phone": None, "distance": "7 km", "coordinates": {"lat": 13.042789, "lng": 80.241234}},
            {"hospital": "MIOT International - Neuro Dept", "email": None, "phone": None, "distance": "8 km", "coordinates": {"lat": 13.028456, "lng": 80.255789}},
            {"hospital": "Kauvery Hospital Chennai", "email": None, "phone": None, "distance": "9 km", "coordinates": {"lat": 13.049123, "lng": 80.234945}}
        ],
        "Coimbatore": [
            {"hospital": "PSG Hospitals - Neurology", "email": None, "phone": None, "distance": "5 km", "coordinates": {"lat": 11.025234, "lng": 76.965567}},
            {"hospital": "Kovai Medical Center - Neuro", "email": None, "phone": None, "distance": "6 km", "coordinates": {"lat": 11.032789, "lng": 76.958234}},
            {"hospital": "Ganga Hospital - Neurology", "email": None, "phone": None, "distance": "7 km", "coordinates": {"lat": 11.018456, "lng": 76.972789}},
            {"hospital": "Sri Ramakrishna Hospital", "email": None, "phone": None, "distance": "8 km", "coordinates": {"lat": 11.039123, "lng": 76.951945}}
        ],
        "Madurai": [
            {"hospital": "Meenakshi Mission Hospital - Neurology", "email": None, "phone": None, "distance": "5 km", "coordinates": {"lat": 9.925234, "lng": 78.121567}},
            {"hospital": "Apollo Speciality Hospital Madurai", "email": None, "phone": None, "distance": "6 km", "coordinates": {"lat": 9.932789, "lng": 78.114234}},
            {"hospital": "Devadoss Multispecialty Hospital", "email": None, "phone": None, "distance": "7 km", "coordinates": {"lat": 9.918456, "lng": 78.128789}},
            {"hospital": "Vadamalayan Hospital - Neuro", "email": None, "phone": None, "distance": "8 km", "coordinates": {"lat": 9.939123, "lng": 78.107945}}
        ],
        "Trichy": [
            {"hospital": "Kauvery Hospital Trichy - Neurology", "email": None, "phone": None, "distance": "5 km", "coordinates": {"lat": 10.805234, "lng": 78.686567}},
            {"hospital": "Apollo Speciality Hospital Trichy", "email": None, "phone": None, "distance": "6 km", "coordinates": {"lat": 10.812789, "lng": 78.679234}},
            {"hospital": "Harshamitra Hospital - Neuro Dept", "email": None, "phone": None, "distance": "7 km", "coordinates": {"lat": 10.798456, "lng": 78.693789}},
            {"hospital": "Sri Ramachandra Hospital Trichy", "email": None, "phone": None, "distance": "8 km", "coordinates": {"lat": 10.819123, "lng": 78.672945}}
        ]
    },
"Assam": {
    # ========== GUWAHATI ==========
    "Guwahati": [
        {
            "hospital": "Gauhati Medical College Hospital - Neurology Department",
            "email": "gmch-asm@nic.in",
            "phone": "+91-361-2528021",
            "distance": "5 km",
            "coordinates": {
                "lat": 26.1595109,    # ✅ VERIFIED - Bhangagarh
                "lng": 91.7686637
            }
        },
        {
            "hospital": "GNRC Hospital Dispur - Neuroscience Department",
            "email": "info@gnrchospitals.com",
            "phone": "+91-1800-345-0022",
            "distance": "7 km",
            "coordinates": {
                "lat": 26.1389733,    # ✅ VERIFIED - G.S. Road, Dispur
                "lng": 91.7943965
            }
        },
        {
            "hospital": "Down Town Hospital - Neurology Department",
            "email": "dth@downtownhospitals.in",
            "phone": "+91-361-2331003",
            "distance": "8 km",
            "coordinates": {
                "lat": 26.1392003,    # ✅ VERIFIED - G.S. Road, Dispur
                "lng": 91.7994256
            }
        }
    ],
    
    # ========== KAMRUP METROPOLITAN ==========
    "Kamrup Metropolitan": [
        {
            "hospital": "GNRC Sixmile - Neuro-Science Center",
            "email": "info@gnrchospitals.com",
            "phone": "+91-1800-345-0011",
            "distance": "6 km",
            "coordinates": {
                "lat": 26.1311817,    # ✅ VERIFIED - Six Mile, Khanapara
                "lng": 91.8079403
            }
        },
        {
            "hospital": "Marwari Hospitals - Neurology Department",
            "email": "info@marwarihospitals.com",
            "phone": "+91-7099066004",
            "distance": "9 km",
            "coordinates": {
                "lat": 26.173059,
                "lng": 91.751402
            }
        }
    ],
    
    # ========== DIBRUGARH ==========
    "Dibrugarh": [
        {
            "hospital": "Assam Medical College - Neurology Department",
            "email": "viceprincipalamch@gmail.com",
            "phone": "+91-373-2300080",
            "distance": "4 km",
            "coordinates": {
                "lat": 27.4875940,    # ✅ VERIFIED - Barbari, Dibrugarh
                "lng": 94.9400040
            }
        },
        {
            "hospital": "Srimanta Sankardeva Hospital - Neurology",
            "email": "info@sankardevahospital.com",
            "phone": "+91-9365881431",
            "distance": "8 km",
            "coordinates": {
                "lat": 27.486985,
                "lng": 94.944182
            }
        }
    ],
    
    # ========== CACHAR (SILCHAR) ==========
    "Cachar": [
        {
            "hospital": "Silchar Medical College - Neurology Department",
            "email": "smch.cachar@gov.in",
            "phone": "+91-3842-231469",
            "distance": "5 km",
            "coordinates": {
                "lat": 24.7753495,    # ✅ VERIFIED
                "lng": 92.7976397
            }
        },
        {
            "hospital": "Narayana Hospital Silchar - Neurology Unit",
            "email": "info.silchar@narayanahealth.org",
            "phone": "+91-3842-263000",
            "distance": "9 km",
            "coordinates": {
                "lat": 24.820031,
                "lng": 92.805047
            }
        }
    ],
    
    # ========== JORHAT ==========
    "Jorhat": [
        {
            "hospital": "Jorhat Medical College - Neurology Department",
            "email": "jmc-asm@nic.in",
            "phone": "+91-376-2935370",
            "distance": "6 km",
            "coordinates": {
                "lat": 26.7422634,    # ✅ VERIFIED - Konwar Path, Barbheta
                "lng": 94.1960520
            }
        },
        {
            "hospital": "Apeksha Hospital Jorhat - Neurology Center",
            "email": "info@apekshahospital.com",
            "phone": "+91-376-2371234",
            "distance": "10 km",
            "coordinates": {
                "lat": 26.750028,
                "lng": 94.210047
            }
        }
    ],
    
    # ========== SONITPUR (TEZPUR) ==========
    "Sonitpur": [
        {
            "hospital": "Tezpur Medical College - Neurology Department",
            "email": "tmctezpur@gmail.com",
            "phone": "+91-3712-241305",
            "distance": "7 km",
            "coordinates": {
                "lat": 26.6802778,    # ✅ VERIFIED - Bihaguri, Tezpur
                "lng": 92.6533333
            }
        },
        {
            "hospital": "Times Hospital Tezpur - Neuro Care Unit",
            "email": "info@timeshospital.in",
            "phone": "+91-3712-225678",
            "distance": "12 km",
            "coordinates": {
                "lat": 26.633977,
                "lng": 92.800046
            }
        }
    ],
    
    # ========== NAGAON ==========
    "Nagaon": [
        {
            "hospital": "Bhogeswari Phukanani Civil Hospital - Neurology",
            "email": "bpch.nagaon@gov.in",
            "phone": "+91-3672-232000",
            "distance": "5 km",
            "coordinates": {
                "lat": 26.3448040,    # ✅ VERIFIED - Medical Road, Haibargaon
                "lng": 92.6894410
            }
        },
        {
            "hospital": "Nidan Hospital Nagaon - Neuro Clinic",
            "email": "info@nidanhospital.com",
            "phone": "+91-6026026020",
            "distance": "8 km",
            "coordinates": {
                "lat": 26.345028,
                "lng": 92.690042
            }
        }
    ],
    
    # ========== BONGAIGAON ==========
    "Bongaigaon": [
        {
            "hospital": "Bongaigaon Civil Hospital - Neurology Unit",
            "email": "civilhosp.bongaigaon@gov.in",
            "phone": "+91-3664-221234",
            "distance": "6 km",
            "coordinates": {
                "lat": 26.5254284,    # ✅ VERIFIED - Kajalgaon
                "lng": 90.4903363
            }
        },
        {
            "hospital": "Lower Assam Hospital - Neuro Center",
            "email": "info@lowerassamhospital.com",
            "phone": "+91-3664-222345",
            "distance": "9 km",
            "coordinates": {
                "lat": 26.476527,
                "lng": 90.563045
            }
        }
    ],
    
    # ========== TINSUKIA ==========
    "Tinsukia": [
        {
            "hospital": "Tinsukia Civil Hospital - Neurology Department",
            "email": "civilhosp.tinsukia@gov.in",
            "phone": "+91-3742-331000",
            "distance": "7 km",
            "coordinates": {
                "lat": 27.49912,      # ✅ VERIFIED - Bordoloi Nagar
                "lng": 95.35876
            }
        },
        {
            "hospital": "Aditya Hospital Tinsukia - Neuro Care",
            "email": "info@adityahospital.org",
            "phone": "+91-3742-332111",
            "distance": "11 km",
            "coordinates": {
                "lat": 27.485028,
                "lng": 95.365042
            }
        }
    ],
    
    # ========== GOLAGHAT ==========
    "Golaghat": [
        {
            "hospital": "Golaghat Civil Hospital - Neurology",
            "email": "civilhosp.golaghat@gov.in",
            "phone": "+91-3774-270123",
            "distance": "5 km",
            "coordinates": {
                "lat": 26.5096254,    # ✅ VERIFIED - K.K. Civil Hospital
                "lng": 93.9642533
            }
        },
        {
            "hospital": "Golaghat District Hospital - Neuro Unit",
            "email": "districth.golaghat@gov.in",
            "phone": "+91-3774-271234",
            "distance": "8 km",
            "coordinates": {
                "lat": 26.518028,
                "lng": 93.970047
            }
        }
    ],
    
    # ========== SIVASAGAR ==========
    "Sivasagar": [
        {
            "hospital": "Sivasagar Civil Hospital - Neurology Department",
            "email": "civilhosp.sivasagar@gov.in",
            "phone": "+91-3772-220345",
            "distance": "6 km",
            "coordinates": {
                "lat": 26.98609,      # ✅ VERIFIED - Rupahi Pathar, Joysagar
                "lng": 94.63387
            }
        },
        {
            "hospital": "Sivasagar District Hospital - Neuro Clinic",
            "email": "districth.sivasagar@gov.in",
            "phone": "+91-3772-221456",
            "distance": "10 km",
            "coordinates": {
                "lat": 26.980028,
                "lng": 94.645047
            }
        }
    ],
    
    # ========== DHEMAJI ==========
    "Dhemaji": [
        {
            "hospital": "Dhemaji Civil Hospital - Neurology Unit",
            "email": "civilhosp.dhemaji@gov.in",
            "phone": "+91-3753-240123",
            "distance": "5 km",
            "coordinates": {
                "lat": 27.45804,      # ✅ VERIFIED - Natun Nagar
                "lng": 94.57437
            }
        },
        {
            "hospital": "Dhemaji District Hospital - Neuro Care",
            "email": "districth.dhemaji@gov.in",
            "phone": "+91-3753-241234",
            "distance": "9 km",
            "coordinates": {
                "lat": 27.468028,
                "lng": 94.585047
            }
        }
    ],
    
    # ========== LAKHIMPUR ==========
    "Lakhimpur": [
        {
            "hospital": "North Lakhimpur Civil Hospital - Neurology",
            "email": "civilhosp.lakhimpur@gov.in",
            "phone": "+91-3752-262345",
            "distance": "6 km",
            "coordinates": {
                "lat": 27.236039,     # ✅ VERIFIED - Chowkham
                "lng": 94.103834
            }
        },
        {
            "hospital": "Lakhimpur District Hospital - Neuro Department",
            "email": "districth.lakhimpur@gov.in",
            "phone": "+91-3752-263456",
            "distance": "11 km",
            "coordinates": {
                "lat": 27.232028,
                "lng": 94.110047
            }
        }
    ],
    
    # ========== DARRANG ==========
    "Darrang": [
        {
            "hospital": "Mangaldai Civil Hospital - Neurology Unit",
            "email": "civilhosp.mangaldai@gov.in",
            "phone": "+91-3713-260123",
            "distance": "7 km",
            "coordinates": {
                "lat": 26.4375,       # ✅ VERIFIED - NH 52, Mangaldoi
                "lng": 92.03639
            }
        },
        {
            "hospital": "Darrang District Hospital - Neuro Center",
            "email": "districth.darrang@gov.in",
            "phone": "+91-3713-261234",
            "distance": "10 km",
            "coordinates": {
                "lat": 26.438028,
                "lng": 92.035047
            }
        }
    ],
    
    # ========== BARPETA ==========
    "Barpeta": [
        {
            "hospital": "Barpeta Civil Hospital - Neurology Department",
            "email": "civilhosp.barpeta@gov.in",
            "phone": "+91-3665-232123",
            "distance": "6 km",
            "coordinates": {
                "lat": 26.33042,      # ✅ VERIFIED - Kalgachia
                "lng": 91.00405
            }
        },
        {
            "hospital": "Barpeta District Hospital - Neuro Care",
            "email": "districth.barpeta@gov.in",
            "phone": "+91-3665-233234",
            "distance": "9 km",
            "coordinates": {
                "lat": 26.320028,
                "lng": 90.972047
            }
        }
    ],
    
    # ========== KOKRAJHAR ==========
    "Kokrajhar": [
        {
            "hospital": "Kokrajhar Civil Hospital - Neurology Unit",
            "email": "civilhosp.kokrajhar@gov.in",
            "phone": "+91-3661-272123",
            "distance": "5 km",
            "coordinates": {
                "lat": 26.40107,      # ✅ VERIFIED - RNB Civil Hospital
                "lng": 90.27286
            }
        },
        {
            "hospital": "Kokrajhar District Hospital - Neuro Department",
            "email": "districth.kokrajhar@gov.in",
            "phone": "+91-3661-273234",
            "distance": "8 km",
            "coordinates": {
                "lat": 26.398028,
                "lng": 90.278047
            }
        }
    ],
    
    # ========== DHUBRI ==========
    "Dhubri": [
        {
            "hospital": "Dhubri Civil Hospital - Neurology",
            "email": "civilhosp.dhubri@gov.in",
            "phone": "+91-3662-230345",
            "distance": "6 km",
            "coordinates": {
                "lat": 26.022339,     # ✅ VERIFIED
                "lng": 89.978896
            }
        },
        {
            "hospital": "Dhubri District Hospital - Neuro Clinic",
            "email": "districth.dhubri@gov.in",
            "phone": "+91-3662-231456",
            "distance": "10 km",
            "coordinates": {
                "lat": 26.015028,
                "lng": 89.992047
            }
        }
    ],
    
    # ========== GOALPARA ==========
    "Goalpara": [
        {
            "hospital": "Goalpara Civil Hospital - Neurology Department",
            "email": "civilhosp.goalpara@gov.in",
            "phone": "+91-3663-262123",
            "distance": "7 km",
            "coordinates": {
                "lat": 26.166739,     # ✅ VERIFIED - Bapuji Nagar
                "lng": 90.616634
            }
        },
        {
            "hospital": "Goalpara District Hospital - Neuro Unit",
            "email": "districth.goalpara@gov.in",
            "phone": "+91-3663-263234",
            "distance": "10 km",
            "coordinates": {
                "lat": 26.162028,
                "lng": 90.623047
            }
        }
    ],
    
    # ========== HAILAKANDI ==========
    "Hailakandi": [
        {
            "hospital": "Hailakandi Civil Hospital - Neurology",
            "email": "civilhosp.hailakandi@gov.in",
            "phone": "+91-3844-262345",
            "distance": "5 km",
            "coordinates": {
                "lat": 24.68845,      # ✅ VERIFIED - S.K. Roy Civil Hospital
                "lng": 92.57382
            }
        },
        {
            "hospital": "Hailakandi District Hospital - Neuro Care",
            "email": "districth.hailakandi@gov.in",
            "phone": "+91-3844-263456",
            "distance": "9 km",
            "coordinates": {
                "lat": 24.682028,
                "lng": 92.568047
            }
        }
    ],
    
    # ========== KARIMGANJ ==========
    "Karimganj": [
        {
            "hospital": "Karimganj Civil Hospital - Neurology Unit",
            "email": "civilhosp.karimganj@gov.in",
            "phone": "+91-3843-262123",
            "distance": "6 km",
            "coordinates": {
                "lat": 24.86809,      # ✅ VERIFIED - Hospital Road
                "lng": 92.36229
            }
        },
        {
            "hospital": "Karimganj District Hospital - Neuro Department",
            "email": "districth.karimganj@gov.in",
            "phone": "+91-3843-263234",
            "distance": "10 km",
            "coordinates": {
                "lat": 24.865028,
                "lng": 92.363047
            }
        }
    ],
    
    # ========== NALBARI ==========
    "Nalbari": [
        {
            "hospital": "Nalbari Civil Hospital - Neurology",
            "email": "civilhosp.nalbari@gov.in",
            "phone": "+91-3624-220123",
            "distance": "7 km",
            "coordinates": {
                "lat": 26.5,          # ✅ VERIFIED - SMK Civil Hospital
                "lng": 91.4
            }
        },
        {
            "hospital": "Nalbari District Hospital - Neuro Clinic",
            "email": "districth.nalbari@gov.in",
            "phone": "+91-3624-221234",
            "distance": "11 km",
            "coordinates": {
                "lat": 26.442028,
                "lng": 91.440047
            }
        }
    ],
    
    # ========== MORIGAON ==========
    "Morigaon": [
        {
            "hospital": "Morigaon Civil Hospital - Neurology Department",
            "email": "civilhosp.morigaon@gov.in",
            "phone": "+91-3678-252123",
            "distance": "6 km",
            "coordinates": {
                "lat": 26.25227,      # ✅ VERIFIED - KK Handique Path
                "lng": 92.35488
            }
        },
        {
            "hospital": "Morigaon District Hospital - Neuro Unit",
            "email": "districth.morigaon@gov.in",
            "phone": "+91-3678-253234",
            "distance": "9 km",
            "coordinates": {
                "lat": 26.248028,
                "lng": 92.348047
            }
        }
    ],
    
    # ========== HOJAI ==========
    "Hojai": [
        {
            "hospital": "Hojai Civil Hospital - Neurology",
            "email": "civilhosp.hojai@gov.in",
            "phone": "+91-3674-240123",
            "distance": "5 km",
            "coordinates": {
                "lat": 26.001802,     # ✅ VERIFIED
                "lng": 92.848373
            }
        },
        {
            "hospital": "Hojai District Hospital - Neuro Care",
            "email": "districth.hojai@gov.in",
            "phone": "+91-3674-241234",
            "distance": "9 km",
            "coordinates": {
                "lat": 26.000028,
                "lng": 92.863047
            }
        }
    ]
}

}

def send_emergency_email(recipient_email, hospital_name, patient_location, contact_name=None, vitals_summary=None):
    if not is_live_emergency_dispatch_enabled():
        return {'status': 'simulated_demo_safe'}
    if not recipient_email or not GMAIL_SENDER or not GMAIL_APP_PASSWORD:
        return {'status': 'skipped'}
    try:
        msg = MIMEMultipart('alternative')
        msg['From'] = GMAIL_SENDER
        msg['To'] = recipient_email
        msg['Subject'] = '🚨 EMERGENCY CONTACT ALERT - NEUROBUDDYY.AI'

        vitals_line = f"<p><strong>Vitals:</strong> {vitals_summary}</p>" if vitals_summary else ""
        contact_line = f"<p><strong>Registered Contact:</strong> {contact_name}</p>" if contact_name else ""
        html_body = f"""
        <html><body>
            <h2 style="color: red;">🚨 NEUROBUDDYY.AI EMERGENCY ALERT</h2>
            {contact_line}
            <p><strong>Nearest Hospital Reference:</strong> {hospital_name}</p>
            <p><strong>Location:</strong> {patient_location.get('area') or ''}, {patient_location.get('district') or ''}, {patient_location.get('state') or ''}</p>
            {vitals_line}
            <p><strong>Time:</strong> {datetime.now().strftime('%d %B %Y, %I:%M %p')}</p>
            <p><em>Please call 108 / 112 immediately for emergency medical dispatch.</em></p>
        </body></html>
        """

        msg.attach(MIMEText(html_body, 'html'))

        with smtplib.SMTP('smtp.gmail.com', 587, timeout=10) as server:
            server.starttls()
            server.login(GMAIL_SENDER, GMAIL_APP_PASSWORD)
            server.send_message(msg)

        return {'status': 'success'}
    except Exception:
        return {'status': 'failed'}


# ========================================
# SUPPORT MESSAGE — Save & Deliver (Support Desk)
# ========================================
@app.route('/api/support-message', methods=['POST'])
@limiter.limit("10 per hour")
def support_message():
    """Receive a Support Desk message, email it to the support inbox when
    Gmail is configured, and append it to the local JSONL audit log.
    Never fails hard on email errors — the ticket is still logged."""
    try:
        import uuid as _uuid

        data = request.get_json(silent=True) or {}

        def _clean(v, default=''):
            return str(v or default).strip().replace('\r', '').replace('\n', '')

        name = _clean(data.get('name'), 'Anonymous') or 'Anonymous'
        email = _clean(data.get('email'))
        category = _clean(data.get('category'), 'General') or 'General'
        message = str(data.get('message') or '').strip()
        app_version = _clean(data.get('appVersion'), 'unknown') or 'unknown'
        device_id = _clean(data.get('deviceId'))

        if not email or '@' not in email:
            return jsonify({'success': False, 'error': 'Please enter a valid email address.'}), 400
        if not message:
            return jsonify({'success': False, 'error': 'Message body cannot be empty.'}), 400
        if len(message) > 2000:
            return jsonify({'success': False, 'error': 'Message is too long (max 2000 characters).'}), 400

        valid_categories = ['Bug Report', 'Account Help', 'Medical Info Feedback', 'General']
        if category not in valid_categories:
            category = 'General'

        ticket_id = f"NB-{_uuid.uuid4().hex[:6].upper()}"
        payload = {
            'ticketId': ticket_id,
            'name': name,
            'email': email,
            'category': category,
            'message': message,
            'appVersion': app_version,
            'deviceId': device_id,
            'timestamp': datetime.now(timezone.utc).isoformat(),
        }

        def _esc(s):
            return (str(s).replace('&', '&amp;').replace('<', '&lt;')
                    .replace('>', '&gt;').replace('"', '&quot;'))

        email_result = {'status': 'skipped', 'error': None}
        if GMAIL_SENDER and GMAIL_APP_PASSWORD:
            try:
                msg = MIMEMultipart('alternative')
                msg['From'] = GMAIL_SENDER
                msg['To'] = SUPPORT_RECEIVER_EMAIL
                msg['Reply-To'] = email
                msg['Subject'] = f'NEUROBUDDYY.AI Support Ticket {ticket_id}: {category}'
                html_body = f"""
                <html><body style="font-family: Arial, sans-serif; margin: 20px;">
                    <h3 style="color: #1e3a8a;">New NEUROBUDDYY.AI Support Ticket</h3>
                    <p><strong>Ticket ID:</strong> {_esc(ticket_id)}</p>
                    <p><strong>Category:</strong> {_esc(category)}</p>
                    <p><strong>Name:</strong> {_esc(name)}</p>
                    <p><strong>Email:</strong> {_esc(email)}</p>
                    <p><strong>App Version:</strong> {_esc(app_version)}</p>
                    <p><strong>Submitted:</strong> {_esc(payload['timestamp'])}</p>
                    <p><strong>Message:</strong></p>
                    <p style="white-space: pre-wrap; background: #f8fafc; padding: 12px; border-radius: 8px;">{_esc(message)}</p>
                    <p style="color: #64748b; font-size: 0.85rem;">Reply directly to this email to respond to the sender.</p>
                </body></html>
                """
                msg.attach(MIMEText(html_body, 'html'))
                with smtplib.SMTP('smtp.gmail.com', 587, timeout=10) as server:
                    server.starttls()
                    server.login(GMAIL_SENDER, GMAIL_APP_PASSWORD)
                    server.send_message(msg)
                email_result = {'status': 'success', 'error': None}
            except Exception as exc:
                email_result = {'status': 'failed', 'error': str(exc)}

        # Local JSONL audit trail (ephemeral on Render; Firestore tickets are the durable copy)
        try:
            log_entry = json.dumps({**payload, 'emailStatus': email_result['status'],
                                    'emailError': email_result['error']})
            with open(os.path.join(_REPO_ROOT, 'support_log.jsonl'), 'a', encoding='utf-8') as log_file:
                log_file.write(log_entry + '\n')
        except Exception:
            pass

        return jsonify({
            'success': True,
            'ticketId': ticket_id,
            'message': 'Message received and delivered.',
            'savedTo': 'smtp' if email_result['status'] == 'success' else 'local-log',
            'emailStatus': email_result['status'],
        }), 200
    except Exception:
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': 'An unexpected error occurred. Please try again later.'}), 500


def build_emergency_sms_text(hospital_name, patient_location, vitals_summary=None):
    area = patient_location.get('area') or 'Unknown Area'
    district = patient_location.get('district') or 'Unknown District'
    state = patient_location.get('state') or 'Unknown State'
    base_msg = f"NEUROBUDDYY.AI SOS: Needs urgent assistance near {area}, {district}, {state} (Nearest hospital: {hospital_name})."
    if vitals_summary:
        base_msg += f" Vitals: {vitals_summary}."
    return base_msg + " Call 108 / 112 immediately."


def send_emergency_sms(phone_number, hospital_name, patient_location, vitals_summary=None):
    if not is_live_emergency_dispatch_enabled():
        return {'status': 'simulated_demo_safe'}
    if not ENABLE_SMS or not phone_number or not FAST2SMS_API_KEY or FAST2SMS_API_KEY == "YOUR_API_KEY_HERE":
        return {'status': 'skipped'}
    digits = "".join(ch for ch in str(phone_number) if ch.isdigit())
    if len(digits) > 10 and digits.startswith("91"):
        digits = digits[2:]
    if len(digits) < 10:
        return {'status': 'skipped'}
    try:
        message = build_emergency_sms_text(hospital_name, patient_location, vitals_summary=vitals_summary)
        url = "https://www.fast2sms.com/dev/bulkV2"
        payload = {
            'sender_id': 'FSTSMS',
            'message': message,
            'route': 'q',
            'numbers': digits,
            'language': 'english',
        }
        headers = {'authorization': FAST2SMS_API_KEY, 'Content-Type': "application/x-www-form-urlencoded"}
        response = requests.post(url, data=payload, headers=headers, timeout=10)
        return {'status': 'success' if response.json().get('return') else 'failed'}
    except Exception:
        return {'status': 'failed'}

# ========================================================================
# NLP & TRIAGE ENGINE — ported from backend/app.py
# These structures and routes were previously only in the local dev server.
# They are now live in production so /api/chat and /api/triage resolve.
# ========================================================================

# ── Infermedica optional config ──────────────────────────────────────────
INFERMEDICA_APP_ID  = os.getenv("INFERMEDICA_APP_ID", "")
INFERMEDICA_APP_KEY = os.getenv("INFERMEDICA_APP_KEY", "")
INFERMEDICA_BASE    = "https://api.infermedica.com/v3"

# ── Keyword-severity fallback table (no external deps) ───────────────────
_TRIAGE_FALLBACK = [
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
    detected: list = []

    for level, advice, keywords in _TRIAGE_FALLBACK:
        for kw in keywords:
            if kw in text_lower:
                detected.append(kw.title())
                if level == "EMERGENCY":
                    return {
                        "triage_level": level,
                        "label":        "Critical / Emergency",
                        "advice":       advice,
                        "symptoms_detected": list(set(detected)),
                        "source":       "keyword_fallback"
                    }

    best_level, best_advice, best_score = "SELF_CARE", _TRIAGE_FALLBACK[2][1], 0
    for level, advice, keywords in _TRIAGE_FALLBACK:
        score = sum(1 for kw in keywords if kw in text_lower)
        if score > best_score:
            best_score  = score
            best_level  = level
            best_advice = advice

    label_map = {
        "EMERGENCY":   "Critical / Emergency",
        "CONSULTATION": "Consult a Doctor",
        "SELF_CARE":   "Minor / Self-Care",
    }
    return {
        "triage_level":      best_level,
        "label":             label_map[best_level],
        "advice":            best_advice,
        "symptoms_detected": list(set(detected)) or ["(no specific symptom matched)"],
        "source":            "keyword_fallback"
    }


# ── NLP filler-word stoplist ─────────────────────────────────────────────
_FILLER_WORDS = frozenset([
    "i", "am", "feel", "feeling", "having", "have", "got", "getting",
    "suffer", "suffering", "experiencing", "noticed", "notice",
    "seems", "seem", "look", "looks", "think", "thought",
    "today", "yesterday", "lately", "recently", "since", "for",
    "a", "an", "the", "and", "or", "but", "very", "really", "quite",
    "bit", "little", "some", "any", "my", "me", "myself",
    "it", "in", "on", "at", "of", "with", "from", "to",
    "is", "are", "was", "were", "be", "been",
    "bad", "worse", "horrible", "terrible", "awful",
    "so", "too", "much", "lot", "lots",
    "please", "help", "can", "could", "would", "should",
    "what", "when", "why", "how", "who", "where",
    "do", "does", "did", "has", "had", "will", "may",
    "body", "self", "person", "something", "nothing",
    "thing", "going", "happen", "happened", "happening",
])

# ── High-value medical bigrams (checked before single-word pass) ─────────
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

# ── Core medical vocabulary for single-word extraction ───────────────────
_MEDICAL_TERMS = frozenset([
    "fever", "headache", "cough", "cold", "flu", "nausea", "vomiting", "diarrhea",
    "fatigue", "weakness", "dizziness", "vertigo", "fainting", "sweating",
    "chills", "tremor", "numbness", "tingling", "paralysis", "seizure",
    "convulsion", "cramp", "spasm", "bloating", "constipation", "indigestion",
    "heartburn", "reflux", "jaundice", "swelling", "inflammation", "bleeding",
    "bruising", "itching", "rash", "hives", "acne", "eczema", "psoriasis",
    "pain", "ache", "sore", "stiffness", "tenderness",
    "head", "neck", "throat", "chest", "back", "stomach", "abdomen",
    "shoulder", "arm", "elbow", "wrist", "hand", "finger", "leg", "knee",
    "ankle", "foot", "toe", "ear", "eye", "nose", "mouth", "tongue", "skin",
    "joint", "muscle", "bone", "nerve", "spine", "hip", "pelvis",
    "migraine", "anxiety", "depression", "insomnia", "stress", "trauma",
    "infection", "inflammation", "allergy", "asthma", "diabetes", "hypertension",
    "cholesterol", "thyroid", "anemia", "arthritis", "bronchitis", "pneumonia",
    "tuberculosis", "malaria", "dengue", "typhoid", "covid",
    "stroke", "seizure", "epilepsy", "parkinson", "alzheimer", "dementia",
    "cancer", "tumor", "cyst", "ulcer", "hernia", "appendicitis", "sepsis",
    "overdose", "poisoning", "fracture",
    "hot", "cold", "shivering", "sweaty", "dizzy", "nauseous", "tired",
    "breathless", "breathe", "breathing", "unconscious", "bleed",
    "vomit", "sneeze", "sneezing",
])

# ── Colloquial → clinical mapping ────────────────────────────────────────
_COLLOQUIAL_MAP = {
    "hot":         "fever",
    "burning up":  "fever",
    "feverish":    "fever",
    "throwing up": "vomiting",
    "sick":        "nausea",
    "dizzy":       "dizziness",
    "breathless":  "shortness of breath",
    "breathe":     "shortness of breath",
    "breathing":   "difficulty breathing",
    "unconscious": "loss of consciousness",
    "bleed":       "bleeding",
    "sneeze":      "sneezing",
    "tired":       "fatigue",
    "shivering":   "chills",
    "sweaty":      "sweating",
    "nauseous":    "nausea",
    "vomit":       "vomiting",
}


def extract_medical_keywords(raw_text: str) -> list:
    """
    Extracts clean medical symptom keywords from conversational text.

    Pipeline:
      1. Try Infermedica /parse (if keys configured).
      2. Fallback: bigram detection + token filtering + colloquial mapping.

    Returns: deduplicated list of lowercase symptom strings.
    """
    text_lower = raw_text.strip().lower()
    extracted  = []

    # Step 1: Infermedica /parse (optional, requires env keys)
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
                seen = set()
                return [x for x in extracted if not (x in seen or seen.add(x))]
        except Exception:
            pass  # Fall through to local extraction

    # Step 2a: Bigram detection
    for bigram in _MEDICAL_BIGRAMS:
        if bigram in text_lower:
            extracted.append(bigram)

    # Step 2b: Token filter + colloquial mapping
    tokens = re.findall(r'[a-zA-Z]+', text_lower)
    for token in tokens:
        mapped = _COLLOQUIAL_MAP.get(token)
        if mapped:
            extracted.append(mapped)
            continue
        if token in _FILLER_WORDS or len(token) < 3:
            continue
        if token in _MEDICAL_TERMS:
            extracted.append(token)

    # Deduplicate preserving order
    seen = set()
    return [x for x in extracted if not (x in seen or seen.add(x))]


# ── Synonym → canonical key map ──────────────────────────────────────────
_SYNONYM_MAP = {
    # Head / Neuro
    "head hurts":           "headache",
    "head pain":            "headache",
    "my head is paining":   "headache",
    "sir dard":             "headache",
    "headache":             "headache",
    "worst headache":       "thunderclap_headache",
    "thunderclap headache": "thunderclap_headache",
    "sudden severe headache":"thunderclap_headache",
    "brain ache":           "headache",
    # Stroke signs
    "face drooping":        "stroke_sign",
    "mouth drooping":       "stroke_sign",
    "face twisted":         "stroke_sign",
    "arm weakness":         "stroke_sign",
    "arm numb":             "stroke_sign",
    "sudden weakness":      "stroke_sign",
    "can't speak":          "stroke_sign",
    "speech problem":       "stroke_sign",
    "slurred speech":       "stroke_sign",
    "confusion sudden":     "stroke_sign",
    "sudden confusion":     "stroke_sign",
    # Bleeding / trauma
    "blood from ear":       "ear_bleeding",
    "ear bleeding":         "ear_bleeding",
    "bleeding ear":         "ear_bleeding",
    "blood in ear":         "ear_bleeding",
    "bleeding from head":   "head_trauma_bleed",
    "head is bleeding":     "head_trauma_bleed",
    "head wound":           "head_trauma_bleed",
    "blood from nose":      "nosebleed",
    "nose bleed":           "nosebleed",
    "nosebleed":            "nosebleed",
    # Seizure
    "seizure":              "seizure",
    "convulsion":           "seizure",
    "fit":                  "seizure",
    "miri":                 "seizure",
    "jhatkhe aana":         "seizure",
    "shaking uncontrollably":"seizure",
    "body shaking":         "seizure",
    # Loss of consciousness
    "unconscious":          "loss_of_consciousness",
    "passed out":           "loss_of_consciousness",
    "fainted":              "loss_of_consciousness",
    "not responding":       "loss_of_consciousness",
    "unresponsive":         "loss_of_consciousness",
    # Chest / cardiac
    "chest pain":           "chest_pain",
    "chest tightness":      "chest_pain",
    "heart pain":           "chest_pain",
    "chest pressure":       "chest_pain",
    "heart attack":         "chest_pain",
    # Breathing
    "can't breathe":        "breathing_difficulty",
    "shortness of breath":  "breathing_difficulty",
    "difficulty breathing": "breathing_difficulty",
    "breathless":           "breathing_difficulty",
    "not breathing":        "not_breathing",
    "stopped breathing":    "not_breathing",
    "no breath":            "not_breathing",
    # Fever
    "feeling hot":          "fever",
    "body hot":             "fever",
    "running temperature":  "fever",
    "high temperature":     "fever",
    "fever":                "fever",
    "bukhar":               "fever",
    "jor":                  "fever",
    # Nausea / vomiting
    "vomiting":             "vomiting",
    "throwing up":          "vomiting",
    "nausea":               "nausea",
    "feel sick":            "nausea",
    "ulti":                 "vomiting",
    # Dizziness
    "dizzy":                "dizziness",
    "dizziness":            "dizziness",
    "spinning":             "dizziness",
    "vertigo":              "dizziness",
    # General
    "fatigue":              "fatigue",
    "tired":                "fatigue",
    "weakness":             "weakness",
    "cough":                "cough",
    "cold":                 "cold",
    "runny nose":           "cold",
    "sore throat":          "sore_throat",
    "throat pain":          "sore_throat",
    "eye pain":             "eye_pain",
    "eye redness":          "eye_pain",
    "back pain":            "back_pain",
    "joint pain":           "joint_pain",
    "body pain":            "body_pain",
    "skin rash":            "skin_rash",
    "rash":                 "skin_rash",
    "itching":              "skin_rash",
    "stomach pain":         "abdominal_pain",
    "abdominal pain":       "abdominal_pain",
    "diarrhea":             "diarrhea",
    "loose motions":        "diarrhea",
    "constipation":         "constipation",
    "not feeling well":     "unwell",
    "feeling unwell":       "unwell",
    "feeling sick":         "unwell",
    "unwell":               "unwell",
    "malaise":              "unwell",
    "mujhe acha nahi lag raha": "unwell",
    "mujhe acha nhi lak raha": "unwell",
    "mujhe acha nhi lag raha": "unwell",
    "tabiyat kharab":       "unwell",
    "man theek nahi":       "unwell",
    "man thik nahi":        "unwell",
    "mor bhal laga nai":    "unwell",
    "gaa bhal laga nai":    "unwell",
    "gaa bhal loga nai":    "unwell",
    "shorir bhal nai":      "unwell",
}

# ── Canonical key → (severity, response text) ────────────────────────────
_SYMPTOM_INFO = {
    # CRITICAL
    "stroke_sign": (
        "critical",
        "CRITICAL: The symptoms you described (face drooping, arm weakness, slurred speech) "
        "are classic warning signs of a STROKE. This is a medical emergency. "
        "Call 108 immediately. Do not drive. Note the exact time symptoms started."
    ),
    "thunderclap_headache": (
        "critical",
        "CRITICAL: A sudden, extremely severe headache (thunderclap headache) can indicate "
        "a brain bleed or aneurysm. This requires IMMEDIATE emergency care. "
        "Call 108 right now. Do not take pain relievers and wait."
    ),
    "ear_bleeding": (
        "critical",
        "CRITICAL: Bleeding from the ear after a head injury can indicate a skull fracture "
        "or serious brain trauma. Keep the patient still, do NOT insert anything in the ear, "
        "and call 108 immediately."
    ),
    "head_trauma_bleed": (
        "critical",
        "CRITICAL: Bleeding from the head indicates trauma that may involve internal injury. "
        "Apply gentle pressure with a clean cloth. Keep the patient calm and still. Call 108 immediately."
    ),
    "seizure": (
        "critical",
        "CRITICAL: Seizure detected. Place the person on their side to prevent choking. "
        "Clear the area of hard objects. Do NOT put anything in their mouth. "
        "Time the seizure. If it lasts more than 5 minutes, call 108 immediately."
    ),
    "loss_of_consciousness": (
        "critical",
        "CRITICAL: The patient is unconscious or unresponsive. Check breathing immediately. "
        "If not breathing, begin CPR if trained. Call 108 immediately and stay on the line."
    ),
    "not_breathing": (
        "critical",
        "CRITICAL: The patient is not breathing. Begin CPR immediately if trained: "
        "30 chest compressions + 2 rescue breaths. Call 108 NOW — keep the line open."
    ),
    "chest_pain": (
        "critical",
        "CRITICAL: Chest pain can indicate a heart attack or other life-threatening condition. "
        "Have the person sit or lie down comfortably. "
        "If prescribed, give aspirin (325 mg) to chew. Call 108 immediately."
    ),
    "breathing_difficulty": (
        "critical",
        "CRITICAL: Severe difficulty breathing requires immediate attention. "
        "Sit the person upright to ease breathing. Loosen tight clothing. "
        "Call 108 immediately if the condition does not improve within 1-2 minutes."
    ),
    # MODERATE
    "headache": (
        "moderate",
        "MODERATE: You have a headache. Rest in a quiet, dark room and drink plenty of water. "
        "You may take paracetamol as directed. "
        "If the headache is very severe, worsens rapidly, or you have fever/stiff neck, "
        "please see a doctor within 24 hours."
    ),
    "fever": (
        "moderate",
        "MODERATE: You appear to have a fever. Rest and drink plenty of fluids. "
        "Take paracetamol to reduce temperature. Sponge with lukewarm water if needed. "
        "If temperature exceeds 103 F (39.4 C) or persists beyond 3 days, consult a doctor."
    ),
    "vomiting": (
        "moderate",
        "MODERATE: Vomiting can lead to dehydration. Sip small amounts of water or ORS frequently. "
        "Avoid solid food for a few hours. If vomiting is blood-stained or lasts over 24 hours, "
        "see a doctor promptly."
    ),
    "dizziness": (
        "moderate",
        "MODERATE: Dizziness can be caused by dehydration, inner-ear issues, or low blood pressure. "
        "Sit or lie down immediately to prevent a fall. Drink water. "
        "If dizziness is severe, sudden, or accompanied by chest pain or speech difficulty, "
        "seek emergency care immediately."
    ),
    "abdominal_pain": (
        "moderate",
        "MODERATE: Abdominal pain can have many causes. Avoid eating for 1-2 hours and sip water. "
        "Apply a warm compress gently. "
        "If pain is severe, right-sided, or accompanied by fever, see a doctor today."
    ),
    "sore_throat": (
        "moderate",
        "MODERATE: A sore throat is often viral. Gargle with warm salt water 3x daily. "
        "Drink warm fluids and rest your voice. "
        "If you cannot swallow, have high fever, or have white patches in the throat, see a doctor."
    ),
    "nausea": (
        "moderate",
        "MODERATE: Nausea can have many causes. Sit upright or lie propped up. "
        "Sip ginger tea or cold water. Avoid strong smells and fatty foods. "
        "If persistent, consult a doctor."
    ),
    # MILD
    "nosebleed": (
        "mild",
        "MILD: For a nosebleed, sit upright and tilt your head slightly forward (NOT backward). "
        "Pinch the soft part of your nose firmly for 10-15 minutes. "
        "Apply a cold compress to the bridge of the nose. "
        "If bleeding does not stop after 20 minutes, seek medical care."
    ),
    "fatigue": (
        "mild",
        "MILD: Fatigue often results from lack of sleep, dehydration, or stress. "
        "Get 7-9 hours of sleep, drink 2-3 litres of water daily, and eat a balanced diet. "
        "If fatigue persists more than 2 weeks or is sudden and severe, consult a doctor."
    ),
    "weakness": (
        "mild",
        "MILD: General weakness may be due to dehydration, poor nutrition, or lack of rest. "
        "Rest, eat nutritious food, and drink plenty of water. "
        "If weakness affects one side of the body or is sudden, seek emergency care immediately."
    ),
    "cold": (
        "mild",
        "MILD: A common cold typically resolves in 7-10 days. Rest, stay hydrated, and use "
        "saline nasal drops to relieve congestion. Honey and lemon in warm water can help. "
        "See a doctor if symptoms worsen or you develop a high fever."
    ),
    "cough": (
        "mild",
        "MILD: For a cough, stay hydrated and breathe steam to loosen mucus. "
        "Honey (for adults) can soothe the throat. Avoid cold drinks and dusty environments. "
        "See a doctor if the cough persists over 2 weeks or produces blood-tinged sputum."
    ),
    "eye_pain": (
        "mild",
        "MILD: Eye pain or redness may indicate irritation, infection, or strain. "
        "Wash your eye gently with clean water. Avoid rubbing. "
        "If pain is severe, vision is affected, or there is discharge, see a doctor today."
    ),
    "back_pain": (
        "mild",
        "MILD: Most back pain improves with rest and gentle movement. "
        "Apply a warm compress and try gentle stretches. Avoid heavy lifting. "
        "If pain radiates down the leg, is very severe, or follows an injury, see a doctor."
    ),
    "joint_pain": (
        "mild",
        "MILD: Joint pain may be caused by inflammation, injury, or arthritis. "
        "Rest the affected joint and apply ice for 20 minutes. "
        "If swelling, redness, or fever accompanies the pain, consult a doctor."
    ),
    "body_pain": (
        "mild",
        "MILD: Generalised body aches are often associated with viral illness or exertion. "
        "Rest, drink fluids, and take paracetamol as directed. "
        "If body pain is severe or accompanied by high fever, consult a doctor."
    ),
    "skin_rash": (
        "mild",
        "MILD: Avoid scratching the rash. Apply a fragrance-free moisturiser or calamine lotion. "
        "If the rash is spreading rapidly, blistering, or accompanied by facial swelling or "
        "difficulty breathing, seek emergency care immediately — it may indicate a severe allergic reaction."
    ),
    "diarrhea": (
        "mild",
        "MILD: Drink plenty of ORS (oral rehydration solution) or electrolyte fluids to prevent "
        "dehydration. Eat bland foods (rice, bananas, toast). Avoid dairy and fatty foods. "
        "See a doctor if diarrhea contains blood, lasts over 48 hours, or comes with high fever."
    ),
    "constipation": (
        "mild",
        "MILD: Increase water intake (8-10 glasses/day), eat more fibre-rich foods "
        "(fruits, vegetables, whole grains), and exercise regularly. Prune juice may help. "
        "See a doctor if constipation lasts more than 2 weeks or comes with severe pain or bleeding."
    ),
    "unwell": (
        "mild",
        "I'm sorry you're not feeling well. Could you tell me what specific symptoms you're having — "
        "like fever, headache, dizziness, body ache, or weakness? You can also tap Symptom Check (Loop Triage) for a quick guided check."
    ),
}

# ── Critical symptom keys that trigger is_emergency=True ─────────────────
_CRITICAL_SYMPTOMS = frozenset([
    "stroke_sign", "thunderclap_headache", "ear_bleeding", "head_trauma_bleed",
    "seizure", "loss_of_consciousness", "not_breathing", "chest_pain",
    "breathing_difficulty"
])


def _extract_symptom_from_text(text: str) -> tuple:
    """
    Scans text for known synonym phrases.
    Returns (canonical_key, matched_phrase) for the longest match,
    or (None, None) if nothing found.
    Longer phrases checked first to prefer specific matches.
    """
    text_lower = text.lower().strip()
    sorted_synonyms = sorted(_SYNONYM_MAP.keys(), key=len, reverse=True)
    for phrase in sorted_synonyms:
        if phrase in text_lower:
            return _SYNONYM_MAP[phrase], phrase
    return None, None


# ────────────────────────────────────────────────────────────────────────
# POST /api/triage
# ────────────────────────────────────────────────────────────────────────
@app.route('/api/triage', methods=['POST'])
@limiter.limit("30 per minute")
@optional_firebase_auth
def triage():
    """
    Analyses free-text input and returns a triage classification.

    Request:  { "text": "I have chest pain and shortness of breath",
                "sex": "male",   (optional, default male)
                "age": 30        (optional, default 30) }

    Response: { "ok": true, "triage_level": "EMERGENCY"|"CONSULTATION"|"SELF_CARE",
                "label": "...", "advice": "...",
                "symptoms_detected": [...], "source": "infermedica"|"keyword_fallback" }
    """
    data = request.get_json(silent=True) or {}
    text = (data.get("text") or "").strip()

    if not text:
        return jsonify({"ok": False, "error": "'text' field is required"}), 400

    # PATH A: Infermedica API (if configured)
    if INFERMEDICA_APP_ID and INFERMEDICA_APP_KEY:
        headers = {
            "App-Id":       INFERMEDICA_APP_ID,
            "App-Key":      INFERMEDICA_APP_KEY,
            "Content-Type": "application/json"
        }
        try:
            parse_resp = requests.post(
                f"{INFERMEDICA_BASE}/parse",
                json={"text": text, "context": [], "include_tokens": True},
                headers=headers,
                timeout=6
            )
            parse_resp.raise_for_status()
            parse_data = parse_resp.json()
            mentions   = parse_data.get("mentions", [])
            symptoms_detected = [
                m.get("name", m.get("id", "")).title()
                for m in mentions if m.get("type") == "symptom"
            ]
            evidence = [
                {"id": m["id"], "choice_id": "present" if m.get("choice_id") != "absent" else "absent"}
                for m in mentions if "id" in m
            ]
            if not evidence:
                raise ValueError("No evidence extracted")

            triage_resp = requests.post(
                f"{INFERMEDICA_BASE}/triage",
                json={
                    "sex":      data.get("sex", "male"),
                    "age":      {"value": int(data.get("age", 30))},
                    "evidence": evidence
                },
                headers=headers,
                timeout=6
            )
            triage_resp.raise_for_status()
            triage_data = triage_resp.json()

            level_raw = triage_data.get("triage_level", "self_care").upper()
            level_map = {
                "EMERGENCY_AMBULANCE": "EMERGENCY",
                "EMERGENCY":           "EMERGENCY",
                "CONSULTATION_24":     "CONSULTATION",
                "CONSULTATION":        "CONSULTATION",
                "SELF_CARE":           "SELF_CARE",
            }
            advice_map = {
                "EMERGENCY":    ("Call emergency services (112/108) immediately. "
                                 "Do NOT drive yourself. Monitor breathing and stay calm."),
                "CONSULTATION": ("Schedule a doctor's appointment within 24-48 hours. "
                                 "Monitor symptoms; go to A&E if they worsen suddenly."),
                "SELF_CARE":    ("Rest, stay hydrated, and use OTC remedies where appropriate. "
                                 "If symptoms persist beyond 48 hours, consult a doctor."),
            }
            label_map = {
                "EMERGENCY":    "Critical / Emergency",
                "CONSULTATION": "Consult a Doctor",
                "SELF_CARE":    "Minor / Self-Care",
            }
            level = level_map.get(level_raw, "CONSULTATION")
            return jsonify({
                "ok":                True,
                "triage_level":      level,
                "label":             label_map[level],
                "advice":            advice_map[level],
                "symptoms_detected": symptoms_detected or ["(see extracted mentions)"],
                "source":            "infermedica"
            })

        except requests.exceptions.Timeout:
            pass  # fall through to keyword fallback
        except requests.exceptions.HTTPError:
            pass
        except ValueError:
            pass
        except Exception:
            pass

    # PATH B: Keyword fallback (always available)
    result = _keyword_triage(text)
    return jsonify({"ok": True, **result})


# ────────────────────────────────────────────────────────────────────────
# POST /api/chat  —  Conversational AI engine
# ────────────────────────────────────────────────────────────────────────
@app.route('/api/chat', methods=['POST'])
@limiter.limit("60 per minute")
@optional_firebase_auth
def chat():
    data = request.get_json(silent=True) or {}
    raw_text = (data.get("text") or "").strip()
    forced_lang = data.get("src_lang")
    raw_context = data.get("context") if isinstance(data.get("context"), dict) else {}

    raw_history = raw_context.get("history") if isinstance(raw_context.get("history"), list) else data.get("history")
    if not isinstance(raw_history, list):
        raw_history = []

    neuroscore = raw_context.get("neuroscore") if isinstance(raw_context.get("neuroscore"), dict) else (
        data.get("neuroscore") if isinstance(data.get("neuroscore"), dict) else None
    )
    vitals = raw_context.get("vitals") if isinstance(raw_context.get("vitals"), dict) else (
        data.get("vitals") if isinstance(data.get("vitals"), dict) else None
    )
    device_id = (data.get("deviceId") or raw_context.get("deviceId") or "").strip()
    pairing_code = (data.get("pairingCode") or raw_context.get("pairingCode") or "").strip()

    if not raw_text:
        return jsonify({"ok": False, "error": "'text' field is required"}), 400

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
        "none":     "Information",
    }
    severity_code_map = {
        "critical": "EMERGENCY",
        "moderate": "MODERATE",
        "mild":     "MILD",
        "unknown":  "INFO",
        "none":     "INFO",
    }

    # ── PRIORITY 1A: Typo-Tolerant First-Priority Emergency Red-Flag Detection ──
    raw_red_flag = detect_red_flags_detailed(raw_text)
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

    # ── Step 0A: Language Bridge Translation (Universal Multi-Script -> Plain English) ──
    bridge_res = language_bridge.to_plain_english(raw_text, selected_lang=forced_lang)
    text = bridge_res.get("english_text") or raw_text
    lex_key = bridge_res.get("symptom_key")
    lex_keys = bridge_res.get("symptom_keys") or ([lex_key] if lex_key else [])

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
        extra_suggestions: Optional[list] = None,
        severity: Optional[str] = None,
        localized_override: Optional[str] = None,
    ):
        localized_response = localized_override or language_bridge.to_target_language(
            response_en,
            target_lang=target_lang,
            symptom_key=symptom_key,
            symptom_keys=symptom_keys,
        )
        full_en = response_en
        full_local = localized_response
        if (
            health_context_note
            and not is_emergency
            and not source.startswith("ai_")
            and source not in ("greeting", "fts5_report_synthesizer", "contextual_triage_synthesizer")
        ):
            full_en = f"{response_en}\n\n{health_context_note}"
            full_local = f"{localized_response}\n\n{health_context_note}"

        merged_suggestions = []
        seen_sug = set()
        for item in (bridge_res.get("did_you_mean", []) or []) + (extra_suggestions or []):
            s = str(item or "").strip()
            if s and s.lower() not in seen_sug:
                seen_sug.add(s.lower())
                merged_suggestions.append(s)

        resolved_sev = severity or ("EMERGENCY" if is_emergency else severity_code_map.get(triage_level, "INFO"))
        resolved_label = _localize_chat_label(label or label_map.get(triage_level, "Information"), target_lang)
        trans_meta_out = dict(bridge_res)
        if str(trans_meta_out.get("english_text") or "").strip().lower() == raw_text.strip().lower():
            trans_meta_out["bypassed"] = True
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
            "translation_meta": trans_meta_out,
            "suggestions":      merged_suggestions[:5]
        }
        if neuroscore or vitals:
            payload["health_context"] = {"neuroscore": neuroscore, "vitals": vitals}
        return jsonify(payload)

    # ── PRIORITY 1B: Red-Flag Check on Translated English Text ──
    translated_red_flag = detect_red_flags_detailed(text)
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

    history_turns = []
    for t in raw_history[-6:]:
        if isinstance(t, dict) and str(t.get("text") or t.get("content") or "").strip():
            role_val = str(t.get("role") or t.get("sender") or "user").strip().lower()
            history_turns.append({
                "role": "assistant" if role_val in ("assistant", "bot") else "user",
                "text": str(t.get("text") or t.get("content"))[:400],
            })

    is_report_prompt = "summarize & highlight key terms in this report text:" in text.lower()
    history_sym_key, history_sym_phrase = extract_active_symptom_from_history(
        history_turns, _extract_symptom_from_text, extract_medical_keywords
    )
    direct_symptom_key, direct_matched_phrase = _extract_symptom_from_text(text)
    personalized = (not is_report_prompt) and is_personalized_query(text, neuroscore=neuroscore, vitals=vitals)
    vague_followup = (not is_report_prompt) and is_vague_followup_query(text, direct_symptom_key or lex_key)
    active_symptom_phrase = history_sym_phrase or (
        (direct_matched_phrase or direct_symptom_key.replace("_", " ")) if direct_symptom_key else None
    )

    fts_query = f"{history_sym_phrase} {text}".strip() if (vague_followup and history_sym_phrase) else text

    enriched_ctx = {
        "history": history_turns,
        "neuroscore": neuroscore,
        "vitals": vitals,
        "language": target_lang,
        "active_symptom": active_symptom_phrase,
        "rag_snippets": qa_search_engine.get_rag_snippets(fts_query, limit=3, min_score=4.0),
    }

    # ── Step 0: Greeting passthrough ──
    if not personalized and not vague_followup:
        if lex_key == "greeting":
            greeting_resp = check_greeting("hello") or "👋 Hello! I am NeuroBuddyy.AI. Please describe your health symptoms or ask a medical question!"
            return _format_reply(greeting_resp, label="Greeting", source="greeting", symptom_key="greeting")

        greeting_resp = check_greeting(text.lower())
        if greeting_resp:
            return _format_reply(greeting_resp, label="Greeting", source="greeting", symptom_key="greeting")

    # ── Step 0B: Route Personalized / Follow-Up Queries to Active LLM First ──
    if not is_report_prompt and ai_fallback_adapter.is_active() and (
        personalized or (vague_followup and (history_turns or neuroscore or vitals))
    ):
        llm_res = ai_fallback_adapter.route_query(text, context=enriched_ctx)
        if llm_res.get("ok") and str(llm_res.get("source", "")).startswith("ai_"):
            return _format_reply(
                llm_res.get("response", ""),
                triage_level=llm_res.get("triage_level", "moderate"),
                is_emergency=bool(llm_res.get("is_emergency", False)),
                label=llm_res.get("label", "NeuroBuddyy AI Assistant"),
                symptom_key=history_sym_key or direct_symptom_key,
                source=llm_res.get("source", "ai_gemini"),
                extra_suggestions=llm_res.get("suggestions"),
            )

    # ── Step 0C: Lexicon direct symptom match (single or multi-symptom) ──
    valid_lex_keys = [k for k in lex_keys if k in _SYMPTOM_INFO]
    if valid_lex_keys:
        if valid_lex_keys == ["unwell"]:
            return _format_reply(
                _SYMPTOM_INFO["unwell"][1],
                triage_level="mild",
                is_emergency=False,
                label="Symptom Clarification",
                symptom_key="unwell",
                symptom_keys=["unwell"],
                matched_phrase=bridge_res.get("original_text"),
                source="phonetic_lexicon",
                extra_suggestions=["Fever", "Headache", "Dizziness", "Weakness", "Stomach / Nausea"],
            )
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

    # ── Step 1.5: Context-Aware Unified QAStore + BM25/SymSpell Knowledge Base Lookup ──
    if not is_report_prompt:
        kb_hit = None
        kb_weak_blocked = False
        if not (vague_followup and not history_sym_phrase):
            kb_res = qa_search_engine.get_answer_match(
                fts_query,
                min_score=10.5 if vague_followup else 8.0,
                active_symptom=history_sym_phrase if vague_followup else None,
            )
            kb_weak_blocked = bool(kb_res.get("weak_emergency_blocked"))
            kb_hit = kb_res if kb_res.get("matched") else None
        has_personal_ctx = bool(enriched_ctx["neuroscore"] or enriched_ctx["vitals"] or len(history_turns) >= 2)
        if kb_hit and (kb_hit.get("exact") or not (ai_fallback_adapter.is_active() and has_personal_ctx)):
            is_unwell_kb = kb_hit.get("category") == "general wellness"
            followups = (
                ["Fever", "Headache", "Dizziness", "Weakness", "Stomach / Nausea"]
                if is_unwell_kb
                else [
                    q for q in qa_search_engine.get_suggestions(fts_query, limit=5).get("suggestions", [])
                    if q != kb_hit["question"]
                ][:3]
            )
            return _format_reply(
                kb_hit["answer"],
                triage_level="mild" if is_unwell_kb else "none",
                is_emergency=False,
                label="Symptom Clarification" if is_unwell_kb else "Information",
                symptom_key="unwell" if is_unwell_kb else history_sym_key,
                source="fts5_knowledge_base",
                extra_suggestions=followups,
                localized_override=_localize_cat7_crisis(kb_hit.get("category"), target_lang),
            )
        if kb_weak_blocked and not direct_symptom_key:
            return _format_reply(
                _SYMPTOM_INFO["unwell"][1],
                triage_level="mild",
                is_emergency=False,
                label="Symptom Clarification",
                symptom_key="unwell",
                source="confidence_clarifier",
                extra_suggestions=["Fever", "Headache", "Dizziness", "Weakness", "Stomach / Nausea"],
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

    # ── Step 2: Symptom synonym + NLP keyword triage ──
    if not is_report_prompt:
        if direct_symptom_key and direct_symptom_key in _SYMPTOM_INFO:
            severity, response_text = _SYMPTOM_INFO[direct_symptom_key]
            is_emergency = direct_symptom_key in _CRITICAL_SYMPTOMS
            return _format_reply(
                response_text,
                triage_level=severity,
                is_emergency=is_emergency,
                label="Symptom Clarification" if direct_symptom_key == "unwell" else label_map.get(severity, severity.title()),
                symptom_key=direct_symptom_key,
                matched_phrase=direct_matched_phrase,
                source="knowledge_base",
                extra_suggestions=["Fever", "Headache", "Dizziness", "Weakness", "Stomach / Nausea"] if direct_symptom_key == "unwell" else None,
            )

        extracted_kws = extract_medical_keywords(text)
        if extracted_kws and not (ai_fallback_adapter.is_active() and enriched_ctx["rag_snippets"]):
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

            tr = _keyword_triage(text)
            level_to_triage = {
                "EMERGENCY":    ("critical", True,  "Critical / Emergency"),
                "CONSULTATION": ("moderate", False, "Consult a Doctor"),
                "SELF_CARE":    ("mild",     False, "Minor / Self-Care"),
            }
            sev, emer, lbl = level_to_triage.get(
                tr["triage_level"], ("mild", False, "Minor / Self-Care")
            )
            return _format_reply(
                tr["advice"],
                triage_level=sev,
                is_emergency=emer,
                label=lbl,
                source="triage_fallback"
            )

    # ── Step 3: Context-Aware AI / FTS5-Synthesized Assistant Layer ──
    ai_result = ai_fallback_adapter.route_query(text, context=enriched_ctx)
    return _format_reply(
        ai_result.get("response", ""),
        triage_level=ai_result.get("triage_level", "none"),
        is_emergency=bool(ai_result.get("is_emergency", False)),
        label=ai_result.get("label", "Wellness Guidance"),
        source=ai_result.get("source", "ai_fallback"),
        extra_suggestions=ai_result.get("suggestions"),
    )



# ── End of NLP & Triage Engine ───────────────────────────────────────────

@app.route('/api/get-suggestions', methods=['GET', 'POST'])
@limiter.limit("300 per minute")
@optional_firebase_auth
def get_suggestions():
    try:
        if request.method == 'GET':
            raw_query = (request.args.get('q') or request.args.get('text') or request.args.get('query') or '').strip()
            limit = request.args.get('limit', 6)
        else:
            payload = request.get_json(silent=True) or {}
            raw_query = (payload.get('text') or payload.get('query') or payload.get('q') or '').strip()
            limit = payload.get('limit', 10)
        try:
            limit_int = max(1, min(int(limit), 10))
        except (TypeError, ValueError):
            limit_int = 6

        if not raw_query:
            return jsonify({'query': raw_query, 'suggestions': [], 'matches': [], 'latency_ms': 0.0})

        return jsonify(qa_search_engine.get_suggestions(raw_query, limit=limit_int))
    except Exception:
        return jsonify({'query': '', 'suggestions': [], 'matches': [], 'latency_ms': 0.0})


# ── NEW: /api/suggestions — Lightweight suggestion engine endpoint ────────────
@app.route('/api/suggestions', methods=['GET'])
@limiter.limit("300 per minute")
def api_suggestions():
    """Lightweight suggestions endpoint for the smart-suggestions.js frontend.

    GET /api/suggestions?q=<query>&lang=<en|hi|as>
    Returns a JSON list of up to 8 high-relevance question suggestions,
    deduplicated with category tags.
    """
    raw_query = ''
    try:
        raw_query = (request.args.get('q') or '').strip()
        lang = request.args.get('lang')  # optional: en, hi, as

        if not raw_query:
            return jsonify({
                'query': '',
                'suggestions': [],
                'matches': [],
                'latency_ms': 0.0
            })

        # Normalize language safely (accepts en/hi/as and variants like as-IN).
        normalized_lang = normalize_target_lang(lang, None) if lang else 'en'

        try:
            max_items = int(request.args.get('limit', 6))
        except (TypeError, ValueError):
            max_items = 6
        max_items = max(1, min(8, max_items))

        # Use the QASearchEngine for rich, deduplicated suggestions
        # with category tags and relevance scoring.
        suggestions_data = qa_search_engine.get_suggestions(raw_query, limit=max_items)

        formatted = []
        seen_questions = set()
        for match in (suggestions_data.get('matches') or [])[:max_items]:
            q = match.get('question', '') if isinstance(match, dict) else str(match)
            if q and q.lower() not in seen_questions:
                seen_questions.add(q.lower())
                formatted.append({
                    'question': q,
                    'category': (match.get('category', 'Medical') if isinstance(match, dict) else 'Medical'),
                    'score': (match.get('score', 0.0) if isinstance(match, dict) else 0.0)
                })

        # Plain suggestion strings (matches may be absent for some engines).
        for q in (suggestions_data.get('suggestions') or []):
            if len(formatted) >= max_items:
                break
            if q and q.lower() not in seen_questions:
                seen_questions.add(q.lower())
                formatted.append({'question': q, 'category': 'Medical', 'score': 0.0})

        return jsonify({
            'query': raw_query,
            'lang': normalized_lang,
            'suggestions': [item['question'] for item in formatted],
            'matches': formatted,
            'latency_ms': suggestions_data.get('latency_ms', 0.0)
        })
    except Exception as e:
        logging.warning('[api_suggestions] Error: %s', type(e).__name__)
        return jsonify({
            'query': raw_query,
            'suggestions': [],
            'matches': [],
            'latency_ms': 0.0
        })


@app.route('/api/get-answer', methods=['GET', 'POST'])
@limiter.limit("300 per minute")
@optional_firebase_auth
def get_answer():
    try:
        if request.method == 'GET':
            raw_question = (request.args.get('q') or request.args.get('question') or '').strip()
            forced_lang = request.args.get('src_lang')
        else:
            payload = request.get_json(silent=True) or {}
            raw_question = (payload.get('question') or payload.get('q') or '').strip()
            forced_lang = payload.get('src_lang')

        if not raw_question:
            return jsonify({'error': True, 'message': 'Question cannot be empty', 'suggestions': []}), 400

        # Direct exact match fast-path (avoids unnecessary translation overhead on clean English/Romanized exact Qs)
        exact_ans = qa_store.get_exact_raw(raw_question) or qa_store.get_exact_clean(normalize_question_text(raw_question))
        if exact_ans is not None:
            _exact_target = normalize_target_lang(forced_lang, None)
            _exact_local = exact_ans
            if _exact_target != 'en':
                _exact_local = _localize_cat7_crisis('urgent_severe_hopelessness' if 'CRISIS INTENT' in exact_ans else None, _exact_target) or language_bridge.to_target_language(exact_ans, target_lang=_exact_target)
            return jsonify({
                'answer': _exact_local,
                'english_answer': exact_ans,
                'matched_question': raw_question,
                'source': 'knowledge_base',
                'suggestions': [],
            })

        # ── Language Bridge Translation (Universal Multi-Script -> Plain English) ──
        bridge_res = language_bridge.to_plain_english(raw_question, selected_lang=forced_lang)
        question = bridge_res.get('english_text') or raw_question
        target_lang = normalize_target_lang(forced_lang, bridge_res.get("detected_mode"))

        # Check symptom key from lexicon or NLP first
        sym_key = bridge_res.get('symptom_key')
        if not sym_key:
            sym_key, _ = _extract_symptom_from_text(question)
        if sym_key and sym_key in _SYMPTOM_INFO:
            _, sym_advice = _SYMPTOM_INFO[sym_key]
            localized_advice = language_bridge.to_target_language(sym_advice, target_lang=target_lang, symptom_key=sym_key)
            return jsonify({
                'answer': localized_advice,
                'english_answer': sym_advice,
                'translation_meta': bridge_res,
                'symptom_key': sym_key,
                'source': 'phonetic_lexicon',
            })

        # Check greeting first
        greeting = qa_search_engine.check_greeting(question) or check_greeting(question)
        if greeting:
            localized_greet = language_bridge.to_target_language(greeting, target_lang=target_lang, symptom_key="greeting")
            return jsonify({'answer': localized_greet, 'english_answer': greeting, 'translation_meta': bridge_res, 'source': 'greeting'})

        clean_question = re.sub(r'[^\w\s]', '', question.lower().strip())
        if clean_question.strip() in ['unwell', 'not well', 'sick']:
            return jsonify({
                'error': True,
                'message': 'generic_unwell',
                'suggestions': []
            })

        if not clean_question:
            return jsonify({'error': True, 'message': 'Question cannot be empty', 'suggestions': []}), 400

        best_hit = qa_search_engine.get_answer_match(question, min_score=6.5)
        if best_hit.get('matched'):
            eng_ans = best_hit['answer']
            loc_ans = _localize_cat7_crisis(best_hit.get('category'), target_lang) or language_bridge.to_target_language(eng_ans, target_lang=target_lang)
            return jsonify({
                'answer': loc_ans,
                'english_answer': eng_ans,
                'matched_question': best_hit['question'],
                'category': best_hit.get('category', 'general'),
                'translation_meta': bridge_res,
                'source': 'knowledge_base',
                'suggestions': best_hit.get('suggestions', []),
            })

        top_suggestions = best_hit.get('suggestions') or qa_search_engine.get_suggestions(question, limit=5).get('suggestions', [])
        if top_suggestions:
            return jsonify({
                'error': True,
                'message': 'Did you mean one of these related questions?',
                'suggestions': top_suggestions
            })

        ai_result = ai_fallback_adapter.route_query(
            clean_question,
            context={"rag_snippets": qa_search_engine.get_rag_snippets(clean_question, limit=3, min_score=3.5), "language": target_lang},
        )
        return jsonify({
            'answer': language_bridge.to_target_language(ai_result.get('response', ''), target_lang=target_lang),
            'english_answer': ai_result.get('response', ''),
            'source': ai_result.get('source', 'ai_fallback'),
            'is_fallback': True,
            'suggestions': ai_result.get('suggestions', [])
        })
    except Exception as e:
        logging.exception("Error in /api/get-answer: %s", type(e).__name__)
        return jsonify({'answer': 'Error processing request'}), 500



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


_DISTRICT_ALIASES = {
    "bengaluru urban": "Bangalore Urban",
    "bangalore urban": "Bangalore Urban",
    "bengaluru": "Bangalore Urban",
    "mysuru": "Mysore",
    "mysore": "Mysore",
    "dakshina kannada": "Mangalore",
    "mangaluru": "Mangalore",
    "dharwad": "Hubli-Dharwad",
    "hubballi-dharwad": "Hubli-Dharwad",
    "tiruchirappalli": "Trichy",
    "trichy": "Trichy",
    "kamrup metro": "Kamrup Metropolitan",
    "sibsagar": "Sivasagar",
}


def _lookup_curated_hospitals(state, district):
    if not state or not district:
        return None
    s_norm = str(state).strip().lower()
    d_raw = str(district).strip()
    d_norm = d_raw.lower()
    d_alias = _DISTRICT_ALIASES.get(d_norm, d_raw)

    for st_key, dist_map in hospitals_database.items():
        if st_key.lower() == s_norm:
            for d_key, hs in dist_map.items():
                if d_key.lower() in (d_norm, d_alias.lower()):
                    return hs if isinstance(hs, list) else [hs]
    return None


def _build_regional_maps_fallback(district, state, area=""):
    query_str = ", ".join(p for p in (f"Neurology & Emergency Hospitals near {district or area}".strip(), state, "India") if p)
    maps_url = f"https://www.google.com/maps/search/?api=1&query={quote_plus(query_str)}"
    return {
        "hospital": f"Neurology & Emergency Hospitals near {district or state}",
        "email": None,
        "phone": None,
        "distance": "Nearby via Google Maps",
        "coord_source": "maps_search_fallback",
        "is_verified": False,
        "maps_url": maps_url,
        "directions_url": maps_url,
        "curated_coverage": False,
        "notice": "Curated local directory expanding to this region soon",
    }


@app.route('/api/save-user-location', methods=['POST'])
@limiter.limit("30 per minute")
@optional_firebase_auth
def save_user_location():
    try:
        data = request.get_json(silent=True) or {}
        state = str(data.get('state') or '').strip()
        district = str(data.get('district') or '').strip()
        area = str(data.get('area') or '').strip()

        if not state or not district:
            return jsonify({"success": False, "message": "Please select both state and district."}), 400

        curated_hospitals = _lookup_curated_hospitals(state, district)
        if curated_hospitals:
            enriched_hospitals = _enrich_hospitals_from_store(curated_hospitals, district=district, state=state)
            return jsonify({
                "success": True,
                "hospital": enriched_hospitals,
                "curated_coverage": True,
                "message": "Location saved successfully",
            })

        # Fallback 1: Live OpenStreetMap Nominatim lookup (no paid API keys needed)
        osm_hospitals = []
        if default_location_resolver is not None:
            try:
                osm_hospitals = default_location_resolver.search_hospitals_osm(
                    district=district,
                    state=state,
                    limit=4,
                )
            except Exception as osm_err:
                logging.warning("OSM hospital search failed: %s", type(osm_err).__name__)

        if osm_hospitals:
            return jsonify({
                "success": True,
                "hospital": osm_hospitals,
                "curated_coverage": False,
                "directory_notice": "Curated local directory expanding to this region soon — showing OpenStreetMap hospital results.",
                "message": "Location saved with OpenStreetMap nearby hospitals",
            })

        # Fallback 2: Guaranteed non-404 Google Maps deep-link near [District, State]
        maps_fallback = _build_regional_maps_fallback(district=district, state=state, area=area)
        return jsonify({
            "success": True,
            "hospital": [maps_fallback],
            "curated_coverage": False,
            "directory_notice": "Curated local directory expanding to this region soon — use the verified Google Maps search link below.",
            "message": "Location saved with Google Maps emergency hospital search link",
        })
    except Exception as e:
        logging.exception("Error in /api/save-user-location: %s", type(e).__name__)
        return jsonify({"success": False, "error": "Unable to save location right now."}), 500


@app.route('/api/hospitals/resolve', methods=['GET', 'POST'])
@limiter.limit("60 per minute")
@optional_firebase_auth
def resolve_hospital_location():
    """DB-first hospital location resolver endpoint with free OSM fallback (never exposes API keys)."""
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
        allow_osm_fallback=True,
    )
    return jsonify({"success": True, "hospital": resolved})

@app.route('/api/vitals/claim', methods=['POST'])
@limiter.limit("30 per minute")
@require_firebase_auth
def claim_vitals_device():
    payload = request.get_json(silent=True) or {}
    result, status = vitals_store.claim_device(
        device_id=payload.get('deviceId'),
        pairing_code=payload.get('pairingCode') or payload.get('deviceKey'),
        owner_uid=g.firebase_user['uid'],
    )
    return jsonify(result), status


@app.route('/api/webrtc-config', methods=['GET'])
@app.route('/api/rtc-config', methods=['GET'])
@optional_firebase_auth
def get_rtc_config():
    """Return WebRTC ICE server config (Google multi-STUN defaults + optional env TURN relay)."""
    ice_servers = [
        {"urls": "stun:stun.l.google.com:19302"},
        {"urls": "stun:stun1.l.google.com:19302"},
        {"urls": "stun:stun2.l.google.com:19302"},
    ]
    turn_url = os.getenv("TURN_URL", "").strip()
    if turn_url:
        turn_entry: Dict[str, Any] = {"urls": turn_url}
        turn_user = os.getenv("TURN_USERNAME", "").strip()
        turn_cred = os.getenv("TURN_CREDENTIAL", "").strip()
        if turn_user:
            turn_entry["username"] = turn_user
        if turn_cred:
            turn_entry["credential"] = turn_cred
        ice_servers.append(turn_entry)
    return jsonify({"success": True, "iceServers": ice_servers})


@app.route('/api/vitals', methods=['POST'])
@limiter.exempt
def ingest_vitals():
    payload = request.get_json(silent=True)
    result, status = vitals_store.record_reading(payload)
    return jsonify(result), status


@app.route('/api/vitals/latest', methods=['GET'])
@limiter.exempt
@optional_firebase_auth
def get_latest_vitals():
    device_id = request.args.get('deviceId')
    pairing_code = request.args.get('pairingCode') or request.headers.get('X-Device-Pairing-Code')
    result, status = vitals_store.get_latest(device_id=device_id, pairing_code=pairing_code)
    return jsonify(result), status


@app.route('/api/vitals/stream', methods=['GET'])
@limiter.exempt
@optional_firebase_auth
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


def send_family_vitals_email(family_email, level, reason, patient_name, vitals, gps):
    if not is_live_emergency_dispatch_enabled():
        return {'status': 'simulated_demo_safe'}
    if not GMAIL_SENDER or not GMAIL_APP_PASSWORD:
        return {'status': 'skipped_smtp_unconfigured'}
    try:
        msg = MIMEMultipart('alternative')
        msg['From'] = GMAIL_SENDER
        msg['To'] = family_email
        severity_label = 'CRITICAL EMERGENCY' if int(level) >= 2 else 'MODERATE VITALS WARNING'
        msg['Subject'] = f'🚨 NEUROBUDDYY HealthWatch Level {level} ({severity_label})'

        v = vitals or {}
        g = gps or {}
        lat = g.get('lat')
        lng = g.get('lng')
        maps_url = f"https://www.google.com/maps?q={lat},{lng}" if (lat is not None and lng is not None) else ""
        maps_html = (
            f'<p><strong>GPS Location:</strong> <a href="{_html.escape(maps_url)}">{_html.escape(str(lat))}, {_html.escape(str(lng))} (Open Google Maps)</a></p>'
            if maps_url
            else '<p><strong>GPS Location:</strong> Unavailable</p>'
        )
        spo2_part = f" | SpO2: {_html.escape(str(v.get('spo2')))}%" if v.get('spo2') is not None else ""

        html_body = f"""
        <html><body>
            <h2>🚨 NEUROBUDDYY HealthWatch — Level {int(level)} Alert</h2>
            <p><strong>Patient:</strong> {_html.escape(str(patient_name or 'Wearable Patient'))}</p>
            <p><strong>Reason:</strong> {_html.escape(str(reason or 'Vital signs outside clinical range'))}</p>
            <p><strong>Vitals:</strong> Temp {_html.escape(str(v.get('tempF', '--')))}°F ({_html.escape(str(v.get('tempC', '--')))}°C) | Pulse {_html.escape(str(v.get('bpm', '--')))} BPM{spo2_part}</p>
            {maps_html}
        </body></html>
        """
        msg.attach(MIMEText(html_body, 'html'))
        with smtplib.SMTP('smtp.gmail.com', 587, timeout=10) as server:
            server.starttls()
            server.login(GMAIL_SENDER, GMAIL_APP_PASSWORD)
            server.send_message(msg)
        return {'status': 'sent'}
    except Exception:
        return {'status': 'failed'}


@app.route('/api/vitals/family-alert', methods=['POST'])
@limiter.limit("30 per minute")
@optional_firebase_auth
def vitals_family_alert():
    data = request.get_json(silent=True) or {}
    device_id = str(data.get('deviceId') or (data.get('vitals') or {}).get('deviceId') or 'default').strip()[:64]
    try:
        level = int(data.get('level') or 1)
    except (TypeError, ValueError):
        level = 1
    demo_mode = bool(data.get('demoMode', False))
    family_email = str(data.get('familyEmail') or '').strip()
    reason = str(data.get('reason') or '').strip()
    patient_name = str(data.get('patientName') or 'Patient').strip()
    vitals_snapshot = data.get('vitals') if isinstance(data.get('vitals'), dict) else {}
    gps_snapshot = data.get('gps') if isinstance(data.get('gps'), dict) else {}

    if demo_mode:
        return jsonify({
            'success': True,
            'demo_mode': True,
            'simulated': True,
            'dispatch_mode': 'demo_safe',
            'real_dispatch_blocked': not is_live_emergency_dispatch_enabled(),
            'level': level,
            'email_status': 'demo_simulated',
            'sms_status': 'simulated_demo_safe',
            'gps': gps_snapshot,
            'cooldown_remaining_s': 0,
            'notice': DEMO_SAFE_NOTICE,
        })

    if not family_email or '@' not in family_email:
        return jsonify({
            'success': True,
            'level': level,
            'email_status': 'skipped_no_email',
            'cooldown_remaining_s': 0,
            'simulated': not is_live_emergency_dispatch_enabled(),
            'dispatch_mode': 'live' if is_live_emergency_dispatch_enabled() else 'demo_safe',
            'real_dispatch_blocked': not is_live_emergency_dispatch_enabled(),
        })

    allowed, remaining_s = vitals_store.check_and_mark_alert_cooldown(device_id, level, cooldown_seconds=300)
    if not allowed:
        return jsonify({
            'success': True,
            'level': level,
            'email_status': 'cooldown_active',
            'cooldown_remaining_s': remaining_s,
            'simulated': not is_live_emergency_dispatch_enabled(),
            'dispatch_mode': 'live' if is_live_emergency_dispatch_enabled() else 'demo_safe',
            'real_dispatch_blocked': not is_live_emergency_dispatch_enabled(),
        })

    res = send_family_vitals_email(family_email, level, reason, patient_name, vitals_snapshot, gps_snapshot)
    live_enabled = is_live_emergency_dispatch_enabled()
    payload_out = {
        'success': True,
        'level': level,
        'email_status': res.get('status', 'failed'),
        'cooldown_remaining_s': 0,
        'simulated': not live_enabled,
        'dispatch_mode': 'live' if live_enabled else 'demo_safe',
        'real_dispatch_blocked': not live_enabled,
        'gps': gps_snapshot,
    }
    if not live_enabled:
        payload_out['sms_status'] = 'simulated_demo_safe'
        payload_out['notice'] = DEMO_SAFE_NOTICE
    return jsonify(payload_out)


_triage_summary_lock = threading.Lock()
_triage_sent_sessions: Dict[str, float] = {}
_triage_email_cooldowns: Dict[tuple, float] = {}
TRIAGE_FAMILY_COOLDOWN_SECONDS = 300


def send_triage_family_summary_email(
    family_email: str,
    patient_name: str,
    chief_symptom: str,
    severity: str,
    duration: str,
    disposition: str,
    monitoring_steps: List[str],
    timestamp_str: str,
    temperature: Optional[str] = None,
    associated_flags: Optional[List[str]] = None,
    urgency: str = 'routine',
) -> Dict[str, str]:
    """Send a structured clinical consultation summary to the patient's family email."""
    if not is_live_emergency_dispatch_enabled():
        return {'status': 'simulated_demo_safe'}
    if not GMAIL_SENDER or not GMAIL_APP_PASSWORD:
        return {'status': 'skipped_smtp_unconfigured'}
    try:
        is_urgent = (urgency == 'urgent') or (disposition == 'severe')
        msg = MIMEMultipart('alternative')
        msg['From'] = GMAIL_SENDER
        msg['To'] = family_email
        if is_urgent:
            msg['Subject'] = f'🚨 URGENT NEUROBUDDYY Triage Escalation — {patient_name}'
            heading = '🚨 NEUROBUDDYY.AI — Urgent Symptom Escalation'
            banner_color = '#b91c1c'
        else:
            msg['Subject'] = f'🩺 NEUROBUDDYY Care Summary — {patient_name} ({chief_symptom})'
            heading = '🩺 NEUROBUDDYY.AI — Consultation & Home Monitoring Summary'
            banner_color = '#1d4ed8'

        steps_html = ''.join(
            f'<li>{_html.escape(str(step))}</li>' for step in (monitoring_steps or [])
        ) or '<li>Continue rest, hydration, and regular symptom checks.</li>'
        flags_text = ', '.join(str(f) for f in (associated_flags or [])) or 'None reported'
        temp_line = (
            f'<p><strong>Temperature:</strong> {_html.escape(str(temperature))}</p>'
            if temperature
            else ''
        )

        html_body = f"""
        <html><body style="font-family:Segoe UI,Arial,sans-serif;color:#1e293b;">
            <h2 style="color:{banner_color};">{heading}</h2>
            <p><strong>Patient:</strong> {_html.escape(str(patient_name or 'Patient'))}</p>
            <p><strong>Chief Symptom:</strong> {_html.escape(str(chief_symptom or 'Symptom check'))}</p>
            <p><strong>Severity / Disposition:</strong> {_html.escape(str(severity or disposition))} ({_html.escape(str(disposition))})</p>
            <p><strong>Duration:</strong> {_html.escape(str(duration or 'Not specified'))}</p>
            {temp_line}
            <p><strong>Associated Flags:</strong> {_html.escape(flags_text)}</p>
            <p><strong>Home Monitoring Steps:</strong></p>
            <ul>{steps_html}</ul>
            <p><strong>Recorded At:</strong> {_html.escape(str(timestamp_str))}</p>
            <p style="font-size:12px;color:#64748b;"><em>Sent by NEUROBUDDYY.AI Loop Triage. Seek urgent medical care or dial 108 if symptoms worsen.</em></p>
        </body></html>
        """
        msg.attach(MIMEText(html_body, 'html'))
        with smtplib.SMTP('smtp.gmail.com', 587, timeout=10) as server:
            server.starttls()
            server.login(GMAIL_SENDER, GMAIL_APP_PASSWORD)
            server.send_message(msg)
        return {'status': 'sent'}
    except Exception:
        return {'status': 'failed'}


@app.route('/api/triage/family-summary', methods=['POST'])
@limiter.limit("20 per minute")
@optional_firebase_auth
def triage_family_summary():
    data = request.get_json(silent=True) or {}
    session_id = str(data.get('sessionId') or '').strip()[:128]
    patient_name = str(data.get('patientName') or 'Patient').strip()[:120]
    family_email = str(data.get('familyEmail') or '').strip()[:160]
    chief_symptom = str(data.get('chiefSymptom') or 'Health check').strip()[:120]
    severity = str(data.get('severity') or 'moderate').strip()[:40]
    duration = str(data.get('duration') or 'Not specified').strip()[:80]
    temperature = data.get('temperature')
    associated_flags = data.get('associatedFlags') if isinstance(data.get('associatedFlags'), list) else []
    disposition = str(data.get('disposition') or 'moderate').strip().lower()
    monitoring_steps = data.get('homeMonitoringSteps') if isinstance(data.get('homeMonitoringSteps'), list) else []
    timestamp_str = str(data.get('timestamp') or datetime.now(timezone.utc).isoformat()).strip()[:64]
    urgency = str(data.get('urgency') or ('urgent' if disposition == 'severe' else 'routine')).strip().lower()
    demo_mode = bool(data.get('demoMode', False))

    if demo_mode:
        return jsonify({
            'success': True,
            'demo_mode': True,
            'simulated': True,
            'dispatch_mode': 'demo_safe',
            'real_dispatch_blocked': not is_live_emergency_dispatch_enabled(),
            'sessionId': session_id,
            'disposition': disposition,
            'urgency': urgency,
            'email_status': 'demo_simulated',
            'sms_status': 'simulated_demo_safe',
            'cooldown_remaining_s': 0,
            'notice': DEMO_SAFE_NOTICE,
        })

    if disposition == 'mild' and urgency != 'urgent':
        return jsonify({
            'success': True,
            'sessionId': session_id,
            'disposition': disposition,
            'urgency': urgency,
            'email_status': 'skipped_mild',
            'cooldown_remaining_s': 0,
        })

    if not family_email or '@' not in family_email:
        return jsonify({
            'success': True,
            'sessionId': session_id,
            'disposition': disposition,
            'urgency': urgency,
            'email_status': 'skipped_no_email',
            'cooldown_remaining_s': 0,
        })

    now_ts = time.time()
    urgency_bucket = 'urgent' if (urgency == 'urgent' or disposition == 'severe') else 'routine'
    dedupe_key = f"{session_id}:{urgency_bucket}" if session_id else ''
    cooldown_key = (family_email.lower(), urgency_bucket)

    with _triage_summary_lock:
        if dedupe_key and dedupe_key in _triage_sent_sessions:
            return jsonify({
                'success': True,
                'sessionId': session_id,
                'disposition': disposition,
                'urgency': urgency_bucket,
                'email_status': 'deduped_session',
                'cooldown_remaining_s': 0,
            })

        last_sent = _triage_email_cooldowns.get(cooldown_key)
        if last_sent is not None:
            elapsed = now_ts - last_sent
            if elapsed < TRIAGE_FAMILY_COOLDOWN_SECONDS:
                return jsonify({
                    'success': True,
                    'sessionId': session_id,
                    'disposition': disposition,
                    'urgency': urgency_bucket,
                    'email_status': 'cooldown_active',
                    'cooldown_remaining_s': max(1, int(TRIAGE_FAMILY_COOLDOWN_SECONDS - elapsed)),
                })

        if dedupe_key:
            _triage_sent_sessions[dedupe_key] = now_ts
        _triage_email_cooldowns[cooldown_key] = now_ts

    res = send_triage_family_summary_email(
        family_email=family_email,
        patient_name=patient_name,
        chief_symptom=chief_symptom,
        severity=severity,
        duration=duration,
        disposition=disposition,
        monitoring_steps=[str(s) for s in monitoring_steps[:8]],
        timestamp_str=timestamp_str,
        temperature=str(temperature) if temperature is not None else None,
        associated_flags=[str(f) for f in associated_flags[:10]],
        urgency=urgency_bucket,
    )
    live_enabled = is_live_emergency_dispatch_enabled()
    payload_out = {
        'success': True,
        'sessionId': session_id,
        'disposition': disposition,
        'urgency': urgency_bucket,
        'email_status': res.get('status', 'failed'),
        'cooldown_remaining_s': 0,
        'simulated': not live_enabled,
        'dispatch_mode': 'live' if live_enabled else 'demo_safe',
        'real_dispatch_blocked': not live_enabled,
    }
    if not live_enabled:
        payload_out['sms_status'] = 'simulated_demo_safe'
        payload_out['notice'] = DEMO_SAFE_NOTICE
    return jsonify(payload_out)


@app.route('/api/emergency-alert', methods=['POST'])
@app.route('/api/emergency', methods=['POST'])
@limiter.limit("10 per minute;30 per hour")
@optional_firebase_auth
def emergency_alert():
    try:
        data = request.get_json(silent=True) or {}
        location = data.get('location') if isinstance(data.get('location'), dict) else data

        state = str(location.get('state') or data.get('state') or '').strip()
        district = str(location.get('district') or data.get('district') or '').strip()
        area = str(location.get('area') or data.get('area') or '').strip()
        requested_hospital = data.get('hospital') or location.get('hospital')
        vitals_summary = str(data.get('vitals_summary') or '').strip() or None
        demo_mode = bool(data.get('demoMode', False))
        vitals_snapshot = data.get('vitals') if isinstance(data.get('vitals'), dict) else None
        gps_snapshot = data.get('gps') if isinstance(data.get('gps'), dict) else None
        anomaly_level = data.get('anomalyLevel')

        if demo_mode:
            hospital_name = requested_hospital or "Demo Emergency Dispatch Center (Simulated)"
            if state and district:
                curated_demo = _lookup_curated_hospitals(state, district)
                if curated_demo:
                    hospital_name = curated_demo[0].get('hospital', hospital_name)
            return jsonify({
                "success": True,
                "demo_mode": True,
                "simulated": True,
                "dispatch_mode": "demo_safe",
                "real_dispatch_blocked": not is_live_emergency_dispatch_enabled(),
                "reference_id": f"EMG-DEMO-{random.randint(10000, 99999)}",
                "tel_number": "108",
                "hospital_name": hospital_name,
                "hospital_phone": "108 (Simulated)",
                "hospital_email": None,
                "target_hospital": {
                    "name": hospital_name,
                    "phone": "108 (Simulated)",
                    "email": None,
                },
                "regulatory_notice": (
                    "Direct national 108 dispatch is a future milestone pending official authorization; "
                    "demo simulation only — no real email or SMS was dispatched."
                ),
                "message": "Demo SOS escalation simulated (no real hospital email/SMS sent)",
                "notice": DEMO_SAFE_NOTICE,
                "email_status": "demo_simulated",
                "sms_status": "demo_simulated",
                "anomaly_level": anomaly_level,
                "vitals": vitals_snapshot,
                "gps": gps_snapshot,
            })

        emergency_contact = data.get('emergency_contact') if isinstance(data.get('emergency_contact'), dict) else {}
        if not emergency_contact.get('phone') and getattr(g, 'firebase_user', None) and firestore_rest.is_configured():
            try:
                p_doc = firestore_rest.get_document("patients", g.firebase_user['uid'])
                if p_doc and isinstance(p_doc.get('emergencyContact'), dict):
                    emergency_contact = p_doc['emergencyContact']
            except Exception:
                pass

        contact_name = str(emergency_contact.get('name') or 'Registered Emergency Contact').strip()
        contact_phone = str(emergency_contact.get('phone') or '').strip()
        contact_email = str(emergency_contact.get('email') or '').strip() or None

        if not state and not district and not contact_phone:
            return jsonify({
                "success": False,
                "tel_number": "108",
                "message": "No location or emergency contact provided. Please call emergency services (108 / 112) immediately.",
            }), 404

        curated = _lookup_curated_hospitals(state, district)
        if curated:
            primary = curated[0]
            if requested_hospital:
                for h in curated:
                    if str(h.get('hospital', '')).lower() == str(requested_hospital).lower():
                        primary = h
                        break
        else:
            primary = _build_regional_maps_fallback(district=district or 'Area', state=state or 'India', area=area)

        hospital_name = primary.get('hospital') or f"Nearest Emergency Hospital ({district or state})"
        loc_info = {'state': state, 'district': district, 'area': area}

        # Target user's registered family contact first; never dispatch to purged fake contacts
        sms_target = contact_phone or primary.get('phone')
        email_target = contact_email or primary.get('email')

        email_result = send_emergency_email(
            email_target,
            hospital_name,
            loc_info,
            contact_name=contact_name if contact_email else None,
            vitals_summary=vitals_summary,
        )
        sms_result = send_emergency_sms(
            sms_target,
            hospital_name,
            loc_info,
            vitals_summary=vitals_summary,
        )

        ref_id = f"EMG{random.randint(10000, 99999)}"
        sms_body = build_emergency_sms_text(hospital_name, loc_info, vitals_summary=vitals_summary)
        clean_sms_num = "".join(ch for ch in (contact_phone or str(primary.get('phone') or '')) if ch.isdigit() or ch == '+')
        sms_uri = f"sms:{clean_sms_num}?body={quote_plus(sms_body)}" if clean_sms_num else f"sms:?body={quote_plus(sms_body)}"
        live_enabled = is_live_emergency_dispatch_enabled()
        target_hospital = {
            "name": hospital_name,
            "phone": primary.get("phone"),
            "email": primary.get("email"),
            "latitude": primary.get("latitude"),
            "longitude": primary.get("longitude"),
            "maps_url": primary.get("maps_url"),
        }

        return jsonify({
            "success": True,
            "simulated": not live_enabled,
            "dispatch_mode": "live" if live_enabled else "demo_safe",
            "real_dispatch_blocked": not live_enabled,
            "reference_id": ref_id,
            "tel_number": "108",
            "sms_uri": sms_uri,
            "hospital_name": hospital_name,
            "hospital_phone": primary.get('phone'),
            "hospital_email": primary.get('email'),
            "target_hospital": target_hospital,
            "gps": gps_snapshot,
            "emergency_contact_name": contact_name if contact_phone else None,
            "emergency_contact_phone": contact_phone or None,
            "regulatory_notice": (
                "Direct national 108 dispatch is a future milestone pending official authorization; "
                "alerting your registered emergency contact and providing direct 108 dial."
            ),
            "message": (
                "Demonstration mode: emergency alert simulated safely without sending real email/SMS."
                if not live_enabled
                else "Emergency alert prepared. Tap 108 to dial emergency services immediately."
            ),
            "notice": DEMO_SAFE_NOTICE if not live_enabled else "Live emergency dispatch active.",
            "email_status": email_result['status'],
            "sms_status": sms_result['status'],
        })
    except Exception as e:
        logging.exception("Error in /api/emergency: %s", type(e).__name__)
        return jsonify({"success": False, "tel_number": "108", "error": "Unable to process automated alert. Please dial 108 or 112 immediately."}), 500

@app.route('/test', methods=['GET'])
def test():
    return jsonify({
        'status': 'Backend working!',
        'total_questions': len(questions_database),
        'greetings': len(greetings_database),
        'hospitals': len(hospitals_database),
        'developer': 'ZERODAYCODERS',
        'project': 'NEUROBUDDYY.AI'
    })
# ========== DOCTOR AUTHENTICATION API ==========

@app.route('/api/doctor/register', methods=['POST'])
@limiter.limit("10 per minute")
@require_firebase_auth
def register_doctor():
    """Register new doctor (authenticated Firebase user)."""
    try:
        data = request.get_json(silent=True) or {}
        for field in ('name', 'email', 'password', 'specialty', 'phone', 'license'):
            if not str(data.get(field) or '').strip():
                return jsonify({'success': False, 'message': f'Missing required field: {field}'}), 400
        doctors_db = load_doctors()
        email_norm = str(data['email']).strip().lower()
        
        # Check if email already exists
        for doc in doctors_db['doctors']:
            if str(doc.get('email', '')).strip().lower() == email_norm:
                return jsonify({'success': False, 'message': 'Email already registered'}), 400
        
        # Create new doctor
        new_doctor = {
            'id': g.firebase_user['uid'],
            'user_id': g.firebase_user['uid'],
            'name': str(data['name']).strip(),
            'email': email_norm,
            'password': hash_password(str(data['password'])),
            'specialty': str(data['specialty']).strip(),
            'phone': str(data['phone']).strip(),
            'license': str(data['license']).strip(),
            'status': 'available',
            'registered_at': datetime.now().isoformat()
        }
        
        doctors_db['doctors'].append(new_doctor)
        save_doctors(doctors_db)
        
        return jsonify({
            'success': True,
            'message': 'Registration successful',
            'doctor': {
                'id': new_doctor['id'],
                'name': new_doctor['name'],
                'specialty': new_doctor['specialty']
            }
        })
    except Exception as e:
        logging.exception("Doctor registration error: %s", type(e).__name__)
        return jsonify({'success': False, 'message': 'Registration failed. Please try again.'}), 500

@app.route('/api/doctor/login', methods=['POST'])
@limiter.limit("20 per minute")
@require_firebase_auth
def login_doctor():
    """Login doctor (authenticated Firebase user)."""
    try:
        data = request.get_json(silent=True) or {}
        doctors_db = load_doctors()
        
        email = str(data.get('email') or '').strip().lower()
        raw_password = str(data.get('password') or '')
        if not email or not raw_password:
            return jsonify({'success': False, 'message': 'Email and password are required'}), 400
        
        # Find doctor
        for doc in doctors_db['doctors']:
            if str(doc.get('email', '')).strip().lower() == email and verify_password(doc.get('password', ''), raw_password):
                return jsonify({
                    'success': True,
                    'message': 'Login successful',
                    'doctor': {
                        'id': doc['id'],
                        'name': doc['name'],
                        'specialty': doc['specialty'],
                        'status': doc['status']
                    }
                })
        
        return jsonify({'success': False, 'message': 'Invalid email or password'}), 401
    except Exception as e:
        logging.exception("Doctor login error: %s", type(e).__name__)
        return jsonify({'success': False, 'message': 'Login failed. Please try again.'}), 500

@app.route('/api/doctor/profile/<doctor_id>', methods=['GET'])
@require_firebase_auth
def get_doctor_profile(doctor_id):
    """Get public doctor profile"""
    try:
        doctors_db = load_doctors()
        
        for doc in doctors_db['doctors']:
            if doc['id'] == doctor_id:
                return jsonify({
                    'success': True,
                    'doctor': {
                        'id': doc['id'],
                        'name': doc.get('name', ''),
                        'specialty': doc.get('specialty', ''),
                        'status': doc.get('status', 'offline'),
                    }
                })
        
        return jsonify({'success': False, 'message': 'Doctor not found'}), 404
    except Exception as e:
        logging.exception("Error getting doctor profile: %s", type(e).__name__)
        return jsonify({'success': False, 'message': 'Unable to load doctor profile.'}), 500

@app.route('/api/doctor/status', methods=['POST'])
@limiter.limit("30 per minute")
@require_firebase_auth
def update_doctor_status():
    """Update doctor status (available, engaged, offline)"""
    try:
        data = request.get_json(silent=True) or {}
        doctor_id = str(data.get('doctor_id') or g.firebase_user['uid']).strip()
        new_status = str(data.get('status') or '').strip().lower()
        if new_status not in ('available', 'engaged', 'offline'):
            return jsonify({'success': False, 'message': 'Invalid status value'}), 400
        doctors_db = load_doctors()
        
        for doc in doctors_db['doctors']:
            if doc['id'] == doctor_id:
                owner_uid = doc.get('user_id') or doc['id']
                if owner_uid != g.firebase_user['uid']:
                    return jsonify({'success': False, 'message': 'Forbidden'}), 403
                doc['status'] = new_status
                save_doctors(doctors_db)
                return jsonify({'success': True, 'message': 'Status updated'})
        
        return jsonify({'success': False, 'message': 'Doctor not found'}), 404
    except Exception as e:
        logging.exception("Error updating doctor status: %s", type(e).__name__)
        return jsonify({'success': False, 'message': 'Unable to update status.'}), 500

@app.route('/api/doctor/list', methods=['GET'])
@require_firebase_auth
def list_doctors():
    """List all doctors (for Connect to Doctors feature)"""
    try:
        doctors_db = load_doctors()
        doctors_list = []
        
        for doc in doctors_db['doctors']:
            doctors_list.append({
                'id': doc['id'],
                'name': doc['name'],
                'specialty': doc['specialty'],
                'status': doc['status']
            })
        
        return jsonify({'success': True, 'doctors': doctors_list})
    except Exception as e:
        logging.exception("Error listing doctors: %s", e)
        return jsonify({'success': False, 'message': 'Unable to list doctors.'}), 500

# Get NeuroScore history
@app.route('/api/neuroscore/history/<user_id>', methods=['GET'])
@require_firebase_auth
def get_neuroscore_history(user_id):
    """Get authenticated user's NeuroScore history via Firestore REST when configured."""
    try:
        if g.firebase_user['uid'] != user_id:
            return jsonify({'success': False, 'message': 'Forbidden'}), 403
        if firestore_rest.is_configured():
            scores = firestore_rest.list_documents_by_field('neuroscores', 'userId', user_id, limit=30)
            return jsonify({
                'success': True,
                'source': 'firestore_rest',
                'scores': scores
            })
        return jsonify({
            'success': True,
            'source': 'client_firestore',
            'message': 'Read neuroscores directly from Firebase Firestore client SDK',
            'scores': []
        })
    except Exception as e:
        logging.exception("Error retrieving NeuroScore history: %s", type(e).__name__)
        return jsonify({'success': False, 'message': 'Unable to retrieve history.'}), 500




# =========================================================================
# LANGUAGE BRIDGE TRANSLATION APIS
# =========================================================================
@app.route('/api/translate', methods=['POST'])
@limiter.limit("60 per minute")
@optional_firebase_auth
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
@optional_firebase_auth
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
    app.run()

