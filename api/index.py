from flask import Flask, request, jsonify, send_from_directory, Response, make_response
from flask_cors import CORS
from dotenv import load_dotenv
import json
import random
from datetime import datetime
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import requests
import os
import sys
import hashlib
import uuid
import logging
from typing import Optional, Dict, Any, List


# Ensure api directory and repo root are in sys.path for Gunicorn/Render module resolution
_API_DIR = os.path.dirname(os.path.abspath(__file__))
_REPO_ROOT = os.path.dirname(_API_DIR)
if _API_DIR not in sys.path:
    sys.path.insert(0, _API_DIR)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

try:
    from api.ai_fallback_adapter import ai_fallback_adapter, detect_red_flags
except ImportError:
    from ai_fallback_adapter import ai_fallback_adapter, detect_red_flags

try:
    from api.language_bridge import language_bridge
except ImportError:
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


# Load environment variables
load_dotenv()

app = Flask(__name__, static_folder='../frontend', static_url_path='')
app.config['JSON_AS_ASCII'] = False

@app.after_request
def enforce_utf8_charset(response):
    ctype = response.headers.get("Content-Type", "")
    if "charset" not in ctype.lower():
        if "application/json" in ctype or "text/html" in ctype:
            response.headers["Content-Type"] = f"{ctype}; charset=utf-8"
    return response


# ============================================
# ENHANCED CORS & SECURITY CONFIGURATION
# ============================================

# Define allowed origins (combining defaults with optional env override)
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
    """Handle OPTIONS preflight requests"""
    if request.method == "OPTIONS":
        origin = request.headers.get('Origin', 'https://neurobuddyy-ai.onrender.com')
        
        # Check if origin is allowed
        if origin in ALLOWED_ORIGINS or origin is None:
            response = make_response('', 204)
            response.headers['Access-Control-Allow-Origin'] = origin if origin else ALLOWED_ORIGINS[0]
            response.headers['Access-Control-Allow-Methods'] = 'GET, POST, PUT, DELETE, OPTIONS, PATCH'
            response.headers['Access-Control-Allow-Headers'] = 'Content-Type, Authorization, Accept, X-Requested-With, X-Device-Pairing-Code'
            response.headers['Access-Control-Max-Age'] = '3600'
            response.headers['Access-Control-Allow-Credentials'] = 'false'
            return response
        else:
            return make_response('Forbidden', 403)

# Layer 3: Add CORS & Security Headers to ALL responses
@app.after_request
def add_cors_and_security_headers(response):
    """Add CORS and DevSecOps security headers to every response"""
    origin = request.headers.get('Origin')
    
    # If origin is in allowed list, add it to response
    if origin in ALLOWED_ORIGINS:
        response.headers['Access-Control-Allow-Origin'] = origin
        response.headers['Access-Control-Allow-Methods'] = 'GET, POST, PUT, DELETE, OPTIONS, PATCH'
        response.headers['Access-Control-Allow-Headers'] = 'Content-Type, Authorization, Accept, X-Requested-With, X-Device-Pairing-Code'
        response.headers['Access-Control-Expose-Headers'] = 'Content-Type'
    elif not origin:
        response.headers['Access-Control-Allow-Origin'] = ALLOWED_ORIGINS[0]

    # Essential Production Security Headers
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'SAMEORIGIN'
    response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
    response.headers['Permissions-Policy'] = 'camera=(self), microphone=(self), geolocation=(self)'
    response.headers['Strict-Transport-Security'] = 'max-age=31536000; includeSubDomains'
    
    return response

# Standardized Error Handlers (prevent stack trace leak)
@app.errorhandler(404)
def handle_404(e):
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
def health_check():
    """Simple health check to test CORS and expose safe AI diagnostics"""
    ai_status = ai_fallback_adapter.get_status()
    return jsonify({
        'status': 'healthy',
        'message': 'CORS is working!',
        'timestamp': datetime.now().isoformat(),
        'ai_provider_configured': ai_status['ai_provider_configured'],
        'ai_model': ai_status['ai_model'],
        'last_ai_error_code': ai_status['last_ai_error_code'],
    }), 200


# ============================================================
# HEALTH CHECK ENDPOINT  —  /api/health-check
# ============================================================
import time as _time

_SERVER_START_TIME = _time.time()

@app.route('/api/health-check', methods=['GET'])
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

# ================================
# NEUROSCORE ASSESSMENT ENDPOINT
# ================================

@app.route('/api/neuroscore/submit', methods=['POST', 'OPTIONS'])  # ← Added OPTIONS explicitly
def submit_neuroscore():
    """Handle NeuroScore assessment submissions"""
    
    # Log the request for debugging
    print(f"📨 Received {request.method} request to /api/neuroscore/submit")
    print(f"📨 Origin: {request.headers.get('Origin', 'No origin header')}")
    print(f"📨 Content-Type: {request.headers.get('Content-Type', 'No content-type')}")
    
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({
                'success': False,
                'message': 'No data received'
            }), 400
        
        print(f"📊 Received NeuroScore submission from user: {data.get('user_email', 'unknown')}")
        
        # Extract data
        user_id = data.get('user_id')
        user_email = data.get('user_email')
        user_role = data.get('user_role')
        responses = data.get('responses', {})
        timestamp = data.get('timestamp', datetime.now().isoformat())
        
        print(f"📝 Processing responses for {user_email} ({user_role})")
        
        # Calculate the score
        score_result = calculate_neuroscore(responses)
        
        # Add user metadata
        score_result['user_id'] = user_id
        score_result['user_email'] = user_email
        score_result['user_role'] = user_role
        score_result['submission_timestamp'] = timestamp
        score_result['success'] = True
        
        print(f"✅ NeuroScore calculated: {score_result['total_score']}/100 - {score_result['category']}")
        
        return jsonify(score_result), 200
        
    except Exception as e:
        print(f"❌ Error in NeuroScore submission: {str(e)}")
        import traceback
        traceback.print_exc()
        
        return jsonify({
            'success': False,
            'message': f'Server error: {str(e)}'
        }), 500



def calculate_neuroscore(responses):
    """
    Calculate comprehensive NeuroScore from user responses
    Maximum score: 100 (20 points per category)
    """
    print("🧮 Starting NeuroScore calculation...")
    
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
    
    # ==================
    # SLEEP SCORING (Max 20 points)
    # ==================
    sleep_hours = float(responses.get('sleep_hours', 7))
    sleep_quality = int(responses.get('sleep_quality', 3))
    
    # Hours scoring (10 points)
    if 7 <= sleep_hours <= 9:
        breakdown['sleep'] += 10  # Optimal
        print(f"💤 Sleep hours optimal: {sleep_hours}h = 10pts")
    elif (6 <= sleep_hours < 7) or (9 < sleep_hours <= 10):
        breakdown['sleep'] += 7  # Good
        print(f"💤 Sleep hours good: {sleep_hours}h = 7pts")
    elif (5 <= sleep_hours < 6) or (10 < sleep_hours <= 11):
        breakdown['sleep'] += 5  # Fair
        print(f"💤 Sleep hours fair: {sleep_hours}h = 5pts")
        insights.append(f"Sleep duration is {sleep_hours} hours - aim for 7-9 hours for optimal brain health")
    else:
        breakdown['sleep'] += 3  # Poor
        print(f"💤 Sleep hours poor: {sleep_hours}h = 3pts")
        risk_flags.append(f"Insufficient sleep detected ({sleep_hours} hours) - This can impair cognitive function")
    
    # Quality scoring (10 points)
    breakdown['sleep'] += (sleep_quality * 2)
    print(f"💤 Sleep quality: {sleep_quality}/5 = {sleep_quality * 2}pts")
    
    # ==================
    # STRESS SCORING (Max 20 points)
    # ==================
    stress_level = int(responses.get('stress_level', 3))
    took_breaks = responses.get('took_breaks', False)
    meditation = responses.get('meditation_done', False)
    
    # Inverse stress (12 points)
    breakdown['stress'] += (6 - stress_level) * 3
    print(f"🧘 Stress level: {stress_level}/5 = {breakdown['stress']}pts")
    
    # Breaks (4 points)
    if took_breaks:
        breakdown['stress'] += 4
        print("🧘 Took breaks = +4pts")
    
    # Meditation (4 points)
    if meditation:
        breakdown['stress'] += 4
        print("🧘 Meditation = +4pts")
    
    if stress_level >= 4:
        risk_flags.append("High stress levels detected - Consider stress management techniques")
    
    # ==================
    # FOCUS SCORING (Max 20 points)
    # ==================
    concentration = int(responses.get('concentration', 3))
    brain_fog = responses.get('brain_fog', False)
    memory_issues = responses.get('memory_issues', False)
    
    # Concentration (10 points)
    breakdown['focus'] += (concentration * 4)
    print(f"🎯 Concentration: {concentration}/5 = {concentration * 4}pts")
    
    # No brain fog (5 points)
    if not brain_fog:
        breakdown['focus'] += 5
        print("🎯 No brain fog = +5pts")
    else:
        risk_flags.append("Brain fog reported - May indicate fatigue, dehydration, or stress")
    
    # No memory issues (5 points)
    if not memory_issues:
        breakdown['focus'] += 5
        print("🎯 No memory issues = +5pts")
    else:
        risk_flags.append("Memory difficulties noted - Consider cognitive exercises and adequate rest")
    
    # ==================
    # LIFESTYLE SCORING (Max 20 points)
    # ==================
    exercised = responses.get('exercised', False)
    exercise_duration = int(responses.get('exercise_duration', 0))
    meals_count = int(responses.get('meals_count', 2))
    water_intake = int(responses.get('water_intake', 4))
    screen_before_bed = responses.get('screen_before_bed', False)
    
    # Exercise (8 points)
    if exercised:
        if exercise_duration >= 30:
            breakdown['lifestyle'] += 8
            print(f"🏃 Exercise: {exercise_duration}min = 8pts")
        else:
            breakdown['lifestyle'] += 5
            print(f"🏃 Exercise: {exercise_duration}min = 5pts")
    else:
        insights.append("No exercise today - Physical activity boosts brain health and cognitive function")
    
    # Meals (6 points)
    breakdown['lifestyle'] += min(meals_count * 2, 6)
    print(f"🍽️ Meals: {meals_count} = {min(meals_count * 2, 6)}pts")
    
    # Water (6 points)
    if water_intake >= 8:
        breakdown['lifestyle'] += 6
        print(f"💧 Water: {water_intake} glasses = 6pts")
    else:
        water_pts = int(water_intake * 0.75)
        breakdown['lifestyle'] += water_pts
        print(f"💧 Water: {water_intake} glasses = {water_pts}pts")
        insights.append(f"Low water intake ({water_intake} glasses) - Aim for 8 glasses daily")
    
    # No screen before bed (2 points)
    if not screen_before_bed:
        breakdown['lifestyle'] += 2
        print("💧 No screen before bed = +2pts")
    else:
        insights.append("Screen time before bed can disrupt sleep quality - Try reading instead")
    
    # ==================
    # MENTAL WELLNESS (Max 20 points)
    # ==================
    mood_rating = int(responses.get('mood_rating', 3))
    social_interaction = responses.get('social_interaction', False)
    
    # Mood (15 points)
    breakdown['mental'] += (mood_rating * 3)
    print(f"😊 Mood: {mood_rating}/5 = {mood_rating * 3}pts")
    
    # Social interaction (5 points)
    if social_interaction:
        breakdown['mental'] += 5
        print("😊 Social interaction = +5pts")
    else:
        insights.append("Social connection is important for mental wellness")
    
    if mood_rating <= 2:
        risk_flags.append("Low mood detected - Consider reaching out to support systems or professionals")
    
    # ==================
    # CALCULATE TOTAL & CATEGORY
    # ==================
    total_score = sum(breakdown.values())
    total_score = round(total_score)
    
    print(f"📊 Breakdown: {breakdown}")
    print(f"📊 Total Score: {total_score}/100")
    
    # Determine category
    if total_score >= 85:
        category = "Excellent Brain Health"
        risk_level = "low"
        emoji = "🌟"
    elif total_score >= 70:
        category = "Good Brain Health"
        risk_level = "low"
        emoji = "✅"
    elif total_score >= 55:
        category = "Fair Brain Health"
        risk_level = "moderate"
        emoji = "⚠️"
    elif total_score >= 40:
        category = "Needs Attention"
        risk_level = "moderate"
        emoji = "🔔"
    else:
        category = "Critical - Seek Professional Help"
        risk_level = "high"
        emoji = "🚨"
    
    print(f"{emoji} Category: {category} | Risk: {risk_level}")
    
    # ==================
    # GENERATE RECOMMENDATIONS
    # ==================
    if breakdown['sleep'] < 15:
        recommendations.append({
            "area": "Sleep Quality",
            "tip": "Aim for 7-9 hours of quality sleep. Maintain a consistent sleep schedule and create a relaxing bedtime routine."
        })
    
    if breakdown['stress'] < 15:
        recommendations.append({
            "area": "Stress Management",
            "tip": "Practice daily meditation (10-15 minutes), deep breathing exercises, or yoga. Take regular breaks during work."
        })
    
    if breakdown['focus'] < 15:
        recommendations.append({
            "area": "Cognitive Focus",
            "tip": "Try brain training exercises, limit multitasking, take focus breaks every 50 minutes, and ensure proper nutrition."
        })
    
    if breakdown['lifestyle'] < 15:
        recommendations.append({
            "area": "Lifestyle Habits",
            "tip": "Exercise 30+ minutes daily, eat 3 balanced meals, stay hydrated (8 glasses of water), limit screen time before bed."
        })
    
    if breakdown['mental'] < 15:
        recommendations.append({
            "area": "Mental Wellness",
            "tip": "Connect with friends/family regularly, practice gratitude, engage in hobbies, seek professional support if needed."
        })
    
    print(f"💡 Generated {len(recommendations)} recommendations")
    
    # ==================
    # RETURN RESULT
    # ==================
    result = {
        'total_score': total_score,
        'category': category,
        'risk_level': risk_level,
        'breakdown': breakdown,
        'insights': insights,
        'recommendations': recommendations,
        'risk_flags': risk_flags
    }
    
    print("✅ NeuroScore calculation complete")
    return result



GMAIL_SENDER       = os.getenv("GMAIL_SENDER", "")
GMAIL_APP_PASSWORD = os.getenv("GMAIL_APP_PASSWORD", "")
FAST2SMS_API_KEY   = os.getenv("FAST2SMS_API_KEY", "")
ENABLE_SMS         = os.getenv("ENABLE_SMS", "False").lower() == "true"

@app.route('/')
def home():
    possible_paths = [
        '/var/task/frontend/index.html',
        'frontend/index.html',
        '../frontend/index.html',
        os.path.join(os.path.dirname(__file__), '..', 'frontend', 'index.html'),
        '/var/task/src/frontend/index.html',
        './frontend/index.html',
    ]
    
    for file_path in possible_paths:
        try:
            if os.path.exists(file_path):
                with open(file_path, 'r', encoding='utf-8') as f:
                    return Response(f.read(), mimetype='text/html')
        except Exception:
            continue
    
    return Response(f"Frontend not found. Tried: {', '.join(possible_paths)}", status=404)

def load_greetings():
    paths = ['api/data/greetings.json', 'data/greetings.json', '../data/greetings.json']
    for path in paths:
        try:
            if os.path.exists(path):
                with open(path, 'r', encoding='utf-8') as f:
                    return json.load(f).get('greetings', [])
        except Exception:
            continue
    print("⚠️ greetings.json not found")
    return []

def load_questions():
    all_questions = []
    files = ['category1_questions.json', 'category2_questions.json', 
             'category3_questions.json', 'category4_questions.json']
    
    # Try multiple possible directories on Render
    dirs = [
        'backend/data/',
        'api/data/',
        'data/',
        '../data/',
        '/var/task/backend/data/',
        '/var/task/data/',
        './backend/data/',
        './data/'
    ]
    
    for file in files:
        loaded = False
        for d in dirs:
            try:
                path = os.path.join(d, file)
                if os.path.exists(path):
                    with open(path, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                        questions = data.get('questions', [])
                        all_questions.extend(questions)
                        print(f"✅ Loaded {len(questions)} questions from {file}")
                        loaded = True
                    break
            except Exception as e:
                print(f"⚠️ Error loading {path}: {str(e)}")
                continue
        
        if not loaded:
            print(f"❌ WARNING: Could not load {file}!")
    
    print(f"📊 TOTAL: {len(all_questions)} questions loaded from all categories")
    return all_questions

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
    """Hash password using SHA256"""
    return hashlib.sha256(password.encode()).hexdigest()



greetings_database = load_greetings()
questions_database = load_questions()

print(f"✓ Loaded {len(greetings_database)} greetings, {len(questions_database)} questions")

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
    
    # Clean input
    clean = user_input.lower().strip().replace('?', '').replace('!', '').replace('.', '').replace(',', '')
    if not clean:
        return None

    # Never treat clinical symptom keywords as greetings
    medical_exclusion = {"fever", "headache", "head", "pain", "seizure", "stroke", "bleed", "dizziness", "chest", "cough", "nausea", "vomit", "emergency"}
    input_words = set(re.findall(r'[a-zA-Z0-9]+', clean))
    if input_words & medical_exclusion:
        return None
    
    # Only check greeting if input is SHORT (less than 6 words)
    if len(input_words) > 5:
        return None
    
    for g in greetings_database:
        for p in g.get('patterns', []):
            pattern_clean = p.lower().strip()
            # Exact match
            if clean == pattern_clean:
                return g.get('response')
            # Whole word match
            if len(pattern_clean) >= 2 and re.search(r'\b' + re.escape(pattern_clean) + r'\b', clean):
                if len(clean) <= len(pattern_clean) + 12:
                    return g.get('response')
    
    return None

hospitals_database = {
    "Delhi": {
        "Central Delhi": [
            {"hospital": "Ram Manohar Lohia Hospital - Neurology", "email": "demo.rml@example.com", "phone": "+919999991001", "distance": "3 km", "coordinates": {"lat": 28.636251, "lng": 77.214447}},
            {"hospital": "Lady Hardinge Medical College - Neuro Dept", "email": "demo.lhmc@example.com", "phone": "+919999991002", "distance": "4 km", "coordinates": {"lat": 28.634589, "lng": 77.212834}},
            {"hospital": "Dr. Ram Manohar Lohia Hospital ICU", "email": "demo.rmlicu@example.com", "phone": "+919999991003", "distance": "3.5 km", "coordinates": {"lat": 28.636789, "lng": 77.215123}},
            {"hospital": "Lok Nayak Hospital - Neurology Unit", "email": "demo.lnjp@example.com", "phone": "+919999991004", "distance": "5 km", "coordinates": {"lat": 28.647234, "lng": 77.233456}}
        ],
        "South Delhi": [
            {"hospital": "AIIMS Delhi - Neurosciences Centre", "email": "demo.aiims@example.com", "phone": "+919999992001", "distance": "5 km", "coordinates": {"lat": 28.568235, "lng": 77.209657}},
            {"hospital": "Fortis Escorts Hospital - Neurology", "email": "demo.fortisescorts@example.com", "phone": "+919999992002", "distance": "7 km", "coordinates": {"lat": 28.569823, "lng": 77.243156}},
            {"hospital": "Max Super Speciality Hospital Saket", "email": "demo.maxsaket@example.com", "phone": "+919999992003", "distance": "8 km", "coordinates": {"lat": 28.527234, "lng": 77.218945}},
            {"hospital": "Batra Hospital - Neurology Department", "email": "demo.batra@example.com", "phone": "+919999992004", "distance": "6 km", "coordinates": {"lat": 28.538967, "lng": 77.240123}}
        ],
        "North Delhi": [
            {"hospital": "Hindu Rao Hospital - Neurology", "email": "demo.hindurao@example.com", "phone": "+919999993001", "distance": "4 km", "coordinates": {"lat": 28.691234, "lng": 77.215678}},
            {"hospital": "Kasturba Hospital - Neuro Unit", "email": "demo.kasturba@example.com", "phone": "+919999993002", "distance": "5 km", "coordinates": {"lat": 28.694567, "lng": 77.219834}},
            {"hospital": "Civil Hospital - Neurology Dept", "email": "demo.civilhosp@example.com", "phone": "+919999993003", "distance": "6 km", "coordinates": {"lat": 28.698234, "lng": 77.221945}},
            {"hospital": "Aruna Asaf Ali Hospital", "email": "demo.arunasaf@example.com", "phone": "+919999993004", "distance": "5.5 km", "coordinates": {"lat": 28.693456, "lng": 77.218123}}
        ],
        "East Delhi": [
            {"hospital": "Guru Teg Bahadur Hospital - Neurology", "email": "demo.gtb@example.com", "phone": "+919999994001", "distance": "6 km", "coordinates": {"lat": 28.661234, "lng": 77.305678}},
            {"hospital": "Lal Bahadur Shastri Hospital", "email": "demo.lbsh@example.com", "phone": "+919999994002", "distance": "7 km", "coordinates": {"lat": 28.647823, "lng": 77.298456}},
            {"hospital": "Hedgewar Hospital - Neuro Clinic", "email": "demo.hedgewar@example.com", "phone": "+919999994003", "distance": "8 km", "coordinates": {"lat": 28.655234, "lng": 77.301234}},
            {"hospital": "Max Hospital Patparganj", "email": "demo.maxpat@example.com", "phone": "+919999994004", "distance": "9 km", "coordinates": {"lat": 28.635678, "lng": 77.295123}}
        ],
        "West Delhi": [
            {"hospital": "Acharya Shree Bhikshu Hospital", "email": "demo.bhikshu@example.com", "phone": "+919999995001", "distance": "5 km", "coordinates": {"lat": 28.659234, "lng": 77.109567}},
            {"hospital": "Deen Dayal Upadhyay Hospital - Neurology", "email": "demo.ddu@example.com", "phone": "+919999995002", "distance": "6 km", "coordinates": {"lat": 28.651823, "lng": 77.095234}},
            {"hospital": "Jaipur Golden Hospital - Neuro", "email": "demo.jgh@example.com", "phone": "+919999995003", "distance": "7 km", "coordinates": {"lat": 28.667234, "lng": 77.113456}},
            {"hospital": "Sanjay Gandhi Memorial Hospital", "email": "demo.sgmh@example.com", "phone": "+919999995004", "distance": "8 km", "coordinates": {"lat": 28.643567, "lng": 77.089123}}
        ],
        "New Delhi": [
            {"hospital": "Safdarjung Hospital - Neurology", "email": "demo.safdarjung@example.com", "phone": "+919999996001", "distance": "4 km", "coordinates": {"lat": 28.567234, "lng": 77.206789}},
            {"hospital": "Apollo Hospital New Delhi", "email": "demo.apollond@example.com", "phone": "+919999996002", "distance": "5 km", "coordinates": {"lat": 28.573456, "lng": 77.201234}},
            {"hospital": "BLK Super Speciality Hospital", "email": "demo.blk@example.com", "phone": "+919999996003", "distance": "6 km", "coordinates": {"lat": 28.635234, "lng": 77.184567}},
            {"hospital": "Indraprastha Apollo Hospital", "email": "demo.indraprastha@example.com", "phone": "+919999996004", "distance": "7 km", "coordinates": {"lat": 28.545678, "lng": 77.270123}}
        ],
        "North West Delhi": [
            {"hospital": "Babu Jagjivan Ram Hospital", "email": "demo.bjrh@example.com", "phone": "+919999997001", "distance": "5 km", "coordinates": {"lat": 28.723456, "lng": 77.135678}},
            {"hospital": "Sanjay Gandhi Memorial Hospital", "email": "demo.sgmhnw@example.com", "phone": "+919999997002", "distance": "6 km", "coordinates": {"lat": 28.719234, "lng": 77.128945}},
            {"hospital": "Rao Tula Ram Memorial Hospital", "email": "demo.rtrm@example.com", "phone": "+919999997003", "distance": "7 km", "coordinates": {"lat": 28.714567, "lng": 77.142123}},
            {"hospital": "Pitampura Hospital - Neurology", "email": "demo.pitampura@example.com", "phone": "+919999997004", "distance": "8 km", "coordinates": {"lat": 28.726789, "lng": 77.138456}}
        ],
        "South West Delhi": [
            {"hospital": "Fortis Flt. Lt. Rajan Dhall Hospital", "email": "demo.fortissw@example.com", "phone": "+919999998001", "distance": "6 km", "coordinates": {"lat": 28.591234, "lng": 77.067856}},
            {"hospital": "Vivekananda Polyclinic - Neurology", "email": "demo.vivek@example.com", "phone": "+919999998002", "distance": "7 km", "coordinates": {"lat": 28.585678, "lng": 77.074123}},
            {"hospital": "Moolchand Hospital - Neuro Dept", "email": "demo.moolchand@example.com", "phone": "+919999998003", "distance": "8 km", "coordinates": {"lat": 28.578234, "lng": 77.081456}},
            {"hospital": "Manipal Hospital Dwarka", "email": "demo.manipaldwarka@example.com", "phone": "+919999998004", "distance": "9 km", "coordinates": {"lat": 28.570456, "lng": 77.058789}}
        ],
        "South East Delhi": [
            {"hospital": "Moolchand Medcity - Neurology", "email": "demo.moolchandse@example.com", "phone": "+919999999001", "distance": "5 km", "coordinates": {"lat": 28.547234, "lng": 77.248967}},
            {"hospital": "Pushpawati Singhania Hospital", "email": "demo.psri@example.com", "phone": "+919999999002", "distance": "6 km", "coordinates": {"lat": 28.539456, "lng": 77.255123}},
            {"hospital": "Max Smart Hospital Saket", "email": "demo.maxsmart@example.com", "phone": "+919999999003", "distance": "7 km", "coordinates": {"lat": 28.532678, "lng": 77.261456}},
            {"hospital": "Apollo Spectra Hospital Nehru Place", "email": "demo.spectra@example.com", "phone": "+919999999004", "distance": "8 km", "coordinates": {"lat": 28.550234, "lng": 77.246789}}
        ],
        "North East Delhi": [
            {"hospital": "Jag Pravesh Chandra Hospital", "email": "demo.jpc@example.com", "phone": "+919998881001", "distance": "5 km", "coordinates": {"lat": 28.693234, "lng": 77.284567}},
            {"hospital": "Yashoda Super Speciality Hospital", "email": "demo.yashoda@example.com", "phone": "+919998881002", "distance": "6 km", "coordinates": {"lat": 28.686789, "lng": 77.291234}},
            {"hospital": "Shree Hospital - Neurology Unit", "email": "demo.shree@example.com", "phone": "+919998881003", "distance": "7 km", "coordinates": {"lat": 28.679456, "lng": 77.297856}},
            {"hospital": "Metro Hospital Preet Vihar", "email": "demo.metro@example.com", "phone": "+919998881004", "distance": "8 km", "coordinates": {"lat": 28.672123, "lng": 77.303945}}
        ],
        "Shahdara": [
            {"hospital": "Max Super Speciality Hospital Patparganj", "email": "demo.maxshd@example.com", "phone": "+919998882001", "distance": "6 km", "coordinates": {"lat": 28.638234, "lng": 77.307856}},
            {"hospital": "Fortis Hospital Noida Extension", "email": "demo.fortisshd@example.com", "phone": "+919998882002", "distance": "7 km", "coordinates": {"lat": 28.630567, "lng": 77.314123}},
            {"hospital": "Kailash Hospital - Neurology", "email": "demo.kailash@example.com", "phone": "+919998882003", "distance": "8 km", "coordinates": {"lat": 28.623789, "lng": 77.320456}},
            {"hospital": "Shanti Mukand Hospital", "email": "demo.shantimukand@example.com", "phone": "+919998882004", "distance": "9 km", "coordinates": {"lat": 28.616234, "lng": 77.326789}}
        ]
    },

    # ========== MAHARASHTRA (Major Districts) ==========
    "Maharashtra": {
        "Mumbai City": [
            {"hospital": "KEM Hospital - Neurology Department", "email": "demo.kem@example.com", "phone": "+919888881001", "distance": "5 km", "coordinates": {"lat": 19.002474, "lng": 72.841480}},
            {"hospital": "Lilavati Hospital - Neurosciences", "email": "demo.lilavati@example.com", "phone": "+919888881002", "distance": "7 km", "coordinates": {"lat": 19.059600, "lng": 72.829500}},
            {"hospital": "Hinduja Hospital - Neurology", "email": "demo.hinduja@example.com", "phone": "+919888881003", "distance": "10 km", "coordinates": {"lat": 19.052200, "lng": 72.834600}},
            {"hospital": "Bombay Hospital - Neuro Unit", "email": "demo.bombay@example.com", "phone": "+919888881004", "distance": "12 km", "coordinates": {"lat": 18.968234, "lng": 72.826789}}
        ],
        "Mumbai Suburban": [
            {"hospital": "Kokilaben Dhirubhai Ambani Hospital", "email": "demo.kokilaben@example.com", "phone": "+919888882001", "distance": "8 km", "coordinates": {"lat": 19.173456, "lng": 72.836789}},
            {"hospital": "Nanavati Super Speciality Hospital", "email": "demo.nanavati@example.com", "phone": "+919888882002", "distance": "9 km", "coordinates": {"lat": 19.045234, "lng": 72.828967}},
            {"hospital": "Fortis Hospital Mulund", "email": "demo.fortismulund@example.com", "phone": "+919888882003", "distance": "11 km", "coordinates": {"lat": 19.172789, "lng": 72.956123}},
            {"hospital": "Hiranandani Hospital Powai", "email": "demo.hiranandani@example.com", "phone": "+919888882004", "distance": "13 km", "coordinates": {"lat": 19.120456, "lng": 72.907234}}
        ],
        "Pune": [
            {"hospital": "Ruby Hall Clinic - Neurology", "email": "demo.ruby@example.com", "phone": "+919888883001", "distance": "5 km", "coordinates": {"lat": 18.518234, "lng": 73.866789}},
            {"hospital": "Jehangir Hospital - Neuro Department", "email": "demo.jehangir@example.com", "phone": "+919888883002", "distance": "6 km", "coordinates": {"lat": 18.526567, "lng": 73.855123}},
            {"hospital": "Deenanath Mangeshkar Hospital", "email": "demo.deenanath@example.com", "phone": "+919888883003", "distance": "7 km", "coordinates": {"lat": 18.476789, "lng": 73.871456}},
            {"hospital": "Sahyadri Super Speciality Hospital", "email": "demo.sahyadri@example.com", "phone": "+919888883004", "distance": "8 km", "coordinates": {"lat": 18.534234, "lng": 73.844967}}
        ],
        "Thane": [
            {"hospital": "Jupiter Hospital - Neurology", "email": "demo.jupiter@example.com", "phone": "+919888884001", "distance": "6 km", "coordinates": {"lat": 19.184234, "lng": 72.970567}},
            {"hospital": "Bethany Hospital - Neuro Unit", "email": "demo.bethany@example.com", "phone": "+919888884002", "distance": "7 km", "coordinates": {"lat": 19.190789, "lng": 72.963234}},
            {"hospital": "Oscar Hospital Thane", "email": "demo.oscar@example.com", "phone": "+919888884003", "distance": "8 km", "coordinates": {"lat": 19.197456, "lng": 72.956789}},
            {"hospital": "Currae Hospital - Neurology", "email": "demo.currae@example.com", "phone": "+919888884004", "distance": "9 km", "coordinates": {"lat": 19.202123, "lng": 72.978945}}
        ],
        "Nagpur": [
            {"hospital": "AIIMS Nagpur - Neurosciences", "email": "demo.aiimsnagpur@example.com", "phone": "+919888885001", "distance": "5 km", "coordinates": {"lat": 21.145800, "lng": 79.088158}},
            {"hospital": "Wockhardt Hospital Nagpur", "email": "demo.wockhardtnagpur@example.com", "phone": "+919888885002", "distance": "6 km", "coordinates": {"lat": 21.151234, "lng": 79.093456}},
            {"hospital": "Orange City Hospital - Neurology", "email": "demo.orangecity@example.com", "phone": "+919888885003", "distance": "7 km", "coordinates": {"lat": 21.138567, "lng": 79.081234}},
            {"hospital": "Meditrina Hospital - Neuro Dept", "email": "demo.meditrina@example.com", "phone": "+919888885004", "distance": "8 km", "coordinates": {"lat": 21.144789, "lng": 79.076789}}
        ],
        "Nashik": [
            {"hospital": "Wockhardt Hospital Nashik", "email": "demo.wockhardtnashik@example.com", "phone": "+919888886001", "distance": "5 km", "coordinates": {"lat": 19.998234, "lng": 73.791567}},
            {"hospital": "Ashoka Medicover Hospital", "email": "demo.ashoka@example.com", "phone": "+919888886002", "distance": "6 km", "coordinates": {"lat": 20.004789, "lng": 73.784234}},
            {"hospital": "Suyash Hospital - Neurology", "email": "demo.suyash@example.com", "phone": "+919888886003", "distance": "7 km", "coordinates": {"lat": 19.991456, "lng": 73.798789}},
            {"hospital": "Lifeline Hospital Nashik", "email": "demo.lifeline@example.com", "phone": "+919888886004", "distance": "8 km", "coordinates": {"lat": 20.011123, "lng": 73.777945}}
        ]
    },

    # ========== KARNATAKA (Major Districts) ==========
    "Karnataka": {
        "Bangalore Urban": [
            {"hospital": "NIMHANS - Neurosciences Centre", "email": "demo.nimhans@example.com", "phone": "+919777771001", "distance": "6 km", "coordinates": {"lat": 12.943253, "lng": 77.596603}},
            {"hospital": "Manipal Hospital - Neurology", "email": "demo.manipalblr@example.com", "phone": "+919777771002", "distance": "8 km", "coordinates": {"lat": 12.977234, "lng": 77.608456}},
            {"hospital": "Apollo Hospital Bangalore", "email": "demo.apolloblr@example.com", "phone": "+919777771003", "distance": "10 km", "coordinates": {"lat": 12.956789, "lng": 77.638123}},
            {"hospital": "Fortis Hospital Bannerghatta Road", "email": "demo.fortisblr@example.com", "phone": "+919777771004", "distance": "12 km", "coordinates": {"lat": 12.889456, "lng": 77.608967}}
        ],
        "Mysore": [
            {"hospital": "JSS Hospital - Neurology Department", "email": "demo.jss@example.com", "phone": "+919777772001", "distance": "5 km", "coordinates": {"lat": 12.307234, "lng": 76.639567}},
            {"hospital": "Apollo BGS Hospital Mysore", "email": "demo.apollomysore@example.com", "phone": "+919777772002", "distance": "6 km", "coordinates": {"lat": 12.314789, "lng": 76.632234}},
            {"hospital": "Columbia Asia Hospital - Neuro", "email": "demo.columbiamysore@example.com", "phone": "+919777772003", "distance": "7 km", "coordinates": {"lat": 12.299456, "lng": 76.646789}},
            {"hospital": "Vikram Hospital Mysore", "email": "demo.vikrammysore@example.com", "phone": "+919777772004", "distance": "8 km", "coordinates": {"lat": 12.321123, "lng": 76.625945}}
        ],
        "Mangalore": [
            {"hospital": "KMC Hospital Mangalore - Neurology", "email": "demo.kmc@example.com", "phone": "+919777773001", "distance": "5 km", "coordinates": {"lat": 12.917234, "lng": 74.856567}},
            {"hospital": "AJ Hospital - Neuro Department", "email": "demo.ajhosp@example.com", "phone": "+919777773002", "distance": "6 km", "coordinates": {"lat": 12.924789, "lng": 74.849234}},
            {"hospital": "Yenepoya Hospital - Neurology", "email": "demo.yenepoya@example.com", "phone": "+919777773003", "distance": "7 km", "coordinates": {"lat": 12.909456, "lng": 74.863789}},
            {"hospital": "Father Muller Medical College Hospital", "email": "demo.fathermuller@example.com", "phone": "+919777773004", "distance": "8 km", "coordinates": {"lat": 12.931123, "lng": 74.842945}}
        ],
        "Hubli-Dharwad": [
            {"hospital": "SDM Hospital Dharwad - Neurology", "email": "demo.sdm@example.com", "phone": "+919777774001", "distance": "5 km", "coordinates": {"lat": 15.457234, "lng": 75.007567}},
            {"hospital": "KIMS Hubli - Neuro Department", "email": "demo.kimshubli@example.com", "phone": "+919777774002", "distance": "6 km", "coordinates": {"lat": 15.364789, "lng": 75.123234}},
            {"hospital": "Srinivas Hospital - Neurology", "email": "demo.srinivas@example.com", "phone": "+919777774003", "distance": "7 km", "coordinates": {"lat": 15.450456, "lng": 75.014789}},
            {"hospital": "Max Hospital Hubli", "email": "demo.maxhubli@example.com", "phone": "+919777774004", "distance": "8 km", "coordinates": {"lat": 15.371123, "lng": 75.116945}}
        ]
    },

    # ========== WEST BENGAL (Major Districts) ==========
    "West Bengal": {
        "Kolkata": [
            {"hospital": "AMRI Hospital - Neurosciences", "email": "demo.amri@example.com", "phone": "+919666661001", "distance": "5 km", "coordinates": {"lat": 22.533234, "lng": 88.363567}},
            {"hospital": "Apollo Gleneagles Hospital", "email": "demo.apollokol@example.com", "phone": "+919666661002", "distance": "6 km", "coordinates": {"lat": 22.540789, "lng": 88.356234}},
            {"hospital": "Medica Superspecialty Hospital", "email": "demo.medica@example.com", "phone": "+919666661003", "distance": "7 km", "coordinates": {"lat": 22.526456, "lng": 88.370789}},
            {"hospital": "Rabindranath Tagore Hospital", "email": "demo.rthospital@example.com", "phone": "+919666661004", "distance": "8 km", "coordinates": {"lat": 22.547123, "lng": 88.349945}}
        ],
        "Howrah": [
            {"hospital": "Narayana Superspecialty Hospital", "email": "demo.narayanahowrah@example.com", "phone": "+919666662001", "distance": "6 km", "coordinates": {"lat": 22.595234, "lng": 88.266567}},
            {"hospital": "CMRI Hospital Howrah", "email": "demo.cmri@example.com", "phone": "+919666662002", "distance": "7 km", "coordinates": {"lat": 22.602789, "lng": 88.259234}},
            {"hospital": "Horizon Life Line Hospital", "email": "demo.horizon@example.com", "phone": "+919666662003", "distance": "8 km", "coordinates": {"lat": 22.588456, "lng": 88.273789}},
            {"hospital": "Belle Vue Clinic - Neurology", "email": "demo.bellevue@example.com", "phone": "+919666662004", "distance": "9 km", "coordinates": {"lat": 22.609123, "lng": 88.252945}}
        ],
        "Darjeeling": [
            {"hospital": "North Bengal Medical College - Neurology", "email": "demo.nbmc@example.com", "phone": "+919666663001", "distance": "5 km", "coordinates": {"lat": 26.720234, "lng": 88.428567}},
            {"hospital": "Siliguri District Hospital - Neuro", "email": "demo.siliguri@example.com", "phone": "+919666663002", "distance": "6 km", "coordinates": {"lat": 26.727789, "lng": 88.421234}},
            {"hospital": "Neotia Getwel Hospital Siliguri", "email": "demo.neotiasiliguri@example.com", "phone": "+919666663003", "distance": "7 km", "coordinates": {"lat": 26.713456, "lng": 88.435789}},
            {"hospital": "District Hospital Darjeeling", "email": "demo.darjeeling@example.com", "phone": "+919666663004", "distance": "8 km", "coordinates": {"lat": 27.041123, "lng": 88.262945}}
        ],
        "Durgapur": [
            {"hospital": "IQ City Medical College - Neurology", "email": "demo.iqcity@example.com", "phone": "+919666664001", "distance": "5 km", "coordinates": {"lat": 23.548234, "lng": 87.291567}},
            {"hospital": "Durgapur Steel Plant Hospital", "email": "demo.dsph@example.com", "phone": "+919666664002", "distance": "6 km", "coordinates": {"lat": 23.555789, "lng": 87.284234}},
            {"hospital": "AMRI Hospital Durgapur", "email": "demo.amridur@example.com", "phone": "+919666664003", "distance": "7 km", "coordinates": {"lat": 23.541456, "lng": 87.298789}},
            {"hospital": "Mission Hospital Durgapur", "email": "demo.mission@example.com", "phone": "+919666664004", "distance": "8 km", "coordinates": {"lat": 23.562123, "lng": 87.277945}}
        ]
    },

    # ========== TAMIL NADU (Major Districts) ==========
    "Tamil Nadu": {
        "Chennai": [
            {"hospital": "Apollo Hospitals - Neurosciences", "email": "demo.apollochn@example.com", "phone": "+919555551001", "distance": "6 km", "coordinates": {"lat": 13.035234, "lng": 80.248567}},
            {"hospital": "Fortis Malar Hospital - Neurology", "email": "demo.fortischn@example.com", "phone": "+919555551002", "distance": "7 km", "coordinates": {"lat": 13.042789, "lng": 80.241234}},
            {"hospital": "MIOT International - Neuro Dept", "email": "demo.miot@example.com", "phone": "+919555551003", "distance": "8 km", "coordinates": {"lat": 13.028456, "lng": 80.255789}},
            {"hospital": "Kauvery Hospital Chennai", "email": "demo.kauverychn@example.com", "phone": "+919555551004", "distance": "9 km", "coordinates": {"lat": 13.049123, "lng": 80.234945}}
        ],
        "Coimbatore": [
            {"hospital": "PSG Hospitals - Neurology", "email": "demo.psg@example.com", "phone": "+919555552001", "distance": "5 km", "coordinates": {"lat": 11.025234, "lng": 76.965567}},
            {"hospital": "Kovai Medical Center - Neuro", "email": "demo.kmc@example.com", "phone": "+919555552002", "distance": "6 km", "coordinates": {"lat": 11.032789, "lng": 76.958234}},
            {"hospital": "Ganga Hospital - Neurology", "email": "demo.ganga@example.com", "phone": "+919555552003", "distance": "7 km", "coordinates": {"lat": 11.018456, "lng": 76.972789}},
            {"hospital": "Sri Ramakrishna Hospital", "email": "demo.sriramakrishna@example.com", "phone": "+919555552004", "distance": "8 km", "coordinates": {"lat": 11.039123, "lng": 76.951945}}
        ],
        "Madurai": [
            {"hospital": "Meenakshi Mission Hospital - Neurology", "email": "demo.meenakshi@example.com", "phone": "+919555553001", "distance": "5 km", "coordinates": {"lat": 9.925234, "lng": 78.121567}},
            {"hospital": "Apollo Speciality Hospital Madurai", "email": "demo.apollomadurai@example.com", "phone": "+919555553002", "distance": "6 km", "coordinates": {"lat": 9.932789, "lng": 78.114234}},
            {"hospital": "Devadoss Multispecialty Hospital", "email": "demo.devadoss@example.com", "phone": "+919555553003", "distance": "7 km", "coordinates": {"lat": 9.918456, "lng": 78.128789}},
            {"hospital": "Vadamalayan Hospital - Neuro", "email": "demo.vadamalayan@example.com", "phone": "+919555553004", "distance": "8 km", "coordinates": {"lat": 9.939123, "lng": 78.107945}}
        ],
        "Trichy": [
            {"hospital": "Kauvery Hospital Trichy - Neurology", "email": "demo.kauverytrichy@example.com", "phone": "+919555554001", "distance": "5 km", "coordinates": {"lat": 10.805234, "lng": 78.686567}},
            {"hospital": "Apollo Speciality Hospital Trichy", "email": "demo.apollotrichy@example.com", "phone": "+919555554002", "distance": "6 km", "coordinates": {"lat": 10.812789, "lng": 78.679234}},
            {"hospital": "Harshamitra Hospital - Neuro Dept", "email": "demo.harshamitra@example.com", "phone": "+919555554003", "distance": "7 km", "coordinates": {"lat": 10.798456, "lng": 78.693789}},
            {"hospital": "Sri Ramachandra Hospital Trichy", "email": "demo.ramachandratrichy@example.com", "phone": "+919555554004", "distance": "8 km", "coordinates": {"lat": 10.819123, "lng": 78.672945}}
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

def send_emergency_email(hospital_email, hospital_name, patient_location):
    try:
        msg = MIMEMultipart('alternative')
        msg['From'] = GMAIL_SENDER
        msg['To'] = hospital_email
        msg['Subject'] = '🚨 [DEMO] NEURO EMERGENCY - NEUROBUDDYY.AI'
        
        html_body = f"""
        <html><body>
            <h2 style="color: red;">🚨 NEUROLOGICAL EMERGENCY ALERT</h2>
            <p><strong>Hospital:</strong> {hospital_name}</p>
            <p><strong>Location:</strong> {patient_location['area']}, {patient_location['district']}, {patient_location['state']}</p>
            <p><strong>Time:</strong> {datetime.now().strftime('%d %B %Y, %I:%M %p')}</p>
            <p><strong>Developed by:</strong> ZERODAYCODERS</p>
        </body></html>
        """
        
        msg.attach(MIMEText(html_body, 'html'))
        
        with smtplib.SMTP('smtp.gmail.com', 587) as server:
            server.starttls()
            server.login(GMAIL_SENDER, GMAIL_APP_PASSWORD)
            server.send_message(msg)
        
        return {'status': 'success'}
    except Exception as e:
        return {'status': 'failed', 'error': str(e)}

def send_emergency_sms(phone_number, hospital_name, patient_location):
    if not ENABLE_SMS:
        return {'status': 'skipped'}
    try:
        message = f"🚨 DEMO: Patient at {patient_location['area']}, {patient_location['district']}, {patient_location['state']}. Neuro emergency."
        url = "https://www.fast2sms.com/dev/bulkV2"
        payload = {'sender_id': 'FSTSMS', 'message': message, 'route': 'q', 'numbers': phone_number.replace('+91', '').replace('+', ''), 'language': 'english'}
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

    # Resolve linked vitals from store if deviceId + pairingCode were supplied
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

    # ── PRIORITY 1A: Typo-tolerant Emergency Red-Flag Detection (before static/FAQ lookups) ──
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
        if health_context_note and not is_emergency and source != "ai_fallback" and source != "greeting":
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
            "suggestions":      bridge_res.get("did_you_mean", []),
        }
        if neuroscore or vitals:
            payload["health_context"] = {"neuroscore": neuroscore, "vitals": vitals}
        return jsonify(payload)

    # ── PRIORITY 1B: Red-Flag Check on Translated English Text ────────────────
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

    # ── Step 0B: Extract active symptom from history + classify follow-up/personalized queries ──
    history_sym_key, history_sym_phrase = extract_active_symptom_from_history(
        history, _extract_symptom_from_text, extract_medical_keywords
    )
    direct_symptom_key, direct_matched_phrase = _extract_symptom_from_text(text)
    personalized = is_personalized_query(text, neuroscore=neuroscore, vitals=vitals)
    vague_followup = is_vague_followup_query(text, direct_symptom_key or lex_key)
    active_symptom_phrase = history_sym_phrase or (
        (direct_matched_phrase or direct_symptom_key.replace("_", " ")) if direct_symptom_key else None
    )

    # ── Step 0C: Greeting passthrough ───────────────────────────────────────
    if not personalized and not vague_followup:
        if lex_key == "greeting":
            greeting_resp = check_greeting("hello") or "👋 Hello! I am NeuroBuddyy.AI. Please describe your health symptoms or ask a medical question!"
            return _format_reply(greeting_resp, label="Greeting", source="greeting", symptom_key="greeting")

        greeting_resp = check_greeting(text.lower())
        if greeting_resp:
            return _format_reply(greeting_resp, label="Greeting", source="greeting", symptom_key="greeting")

    # ── Step 0D: Route Personalized / Follow-up Queries to Active LLM First ──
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

    # ── Step 0E: Lexicon direct symptom match (single or multi-symptom) ──────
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
            source="phonetic_lexicon",
        )

    # ── Step 1: Synonym -> canonical key lookup ─────────────────────────────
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
            source="knowledge_base",
        )

    # ── Step 1.5: Context-Aware FTS5 + RapidFuzz FAQ Lookup with Strict Threshold ──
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

    # If follow-up or personalized query did not meet FTS5 threshold, respond cleanly with targeted follow-up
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

    # ── Step 2: NLP keyword extraction → try each keyword against synonym map ──
    extracted_kws = extract_medical_keywords(text)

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
                    source="knowledge_base",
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
            source="triage_fallback",
        )

    # ── Step 3: Hybrid Routing Layer (AI Fallback Hook) ─────────────────────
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



# ── End of NLP & Triage Engine ───────────────────────────────────────────

@app.route('/api/get-suggestions', methods=['POST'])
def get_suggestions():
    try:
        user_input = request.json.get('text', '').lower().strip()
        if not questions_database or check_greeting(user_input):
            return jsonify({'suggestions': []})
        
        import difflib
        import re
        
        user_input_lower = user_input
        user_input_clean = re.sub(r'[^\w\s]', '', user_input_lower)
        search_words = user_input_clean.split()
        
        if not search_words:
            return jsonify({'suggestions': []})
            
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
            
        matches = []
        for q_dict in questions_cleaned:
            q_orig = q_dict['orig']
            q_clean = q_dict['clean']
            q_words_set = q_dict['words_set']
            
            if user_input_clean in q_clean:
                matches.append((100.0, q_orig.get('question')))
                continue
                
            common = corrected_words.intersection(q_words_set)
            if common:
                normalized_score = len(common) / len(search_words)
                ratio = difflib.SequenceMatcher(None, user_input_clean, q_clean).ratio()
                matches.append((normalized_score + (ratio * 0.1), q_orig.get('question')))
        
        matches.sort(key=lambda x: x[0], reverse=True)
        top_suggestions = [m[1] for m in matches[:10]]
        
        return jsonify({'suggestions': top_suggestions})
    except Exception:
        return jsonify({'suggestions': []})

@app.route('/api/get-answer', methods=['POST'])
def get_answer():
    import re  # Import here
    try:
        raw_question = request.json.get('question', '').strip()
        forced_lang  = request.json.get('src_lang')

        # ── Language Bridge Translation (Universal Multi-Script -> Plain English) ──
        bridge_res = language_bridge.to_plain_english(raw_question, selected_lang=forced_lang)
        question = bridge_res.get('english_text') or raw_question
        target_lang = forced_lang or (
            "as" if bridge_res.get("detected_mode") in ("axomish", "asm_Beng") else (
                "hi" if bridge_res.get("detected_mode") in ("hinglish", "hin_Deva") else "en"
            )
        )
        
        print("=" * 60)
        print(f"🔍 Question received: '{raw_question}' -> Translated: '{question}' (mode={bridge_res.get('detected_mode')})")
        print(f"📊 Database size: {len(questions_database)} questions")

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
                'symptom_key': sym_key
            })
        
        # Check greeting first
        greeting = check_greeting(question)
        if greeting:
            print("✅ Greeting match found")
            localized_greet = language_bridge.to_target_language(greeting, target_lang=target_lang, symptom_key="greeting")
            return jsonify({'answer': localized_greet, 'english_answer': greeting, 'translation_meta': bridge_res})

        
        # Clean and normalize
        clean_question = question.lower().strip()
        clean_question = re.sub(r'[^\w\s]', '', clean_question)  # Remove punctuation
        
        # ✅ HINGLISH TO ENGLISH PHONETIC MAPPING
        hinglish_map = {
            'tabiyat kharab': 'unwell',
            'sir dard': 'headache',
            'sirdard': 'headache',
            'bukhar': 'fever',
            'khasi': 'cough',
            'khaanasi': 'cough',
            'ulti': 'vomiting',
            'thakawat': 'fatigue',
            'pet dard': 'stomach ache',
            'dard': 'pain',
            'chakkar': 'dizziness'
        }
        for hinglish_term, eng_term in hinglish_map.items():
            if hinglish_term in clean_question:
                clean_question = clean_question.replace(hinglish_term, eng_term)
                
        # If input resolves purely to generic 'unwell', return localized follow-up trigger
        if clean_question.strip() in ['unwell', 'not well', 'sick']:
            return jsonify({
                'error': True,
                'message': 'generic_unwell',
                'suggestions': []
            })
        
        print(f"🧹 Cleaned: '{clean_question}'")
        
        # Try exact match
        for idx, q in enumerate(questions_database):
            db_question = q.get('question', '')
            db_clean = db_question.lower().strip()
            db_clean = re.sub(r'[^\w\s]', '', db_clean)
            
            if db_clean == clean_question:
                print(f"✅ EXACT MATCH at #{idx}: '{db_question}'")
                return jsonify({'answer': q.get('answer', 'Answer not found')})
        
        # Fuzzy matching
        print("⚠️ No exact match, trying fuzzy...")
        import difflib
        user_input_lower = clean_question
        search_words = user_input_lower.split()
        
        corrected_words = set()
        for w in search_words:
            if w in unique_words:
                corrected_words.add(w)
            else:
                best = difflib.get_close_matches(w, unique_words, n=1, cutoff=0.7)
                if best:
                    corrected_words.add(best[0])
                    
        matches = []
        if corrected_words:
            for q_dict in questions_cleaned:
                q_orig = q_dict['orig']
                q_clean = q_dict['clean']
                q_words_set = q_dict['words_set']
                
                if user_input_lower in q_clean:
                    matches.append((100.0, q_orig.get('question')))
                    continue
                    
                common = corrected_words.intersection(q_words_set)
                if common:
                    normalized_score = len(common) / len(search_words)
                    ratio = difflib.SequenceMatcher(None, user_input_lower, q_clean).ratio()
                    final_score = normalized_score + (ratio * 0.1)
                    # ✅ ENFORCE 60% MINIMUM MATCH THRESHOLD
                    if final_score >= 0.6 or ratio >= 0.6:
                        matches.append((final_score, q_orig.get('question')))
                    
        matches.sort(key=lambda x: x[0], reverse=True)
        
        # ✅ DEDUPLICATE SUGGESTIONS
        top_suggestions = []
        seen_suggestions = set()
        for m in matches:
            sug = m[1]
            if sug not in seen_suggestions:
                seen_suggestions.add(sug)
                top_suggestions.append(sug)
                if len(top_suggestions) == 5:
                    break
        
        if top_suggestions:
            return jsonify({
                'error': True,
                'message': 'Your typed words were wrong or unrecognized.',
                'suggestions': top_suggestions
            })
        else:
            # Route to AI fallback adapter for free-form queries not matching local dataset
            ai_result = ai_fallback_adapter.route_query(clean_question)
            return jsonify({
                'answer': ai_result.get('response', ''),
                'source': ai_result.get('source', 'ai_fallback'),
                'is_fallback': True,
                'suggestions': ai_result.get('suggestions', [])
            })
        
        print("❌ NO MATCH FOUND")
        ai_result = ai_fallback_adapter.route_query(clean_question)
        return jsonify({
            'answer': ai_result.get('response', ''),
            'source': ai_result.get('source', 'ai_fallback'),
            'is_fallback': True,
            'suggestions': ai_result.get('suggestions', [])
        })
        
    except Exception as e:
        print(f"❌ ERROR: {str(e)}")
        import traceback
        traceback.print_exc()
        return jsonify({'answer': 'Error processing request'})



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
        state = data.get('state')
        district = data.get('district')
        area = data.get('area')
        
        hospitals = None
        if state in hospitals_database and district in hospitals_database[state]:
            hospitals = hospitals_database[state][district]
            if isinstance(hospitals, dict):
                hospitals = [hospitals]
        
        if not hospitals:
            return jsonify({"success": False, "message": "No hospital found for this location"}), 404

        enriched_hospitals = _enrich_hospitals_from_store(hospitals, district=district or "", state=state or "")
        return jsonify({"success": True, "hospital": enriched_hospitals, "message": "Location saved successfully"})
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

@app.route('/api/vitals', methods=['POST'])
def ingest_vitals():
    payload = request.get_json(silent=True)
    result, status = vitals_store.record_reading(payload)
    return jsonify(result), status


@app.route('/api/vitals/latest', methods=['GET'])
def get_latest_vitals():
    device_id = request.args.get('deviceId')
    pairing_code = request.args.get('pairingCode') or request.headers.get('X-Device-Pairing-Code')
    result, status = vitals_store.get_latest(device_id=device_id, pairing_code=pairing_code)
    return jsonify(result), status


@app.route('/api/vitals/stream', methods=['GET'])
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


@app.route('/api/emergency-alert', methods=['POST'])
@app.route('/api/emergency', methods=['POST'])
def emergency_alert():
    try:
        data = request.json or {}
        location = data.get('location') if isinstance(data.get('location'), dict) else data
        
        state = location.get('state') or data.get('state')
        district = location.get('district') or data.get('district')
        area = location.get('area') or data.get('area')
        requested_hospital = data.get('hospital') or location.get('hospital')
        
        if not state or not district or state not in hospitals_database or district not in hospitals_database[state]:
            return jsonify({
                "success": False,
                "message": f"No hospital records found for '{district or 'Unknown'}', '{state or 'Unknown'}'. Please call emergency services (108 / 112) immediately."
            }), 404
        
        hospitals = hospitals_database[state][district]
        # Match requested hospital if specified, otherwise pick primary
        primary = hospitals[0]
        if requested_hospital:
            for h in hospitals:
                if h.get('hospital', '').lower() == str(requested_hospital).lower():
                    primary = h
                    break
        
        ref_id = f"EMG{random.randint(10000, 99999)}"
        
        email_result = send_emergency_email(primary['email'], primary['hospital'], {'state': state, 'district': district, 'area': area})
        sms_result = send_emergency_sms(primary['phone'], primary['hospital'], {'state': state, 'district': district, 'area': area})
        
        return jsonify({
            "success": True,
            "reference_id": ref_id,
            "hospital_name": primary['hospital'],
            "hospital_phone": primary['phone'],
            "hospital_email": primary['email'],
            "message": "Emergency alert sent successfully",
            "email_status": email_result['status'],
            "sms_status": sms_result['status']
        })
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500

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
def register_doctor():
    """Register new doctor"""
    try:
        data = request.json
        doctors_db = load_doctors()
        
        # Check if email already exists
        for doc in doctors_db['doctors']:
            if doc['email'] == data['email']:
                return jsonify({'success': False, 'message': 'Email already registered'}), 400
        
        # Create new doctor
        new_doctor = {
            'id': str(uuid.uuid4()),
            'name': data['name'],
            'email': data['email'],
            'password': hash_password(data['password']),
            'specialty': data['specialty'],
            'phone': data['phone'],
            'license': data['license'],
            'status': 'available',
            'registered_at': datetime.now().isoformat()
        }
        
        doctors_db['doctors'].append(new_doctor)
        save_doctors(doctors_db)
        
        print(f"✅ New doctor registered: {new_doctor['name']} ({new_doctor['email']})")
        
        return jsonify({
            'success': True,
            'message': 'Registration successful',
            'doctor': {
                'id': new_doctor['id'],
                'name': new_doctor['name'],
                'email': new_doctor['email'],
                'specialty': new_doctor['specialty']
            }
        })
    except Exception as e:
        print(f"❌ Registration error: {str(e)}")
        return jsonify({'success': False, 'message': str(e)}), 500

@app.route('/api/doctor/login', methods=['POST'])
def login_doctor():
    """Login doctor"""
    try:
        data = request.json
        doctors_db = load_doctors()
        
        email = data['email']
        password = hash_password(data['password'])
        
        # Find doctor
        for doc in doctors_db['doctors']:
            if doc['email'] == email and doc['password'] == password:
                print(f"✅ Doctor logged in: {doc['name']} ({doc['email']})")
                return jsonify({
                    'success': True,
                    'message': 'Login successful',
                    'doctor': {
                        'id': doc['id'],
                        'name': doc['name'],
                        'email': doc['email'],
                        'specialty': doc['specialty'],
                        'phone': doc['phone'],
                        'status': doc['status']
                    }
                })
        
        print(f"❌ Login failed for: {email}")
        return jsonify({'success': False, 'message': 'Invalid email or password'}), 401
    except Exception as e:
        print(f"❌ Login error: {str(e)}")
        return jsonify({'success': False, 'message': str(e)}), 500

@app.route('/api/doctor/profile/<doctor_id>', methods=['GET'])
def get_doctor_profile(doctor_id):
    """Get doctor profile"""
    try:
        doctors_db = load_doctors()
        
        for doc in doctors_db['doctors']:
            if doc['id'] == doctor_id:
                doc_copy = doc.copy()
                doc_copy.pop('password')  # Don't send password
                return jsonify({'success': True, 'doctor': doc_copy})
        
        return jsonify({'success': False, 'message': 'Doctor not found'}), 404
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500

@app.route('/api/doctor/status', methods=['POST'])
def update_doctor_status():
    """Update doctor status (available, engaged, offline)"""
    try:
        data = request.json
        doctors_db = load_doctors()
        
        for doc in doctors_db['doctors']:
            if doc['id'] == data['doctor_id']:
                doc['status'] = data['status']
                save_doctors(doctors_db)
                print(f"✅ Status updated: {doc['name']} -> {data['status']}")
                return jsonify({'success': True, 'message': 'Status updated'})
        
        return jsonify({'success': False, 'message': 'Doctor not found'}), 404
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500

@app.route('/api/doctor/list', methods=['GET'])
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
        return jsonify({'success': False, 'message': str(e)}), 500
    
# ========== NEUROSCORE FEATURE ==========

def calculate_neuroscore(responses):
    """
    Calculate NeuroScore (0-100) from user responses
    """
    total_score = 0
    insights = []
    risk_flags = []
    
    # SLEEP SCORE (20 points)
    sleep_hours = float(responses.get('sleep_hours', 7))
    sleep_quality = int(responses.get('sleep_quality', 3))
    sleep_issues = responses.get('sleep_issues', '')
    
    if 7 <= sleep_hours <= 9:
        sleep_score = 12
        insights.append("✅ Optimal sleep duration")
    elif 6 <= sleep_hours < 7 or 9 < sleep_hours <= 10:
        sleep_score = 8
        insights.append("⚠️ Sleep could be improved")
    else:
        sleep_score = 4
        risk_flags.append("Poor sleep")
        insights.append("❌ Inadequate sleep")
    
    sleep_score += (sleep_quality * 1.6)
    if sleep_issues:
        sleep_score -= 2
    
    sleep_score = min(max(sleep_score, 0), 20)
    total_score += sleep_score
    
    # STRESS SCORE (20 points)
    stress_level = int(responses.get('stress_level', 3))
    took_breaks = responses.get('took_breaks', False)
    meditation = responses.get('meditation_done', False)
    
    stress_score = (6 - stress_level) * 3.5
    if took_breaks:
        stress_score += 3
    if meditation:
        stress_score += 2
    if stress_level >= 4:
        risk_flags.append("High stress")
    
    stress_score = min(stress_score, 20)
    total_score += stress_score
    
    # FOCUS SCORE (20 points)
    concentration = int(responses.get('concentration', 3))
    brain_fog = responses.get('brain_fog', False)
    memory_issues = responses.get('memory_issues', False)
    
    focus_score = concentration * 4
    if brain_fog:
        focus_score -= 4
        risk_flags.append("Brain fog")
    if memory_issues:
        focus_score -= 3
    
    focus_score = max(focus_score, 0)
    total_score += focus_score
    
    # LIFESTYLE SCORE (20 points)
    exercised = responses.get('exercised', False)
    exercise_duration = int(responses.get('exercise_duration', 0))
    meals = int(responses.get('meals_count', 2))
    water = int(responses.get('water_intake', 4))
    screen_bed = responses.get('screen_before_bed', False)
    
    lifestyle_score = 0
    if exercised and exercise_duration >= 30:
        lifestyle_score += 7
    elif exercised:
        lifestyle_score += 4
    
    lifestyle_score += min(meals * 2, 6)
    if water >= 8:
        lifestyle_score += 4
    elif water >= 6:
        lifestyle_score += 2
    
    if not screen_bed:
        lifestyle_score += 3
    
    lifestyle_score = min(max(lifestyle_score, 0), 20)
    total_score += lifestyle_score
    
    # MENTAL WELLNESS (20 points)
    mood = int(responses.get('mood_rating', 3))
    social = responses.get('social_interaction', False)
    
    mental_score = mood * 4
    if social:
        mental_score = min(mental_score + 3, 20)
    if mood <= 2:
        risk_flags.append("Low mood")
    
    mental_score = min(mental_score, 20)
    total_score += mental_score
    
    # Determine category
    total_score = round(total_score)
    if total_score >= 85:
        category = "Excellent"
    elif total_score >= 70:
        category = "Good"
    elif total_score >= 55:
        category = "Fair"
    elif total_score >= 40:
        category = "Needs Attention"
    else:
        category = "Critical"
    
    # Generate recommendations
    recommendations = []
    if sleep_score < 12:
        recommendations.append({"area": "Sleep", "tip": "Aim for 7-9 hours of quality sleep"})
    if stress_score < 12:
        recommendations.append({"area": "Stress", "tip": "Practice meditation and take regular breaks"})
    if focus_score < 12:
        recommendations.append({"area": "Focus", "tip": "Try cognitive exercises and stay hydrated"})
    if lifestyle_score < 12:
        recommendations.append({"area": "Lifestyle", "tip": "Exercise 30 min daily, eat well, drink water"})
    if mental_score < 12:
        recommendations.append({"area": "Mental Health", "tip": "Connect with loved ones, seek support if needed"})
    
    return {
        'success': True,
        'total_score': total_score,
        'category': category,
        'breakdown': {
            'sleep': round(sleep_score, 1),
            'stress': round(stress_score, 1),
            'focus': round(focus_score, 1),
            'lifestyle': round(lifestyle_score, 1),
            'mental_wellness': round(mental_score, 1)
        },
        'insights': insights,
        'risk_flags': risk_flags,
        'recommendations': recommendations,
        'timestamp': datetime.now().isoformat()
    }

# Get NeuroScore history
@app.route('/api/neuroscore/history/<user_id>', methods=['GET'])
def get_neuroscore_history(user_id):
    """Get user's NeuroScore history (from Firebase)"""
    try:
        # Note: You'll store these in Firebase Firestore
        # This is a placeholder - implement Firebase query
        return jsonify({
            'success': True,
            'message': 'History retrieved',
            'scores': []  # Fetch from Firebase
        })
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500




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
    app.run()

