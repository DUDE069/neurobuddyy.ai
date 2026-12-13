/**
 * NEUROBUDDYY.AI — Offline-First Local Chatbot, Hash-Sync & Triage Engine
 *
 * Architecture:
 *  - IndexedDB v2 (`neurobuddyy_offline_db`) with 3 stores:
 *      1. `qa_pack`           ('active_pack') -> deduplicated Q&A dataset
 *      2. `meta`              ('pack_meta')   -> SHA-256 version & quota metadata
 *      3. `pending_sync_logs` (autoIncrement) -> offline chat/triage queue flushed on reconnect
 *  - Meta-first SHA-256 synchronization: fetches tiny `offline_pack_meta.json` (<200B)
 *    and only downloads `offline_qa_pack.json` when the SHA-256 hash changes.
 *  - MiniSearch-style inverted index + length-bucketed vocabulary + Hinglish/Axomish
 *    synonym normalization for <30 ms offline autocomplete and Q&A matching.
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory();
  } else {
    root.OfflineEngine = factory();
  }
}(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  const DB_NAME = 'neurobuddyy_offline_db';
  const DB_VERSION = 2;
  const STORE_QA_PACK = 'qa_pack';
  const STORE_META = 'meta';
  const STORE_SYNC_LOGS = 'pending_sync_logs';
  const PACK_KEY = 'active_pack';
  const META_KEY = 'pack_meta';
  const DEFAULT_PACK_URL = '/offline_qa_pack.json';
  const DEFAULT_META_URL = '/offline_pack_meta.json';

  const FILLER_WORDS = new Set([
    'i', 'am', 'im', 'feel', 'feeling', 'having', 'have', 'has', 'had', 'got',
    'getting', 'suffer', 'suffering', 'experiencing', 'noticed', 'notice',
    'seems', 'seem', 'think', 'thought', 'today', 'yesterday', 'lately',
    'recently', 'since', 'for', 'a', 'an', 'the', 'and', 'or', 'but', 'very',
    'really', 'quite', 'bit', 'little', 'some', 'any', 'my', 'me', 'myself',
    'it', 'in', 'on', 'at', 'of', 'with', 'from', 'to', 'is', 'are', 'was',
    'were', 'be', 'been', 'being', 'so', 'too', 'much', 'lot', 'lots',
    'please', 'help', 'can', 'could', 'would', 'should', 'what', 'when',
    'why', 'how', 'who', 'where', 'which', 'do', 'does', 'did', 'will', 'may',
    'about', 'tell', 'explain', 'mean', 'means', 'something', 'anything',
    'hai', 'ho', 'raha', 'rahi', 'rahe', 'gaya', 'gayi', 'mujhe', 'mera', 'meri',
    'mere', 'ase', 'ashey', 'hoise', 'hise', 'korise', 'mor', 'mur', 'moi',
    'nahi', 'nhi', 'nai', 'nohoi', 'nuhua', 'lag', 'lak', 'laga', 'hain',
    'hota', 'hoti', 'kya', 'karu', 'koru', 'karna', 'acha', 'accha', 'achha',
    'theek', 'thik', 'bhal', 'ki', 'bahut', 'bohut', 'thoda', 'kuch', 'aur',
    'aru', 'bhi', 'ka', 'ke', 'ko', 'me', 'mein', 'se', 'par', 'pe', 'ek',
    'ye', 'woh', 'sab', 'rha'
  ]);

  const GREETING_MEDICAL_EXCLUSIONS = new Set([
    'fever', 'headache', 'head', 'pain', 'seizure', 'seizures', 'stroke',
    'bleed', 'bleeding', 'dizziness', 'dizzy', 'chest', 'cough', 'nausea',
    'vomit', 'vomiting', 'emergency', 'migraine', 'epilepsy', 'paralysis',
    'tremor', 'tremors', 'numbness', 'tingling', 'jor', 'bukhar', 'dard',
    'miri', 'mirgi', 'unconscious', 'breathless', 'breathing', 'hurt', 'hurts',
    'tedha', 'chakkar', 'ulti', 'khasi', 'bomi', 'bikh', 'lakwa'
  ]);

  // Phrase-level Hinglish & Axomish -> clinical English normalization
  const HINGLISH_PHRASE_MAP = [
    ['muh tedha ho gaya', 'face drooping stroke'],
    ['muh tedha', 'face drooping stroke'],
    ['chehra latak gaya', 'face drooping stroke'],
    ['chehra tedha', 'face drooping stroke'],
    ['boli ladkhadana', 'slurred speech stroke'],
    ['bolne me dikkat', 'slurred speech stroke'],
    ['haath sunn', 'arm weakness stroke'],
    ['lakwa maar gaya', 'stroke paralysis'],
    ['bukhar hai', 'fever'],
    ['mujhe bukhar hai', 'fever'],
    ['bukhar aa raha hai', 'fever'],
    ['tez bukhar', 'high fever'],
    ['mor jor uthi ase', 'fever'],
    ['mor jor uthise', 'fever'],
    ['jor uthise', 'fever'],
    ['jor ase', 'fever'],
    ['sir dard ho raha hai', 'headache'],
    ['sir dard hai', 'headache'],
    ['sir dard', 'headache'],
    ['sar dard', 'headache'],
    ['mur bikh', 'headache'],
    ['matha bikh', 'headache'],
    ['seene me dard', 'chest pain'],
    ['chhati me dard', 'chest pain'],
    ['bukut bikh', 'chest pain'],
    ['bukur bikh', 'chest pain'],
    ['saas lene me dikkat', 'difficulty breathing'],
    ['saans lene me dikkat', 'difficulty breathing'],
    ['sah lobo pora nai', 'difficulty breathing'],
    ['chakkar aa rahe hai', 'dizziness'],
    ['chakkar aa raha hai', 'dizziness'],
    ['mur ghurise', 'dizziness'],
    ['ulti ho rahi hai', 'vomiting'],
    ['bomi hise', 'vomiting'],
    ['pet me dard', 'abdominal pain'],
    ['petor bikh', 'abdominal pain'],
    ['gale me dard', 'sore throat'],
    ['dingi bikh', 'sore throat'],
    ['khasi ho rahi hai', 'cough'],
    ['kah hise', 'cough'],
    ['jhatkhe aana', 'seizure'],
    ['mirgi ka daura', 'seizure'],
    ['mujhe acha nahi lag raha', 'feeling unwell'],
    ['mujhe acha nhi lak raha hain', 'feeling unwell'],
    ['mujhe acha nhi lag raha', 'feeling unwell'],
    ['acha nahi lag raha', 'feeling unwell'],
    ['acha nhi lak raha', 'feeling unwell'],
    ['tabiyat kharab lag rahi hai', 'feeling unwell'],
    ['tabiyat kharab hai', 'feeling unwell'],
    ['man theek nahi lag raha', 'feeling unwell'],
    ['man thik nahi lag raha', 'feeling unwell'],
    ['mor bhal laga nai', 'feeling unwell'],
    ['gaa bhal laga nai', 'feeling unwell'],
    ['gaa bhal loga nai', 'feeling unwell'],
    ['bhal lagua nai', 'feeling unwell'],
    ['shorir bhal nai', 'feeling unwell']
  ];

  // Token-level Hinglish & Axomish -> clinical English normalization
  const HINGLISH_WORD_MAP = {
    bukhar: 'fever',
    jor: 'fever',
    jur: 'fever',
    jwor: 'fever',
    dard: 'pain',
    bikh: 'pain',
    bish: 'pain',
    sir: 'head',
    sar: 'head',
    matha: 'head',
    muh: 'face',
    chehra: 'face',
    tedha: 'drooping',
    lakwa: 'stroke',
    chakkar: 'dizziness',
    ulti: 'vomiting',
    bomi: 'vomiting',
    khasi: 'cough',
    khansi: 'cough',
    kah: 'cough',
    mirgi: 'seizure',
    miri: 'seizure',
    daura: 'seizure',
    jhatkhe: 'seizure',
    behosh: 'unconscious',
    saans: 'breathing',
    saas: 'breathing',
    khoon: 'bleeding',
    tej: 'bleeding',
    rokto: 'bleeding',
    pet: 'stomach',
    petor: 'stomach',
    seene: 'chest',
    chhati: 'chest',
    buku: 'chest',
    bukut: 'chest',
    gale: 'throat',
    dingi: 'throat'
  };

  const CRITICAL_TRIAGE_RULES = [
    {
      key: 'stroke_sign',
      phrases: [
        'face drooping', 'mouth drooping', 'face twisted', 'arm weakness',
        'arm numb', 'slurred speech', 'cant speak', "can't speak", 'stroke',
        'sudden confusion', 'sudden vision loss', 'muh tedha', 'chehra latak',
        'lakwa'
      ],
      response: '🚨 CRITICAL: The symptoms you described (stroke warning signs like face drooping / muh tedha, arm weakness, or slurred speech) indicate a possible STROKE. Call 108 / 112 immediately. Do not drive and note the exact time symptoms started.'
    },
    {
      key: 'thunderclap_headache',
      phrases: ['worst headache', 'thunderclap headache', 'sudden severe headache'],
      response: '🚨 CRITICAL: A sudden, extremely severe headache ("thunderclap headache") can indicate a brain bleed or aneurysm. Call 108 / 112 right now. Do not wait.'
    },
    {
      key: 'ear_bleeding',
      phrases: ['blood from ear', 'ear bleeding', 'bleeding ear', 'blood in ear'],
      response: '🚨 CRITICAL: Bleeding from the ear after a head injury can indicate a skull fracture or brain trauma. Keep the patient still, do NOT insert anything in the ear, and call 108 / 112 immediately.'
    },
    {
      key: 'head_trauma_bleed',
      phrases: ['bleeding from head', 'head is bleeding', 'head wound', 'head injury', 'severe bleeding', 'heavy bleeding'],
      response: '🚨 CRITICAL: Severe bleeding or head trauma requires immediate emergency care. Apply gentle pressure with a clean cloth, keep the patient still, and call 108 / 112 immediately.'
    },
    {
      key: 'seizure',
      phrases: ['seizure', 'seizures', 'convulsion', 'convulsions', 'shaking uncontrollably', 'miri', 'mirgi', 'jhatkhe aana', 'epileptic fit'],
      response: '🚨 CRITICAL: Seizure detected. Place the person on their side to prevent choking, clear away hard objects, and do NOT put anything in their mouth. Time the seizure and call 108 / 112 immediately if it lasts over 5 minutes or repeats.'
    },
    {
      key: 'loss_of_consciousness',
      phrases: ['unconscious', 'unresponsive', 'passed out', 'fainted', 'loss of consciousness', 'not responding', 'behosh'],
      response: '🚨 CRITICAL: The person is unconscious or unresponsive. Check breathing immediately, place in recovery position if breathing, or start CPR if trained. Call 108 / 112 immediately.'
    },
    {
      key: 'not_breathing',
      phrases: ['not breathing', 'stopped breathing', 'no breath'],
      response: '🚨 CRITICAL: The person is not breathing. Begin CPR immediately if trained (30 chest compressions + 2 rescue breaths) and call 108 / 112 NOW.'
    },
    {
      key: 'chest_pain',
      phrases: ['chest pain', 'chest tightness', 'chest pressure', 'heart attack', 'heart pain', 'seene me dard', 'chhati me dard', 'bukut bikh'],
      response: '🚨 CRITICAL: Chest pain can indicate a heart attack or life-threatening emergency. Have the person sit or lie down comfortably and call 108 / 112 immediately.'
    },
    {
      key: 'breathing_difficulty',
      phrases: ['cant breathe', "can't breathe", 'shortness of breath', 'difficulty breathing', 'breathless', 'throat swelling', 'anaphylaxis', 'saas lene me dikkat', 'saans lene me dikkat', 'sah lobo pora nai'],
      response: '🚨 CRITICAL: Severe difficulty breathing requires immediate care. Sit upright, loosen tight clothing, and call 108 / 112 immediately.'
    }
  ];

  const MODERATE_TRIAGE_RULES = [
    {
      key: 'headache',
      phrases: ['headache', 'head pain', 'head hurts', 'sir dard', 'sar dard', 'mur bikh', 'matha bikh', 'migraine'],
      response: '⚠️ MODERATE: Rest in a quiet, dark room and stay hydrated. If the headache is sudden and extremely severe, or accompanied by fever, stiff neck, confusion, or weakness, seek emergency care immediately.'
    },
    {
      key: 'fever',
      phrases: ['fever', 'high temperature', 'bukhar', 'jor', 'jwor', 'feeling hot'],
      response: '⚠️ MODERATE: Rest and drink plenty of fluids (water or ORS). Monitor temperature closely; if it exceeds 103°F (39.4°C), lasts over 3 days, or comes with confusion, stiff neck, or seizure, see a doctor or seek emergency care immediately.'
    },
    {
      key: 'dizziness',
      phrases: ['dizziness', 'dizzy', 'vertigo', 'spinning', 'chakkar', 'mur ghurise'],
      response: '⚠️ MODERATE: Sit or lie down immediately to prevent a fall and sip water. Seek urgent medical care if dizziness is sudden or paired with chest pain, slurred speech, or one-sided weakness.'
    },
    {
      key: 'vomiting',
      phrases: ['vomiting', 'throwing up', 'ulti', 'bomi', 'nausea', 'nauseous'],
      response: '⚠️ MODERATE: Sip small amounts of water or ORS frequently and avoid heavy solid foods temporarily. Consult a doctor promptly if vomiting contains blood, lasts over 24 hours, or follows a head injury.'
    }
  ];

  const MILD_TRIAGE_RULES = [
    {
      key: 'cold',
      phrases: ['common cold', 'runny nose', 'stuffy nose', 'sneezing', 'mild cold'],
      response: 'ℹ️ MILD: Rest, stay well hydrated, and use saline nasal drops or steam inhalation for relief. Consult a doctor if symptoms worsen or a high fever develops.'
    },
    {
      key: 'cough',
      phrases: ['cough', 'sore throat', 'throat pain', 'khasi', 'khansi', 'kah'],
      response: 'ℹ️ MILD: Stay hydrated, gargle with warm salt water, and breathe steam. Consult a doctor if a cough lasts over 2 weeks, causes breathing difficulty, or brings up blood.'
    },
    {
      key: 'fatigue',
      phrases: ['fatigue', 'tired', 'insomnia', 'sleep problem'],
      response: 'ℹ️ MILD: Prioritize 7–9 hours of sleep, hydration, and balanced nutrition. If fatigue or sleep disruption persists beyond 2 weeks, consult a doctor.'
    },
    {
      key: 'unwell',
      label: 'Symptom Clarification',
      phrases: [
        'not feeling well', 'feeling unwell', 'mujhe acha nahi lag raha',
        'mujhe acha nhi lak raha', 'tabiyat kharab', 'man theek nahi',
        'man thik nahi', 'mor bhal laga nai', 'gaa bhal laga nai',
        'gaa bhal loga nai', 'bhal lagua nai', 'shorir bhal nai'
      ],
      response: "I'm sorry you're not feeling well. Could you tell me what specific symptoms you're having — like fever, headache, dizziness, body ache, or weakness? You can also tap Symptom Check (Loop Triage) for a quick guided check.",
      suggestions: ['Fever', 'Headache', 'Dizziness', 'Weakness', 'Stomach / Nausea']
    }
  ];

  const CRITICAL_LEX_TERMS = new Set(['lakwa', 'stroke', 'seizure', 'mirgi', 'behosh', 'paralysis', 'unconscious']);

  function nowMs() {
    return (typeof performance !== 'undefined' && typeof performance.now === 'function')
      ? performance.now()
      : Date.now();
  }

  function normalizeText(text) {
    return String(text || '')
      .toLowerCase()
      .replace(/['’`]/g, '')
      .replace(/[^\p{L}\p{N}\s]+/gu, ' ')
      .replace(/\s+/g, ' ')
      .trim();
  }

  function tokenize(normalizedText) {
    if (!normalizedText) return [];
    const matches = normalizedText.match(/[a-z0-9]+/g);
    return matches || [];
  }

  function detectOfflineLanguage(text) {
    const raw = String(text || '');
    for (let i = 0; i < raw.length; i++) {
      const cp = raw.charCodeAt(i);
      if (cp >= 0x0980 && cp <= 0x09FF) return 'as';
      if (cp >= 0x0900 && cp <= 0x097F) return 'hi';
    }
    const lower = raw.toLowerCase();
    if (/\b(jor|jwor|jur|lagise|lagiche|mur|mor|bikhai|bikh|bomi|bukut|bukur|sah\s+lobo|tumi|moi|kene|asa|ase|nomoskar)\b/.test(lower)) {
      return 'as';
    }
    if (/\b(mujhe|mujhko|mera|meri|mere|bukhar|bukhaar|dard|sar\s*dard|sir\s*dard|khansi|khasi|chakkar|ulti|saans|saas|hai|hain|ho\s+gaya|tedha|behosh|namaste|madad)\b/.test(lower)) {
      return 'hi';
    }
    return 'en';
  }

  function resolveOfflineLang(forcedLang, rawText) {
    const c = String(forcedLang || '').trim().toLowerCase();
    if (c === 'as' || c === 'as-in' || c === 'asm' || c === 'assamese') return 'as';
    if (c === 'hi' || c === 'hi-in' || c === 'hin' || c === 'hindi') return 'hi';
    if (c === 'en' || c === 'en-in' || c === 'en-us' || c === 'english') return 'en';
    if (rawText) return detectOfflineLanguage(rawText);
    return 'en';
  }

  const OFFLINE_I18N = {
    as: {
      empty: 'অনুগ্ৰহ কৰি আপোনাৰ লক্ষণ বা স্বাস্থ্য সম্পৰ্কীয় প্ৰশ্ন লিখক।',
      greeting: '👋 নমস্কাৰ! মই NeuroBuddyy.AI (অফলাইন মোড)। অনুগ্ৰহ কৰি আপোনাৰ স্বাস্থ্যৰ লক্ষণ বৰ্ণনা কৰক বা প্ৰশ্ন সোধক!',
      partial: 'মই এতিয়া অফলাইন মোডত আছোঁ আৰু তলত উল্লেখিত বিষয়সমূহ সম্পৰ্কীয় বুলি পাইছোঁ। অনুগ্ৰহ কৰি এটা প্ৰশ্ন বাছনি কৰক বা নিৰ্দিষ্ট লক্ষণ লিখক।',
      fallback: 'মই এতিয়া অফলাইন মোডত আছোঁ আৰু স্থানীয় ডাটাবেছত সঠিক উত্তৰ বিচাৰি নাপালোঁ। অনুগ্ৰহ কৰি সহজ শব্দেৰে লিখক (যেনে: fever, headache, seizure) বা জৰুৰী হ’লে Emergency SOS টিপক।',
      kbPrefix: '📶 অফলাইন ক্লিনিকেল তথ্য (মূল ইংৰাজী উত্তৰ):\n\n',
      triageCriticalHeader: '🚨 জৰুৰীকালীন (অফলাইন মোড): তলত দিয়া লক্ষণসমূহ অতি জৰুৰী হ’ব পাৰে। অনুগ্ৰহ কৰি তৎক্ষণাত 108 / 112-ত ফোন কৰক।\n\n',
      triageModerateHeader: '⚠️ সতৰ্কতা (অফলাইন মোড): বিশ্ৰাম লওক, পৰ্যাপ্ত পানী খাওক আৰু লক্ষণ বাঢ়িলে চিকিৎসকক দেখুৱাওক।\n\n',
      triageMildHeader: 'ℹ️ সাধাৰণ পৰামৰ্শ (অফলাইন মোড): বিশ্ৰাম লওক আৰু পৰ্যাপ্ত তৰল পদাৰ্থ খাওক।\n\n'
    },
    hi: {
      empty: 'कृपया अपने लक्षण या स्वास्थ्य से जुड़ा प्रश्न लिखें।',
      greeting: '👋 नमस्ते! मैं NeuroBuddyy.AI हूँ (ऑफ़लाइन मोड)। कृपया अपने स्वास्थ्य लक्षण बताएँ या कोई चिकित्सा प्रश्न पूछें!',
      partial: 'मैं अभी ऑफ़लाइन मोड में हूँ और नीचे दिए गए संबंधित विषय मिले हैं। कृपया किसी सुझाव पर टैप करें या अपने लक्षण लिखें।',
      fallback: 'मैं अभी ऑफ़लाइन मोड में हूँ और स्थानीय पैक में सटीक मिलान नहीं मिला। कृपया सरल शब्दों में लिखें (जैसे: migraine, fever, seizure) या आपात स्थिति में Emergency SOS दबाएँ।',
      kbPrefix: '📶 ऑफ़लाइन स्वास्थ्य जानकारी (मूल अंग्रेज़ी उत्तर):\n\n',
      triageCriticalHeader: '🚨 आपातकालीन चेतावनी (ऑफ़लाइन मोड): बताए गए लक्षण गंभीर हो सकते हैं। कृपया तुरंत 108 / 112 पर कॉल करें।\n\n',
      triageModerateHeader: '⚠️ मध्यम सतर्कता (ऑफ़लाइन मोड): आराम करें, पर्याप्त पानी/ORS पिएं और लक्षण बढ़ने पर डॉक्टर से मिलें।\n\n',
      triageMildHeader: 'ℹ️ सामान्य सलाह (ऑफ़लाइन मोड): आराम करें, तरल पदार्थ लें और स्वास्थ्य पर ध्यान दें।\n\n'
    }
  };

  function translateHinglishQuery(rawText) {
    const rawStr = String(rawText || '');
    const rawNorm = normalizeText(rawStr);
    if (!rawNorm) {
      return { normalized: '', translated: '', mapped: false };
    }

    const unicodeReplacements = [
      ['জ্বৰ', 'fever'], ['মূৰৰ বিষ', 'headache'], ['মূৰ বিষ', 'headache'], ['মূৰ ঘূৰোৱা', 'dizziness'],
      ['বমি', 'vomiting'], ['বুকুৰ বিষ', 'chest pain'], ['উশাহ', 'breathing'], ['খিঁচুনি', 'seizure'],
      ['অজ্ঞান', 'unconscious'], ['দুৰ্বলতা', 'weakness'],
      ['बुखार', 'fever'], ['सिर दर्द', 'headache'], ['सिरदर्द', 'headache'], ['चक्कर', 'dizziness'],
      ['उल्टी', 'vomiting'], ['सीने में दर्द', 'chest pain'], ['सांस', 'breathing'], ['दौरा', 'seizure'],
      ['बेहोश', 'unconscious'], ['कमजोरी', 'weakness']
    ];
    let working = rawNorm;
    let mapped = false;
    for (let u = 0; u < unicodeReplacements.length; u++) {
      if (rawStr.includes(unicodeReplacements[u][0])) {
        working += ' ' + unicodeReplacements[u][1];
        mapped = true;
      }
    }

    for (let i = 0; i < HINGLISH_PHRASE_MAP.length; i++) {
      const phrase = HINGLISH_PHRASE_MAP[i][0];
      const replacement = HINGLISH_PHRASE_MAP[i][1];
      if (working.includes(phrase)) {
        working = working.split(phrase).join(' ' + replacement + ' ');
        mapped = true;
      }
    }

    const tokens = tokenize(working);
    const outTokens = [];
    for (let i = 0; i < tokens.length; i++) {
      const tok = tokens[i];
      if (Object.prototype.hasOwnProperty.call(HINGLISH_WORD_MAP, tok)) {
        outTokens.push(HINGLISH_WORD_MAP[tok]);
        mapped = true;
      } else {
        outTokens.push(tok);
      }
    }

    const translated = outTokens.join(' ').replace(/\s+/g, ' ').trim();
    return { normalized: rawNorm, translated: translated || rawNorm, mapped };
  }

  function boundedLevenshtein(a, b, maxDist) {
    const lenA = a.length;
    const lenB = b.length;
    if (a === b) return 0;
    if (Math.abs(lenA - lenB) > maxDist) return maxDist + 1;
    if (lenA === 0) return lenB;
    if (lenB === 0) return lenA;

    const prev = new Array(lenB + 1);
    const curr = new Array(lenB + 1);
    for (let j = 0; j <= lenB; j++) prev[j] = j;

    for (let i = 1; i <= lenA; i++) {
      curr[0] = i;
      let rowMin = curr[0];
      const ca = a.charCodeAt(i - 1);
      for (let j = 1; j <= lenB; j++) {
        const cost = ca === b.charCodeAt(j - 1) ? 0 : 1;
        const val = Math.min(
          prev[j] + 1,
          curr[j - 1] + 1,
          prev[j - 1] + cost
        );
        curr[j] = val;
        if (val < rowMin) rowMin = val;
      }
      if (rowMin > maxDist) return maxDist + 1;
      for (let j = 0; j <= lenB; j++) prev[j] = curr[j];
    }
    return prev[lenB];
  }

  function diceBigramSimilarity(a, b) {
    if (a === b) return 1.0;
    if (!a || !b || a.length < 2 || b.length < 2) return 0;
    const bigramsA = new Map();
    for (let i = 0; i < a.length - 1; i++) {
      const bg = a.slice(i, i + 2);
      bigramsA.set(bg, (bigramsA.get(bg) || 0) + 1);
    }
    let overlap = 0;
    const lenB = b.length - 1;
    for (let i = 0; i < lenB; i++) {
      const bg = b.slice(i, i + 2);
      const count = bigramsA.get(bg) || 0;
      if (count > 0) {
        overlap++;
        bigramsA.set(bg, count - 1);
      }
    }
    return (2 * overlap) / ((a.length - 1) + lenB);
  }

  function escapeRegExp(str) {
    return str.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  }

  // ── IndexedDB v2 Helpers (atomic transactions + private-mode resilience) ──
  function openDatabase() {
    return new Promise((resolve, reject) => {
      if (typeof indexedDB === 'undefined') {
        reject(new Error('IndexedDB unavailable'));
        return;
      }
      let req;
      try {
        req = indexedDB.open(DB_NAME, DB_VERSION);
      } catch (err) {
        reject(err);
        return;
      }
      req.onupgradeneeded = function (ev) {
        const db = ev.target.result;
        if (!db.objectStoreNames.contains(STORE_QA_PACK)) {
          db.createObjectStore(STORE_QA_PACK);
        }
        if (!db.objectStoreNames.contains(STORE_META)) {
          db.createObjectStore(STORE_META);
        }
        if (!db.objectStoreNames.contains(STORE_SYNC_LOGS)) {
          db.createObjectStore(STORE_SYNC_LOGS, { keyPath: 'id', autoIncrement: true });
        }
      };
      req.onsuccess = function (ev) {
        resolve(ev.target.result);
      };
      req.onerror = function () {
        reject(req.error || new Error('Failed to open IndexedDB'));
      };
    });
  }

  async function checkStorageQuota() {
    try {
      if (typeof navigator !== 'undefined' && navigator.storage && typeof navigator.storage.estimate === 'function') {
        const est = await navigator.storage.estimate();
        const quota = typeof est.quota === 'number' ? est.quota : null;
        const usage = typeof est.usage === 'number' ? est.usage : null;
        const available = (quota !== null && usage !== null) ? Math.max(0, quota - usage) : null;
        return { supported: true, quota, usage, available };
      }
    } catch (_) {}
    return { supported: false, quota: null, usage: null, available: null };
  }

  async function idbReadState() {
    let db = null;
    try {
      db = await openDatabase();
      const storeNames = [STORE_QA_PACK, STORE_META].filter(n => db.objectStoreNames.contains(n));
      if (storeNames.length === 0) return { pack: null, meta: null };
      return await new Promise((resolve) => {
        const tx = db.transaction(storeNames, 'readonly');
        let pack = null;
        let meta = null;
        if (db.objectStoreNames.contains(STORE_QA_PACK)) {
          const pReq = tx.objectStore(STORE_QA_PACK).get(PACK_KEY);
          pReq.onsuccess = () => { pack = pReq.result || null; };
        }
        if (db.objectStoreNames.contains(STORE_META)) {
          const mReq = tx.objectStore(STORE_META).get(META_KEY);
          mReq.onsuccess = () => { meta = mReq.result || null; };
        }
        tx.oncomplete = () => resolve({ pack, meta });
        tx.onerror = () => resolve({ pack: null, meta: null });
        tx.onabort = () => resolve({ pack: null, meta: null });
      });
    } catch (_) {
      return { pack: null, meta: null };
    } finally {
      if (db) {
        try { db.close(); } catch (_) {}
      }
    }
  }

  async function idbWritePackAndMeta(pack, meta) {
    let db = null;
    try {
      const quotaInfo = await checkStorageQuota();
      if (quotaInfo.available !== null && quotaInfo.available < 2 * 1024 * 1024) {
        console.warn('[OfflineEngine] Low storage quota (<2MB available); keeping in-memory pack only.');
        return false;
      }
      db = await openDatabase();
      const stores = [STORE_QA_PACK, STORE_META].filter(n => db.objectStoreNames.contains(n));
      if (stores.length === 0) return false;
      return await new Promise((resolve) => {
        const tx = db.transaction(stores, 'readwrite');
        if (db.objectStoreNames.contains(STORE_QA_PACK)) {
          tx.objectStore(STORE_QA_PACK).put({
            version: pack.version,
            answers: pack.answers,
            questions: pack.questions,
            greetings: pack.greetings || [],
            cachedAt: new Date().toISOString()
          }, PACK_KEY);
        }
        if (db.objectStoreNames.contains(STORE_META)) {
          tx.objectStore(STORE_META).put({
            version: meta.version,
            count: meta.count || pack.questions.length,
            updated_at: meta.updated_at || new Date().toISOString(),
            synced_at: new Date().toISOString(),
            quota_estimate: quotaInfo
          }, META_KEY);
        }
        tx.oncomplete = () => resolve(true);
        tx.onerror = () => resolve(false);
        tx.onabort = () => resolve(false);
      });
    } catch (_) {
      return false;
    } finally {
      if (db) {
        try { db.close(); } catch (_) {}
      }
    }
  }

  async function idbAddSyncLog(entry) {
    let db = null;
    try {
      db = await openDatabase();
      if (!db.objectStoreNames.contains(STORE_SYNC_LOGS)) return null;
      return await new Promise((resolve) => {
        const tx = db.transaction(STORE_SYNC_LOGS, 'readwrite');
        const req = tx.objectStore(STORE_SYNC_LOGS).add(entry);
        let insertedId = null;
        req.onsuccess = () => { insertedId = req.result; };
        tx.oncomplete = () => resolve(insertedId);
        tx.onerror = () => resolve(null);
      });
    } catch (_) {
      return null;
    } finally {
      if (db) {
        try { db.close(); } catch (_) {}
      }
    }
  }

  async function idbGetAllSyncLogs() {
    let db = null;
    try {
      db = await openDatabase();
      if (!db.objectStoreNames.contains(STORE_SYNC_LOGS)) return [];
      return await new Promise((resolve) => {
        const tx = db.transaction(STORE_SYNC_LOGS, 'readonly');
        const req = tx.objectStore(STORE_SYNC_LOGS).getAll();
        req.onsuccess = () => resolve(Array.isArray(req.result) ? req.result : []);
        tx.onerror = () => resolve([]);
      });
    } catch (_) {
      return [];
    } finally {
      if (db) {
        try { db.close(); } catch (_) {}
      }
    }
  }

  async function idbClearSyncedLogs(ids) {
    if (!ids || ids.length === 0) return true;
    let db = null;
    try {
      db = await openDatabase();
      if (!db.objectStoreNames.contains(STORE_SYNC_LOGS)) return true;
      return await new Promise((resolve) => {
        const tx = db.transaction(STORE_SYNC_LOGS, 'readwrite');
        const store = tx.objectStore(STORE_SYNC_LOGS);
        for (let i = 0; i < ids.length; i++) {
          store.delete(ids[i]);
        }
        tx.oncomplete = () => resolve(true);
        tx.onerror = () => resolve(false);
      });
    } catch (_) {
      return false;
    } finally {
      if (db) {
        try { db.close(); } catch (_) {}
      }
    }
  }

  function createEngine() {
    let _pack = null;
    let _meta = null;
    let _ready = false;
    let _initPromise = null;
    let _memorySyncQueue = [];

    // MiniSearch-style inverted index structures
    let _qNorms = [];
    let _qTokenSets = [];
    let _tokenPostings = new Map();
    let _vocabSet = new Set();
    let _vocabByLen = new Map();
    let _docFreq = new Map();
    let _exactMap = new Map();

    function _isValidPack(pack) {
      return Boolean(
        pack &&
        typeof pack === 'object' &&
        Array.isArray(pack.answers) &&
        Array.isArray(pack.questions)
      );
    }

    function _indexChunk(pack, startIdx, endIdx) {
      for (let i = startIdx; i < endIdx; i++) {
        const item = pack.questions[i];
        const qText = Array.isArray(item) ? String(item[0] || '') : String(item.question || '');
        const norm = normalizeText(qText);
        _qNorms[i] = norm;
        if (norm && !_exactMap.has(norm)) {
          _exactMap.set(norm, i);
        }

        const tokens = tokenize(norm);
        const tSet = new Set(tokens);
        _qTokenSets[i] = tSet;

        tSet.forEach((tok) => {
          let list = _tokenPostings.get(tok);
          if (!list) {
            list = [];
            _tokenPostings.set(tok, list);
          }
          list.push(i);
          _docFreq.set(tok, (_docFreq.get(tok) || 0) + 1);

          if (!_vocabSet.has(tok)) {
            _vocabSet.add(tok);
            let bucket = _vocabByLen.get(tok.length);
            if (!bucket) {
              bucket = [];
              _vocabByLen.set(tok.length, bucket);
            }
            bucket.push(tok);
          }
        });
      }
    }

    function _resetIndexStructures(total) {
      _qNorms = new Array(total);
      _qTokenSets = new Array(total);
      _tokenPostings = new Map();
      _vocabSet = new Set();
      _vocabByLen = new Map();
      _docFreq = new Map();
      _exactMap = new Map();
    }

    function _buildIndex(pack) {
      if (!_isValidPack(pack)) {
        throw new Error('Invalid offline QA pack structure');
      }
      _pack = pack;
      _meta = {
        version: pack.version || '',
        count: pack.questions.length,
        updated_at: new Date().toISOString()
      };
      const total = pack.questions.length;
      _resetIndexStructures(total);
      _indexChunk(pack, 0, total);
      _ready = true;
    }

    async function _buildIndexChunked(pack) {
      if (!_isValidPack(pack)) {
        throw new Error('Invalid offline QA pack structure');
      }
      _pack = pack;
      _meta = {
        version: pack.version || '',
        count: pack.questions.length,
        updated_at: new Date().toISOString()
      };
      const total = pack.questions.length;
      _resetIndexStructures(total);

      const CHUNK_SIZE = 4000;
      for (let start = 0; start < total; start += CHUNK_SIZE) {
        const end = Math.min(total, start + CHUNK_SIZE);
        _indexChunk(pack, start, end);
        if (end < total) {
          await new Promise(resolve => setTimeout(resolve, 0));
        }
      }
      _ready = true;
    }

    function _expandQueryToken(word, allowPrefix) {
      if (!word) return [];
      const isFiller = FILLER_WORDS.has(word);
      if (_vocabSet.has(word)) {
        const out = [{ token: word, weight: 1.0, exact: true }];
        if (!isFiller && allowPrefix && word.length >= 3) {
          for (let len = word.length + 1; len <= word.length + 6; len++) {
            const bucket = _vocabByLen.get(len);
            if (!bucket) continue;
            for (let k = 0; k < bucket.length; k++) {
              const cand = bucket[k];
              if (word.length <= 3 && CRITICAL_LEX_TERMS.has(cand)) continue;
              if (cand.startsWith(word)) {
                out.push({ token: cand, weight: 0.72, exact: false });
                if (out.length >= 6) break;
              }
            }
            if (out.length >= 6) break;
          }
        }
        return out;
      }

      if (isFiller) return [];

      const matches = [];
      if (allowPrefix && word.length >= 3) {
        for (let len = word.length + 1; len <= word.length + 8; len++) {
          const bucket = _vocabByLen.get(len);
          if (!bucket) continue;
          for (let k = 0; k < bucket.length; k++) {
            const cand = bucket[k];
            if (word.length <= 3 && CRITICAL_LEX_TERMS.has(cand)) continue;
            if (cand.startsWith(word)) {
              matches.push({ token: cand, weight: 0.84, exact: false });
              if (matches.length >= 6) break;
            }
          }
          if (matches.length >= 6) break;
        }
      }

      // Never allow edit-distance 2 on short tokens (< 5 chars), and never fuzzy-correct tokens < 4 chars
      if (word.length >= 4) {
        const maxDist = word.length < 5 ? 1 : 2;
        const minLen = Math.max(3, word.length - maxDist);
        const maxLen = word.length + maxDist;
        let bestCand = null;
        let bestSim = 0;

        for (let len = minLen; len <= maxLen; len++) {
          const bucket = _vocabByLen.get(len);
          if (!bucket) continue;
          for (let k = 0; k < bucket.length; k++) {
            const cand = bucket[k];
            if (FILLER_WORDS.has(cand)) continue;
            if (word.length < 5 && CRITICAL_LEX_TERMS.has(cand) && word.slice(0, 2) !== cand.slice(0, 2)) continue;
            const dist = boundedLevenshtein(word, cand, maxDist);
            if (dist <= maxDist && !(dist >= 2 && (word.length < 5 || cand.length < 5))) {
              const sim = 1 - dist / Math.max(word.length, cand.length);
              if (sim >= 0.65 && (sim > bestSim || (sim === bestSim && (_docFreq.get(cand) || 0) > (_docFreq.get(bestCand) || 0)))) {
                bestSim = sim;
                bestCand = cand;
              }
            }
          }
        }
        if (bestCand) {
          matches.push({ token: bestCand, weight: 0.78 * bestSim, exact: false });
        }
      }

      const byTok = new Map();
      for (let i = 0; i < matches.length; i++) {
        const m = matches[i];
        const prev = byTok.get(m.token);
        if (!prev || m.weight > prev.weight) {
          byTok.set(m.token, m);
        }
      }
      return Array.from(byTok.values());
    }

    function checkGreeting(rawInput) {
      const cleaned = String(rawInput || '')
        .toLowerCase()
        .trim()
        .replace(/[?!.,'"]/g, ' ')
        .replace(/\s+/g, ' ')
        .trim();
      if (!cleaned) return null;

      const words = tokenize(cleaned);
      if (words.length === 0 || words.length > 5) return null;
      for (let i = 0; i < words.length; i++) {
        if (GREETING_MEDICAL_EXCLUSIONS.has(words[i])) return null;
      }

      const groups = (_pack && Array.isArray(_pack.greetings)) ? _pack.greetings : [];
      for (let g = 0; g < groups.length; g++) {
        const entry = groups[g];
        const patterns = Array.isArray(entry) ? entry[0] : entry.patterns;
        const response = Array.isArray(entry) ? entry[1] : entry.response;
        if (!Array.isArray(patterns) || !response) continue;

        for (let p = 0; p < patterns.length; p++) {
          const pat = String(patterns[p] || '').toLowerCase().trim();
          if (!pat) continue;
          if (cleaned === pat) return response;
          if (pat.length >= 2 && cleaned.length <= pat.length + 12) {
            const rx = new RegExp('(?:^|\\s)' + escapeRegExp(pat) + '(?:\\s|$)');
            if (rx.test(cleaned)) return response;
          }
        }
      }

      if (/^(hi|hello|hey|hii|hlo|namaste|namaskar|good morning|good afternoon|good evening)$/.test(cleaned)) {
        return "👋 Hello! I'm NeuroBuddyy.AI (Offline Mode). Please describe your symptoms or ask a neurological health question!";
      }
      return null;
    }

    function detectTriage(rawInput) {
      const lower = String(rawInput || '').toLowerCase();
      const norm = normalizeText(rawInput);
      const hinglish = translateHinglishQuery(rawInput).translated;

      for (let i = 0; i < CRITICAL_TRIAGE_RULES.length; i++) {
        const rule = CRITICAL_TRIAGE_RULES[i];
        for (let p = 0; p < rule.phrases.length; p++) {
          const phrase = rule.phrases[p];
          if (lower.includes(phrase) || norm.includes(phrase) || hinglish.includes(phrase)) {
            return {
              triage_level: 'critical',
              is_emergency: true,
              label: 'Critical / Emergency',
              symptom_key: rule.key,
              matched_phrase: phrase,
              response: rule.response
            };
          }
        }
      }

      for (let i = 0; i < MODERATE_TRIAGE_RULES.length; i++) {
        const rule = MODERATE_TRIAGE_RULES[i];
        for (let p = 0; p < rule.phrases.length; p++) {
          const phrase = rule.phrases[p];
          if (lower.includes(phrase) || norm.includes(phrase) || hinglish.includes(phrase)) {
            return {
              triage_level: 'moderate',
              is_emergency: false,
              label: 'Consult a Doctor',
              symptom_key: rule.key,
              matched_phrase: phrase,
              response: rule.response
            };
          }
        }
      }

      for (let i = 0; i < MILD_TRIAGE_RULES.length; i++) {
        const rule = MILD_TRIAGE_RULES[i];
        for (let p = 0; p < rule.phrases.length; p++) {
          const phrase = rule.phrases[p];
          if (lower.includes(phrase) || norm.includes(phrase) || hinglish.includes(phrase)) {
            return {
              triage_level: 'mild',
              is_emergency: false,
              label: rule.label || 'Minor / Self-Care',
              symptom_key: rule.key,
              matched_phrase: phrase,
              response: rule.response,
              suggestions: rule.suggestions || []
            };
          }
        }
      }

      return null;
    }

    function _searchQuestions(rawQuery, limit, options) {
      if (!_ready || !_pack) return [];
      const maxResults = Math.max(1, limit || 10);
      const allowPrefix = Boolean(options && options.allowPrefix);
      const queryInfo = translateHinglishQuery(rawQuery);
      const queryNorm = queryInfo.translated;
      if (!queryNorm) return [];

      const allTokens = tokenize(queryNorm);
      if (allTokens.length === 0) return [];

      const exactIdx = _exactMap.get(queryInfo.normalized) ?? _exactMap.get(queryNorm);
      const filteredTokens = allTokens.filter(t => !FILLER_WORDS.has(t));
      if (filteredTokens.length === 0 && exactIdx === undefined && !queryInfo.mapped) {
        return [];
      }
      const searchTokens = filteredTokens.length > 0 ? filteredTokens : allTokens;
      const contentStr = searchTokens.join(' ');
      const totalDocs = Math.max(_pack.questions.length, 1);

      const candidateAccum = new Map();

      let idfTotal = 0;
      for (let i = 0; i < searchTokens.length; i++) {
        const tok = searchTokens[i];
        const expanded = _expandQueryToken(tok, allowPrefix);
        const baseDf = _docFreq.get(tok) || (expanded[0] ? (_docFreq.get(expanded[0].token) || 1) : 1);
        const slotIdf = Math.log(1 + totalDocs / (1 + baseDf));
        idfTotal += slotIdf;

        if (expanded.length === 0) continue;

        const slotBest = new Map();
        const slotExact = new Map();
        for (let e = 0; e < expanded.length; e++) {
          const exp = expanded[e];
          const postings = _tokenPostings.get(exp.token);
          if (!postings) continue;
          for (let p = 0; p < postings.length; p++) {
            const qIdx = postings[p];
            const prevW = slotBest.get(qIdx) || 0;
            if (exp.weight > prevW) {
              slotBest.set(qIdx, exp.weight);
            }
            if (exp.exact && !FILLER_WORDS.has(exp.token)) {
              slotExact.set(qIdx, true);
            }
          }
        }

        slotBest.forEach((w, qIdx) => {
          let acc = candidateAccum.get(qIdx);
          if (!acc) {
            acc = { weightedHits: 0, idfMatched: 0, exactHits: 0 };
            candidateAccum.set(qIdx, acc);
          }
          acc.weightedHits += w;
          acc.idfMatched += w * slotIdf;
          if (slotExact.get(qIdx)) acc.exactHits += 1;
        });
      }

      if (exactIdx !== undefined && !candidateAccum.has(exactIdx)) {
        candidateAccum.set(exactIdx, { weightedHits: searchTokens.length, idfMatched: idfTotal, exactHits: searchTokens.length });
      }

      const scored = [];
      candidateAccum.forEach((acc, qIdx) => {
        const qNorm = _qNorms[qIdx];
        const qTokCount = Math.max(_qTokenSets[qIdx].size, 1);
        const queryCoverage = acc.weightedHits / searchTokens.length;
        const idfCoverage = idfTotal > 0 ? (acc.idfMatched / idfTotal) : queryCoverage;
        const jaccard = acc.weightedHits / (searchTokens.length + qTokCount - Math.min(acc.weightedHits, qTokCount));
        const dice = diceBigramSimilarity(contentStr, qNorm);

        let score = (idfCoverage * 0.55) + (queryCoverage * 0.30) + (jaccard * 0.10) + (dice * 0.15);

        if (qNorm === queryInfo.normalized || qNorm === queryNorm) {
          score += 100.0;
        } else if (contentStr.length >= 4 && qNorm.includes(contentStr)) {
          score += 1.5 + (contentStr.length / Math.max(qNorm.length, 1)) * 0.25;
        } else if (queryNorm.length >= 4 && qNorm.includes(queryNorm)) {
          score += 1.8;
        }

        const rawItem = _pack.questions[qIdx];
        const questionText = rawItem[0];
        const answerIdx = rawItem[1];
        const category = rawItem[2] || '';
        const ansText = _pack.answers[answerIdx] || '';
        const catLower = category.toLowerCase();
        const ansLower = ansText.toLowerCase();
        const isHighSeverity = catLower.includes('stroke') || catLower.includes('seizure') || ansLower.includes('108') || ansLower.includes('transient ischemic');
        scored.push({
          qIdx,
          question: questionText,
          answer: ansText,
          category,
          score,
          coverage: queryCoverage,
          exactHits: acc.exactHits || 0,
          isHighSeverity
        });
      });

      scored.sort((a, b) => b.score - a.score);

      const seenQuestions = new Set();
      const results = [];
      for (let i = 0; i < scored.length; i++) {
        const entry = scored[i];
        const key = entry.question.toLowerCase();
        if (seenQuestions.has(key)) continue;
        seenQuestions.add(key);
        results.push(entry);
        if (results.length >= maxResults) break;
      }
      return results;
    }

    async function init(options) {
      if (_initPromise) return _initPromise;
      const opts = options || {};
      const packUrl = opts.packUrl || DEFAULT_PACK_URL;
      const metaUrl = opts.metaUrl || DEFAULT_META_URL;

      _initPromise = (async () => {
        let cachedPack = null;
        let cachedMeta = null;

        if (!opts.skipIndexedDB) {
          const state = await idbReadState();
          cachedPack = state.pack;
          cachedMeta = state.meta;
          if (_isValidPack(cachedPack)) {
            await _buildIndexChunked(cachedPack);
            if (cachedMeta) _meta = cachedMeta;
          }
        }

        const isOnline = typeof navigator === 'undefined' ? true : navigator.onLine !== false;
        if ((isOnline || !cachedPack || opts.forceRefresh) && typeof fetch === 'function') {
          try {
            let remoteMeta = null;
            if (metaUrl) {
              try {
                const metaResp = await fetch(metaUrl, { cache: 'no-cache' });
                if (metaResp && metaResp.ok) {
                  remoteMeta = await metaResp.json();
                }
              } catch (_) {
                // Fall back to full pack fetch if meta is unreachable
              }
            }

            const currentVersion = (cachedMeta && cachedMeta.version) || (cachedPack && cachedPack.version) || null;
            const needsDownload = !cachedPack || opts.forceRefresh || !remoteMeta || (remoteMeta.version && remoteMeta.version !== currentVersion);

            if (needsDownload) {
              const packResp = await fetch(packUrl, { cache: 'default' });
              if (packResp && packResp.ok) {
                const remotePack = await packResp.json();
                if (_isValidPack(remotePack)) {
                  const metaToStore = remoteMeta || {
                    version: remotePack.version,
                    count: remotePack.questions.length,
                    updated_at: new Date().toISOString()
                  };
                  if (!cachedPack || remotePack.version !== currentVersion) {
                    await _buildIndexChunked(remotePack);
                    _meta = metaToStore;
                    if (!opts.skipIndexedDB) {
                      await idbWritePackAndMeta(remotePack, metaToStore);
                    }
                  } else if (!opts.skipIndexedDB && (!cachedMeta || cachedMeta.version !== metaToStore.version)) {
                    _meta = metaToStore;
                    await idbWritePackAndMeta(cachedPack, metaToStore);
                  }
                }
              }
            }
          } catch (err) {
            if (!_ready) {
              console.warn('[OfflineEngine] Could not sync offline pack:', err && err.message ? err.message : err);
            }
          }
        }

        return getStatus();
      })();

      return _initPromise;
    }

    function loadPack(pack) {
      _buildIndex(pack);
      return getStatus();
    }

    function suggest(query, limit) {
      const t0 = nowMs();
      const raw = String(query || '').trim();
      if (!raw || checkGreeting(raw)) {
        return {
          suggestions: [],
          source: 'offline_engine',
          offline: true,
          elapsedMs: +(nowMs() - t0).toFixed(2)
        };
      }
      const matches = _searchQuestions(raw, limit || 10, { allowPrefix: true });
      return {
        suggestions: matches.map(m => m.question),
        source: 'offline_engine',
        offline: true,
        elapsedMs: +(nowMs() - t0).toFixed(2)
      };
    }

    // Exact /api/get-suggestions contract alias
    function getSuggestions(text, limit) {
      return suggest(text, limit);
    }

    async function logOfflineEvent(entry) {
      const record = {
        type: entry.type || 'chat_query',
        query: String(entry.query || '').slice(0, 240),
        source: entry.source || 'offline_engine',
        triage_level: entry.triage_level || 'none',
        timestamp: new Date().toISOString(),
        synced: false
      };
      const id = await idbAddSyncLog(record);
      if (id === null) {
        _memorySyncQueue.push({ id: _memorySyncQueue.length + 1, ...record });
      }
      return record;
    }

    async function getPendingSyncLogs() {
      const idbLogs = await idbGetAllSyncLogs();
      return idbLogs.length > 0 ? idbLogs : _memorySyncQueue.slice();
    }

    async function flushPendingSyncLogs(transportFn) {
      const idbLogs = await idbGetAllSyncLogs();
      const pending = idbLogs.length > 0 ? idbLogs : _memorySyncQueue.slice();
      if (pending.length === 0) return { flushed: 0, remaining: 0 };

      try {
        if (typeof transportFn === 'function') {
          await transportFn(pending);
        }
        if (idbLogs.length > 0) {
          await idbClearSyncedLogs(idbLogs.map(item => item.id));
        }
        _memorySyncQueue = [];
        return { flushed: pending.length, remaining: 0 };
      } catch (err) {
        console.warn('[OfflineEngine] Sync flush deferred:', err && err.message ? err.message : err);
        return { flushed: 0, remaining: pending.length };
      }
    }

    function answer(query, forcedLang) {
      const t0 = nowMs();
      const raw = String(query || '').trim();
      const targetLang = resolveOfflineLang(forcedLang, raw);
      const loc = OFFLINE_I18N[targetLang] || null;

      if (!raw) {
        const emptyText = loc ? loc.empty : 'Please enter a symptom or health question.';
        return {
          ok: false,
          is_emergency: false,
          triage_level: 'none',
          label: 'Information',
          response: emptyText,
          answer: emptyText,
          english_response: 'Please enter a symptom or health question.',
          selected_lang: targetLang,
          suggestions: [],
          source: 'offline_engine',
          offline: true,
          elapsedMs: +(nowMs() - t0).toFixed(2)
        };
      }

      const greeting = checkGreeting(raw);
      if (greeting) {
        const localizedGreeting = loc ? loc.greeting : greeting;
        return {
          ok: true,
          is_emergency: false,
          triage_level: 'none',
          label: 'Greeting',
          response: localizedGreeting,
          answer: localizedGreeting,
          english_response: greeting,
          selected_lang: targetLang,
          suggestions: [],
          source: 'offline_greeting',
          offline: true,
          elapsedMs: +(nowMs() - t0).toFixed(2)
        };
      }

      const queryInfo = translateHinglishQuery(raw);
      const translationMeta = queryInfo.mapped
        ? { bypassed: false, english_text: queryInfo.translated }
        : { bypassed: true, english_text: raw };

      const triage = detectTriage(raw);
      if (triage && triage.is_emergency) {
        const related = _searchQuestions(raw, 4, { allowPrefix: false });
        const finalResp = loc ? `${loc.triageCriticalHeader}${triage.response}` : triage.response;
        const result = {
          ok: true,
          is_emergency: true,
          triage_level: 'critical',
          label: triage.label,
          symptom_key: triage.symptom_key,
          matched_phrase: triage.matched_phrase,
          response: finalResp,
          answer: finalResp,
          english_response: triage.response,
          selected_lang: targetLang,
          translation_meta: translationMeta,
          suggestions: related.map(r => r.question),
          source: 'offline_triage',
          offline: true,
          elapsedMs: +(nowMs() - t0).toFixed(2)
        };
        logOfflineEvent({ type: 'offline_chat', query: raw, source: result.source, triage_level: result.triage_level });
        return result;
      }

      if (triage && triage.symptom_key === 'unwell') {
        const finalResp = loc ? `${loc.triageMildHeader || ''}${triage.response}` : triage.response;
        const result = {
          ok: true,
          is_emergency: false,
          triage_level: 'mild',
          label: triage.label || 'Symptom Clarification',
          symptom_key: 'unwell',
          matched_phrase: triage.matched_phrase,
          response: finalResp,
          answer: finalResp,
          english_response: triage.response,
          selected_lang: targetLang,
          translation_meta: translationMeta,
          suggestions: triage.suggestions || ['Fever', 'Headache', 'Dizziness', 'Weakness'],
          source: 'offline_triage',
          offline: true,
          elapsedMs: +(nowMs() - t0).toFixed(2)
        };
        logOfflineEvent({ type: 'offline_chat', query: raw, source: result.source, triage_level: result.triage_level });
        return result;
      }

      const rawMatches = _searchQuestions(raw, 6, { allowPrefix: false });
      // Minimum Confidence Gate: never return high-severity/emergency Q&A from weak fuzzy/prefix overlap alone
      const matches = rawMatches.filter(m => !(m.isHighSeverity && (m.exactHits || 0) === 0));
      const top = matches[0];

      if (top && (top.score >= 1.0 || top.coverage >= 0.55)) {
        const followUps = matches.slice(1, 4).map(m => m.question);
        const triageLevel = triage ? triage.triage_level : 'mild';
        const triageLabel = triage ? triage.label : 'Offline Knowledge Base';
        const finalResp = loc ? `${loc.kbPrefix}${top.answer}` : top.answer;
        const result = {
          ok: true,
          is_emergency: false,
          triage_level: triageLevel,
          label: triageLabel,
          category: top.category,
          matched_question: top.question,
          response: finalResp,
          answer: finalResp,
          english_response: top.answer,
          selected_lang: targetLang,
          translation_meta: translationMeta,
          confidence: +Math.min(1, top.score).toFixed(3),
          suggestions: followUps,
          source: 'offline_qa',
          offline: true,
          elapsedMs: +(nowMs() - t0).toFixed(2)
        };
        logOfflineEvent({ type: 'offline_chat', query: raw, source: result.source, triage_level: result.triage_level });
        return result;
      }

      if (triage) {
        const header = loc
          ? (triage.triage_level === 'moderate' ? loc.triageModerateHeader : loc.triageMildHeader)
          : '';
        const finalResp = loc ? `${header}${triage.response}` : triage.response;
        const result = {
          ok: true,
          is_emergency: false,
          triage_level: triage.triage_level,
          label: triage.label,
          symptom_key: triage.symptom_key,
          matched_phrase: triage.matched_phrase,
          response: finalResp,
          answer: finalResp,
          english_response: triage.response,
          selected_lang: targetLang,
          translation_meta: translationMeta,
          suggestions: matches.slice(0, 4).map(m => m.question),
          source: 'offline_triage',
          offline: true,
          elapsedMs: +(nowMs() - t0).toFixed(2)
        };
        logOfflineEvent({ type: 'offline_chat', query: raw, source: result.source, triage_level: result.triage_level });
        return result;
      }

      if (matches.length > 0) {
        const msgEn = top.coverage >= 0.35
          ? top.answer
          : "I'm currently in Offline Mode and found related topics below. Tap one of the suggested questions or describe specific symptoms (e.g. headache, fever, seizure).";
        const msgLoc = loc
          ? (top.coverage >= 0.35 ? `${loc.kbPrefix}${top.answer}` : loc.partial)
          : msgEn;
        const result = {
          ok: true,
          is_emergency: false,
          triage_level: 'unknown',
          label: 'Offline Suggestions',
          response: msgLoc,
          answer: msgLoc,
          english_response: msgEn,
          selected_lang: targetLang,
          translation_meta: translationMeta,
          matched_question: top.coverage >= 0.35 ? top.question : null,
          suggestions: matches.slice(0, 5).map(m => m.question),
          source: 'offline_qa_partial',
          offline: true,
          elapsedMs: +(nowMs() - t0).toFixed(2)
        };
        logOfflineEvent({ type: 'offline_chat', query: raw, source: result.source, triage_level: result.triage_level });
        return result;
      }

      const fallbackEn = "I'm not sure which specific symptom you're experiencing. Could you tell me if you have fever, headache, dizziness, weakness, or stomach discomfort — or tap Symptom Check (Loop Triage) for a quick guided check?";
      const fallbackMsg = loc ? loc.fallback : fallbackEn;
      const result = {
        ok: true,
        is_emergency: false,
        triage_level: 'unknown',
        label: 'Symptom Clarification',
        response: fallbackMsg,
        answer: fallbackMsg,
        english_response: fallbackEn,
        selected_lang: targetLang,
        translation_meta: translationMeta,
        suggestions: ['Fever', 'Headache', 'Dizziness', 'Weakness', 'Stomach / Nausea'],
        source: 'offline_fallback',
        offline: true,
        elapsedMs: +(nowMs() - t0).toFixed(2)
      };
      logOfflineEvent({ type: 'offline_chat', query: raw, source: result.source, triage_level: result.triage_level });
      return result;
    }

    // Exact /api/get-answer contract parity helper
    function getAnswer(question) {
      const res = answer(question);
      if (res.source === 'offline_qa_partial' && !res.matched_question) {
        return {
          error: true,
          message: `I found some related topics about '${String(question || '').trim()}'. Did you mean one of these?`,
          suggestions: res.suggestions,
          offline: true,
          elapsedMs: res.elapsedMs
        };
      }
      return {
        answer: res.answer,
        suggestions: res.suggestions,
        source: res.source,
        offline: true,
        elapsedMs: res.elapsedMs
      };
    }

    function getStatus() {
      return {
        ready: _ready,
        version: _pack ? _pack.version : (_meta ? _meta.version : null),
        totalQuestions: _pack ? _pack.questions.length : 0,
        uniqueAnswers: _pack ? _pack.answers.length : 0,
        vocabSize: _vocabSet.size
      };
    }

    return {
      init,
      loadPack,
      suggest,
      getSuggestions,
      answer,
      getAnswer,
      checkGreeting,
      detectTriage,
      translateHinglishQuery,
      logOfflineEvent,
      getPendingSyncLogs,
      flushPendingSyncLogs,
      checkStorageQuota,
      getStatus,
      _normalizeText: normalizeText,
      _boundedLevenshtein: boundedLevenshtein
    };
  }

  return createEngine();
}));
