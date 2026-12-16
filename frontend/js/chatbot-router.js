/**
 * NeuroBuddyy.AI - Smart Intent Classifier & Out-of-the-Box AI Router
 * Global API: window.NBChatRouter
 * Classification priority order:
 *   1. Crisis Safety Guardrail (instant, offline-capable)
 *   2. Self-Identity, Neurobuddyy.ai & General Meta Queries (instant, offline-capable)
 *   3. Category 7 Personal & Emotional Well-Being (via window.category7Matcher, confidence >= 0.70)
 *   4. Local Backend Clinical Dataset (/api/chat routing)
 *   5. Integrated AI Out-of-the-Box Fallback (/api/chat)
 *
 * Responses are available in en / hi / as. Tiers 1-3 work fully offline.
 */

window.NBChatRouter = (function () {
  'use strict';

  // ── Crisis helplines (localized) ──────────────────────────────────────────
  var HELPLINES = {
    en: {
      title: '🛑 Crisis Support — You Are Not Alone',
      message: 'If you are feeling overwhelmed, having thoughts of self-harm, or feel like you want to end your life, please reach out for support right away. You are not alone, and help is available.',
      lines: ['• Tele-MANAS: 14416 (24/7 free, English/Hindi/Assamese)', '• Emergency: 112 / 108 (national emergency number)', '• Vandrevala: +91 9999 666 555 (24/7 mental health helpline)'],
      warning: '⚠️ If this is an immediate emergency, please call 112 or 108 right away.',
      closing: 'You are not alone, and there are people who want to support you through this.'
    },
    hi: {
      title: '🛑 संकट सहायता — आप अकेले नहीं हैं',
      message: 'यदि आप अभिभूत महसूस कर रहे हैं, खुद को नुकसान पहुँचाने के विचार आ रहे हैं, या जीवन समाप्त करने का मन कर रहा है, तो कृपया तुरंत सहायता लें। आप अकेले नहीं हैं, और मदद उपलब्ध है।',
      lines: ['• Tele-MANAS: 14416 (24/7 निःशुल्क, English/Hindi/Assamese)', '• आपातकालीन: 112 / 108 (राष्ट्रीय आपातकालीन नंबर)', '• Vandrevala: +91 9999 666 555 (24/7 मानसिक स्वास्थ्य हेल्पलाइन)'],
      warning: '⚠️ यदि यह तत्काल आपात स्थिति है, तो कृपया तुरंत 112 या 108 पर कॉल करें।',
      closing: 'आप अकेले नहीं हैं, और ऐसे लोग हैं जो आपको इस दौर से निकलने में सहारा देना चाहते हैं।'
    },
    as: {
      title: '🛑 সংকট সহায় — আপুনি অকল নহয়',
      message: 'যদি আপুনি অভিভূত অনুভৱ কৰিছে, নিজকে ক্ষতি কৰাৰ কথা ভাবিছে, বা জীৱন শেষ কৰিব বিচাৰিছে, অনুগ্ৰহ কৰি তৎক্ষণাৎ সহায় লওক। আপুনি অকল নহয়, আৰু সহায় উপলব্ধ আছে।',
      lines: ['• Tele-MANAS: 14416 (24/7 বিনামূলীয়া, English/Hindi/Assamese)', '• জৰুৰীকালীন: 112 / 108 (ৰাষ্ট্ৰীয় জৰুৰীকালীন নম্বৰ)', '• Vandrevala: +91 9999 666 555 (24/7 মানসিক স্বাস্থ্য হেল্পলাইন)'],
      warning: '⚠️ যদি এইটো তৎক্ষণাৎ জৰুৰী অৱস্থা হয়, অনুগ্ৰহ কৰি তৎক্ষণাৎ 112 বা 108-ত কল কৰক।',
      closing: 'আপুনি অকল নহয়, আৰু এনে মানুহ আছে যিয়ে এই সময়ত আপোনাক সহায় কৰিব বিচাৰে।'
    }
  };

  // ── Crisis keywords ───────────────────────────────────────────────────────
  var CRISIS_KEYWORDS = {
    en: ['suicide', 'kill myself', 'end it all', 'want to die', 'dont want to live', 'do not want to live',
      'cant go on', 'no reason to go on', 'hurt myself', 'self harm', 'overdose', 'end my life', 'breaking point'],
    hi: ['आत्महत्या', 'खुदकुशी', 'मरना चाहता', 'मरना चाहती', 'मरना है', 'जीना नहीं चाहता', 'जीना नहीं चाहती',
      'जीवन खत्म', 'खुद को नुकसान', 'खुद को चोट', 'जिंदा नहीं रहना', 'जीवन से परेशान'],
    as: ['আত্মহত্যা', 'মৰিব বিচাৰো', 'মৰিব বিচাৰে', 'বাঁচিব নিবিচাৰো', 'জীৱন শেষ', 'নিজকে ক্ষতি',
      'নিজকে আঘাত', 'সকলো শেষ কৰিব', 'জীৱনৰ পৰা বিৰক্ত']
  };

  // ── Identity phrases ──────────────────────────────────────────────────────
  var IDENTITY_PHRASES = {
    en: ['what is neurobuddy', 'who are you', 'explain yourself', 'what can you help me with',
      'how does this work', 'who built you', 'tell me about the watch', 'what do you do',
      'what are your features', 'what is neurobuddyy.ai'],
    hi: ['आप कौन हैं', 'खुद को समझाइए', 'मुझे आप क्या मदद कर सकते हैं', 'यह कैसे काम करता है',
      'घड़ी के बारे में बताइए', 'न्यूरोबडी क्या है'],
    as: ['আপুনি কোন', 'নিজকে বুজাই দিয়ক', 'আপুনি মোক কি সহায় কৰিব পাৰে', 'এইটো কেনেকৈ কাম কৰে',
      'ঘড়ীৰ বিষয়ে কওক', 'নিউৰো বাড্ডী কি']
  };

  // Script-tolerant name patterns ("নিউৰ'বাডী", "न्यूरो बडी", "neurobuddyy.ai")
  var IDENTITY_PATTERNS = [
    /(?:what|who|explain|about|how).{0,40}(neurobuddy|neurobuddyy)/i,
    /(neurobuddy|neurobuddyy).{0,30}(what|who|explain|about|feature)/i,
    /who\s+are\s+you/i,
    /explain\s+yourself/i,
    /(?:न्यूरो\s*बड|न्यूरोबड)/,
    /(?:নিউৰ[ো']?\s*বাড|নিউৰোবাড)/
  ];

  var IDENTITY_TEXT = {
    en: {
      header: '🤖 NeuroBuddyy.AI — Your Offline-Capable Multilingual Health & Well-Being Assistant',
      features: ['AI & Clinical Q&A Chat', 'Symptoms Gallery & OCR', 'Emergency SOS', 'Hospital Locator', 'Connect to Doctor', 'Personal Well-Being Support'],
      wearable: 'The optional NodeMCU ESP8266 wearable watch (temperature/humidity sensor, pulse sensor, GPS module, LCD display) acts solely as a supportive watch streaming real-time data to the website — the website provides the guidance and fills the accessibility gap while the watch supports it.',
      disclaimer: '⚠️ Important Safety Disclaimer: NeuroBuddyy.AI provides supportive guidance and educational information only. It is not a substitute for professional medical advice, diagnosis, or treatment. Always seek the advice of a qualified healthcare provider. In case of emergency, dial 112/108 immediately.',
      languages: '🌐 Available Languages: English (en), Hindi (hi), Assamese (as)'
    },
    hi: {
      header: '🤖 NeuroBuddyy.AI — आपका ऑफ़लाइन-सक्षम बहुभाषी स्वास्थ्य और भलाई सहायक',
      features: ['AI और क्लिनिकल प्रश्नोत्तर चैट', 'लक्षण गैलरी और OCR', 'आपातकालीन SOS', 'अस्पताल लोकेटर', 'डॉक्टर से जुड़ें', 'व्यक्तिगत भलाई सहायता'],
      wearable: 'वैकल्पिक NodeMCU ESP8266 पहनने योग्य घड़ी (तापमान/आर्द्रता सेंसर, पल्स सेंसर, GPS मॉड्यूल और LCD डिस्प्ले के साथ) केवल एक सहायक घड़ी के रूप में काम करती है जो वेबसाइट पर रीयल-टाइम डेटा भेजती है — वेबसाइट मार्गदर्शन देती है और सुलभता का अंतर भरती है जबकि घड़ी उसे सहारा देती है।',
      disclaimer: '⚠️ महत्वपूर्ण सुरक्षा सूचना: NeuroBuddyy.AI केवल सहायक मार्गदर्शन और शैक्षणिक जानकारी देता है। यह पेशेवर चिकित्सा सलाह, निदान या उपचार का विकल्प नहीं है। योग्य स्वास्थ्य प्रदाता से सलाह लें। आपात स्थिति में तुरंत 112/108 पर कॉल करें।',
      languages: '🌐 उपलब्ध भाषाएँ: English (en), हिन्दी (hi), অসমীয়া (as)'
    },
    as: {
      header: '🤖 NeuroBuddyy.AI — আপোনাৰ অফলাইন-সক্ষম বহুভাষিক স্বাস্থ্য আৰু কল্যাণ সহায়ক',
      features: ['AI আৰু ক্লিনিকাল প্ৰশ্নোত্তৰ চেট', 'লক্ষণ গেলেৰী আৰু OCR', 'জৰুৰীকালীন SOS', 'চিকিৎসালয় ল’কেটৰ', 'ডাক্তৰৰ সৈতে সংযোগ', 'ব্যক্তিগত মানসিক সুস্থতা সহায়'],
      wearable: 'ঐচ্ছিক NodeMCU ESP8266 পৰিধানযোগ্য ঘড়ী (উষ্ণতা/আৰ্দ্ৰতা ছেন্সৰ, পাল্ছ ছেন্সৰ, GPS মডিউল আৰু LCD ডিচপ্লেৰ সৈতে) কেৱল এটা সহায়ক ঘড়ী হিচাপে কাম কৰে যিয়ে ৱেবছাইটলৈ ৰিয়েল-টাইম ডেটা পঠায় — ৱেবছাইটে পথনিৰ্দেশ দিয়ে আৰু সুগমতাৰ ব্যৱধান পূৰণ কৰে যেতিয়া ঘড়ীয়ে ইয়াক সহায় কৰে।',
      disclaimer: '⚠️ গুৰুত্বপূৰ্ণ সুৰক্ষা জাননী: NeuroBuddyy.AI য়ে কেৱল সহায়ক পথনিৰ্দেশ আৰু শিক্ষামূলক তথ্য দিয়ে। ই পেছাদাৰী চিকিৎসা পৰামৰ্শ, নিৰ্ণয় বা চিকিৎসাৰ বিকল্প নহয়। যোগ্য স্বাস্থ্য প্ৰদানকাৰীৰ পৰা পৰামৰ্শ লওক। জৰুৰী অৱস্থাত তৎক্ষণাৎ 112/108-ত কল কৰক।',
      languages: '🌐 উপলব্ধ ভাষা: English (en), Hindi (hi), অসমীয়া (as)'
    }
  };

  var GREETING_TEXT = {
    en: '👋 Hello! I am NeuroBuddyy.AI. Please describe your health symptoms or ask a medical question, and I will do my best to help you!',
    hi: '👋 नमस्ते! मैं NeuroBuddyy.AI हूँ। कृपया अपने स्वास्थ्य लक्षण बताएं या कोई चिकित्सा प्रश्न पूछें, मैं पूरी कोशिश से मदद करूँगा!',
    as: '👋 নমস্কাৰ! মই NeuroBuddyy.AI। অনুগ্ৰহ কৰি আপোনাৰ স্বাস্থ্য লক্ষণ কওক বা চিকিৎসা প্ৰশ্ন সোধক, মই যিমান পাৰো সহায় কৰিম!'
  };

  var MEDICAL_GUARD = /\b(pain|fever|headache|chest|breath|cough|vomit|bleed|stroke|seiz|dizz|stomach|rash|swell|weak|numb|injur|accident|dard|bukhar|khansi|chakkar|jor|bikh|bomi|saans)\b/i;

  function normalizeLang(lang) {
    var l = String(lang || '').trim().toLowerCase();
    if (!l) return 'en';
    if (l.indexOf('as') === 0 || l === 'assamese' || l === 'asm') return 'as';
    if (l.indexOf('hi') === 0 || l === 'hindi' || l === 'hinglish') return 'hi';
    return 'en';
  }

  function normalizeText(text) {
    return String(text || '').toLowerCase().replace(/[’'`]/g, '').replace(/\s+/g, ' ').trim();
  }

  function hasPhrase(text, phrase) {
    var p = String(phrase || '').toLowerCase().replace(/[’'`]/g, '');
    if (!p) return false;
    var esc = p.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    return new RegExp('(?:^|[\\s,.;!?])' + esc + '(?:$|[\\s,.;!?])', 'i').test(text);
  }

  function detectCrisis(text, lang) {
    var language = normalizeLang(lang);
    var t = normalizeText(text);
    if (!t) return false;
    var native = CRISIS_KEYWORDS[language] || [];
    var all = language === 'en' ? native : native.concat(CRISIS_KEYWORDS.en);
    if (all.some(function (kw) { return hasPhrase(t, kw); })) return true;
    // Emergency red-flag phrasing in the crisis guardrail
    return /\b(want to die|wanna die|kill myself|end my life|hurt myself)\b/.test(t);
  }

  function detectIdentity(text, lang) {
    var t = normalizeText(text);
    var phrases = IDENTITY_PHRASES[normalizeLang(lang)] || IDENTITY_PHRASES.en;
    if (phrases.some(function (p) { return hasPhrase(t, p); })) return true;
    return IDENTITY_PATTERNS.some(function (re) { return re.test(t); });
  }

  function detectGreeting(text) {
    var t = normalizeText(text);
    if (!t || MEDICAL_GUARD.test(t)) return false;
    return /^(hi|hello|hey|hii|hlo|namaste|namaskar|good\s+(morning|evening|afternoon))\b/i.test(t) && t.length <= 40;
  }

  // ── Lightweight well-being heuristic (used when the Category-7 matcher
  //    is not loaded yet: early boot, Node smoke tests) ─────────────────────
  var WELLBEING_TERMS = ['lonely', 'alone', 'sad', 'depressed', 'anxious', 'anxiety', 'stress', 'stressed',
    'bored', 'tired', 'exhausted', 'overwhelmed', 'numb', 'hopeless', 'angry', 'afraid', 'worried',
    'panic', 'cry', 'grief', 'burnout', 'unmotivated', 'insomnia', 'mood'];

  function levenshtein(a, b) {
    if (a === b) return 0;
    var m = a.length, n = b.length;
    if (!m) return n;
    if (!n) return m;
    var prev = [], curr = [], i, j;
    for (j = 0; j <= n; j++) prev[j] = j;
    for (i = 1; i <= m; i++) {
      curr = [i];
      for (j = 1; j <= n; j++) {
        curr[j] = Math.min(prev[j] + 1, curr[j - 1] + 1, prev[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
      }
      prev = curr;
    }
    return prev[n];
  }

  function detectWellbeingHeuristic(text) {
    var words = normalizeText(text).replace(/[^\w\s]/g, ' ').split(/\s+/).filter(Boolean);
    for (var i = 0; i < WELLBEING_TERMS.length; i++) {
      var term = WELLBEING_TERMS[i];
      for (var k = 0; k < words.length; k++) {
        var w = words[k];
        if (w === term) return term;
        if (term.length >= 5 && w.length >= 5 && Math.abs(w.length - term.length) <= 2 && levenshtein(w, term) <= 2) return term;
      }
    }
    return null;
  }

  function crisisResponse(lang) {
    var L = HELPLINES[normalizeLang(lang)];
    return [L.title, '', L.message, '', L.lines.join('\n'), '', '---', L.warning, L.closing].join('\n').trim();
  }

  function identityResponse(lang) {
    var L = IDENTITY_TEXT[normalizeLang(lang)];
    return [L.header, '', L.features.map(function (f) { return '• ' + f; }).join('\n'), '', L.wearable, '', '---', L.disclaimer, '', L.languages].join('\n').trim();
  }

  function greetingResponse(lang) {
    return GREETING_TEXT[normalizeLang(lang)];
  }

  function classify(userText, lang) {
    var text = String(userText || '');
    var language = normalizeLang(lang);

    // Tier 1: Crisis Safety Guardrail (instant, offline)
    if (detectCrisis(text, language)) {
      return {
        tier: 1,
        priority: 'crisis',
        response: crisisResponse(language),
        confidence: 1.0,
        actions: ['show_helplines', 'crisis_intervention']
      };
    }

    // Tier 2: Self-Identity, Neurobuddyy.ai & General Meta Queries
    if (detectIdentity(text, language)) {
      return {
        tier: 2,
        priority: 'identity',
        response: identityResponse(language),
        confidence: 0.95,
        actions: ['show_identity_info']
      };
    }

    // Greeting (short, non-medical)
    if (detectGreeting(text)) {
      return {
        tier: 2,
        priority: 'greeting',
        response: greetingResponse(language),
        confidence: 1.0,
        actions: ['start_chat']
      };
    }

    // Tier 3: Category 7 Personal & Emotional Well-Being
    try {
      var matcher = window.category7Matcher;
      if (matcher && typeof matcher.match === 'function') {
        var res = matcher.match(text);
        if (res && res.confidence >= 0.70 && res.bestMatch) {
          return {
            tier: 3,
            priority: 'category7',
            response: null,
            confidence: res.confidence,
            category7Match: res,
            actions: ['show_cat7_response']
          };
        }
      }
    } catch (e) {
      console.warn('[NBChatRouter] Category7 matcher unavailable:', e && e.message);
    }
    var heuristicTerm = detectWellbeingHeuristic(text);
    if (heuristicTerm) {
      return {
        tier: 3,
        priority: 'category7',
        response: null,
        confidence: 0.72,
        heuristicTerm: heuristicTerm,
        actions: ['show_cat7_response']
      };
    }

    // Tier 4/5: Local Clinical Dataset + Integrated AI fallback (/api/chat)
    return {
      tier: 4,
      ai_tier: 5,
      priority: 'backend_ai',
      response: null,
      confidence: 0.0,
      needs_ai_fallback: true,
      actions: ['call_api_chat']
    };
  }

  return {
    classify: classify,
    normalizeLang: normalizeLang,
    detectCrisis: detectCrisis,
    detectIdentity: detectIdentity,
    detectGreeting: detectGreeting,
    detectWellbeingHeuristic: detectWellbeingHeuristic,
    crisisResponse: crisisResponse,
    identityResponse: identityResponse,
    greetingResponse: greetingResponse
  };
})();
