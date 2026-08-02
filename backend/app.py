from flask import Flask, request, jsonify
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
from dotenv import load_dotenv

# ========================================
# LOAD ENVIRONMENT VARIABLES
# ========================================
# Reads from backend/.env locally; uses Render Dashboard env vars in production.
load_dotenv()

app = Flask(__name__)
CORS(app)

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

        if not hospitals:
            return jsonify({
                "success": False,
                "message": "No hospital found for this location"
            }), 404

        print(f"\n✅ Location Saved:")
        print(f"   State: {state}")
        print(f"   District: {district}")
        print(f"   Area: {area}")
        print(f"   Total Hospitals: {len(hospitals)}")
        print(f"   Primary Hospital: {hospitals[0]['hospital']}")

        return jsonify({
            "success": True,
            "hospital": hospitals,
            "message": "Location saved successfully"
        })

    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


# ========================================
# EMERGENCY ALERT — RATE LIMITED
# Max 5 requests/minute and 10 requests/hour per IP.
# Prevents SOS spam and DDoS on the emergency endpoint.
# ========================================
@app.route('/api/emergency-alert', methods=['POST'])
@limiter.limit("5 per minute;10 per hour")
def emergency_alert():
    try:
        data     = request.json
        location = data.get('location', {})

        state    = location.get('state')
        district = location.get('district')
        area     = location.get('area')

        print(f"\n{'='*70}")
        print(f"🚨 EMERGENCY ALERT RECEIVED!")
        print(f"{'='*70}")
        print(f"User Location: {area}, {district}, {state}")

        if state not in hospitals_database or district not in hospitals_database[state]:
            return jsonify({
                "success": False,
                "message": f"No hospitals configured for {district}, {state}"
            }), 404

        hospitals        = hospitals_database[state][district]
        primary_hospital = hospitals[0]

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
# LOAD QUESTIONS FROM JSON FILES
# ========================================
def load_greetings():
    try:
        with open('data/greetings.json', 'r', encoding='utf-8') as f:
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
            with open(f'data/{file}', 'r', encoding='utf-8') as f:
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


def check_greeting(user_input):
    user_input_clean = (
        user_input.lower().strip()
        .replace('?', '').replace('!', '').replace('.', '').replace(',', '')
    )
    for greeting in greetings_database:
        for pattern in greeting['patterns']:
            if (user_input_clean == pattern
                    or pattern in user_input_clean
                    or user_input_clean in pattern):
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
        selected_question = (request.json.get('question') or '').strip()

        # ── Greeting check ──────────────────────────────────────────────────
        greeting_response = check_greeting(selected_question)
        if greeting_response:
            logger.info("[Answer] Greeting: %s", selected_question)
            return jsonify({'answer': greeting_response})

        # ── Exact match in DB ───────────────────────────────────────────────
        for q in questions_database:
            if q['question'] == selected_question:
                logger.info("[Answer] Exact match: %s", selected_question)
                return jsonify({'answer': q['answer']})

        # ── NLP EXTRACTION: resolve conversational sentences ────────────────
        extracted_keywords = extract_medical_keywords(selected_question)
        logger.info("[Answer] No exact match. Extracted keywords: %s", extracted_keywords)

        # Graceful fallback: 0 medical keywords detected
        if not extracted_keywords:
            logger.warning("[Answer] Zero medical keywords found for: '%s'", selected_question)
            return jsonify({
                'error': True,
                'message': (
                    "I'm having trouble understanding your symptoms. "
                    "Could you please rephrase? For example: 'What causes fever?' "
                    "or 'I have chest pain and shortness of breath'."
                ),
                'suggestions': []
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
            return jsonify({
                'error': True,
                'message': (
                    f"I couldn't find specific information about '{symptom_label}'. "
                    "Please try asking about neurology, brain health, or other medical conditions."
                ),
                'suggestions': []
            })

    except Exception as e:
        logger.error("[Answer] Error: %s", e, exc_info=True)
        return jsonify({'answer': 'Error processing request', 'error': True, 'message': 'Internal Server Error'})



# ========================================
# HEALTH CHECK
# ========================================
@app.route('/', methods=['GET'])
@app.route('/api/health', methods=['GET'])
def health_check():
    total_patterns = sum(len(g['patterns']) for g in greetings_database)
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
        'triage_fallback': 'Keyword-Severity (built-in, always available)'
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
