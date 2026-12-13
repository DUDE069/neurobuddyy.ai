/**
 * NEUROBUDDYY.AI — Pillar 5: Loop Triage, NHS Pathways Safety Gate,
 * OpenTriage Local GDPR-Safe FSM, Family Summary & 4–6h Re-Check Loop.
 *
 * UMD module: works identically in Node/vm tests and Browser runtime.
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory(root);
  } else {
    const api = factory(root);
    root.LoopTriageEngine = api;
    if (typeof document !== 'undefined') {
      api.initBrowserController();
    }
  }
}(typeof self !== 'undefined' ? self : (typeof window !== 'undefined' ? window : globalThis), function (globalScope) {
  'use strict';

  const STORAGE_KEYS = {
    SESSIONS: 'nb_triage_sessions',
    PENDING_SUMMARIES: 'nb_pending_family_summaries',
    PENDING_RECHECKS: 'nb_pending_rechecks',
    FAMILY_CONTACT: 'nb_family_emergency_contact',
    LEGACY_CONTACT: 'emergencyContact'
  };

  const STATES = {
    IDLE: 'IDLE',
    PROBING_SEVERITY: 'PROBING_SEVERITY',
    PROBING_ASSOCIATED: 'PROBING_ASSOCIATED',
    DISPOSITION_READY: 'DISPOSITION_READY',
    ESCALATED_SOS: 'ESCALATED_SOS',
    CLOSED: 'CLOSED'
  };

  const COOLDOWN_MS = 5 * 60 * 1000;
  const INACTIVITY_AUTO_EVAL_MS = 3 * 60 * 1000;
  const RECHECK_DELAY_MS = 4 * 60 * 60 * 1000;

  // ── NHS Pathways Module 0: Immediate Red-Flag Rules ("If in doubt, shout") ──
  const MODULE0_RULES = [
    {
      key: 'fast_stroke',
      label: 'Possible Stroke (FAST Warning Sign)',
      advice: '🚨 EMERGENCY (Module 0): Stroke warning signs detected (face drooping / one-sided weakness / slurred speech). Call 108 / 112 immediately and note the exact symptom onset time.',
      patterns: [
        'face droop', 'face drooping', 'mouth drooping', 'face twisted',
        'one-sided weakness', 'one sided weakness', 'arm weakness', 'leg weakness',
        'slurred speech', "can't speak", 'cant speak', 'difficulty speaking',
        'stroke', 'muh tedha', 'muh tedha ho gaya', 'chehra latak', 'chehra tedha',
        'boli ladkhadana', 'haath sunn', 'lakwa'
      ]
    },
    {
      key: 'meningism_stiff_neck_fever',
      label: 'Suspected Meningism (Fever + Stiff Neck)',
      advice: '🚨 EMERGENCY (Module 0): Fever combined with a stiff neck requires immediate emergency evaluation for meningitis. Call 108 / 112 immediately.',
      requireFeverContextOrPair: true,
      patterns: [
        'stiff neck', 'neck stiffness', 'neck rigid', 'meningitis',
        'gardan akad', 'gardan me akad'
      ]
    },
    {
      key: 'loss_of_consciousness',
      label: 'Loss of Consciousness / Unresponsive',
      advice: '🚨 EMERGENCY (Module 0): Unconsciousness or fainting requires urgent emergency assessment. Check breathing, keep airway clear, and call 108 / 112 immediately.',
      patterns: [
        'loss of consciousness', 'unconscious', 'unresponsive', 'passed out',
        'not waking up', 'fainted', 'fainting', 'behosh'
      ]
    },
    {
      key: 'airway_breathing_distress',
      label: 'Airway / Breathing Distress',
      advice: '🚨 EMERGENCY (Module 0): Severe breathing difficulty or airway compromise detected. Keep the patient upright and call 108 / 112 immediately.',
      patterns: [
        "can't breathe", 'cant breathe', 'difficulty breathing', 'shortness of breath',
        'not breathing', 'stopped breathing', 'blue lips', 'choking',
        'saas lene me dikkat', 'saans lene me dikkat', 'sah lobo pora nai'
      ]
    },
    {
      key: 'seizure',
      label: 'Active / Prolonged Seizure',
      advice: '🚨 EMERGENCY (Module 0): Seizure activity detected. Place the person on their side, protect their head, do not put anything in their mouth, and call 108 / 112 immediately.',
      patterns: [
        'seizure', 'seizures', 'convulsion', 'convulsions', 'epileptic fit',
        'status epilepticus', 'shaking uncontrollably', 'mirgi', 'miri', 'jhatkhe'
      ]
    },
    {
      key: 'chest_pain',
      label: 'Acute Chest Pain / Cardiac Risk',
      advice: '🚨 EMERGENCY (Module 0): Acute chest pain or pressure requires immediate cardiac evaluation. Rest immediately and call 108 / 112.',
      patterns: [
        'chest pain', 'chest pressure', 'heart attack', 'seene me dard',
        'chhati me dard', 'bukut bikh', 'bukur bikh'
      ]
    },
    {
      key: 'thunderclap_headache_trauma',
      label: 'Thunderclap Headache / Severe Head Trauma',
      advice: '🚨 EMERGENCY (Module 0): Sudden worst-ever headache or head trauma bleeding requires emergency CT/neurological care. Call 108 / 112 immediately.',
      patterns: [
        'thunderclap headache', 'worst headache', 'sudden severe headache',
        'blood from ear', 'ear bleeding', 'head is bleeding', 'bleeding from head'
      ]
    }
  ];

  const PROBING_SYMPTOMS = [
    {
      key: 'fever',
      label: 'Fever',
      patterns: ['fever', 'high temperature', 'feverish', 'bukhar', 'tez bukhar', 'jor', 'jur', 'jwor', 'chills']
    },
    {
      key: 'headache',
      label: 'Headache / Migraine',
      patterns: ['headache', 'migraine', 'head pain', 'sir dard', 'sar dard', 'mur bikh', 'matha bikh']
    },
    {
      key: 'dizziness',
      label: 'Dizziness / Vertigo',
      patterns: ['dizziness', 'dizzy', 'vertigo', 'lightheaded', 'chakkar', 'mur ghurise', 'room spinning']
    },
    {
      key: 'numbness',
      label: 'Numbness / Tingling',
      patterns: ['numbness', 'tingling', 'pins and needles', 'numb', 'sunn']
    },
    {
      key: 'vomiting',
      label: 'Vomiting / Nausea',
      patterns: ['vomiting', 'vomit', 'nausea', 'throwing up', 'ulti', 'bomi']
    },
    {
      key: 'weakness',
      label: 'Post-Fever Weakness / Fatigue',
      patterns: ['post-fever weakness', 'post fever weakness', 'weakness', 'fatigue', 'body ache', 'kamzori']
    }
  ];

  function normalizeText(text) {
    return String(text || '')
      .toLowerCase()
      .replace(/[’']/g, "'")
      .replace(/\s+/g, ' ')
      .trim();
  }

  function hasFeverMention(text) {
    const norm = normalizeText(text);
    return /\b(fever|febrile|bukhar|jor|jur|jwor|temperature|chills)\b/.test(norm) ||
      /\b10[0-6](?:\.\d+)?\s*°?\s*f\b/.test(norm) ||
      /\b(?:3[89]|4[0-2])(?:\.\d+)?\s*°?\s*c\b/.test(norm);
  }

  function parseTemperatureF(text) {
    const norm = normalizeText(text);
    // Ignore comparative/range expressions like "<100.4°F", ">102.5°F", "100.4–102.5°F"
    const scrubbed = norm
      .replace(/[<>]\s*\d+(?:\.\d+)?\s*°?\s*[fc]?/g, ' ')
      .replace(/\d+(?:\.\d+)?\s*[–-]\s*\d+(?:\.\d+)?\s*°?\s*[fc]?/g, ' ');
    const fMatch = scrubbed.match(/\b(9[5-9]|10[0-8])(?:\.(\d+))?\s*°?\s*f\b/);
    if (fMatch) {
      return Number(`${fMatch[1]}.${fMatch[2] || '0'}`);
    }
    const cMatch = scrubbed.match(/\b(3[5-9]|4[0-3])(?:\.(\d+))?\s*°?\s*c\b/);
    if (cMatch) {
      const cVal = Number(`${cMatch[1]}.${cMatch[2] || '0'}`);
      return Math.round(((cVal * 9) / 5 + 32) * 10) / 10;
    }
    const bareF = scrubbed.match(/\b(9[6-9]|10[0-7])(?:\.(\d+))?\b/);
    if (bareF && !/\b(bpm|heart|pulse|age|years|yr)\b/.test(scrubbed)) {
      return Number(`${bareF[1]}.${bareF[2] || '0'}`);
    }
    return null;
  }

  /**
   * NHS Pathways Module 0: Screen EVERY turn before probing or continuing.
   */
  function screenModule0RedFlags(inputText, sessionContext) {
    const norm = normalizeText(inputText);
    if (!norm) return { triggered: false };

    const priorChief = sessionContext && sessionContext.chiefSymptom ? String(sessionContext.chiefSymptom) : '';
    const priorText = sessionContext && sessionContext.historyText ? String(sessionContext.historyText) : '';
    const feverInContext = priorChief === 'fever' || hasFeverMention(priorText) || hasFeverMention(norm);

    // Check extreme hyperpyrexia (>= 104°F)
    const parsedTempF = parseTemperatureF(norm);
    if (parsedTempF !== null && parsedTempF >= 104.0) {
      return {
        triggered: true,
        flagKey: 'hyperpyrexia',
        label: `Dangerously High Fever (${parsedTempF.toFixed(1)}°F)`,
        advice: `🚨 EMERGENCY (Module 0): Temperature ${parsedTempF.toFixed(1)}°F is dangerously high. Seek emergency care or dial 108 / 112 immediately.`,
        urgency: 'urgent'
      };
    }

    for (const rule of MODULE0_RULES) {
      const matchedPattern = rule.patterns.find(p => norm.includes(p));
      if (!matchedPattern) continue;

      if (rule.requireFeverContextOrPair) {
        // Stiff neck + fever (same utterance OR fever established earlier in session)
        if (matchedPattern === 'meningitis' || feverInContext) {
          return {
            triggered: true,
            flagKey: rule.key,
            label: rule.label,
            advice: rule.advice,
            matchedPattern,
            urgency: 'urgent'
          };
        }
        // Even isolated stiff neck during an acute headache/neuro check is treated cautiously in Module 1/0
        if (priorChief === 'headache' || priorChief === 'dizziness') {
          return {
            triggered: true,
            flagKey: rule.key,
            label: 'Acute Stiff Neck with Neurological Symptom',
            advice: rule.advice,
            matchedPattern,
            urgency: 'urgent'
          };
        }
        continue;
      }

      return {
        triggered: true,
        flagKey: rule.key,
        label: rule.label,
        advice: rule.advice,
        matchedPattern,
        urgency: 'urgent'
      };
    }

    return { triggered: false };
  }

  function isInformationalQuery(text) {
    const norm = normalizeText(text);
    const looksLikeQuestion = /^(what is|what are|why does|why do|how does|how to prevent|explain|define|difference between|tell me about)\b/.test(norm);
    if (!looksLikeQuestion) return false;
    const personalSymptomCues = /\b(i have|i am having|i feel|feeling|my |since |for \d|today|yesterday|bukhar hai|mor jor)\b/.test(norm);
    return !personalSymptomCues;
  }

  function detectProbingSymptom(text) {
    const norm = normalizeText(text);
    if (!norm || isInformationalQuery(norm)) return null;
    for (const sym of PROBING_SYMPTOMS) {
      if (sym.patterns.some(p => norm.includes(p))) {
        return sym;
      }
    }
    return null;
  }

  function extractSeverityAndDuration(text) {
    const norm = normalizeText(text);
    const tempF = parseTemperatureF(norm);
    let severity = null;

    if (/\b(mild|low|slight|minor|light)\b/.test(norm)) {
      severity = 'mild';
    } else if (/\b(moderate|medium)\b/.test(norm)) {
      severity = 'moderate';
    } else if (/\b(severe|very high|high|intense|unbearable|extreme)\b/.test(norm)) {
      severity = 'high';
    } else if (tempF !== null) {
      if (tempF >= 102.6) severity = 'high';
      else if (tempF >= 100.4) severity = 'moderate';
      else severity = 'mild';
    }

    let duration = null;
    if (/(>|more than|over)\s*3\s*days?|\b([4-9]|\d{2})\s*days?\b|\bweek\b/.test(norm)) {
      duration = '>3 days';
    } else if (/\b1[\s–-]+3\s*days?\b|\b([23])\s*days?\b|\byesterday\b|\b24\s*hours?\b/.test(norm)) {
      duration = '1-3 days';
    } else if (/(<|less than|under)\s*24\s*h|\btoday\b|\bfew hours\b|\b1\s*day\b|\bjust started\b/.test(norm)) {
      duration = '<24h';
    }

    return { severity, tempF, duration };
  }

  function extractAssociatedFlags(text) {
    const norm = normalizeText(text);
    if (/\b(none|none of these|no|nope|nothing|nahi|nai)\b/.test(norm) && !/\b(cannot|can't|cant|unable)\b/.test(norm)) {
      return [];
    }
    const flags = [];
    if (/stiff neck|neck stiffness/.test(norm)) flags.push('stiff_neck');
    if (/confusion|confused|disoriented|delirium/.test(norm)) flags.push('confusion');
    if (/vision|blurred|double vision|blind/.test(norm)) flags.push('vision_changes');
    if (/faint|fainting|passed out|blackout/.test(norm)) flags.push('fainting');
    if (/vomit|vomiting|fluids|cannot keep|can't keep|cant keep/.test(norm)) flags.push('persistent_vomiting');
    return flags;
  }

  function buildTurn1Prompt(symptomLabel) {
    const isFever = /fever/i.test(symptomLabel);
    return {
      question: `I've started a quick clinical check for **${symptomLabel}**. How severe is it${isFever ? ' (what is your temperature if measured)' : ''}, and how long has it lasted?`,
      chips: isFever
        ? [
            'Mild (<100.4°F / <24h)',
            'Moderate (100.4–102.5°F / 1–3 days)',
            'High (>102.5°F / >3 days)'
          ]
        : [
            'Mild · <24 hours',
            'Moderate · 1–3 days',
            'Severe · >3 days'
          ]
    };
  }

  function buildTurn2Prompt(slots) {
    const summaryParts = [];
    if (slots.severity) summaryParts.push(slots.severity);
    if (slots.temperatureF != null) summaryParts.push(`${slots.temperatureF.toFixed(1)}°F`);
    if (slots.duration) summaryParts.push(slots.duration);
    const contextLabel = summaryParts.length ? ` (${summaryParts.join(', ')})` : '';
    return {
      question: `Got it${contextLabel}. Are you experiencing any of these associated symptoms?`,
      chips: [
        'None of these',
        "Persistent vomiting / can't keep fluids",
        'Confusion or vision changes',
        'Stiff neck',
        'Fainting / severe weakness'
      ]
    };
  }

  function buildHomeMonitoringSteps(disposition, slots) {
    const symptom = slots.chiefSymptomLabel || slots.chiefSymptom || 'symptoms';
    if (disposition === 'mild') {
      return [
        `Rest well and stay hydrated while monitoring your ${symptom.toLowerCase()}.`,
        'Check again in 12–24 hours; seek a doctor if new symptoms develop.'
      ];
    }
    if (disposition === 'moderate') {
      return [
        'Rest and drink fluids (water / ORS) regularly.',
        'Record temperature and symptom changes every 4 hours.',
        'Consult a physician if symptoms persist beyond 48 hours, and call 108 immediately if stiff neck, confusion, or breathing trouble appears.'
      ];
    }
    return [
      'Seek urgent emergency medical attention immediately (Dial 108 / 112).',
      'Do not drive yourself; keep someone with you until help arrives.'
    ];
  }

  function computeDisposition(slots) {
    const flags = slots.associatedFlags || [];
    if (
      flags.includes('stiff_neck') ||
      flags.includes('confusion') ||
      flags.includes('vision_changes') ||
      flags.includes('fainting') ||
      (slots.temperatureF !== null && slots.temperatureF >= 103.0)
    ) {
      return 'severe';
    }

    if (
      flags.includes('persistent_vomiting') ||
      slots.severity === 'moderate' ||
      slots.severity === 'high' ||
      (slots.temperatureF !== null && slots.temperatureF >= 100.4) ||
      slots.duration === '1-3 days' ||
      slots.duration === '>3 days'
    ) {
      return 'moderate';
    }

    return 'mild';
  }

  function createSessionId(nowMs) {
    const ts = nowMs || Date.now();
    const rand = Math.random().toString(36).slice(2, 6);
    return `triage_${ts}_${rand}`;
  }

  /**
   * Pure deterministic FSM instance for unit testing & browser orchestration.
   */
  function createTriageFsm(options) {
    const opts = options || {};
    const nowFn = typeof opts.now === 'function' ? opts.now : () => Date.now();
    let session = null;

    function reset() {
      session = null;
    }

    function getSession() {
      return session ? JSON.parse(JSON.stringify(session)) : null;
    }

    function escalateModule0(m0Result, rawInput) {
      const nowMs = nowFn();
      if (!session) {
        session = {
          sessionId: createSessionId(nowMs),
          state: STATES.ESCALATED_SOS,
          turnCount: 1,
          slots: {
            chiefSymptom: m0Result.flagKey,
            chiefSymptomLabel: m0Result.label,
            severity: 'severe',
            temperatureF: parseTemperatureF(rawInput),
            duration: 'acute',
            associatedFlags: [m0Result.flagKey]
          },
          disposition: 'severe',
          module0Triggered: true,
          module0Reason: m0Result.label,
          advice: m0Result.advice,
          homeMonitoringSteps: buildHomeMonitoringSteps('severe', { chiefSymptomLabel: m0Result.label }),
          historyText: String(rawInput || ''),
          createdAt: new Date(nowMs).toISOString(),
          updatedAt: new Date(nowMs).toISOString(),
          closedAt: null,
          familySummaryStatus: null,
          source: 'loop_triage_fsm'
        };
      } else {
        session.state = STATES.ESCALATED_SOS;
        session.turnCount += 1;
        session.disposition = 'severe';
        session.slots.severity = 'severe';
        if (!session.slots.associatedFlags.includes(m0Result.flagKey)) {
          session.slots.associatedFlags.push(m0Result.flagKey);
        }
        session.module0Triggered = true;
        session.module0Reason = m0Result.label;
        session.advice = m0Result.advice;
        session.homeMonitoringSteps = buildHomeMonitoringSteps('severe', session.slots);
        session.historyText = `${session.historyText} | ${rawInput}`;
        session.updatedAt = new Date(nowMs).toISOString();
      }
      return {
        handled: true,
        state: session.state,
        disposition: 'severe',
        module0Triggered: true,
        shortCircuited: true,
        advice: m0Result.advice,
        reason: m0Result.label,
        chips: [],
        session: getSession()
      };
    }

    function start(inputText, overrides) {
      const nowMs = nowFn();
      const extra = overrides || {};
      const m0 = screenModule0RedFlags(inputText, {
        chiefSymptom: extra.chiefSymptom || null,
        historyText: inputText
      });
      if (m0.triggered) {
        return escalateModule0(m0, inputText);
      }

      const detected = extra.chiefSymptom
        ? { key: extra.chiefSymptom, label: extra.chiefSymptomLabel || extra.chiefSymptom }
        : detectProbingSymptom(inputText);

      if (!detected) {
        return { handled: false, state: STATES.IDLE };
      }

      const parsed = extractSeverityAndDuration(inputText);
      if (parsed.tempF !== null && parsed.tempF >= 104.0) {
        return escalateModule0({
          triggered: true,
          flagKey: 'hyperpyrexia',
          label: `Dangerously High Fever (${parsed.tempF.toFixed(1)}°F)`,
          advice: `🚨 EMERGENCY (Module 0): Temperature ${parsed.tempF.toFixed(1)}°F is dangerously high. Call 108 / 112 immediately.`
        }, inputText);
      }

      session = {
        sessionId: createSessionId(nowMs),
        state: STATES.PROBING_SEVERITY,
        turnCount: 1,
        slots: {
          chiefSymptom: detected.key,
          chiefSymptomLabel: detected.label,
          severity: parsed.severity,
          temperatureF: parsed.tempF,
          duration: parsed.duration,
          associatedFlags: []
        },
        disposition: null,
        module0Triggered: false,
        module0Reason: null,
        homeMonitoringSteps: [],
        historyText: String(inputText || ''),
        createdAt: new Date(nowMs).toISOString(),
        updatedAt: new Date(nowMs).toISOString(),
        closedAt: null,
        familySummaryStatus: null,
        source: extra.source || 'loop_triage_fsm'
      };

      if (parsed.severity && parsed.duration) {
        session.state = STATES.PROBING_ASSOCIATED;
        const prompt2 = buildTurn2Prompt(session.slots);
        return {
          handled: true,
          state: session.state,
          disposition: null,
          module0Triggered: false,
          shortCircuited: false,
          question: prompt2.question,
          chips: prompt2.chips,
          session: getSession()
        };
      }

      const prompt = buildTurn1Prompt(detected.label);
      return {
        handled: true,
        state: session.state,
        disposition: null,
        module0Triggered: false,
        shortCircuited: false,
        question: prompt.question,
        chips: prompt.chips,
        session: getSession()
      };
    }

    function handleTurn(inputText) {
      const nowMs = nowFn();
      if (!session || session.state === STATES.IDLE || session.state === STATES.CLOSED || session.state === STATES.DISPOSITION_READY || session.state === STATES.ESCALATED_SOS) {
        return start(inputText);
      }

      // Module 0 screens EVERY turn first
      const m0 = screenModule0RedFlags(inputText, {
        chiefSymptom: session.slots.chiefSymptom,
        historyText: session.historyText
      });
      if (m0.triggered) {
        return escalateModule0(m0, inputText);
      }

      session.historyText = `${session.historyText} | ${inputText}`;
      session.turnCount += 1;
      session.updatedAt = new Date(nowMs).toISOString();

      if (session.state === STATES.PROBING_SEVERITY) {
        const parsed = extractSeverityAndDuration(inputText);
        if (parsed.severity) session.slots.severity = parsed.severity;
        if (parsed.tempF !== null) session.slots.temperatureF = parsed.tempF;
        if (parsed.duration) session.slots.duration = parsed.duration;
        if (!session.slots.severity) session.slots.severity = 'moderate';
        if (!session.slots.duration) session.slots.duration = '1-3 days';

        if (session.slots.temperatureF !== null && session.slots.temperatureF >= 103.0) {
          return escalateModule0({
            triggered: true,
            flagKey: 'critical_fever',
            label: `High Critical Fever (${session.slots.temperatureF.toFixed(1)}°F)`,
            advice: `🚨 EMERGENCY: Fever of ${session.slots.temperatureF.toFixed(1)}°F exceeds the 103.0°F emergency threshold. Call 108 / 112 immediately.`
          }, inputText);
        }

        session.state = STATES.PROBING_ASSOCIATED;
        const prompt = buildTurn2Prompt(session.slots);
        return {
          handled: true,
          state: session.state,
          disposition: null,
          module0Triggered: false,
          shortCircuited: false,
          question: prompt.question,
          chips: prompt.chips,
          session: getSession()
        };
      }

      if (session.state === STATES.PROBING_ASSOCIATED) {
        const flags = extractAssociatedFlags(inputText);
        session.slots.associatedFlags = flags;
        const disposition = computeDisposition(session.slots);
        session.disposition = disposition;
        session.homeMonitoringSteps = buildHomeMonitoringSteps(disposition, session.slots);

        if (disposition === 'severe') {
          session.state = STATES.ESCALATED_SOS;
          return {
            handled: true,
            state: session.state,
            disposition: 'severe',
            module0Triggered: false,
            shortCircuited: true,
            advice: `🚨 URGENT ESCALATION: Associated neurological warning signs (${flags.join(', ')}) detected with ${session.slots.chiefSymptomLabel}. Seek emergency medical care or call 108 immediately.`,
            reason: flags.join(', '),
            chips: [],
            session: getSession()
          };
        }

        session.state = STATES.DISPOSITION_READY;
        return {
          handled: true,
          state: session.state,
          disposition,
          module0Triggered: false,
          shortCircuited: false,
          homeMonitoringSteps: session.homeMonitoringSteps.slice(),
          familyAlertEligible: disposition === 'moderate',
          recheckEligible: disposition === 'moderate',
          chips: [],
          session: getSession()
        };
      }

      return { handled: false, state: session.state };
    }

    function markClosed(statusText) {
      if (!session) return null;
      const nowMs = nowFn();
      session.state = STATES.CLOSED;
      session.closedAt = new Date(nowMs).toISOString();
      session.updatedAt = session.closedAt;
      if (statusText) session.familySummaryStatus = statusText;
      return getSession();
    }

    return {
      start,
      handleTurn,
      getSession,
      markClosed,
      reset
    };
  }

  // ── Storage Helpers (localStorage-safe) ──
  function readJsonStorage(storage, key, fallback) {
    if (!storage || typeof storage.getItem !== 'function') return fallback;
    try {
      const raw = storage.getItem(key);
      if (!raw) return fallback;
      const parsed = JSON.parse(raw);
      return parsed !== null && parsed !== undefined ? parsed : fallback;
    } catch (_) {
      return fallback;
    }
  }

  function writeJsonStorage(storage, key, value) {
    if (!storage || typeof storage.setItem !== 'function') return false;
    try {
      storage.setItem(key, JSON.stringify(value));
      return true;
    } catch (_) {
      return false;
    }
  }

  function readFamilyContactFromStorage(storage) {
    const primary = readJsonStorage(storage, STORAGE_KEYS.FAMILY_CONTACT, null);
    const legacy = readJsonStorage(storage, STORAGE_KEYS.LEGACY_CONTACT, null);
    const email = String((primary && primary.email) || (legacy && legacy.email) || '').trim();
    const phone = String((primary && primary.phone) || (legacy && legacy.phone) || '').trim();
    const name = String((primary && primary.name) || (legacy && legacy.name) || '').trim();
    return { email, phone, name };
  }

  function buildFamilySummaryPayload(session, options) {
    const opts = options || {};
    const nowMs = opts.nowMs || Date.now();
    const recheckIso = new Date(nowMs + RECHECK_DELAY_MS).toISOString();
    const slots = session.slots || {};
    const tempStr = slots.temperatureF != null ? `${slots.temperatureF.toFixed(1)}°F` : null;
    return {
      sessionId: session.sessionId,
      patientName: opts.patientName || 'Patient',
      familyEmail: opts.familyEmail || '',
      familyPhone: opts.familyPhone || '',
      chiefSymptom: slots.chiefSymptomLabel || slots.chiefSymptom || 'Health check',
      severity: slots.severity || session.disposition || 'moderate',
      duration: slots.duration || 'Not specified',
      temperature: tempStr,
      associatedFlags: Array.isArray(slots.associatedFlags) ? slots.associatedFlags : [],
      disposition: session.disposition || 'moderate',
      homeMonitoringSteps: Array.isArray(session.homeMonitoringSteps) ? session.homeMonitoringSteps : [],
      recheckAt: session.disposition === 'moderate' ? recheckIso : null,
      urgency: opts.urgency || (session.disposition === 'severe' ? 'urgent' : 'routine'),
      timestamp: new Date(nowMs).toISOString(),
      demoMode: Boolean(opts.demoMode)
    };
  }

  /**
   * Post-Consultation Risk Classifier + Family Summary + Offline Queue + 4-6h Recheck
   */
  function createConsultationCoordinator(deps) {
    const d = deps || {};
    const storage = d.storage || (typeof localStorage !== 'undefined' ? localStorage : null);
    const fetchFn = d.fetch || (typeof fetch === 'function' ? fetch : null);
    const isOnlineFn = typeof d.isOnline === 'function'
      ? d.isOnline
      : () => (typeof navigator === 'undefined' ? true : navigator.onLine !== false);
    const nowFn = typeof d.now === 'function' ? d.now : () => Date.now();
    const getApiBase = typeof d.getApiBase === 'function'
      ? d.getApiBase
      : () => (typeof globalScope.BACKEND_URL === 'string' ? globalScope.BACKEND_URL : '');
    const getHeadersFn = typeof d.getHeaders === 'function'
      ? d.getHeaders
      : async (h) => (typeof globalScope.nbGetAuthHeaders === 'function' ? await globalScope.nbGetAuthHeaders(h) : h);
    const getPatientName = typeof d.getPatientName === 'function'
      ? d.getPatientName
      : () => 'Patient';
    const isDemoMode = typeof d.isDemoMode === 'function' ? d.isDemoMode : () => false;

    const sentSessionKeys = new Set();
    const lastSentByBucket = { routine: 0, urgent: 0 };

    function saveSessionRecord(session, summaryStatus) {
      const list = readJsonStorage(storage, STORAGE_KEYS.SESSIONS, []);
      const safeList = Array.isArray(list) ? list : [];
      const slots = session.slots || {};
      const record = {
        sessionId: session.sessionId,
        chiefSymptom: slots.chiefSymptomLabel || slots.chiefSymptom || 'Health check',
        severity: slots.severity || session.disposition || 'mild',
        temperatureF: slots.temperatureF ?? null,
        duration: slots.duration || null,
        associatedFlags: Array.isArray(slots.associatedFlags) ? slots.associatedFlags : [],
        disposition: session.disposition || 'mild',
        homeMonitoringSteps: Array.isArray(session.homeMonitoringSteps) ? session.homeMonitoringSteps : [],
        familySummaryStatus: summaryStatus,
        createdAt: session.createdAt,
        updatedAt: new Date(nowFn()).toISOString(),
        closedAt: new Date(nowFn()).toISOString(),
        source: session.source || 'loop_triage_fsm'
      };
      const idx = safeList.findIndex(item => item && item.sessionId === record.sessionId);
      if (idx >= 0) safeList[idx] = record;
      else safeList.unshift(record);
      writeJsonStorage(storage, STORAGE_KEYS.SESSIONS, safeList.slice(0, 50));
      return record;
    }

    function scheduleRecheckForSession(session, customDelayMs) {
      const nowMs = nowFn();
      const delay = typeof customDelayMs === 'number' ? customDelayMs : RECHECK_DELAY_MS;
      const list = readJsonStorage(storage, STORAGE_KEYS.PENDING_RECHECKS, []);
      const safeList = Array.isArray(list) ? list : [];
      const existing = safeList.find(r => r && r.sessionId === session.sessionId && r.status === 'pending');
      if (existing) return existing;

      const slots = session.slots || {};
      const entry = {
        id: `recheck_${nowMs}_${Math.random().toString(36).slice(2, 6)}`,
        sessionId: session.sessionId,
        chiefSymptom: slots.chiefSymptomLabel || slots.chiefSymptom || 'your symptoms',
        disposition: session.disposition || 'moderate',
        scheduledForMs: nowMs + delay,
        createdAt: new Date(nowMs).toISOString(),
        status: 'pending',
        resolvedAt: null,
        outcome: null
      };
      safeList.unshift(entry);
      writeJsonStorage(storage, STORAGE_KEYS.PENDING_RECHECKS, safeList.slice(0, 25));
      return entry;
    }

    function enqueueOfflineSummary(payload) {
      const queue = readJsonStorage(storage, STORAGE_KEYS.PENDING_SUMMARIES, []);
      const safeQueue = Array.isArray(queue) ? queue : [];
      const dedupeIdx = safeQueue.findIndex(
        item => item && item.sessionId === payload.sessionId && item.payload && item.payload.urgency === payload.urgency
      );
      const entry = {
        sessionId: payload.sessionId,
        payload,
        queuedAt: new Date(nowFn()).toISOString(),
        attempts: 1
      };
      if (dedupeIdx >= 0) safeQueue[dedupeIdx] = entry;
      else safeQueue.push(entry);
      writeJsonStorage(storage, STORAGE_KEYS.PENDING_SUMMARIES, safeQueue);
      return entry;
    }

    async function sendSummaryPayload(payload) {
      const nowMs = nowFn();
      const bucket = payload.urgency === 'urgent' ? 'urgent' : 'routine';
      const dedupeKey = `${payload.sessionId}:${bucket}`;

      if (!payload.demoMode && sentSessionKeys.has(dedupeKey)) {
        return { success: true, email_status: 'deduped_session', cooldown_remaining_s: 0 };
      }

      if (!payload.demoMode && bucket === 'routine' && lastSentByBucket.routine > 0) {
        const elapsed = nowMs - lastSentByBucket.routine;
        if (elapsed < COOLDOWN_MS) {
          return {
            success: true,
            email_status: 'cooldown_active',
            cooldown_remaining_s: Math.ceil((COOLDOWN_MS - elapsed) / 1000)
          };
        }
      }

      if (!payload.demoMode && (!payload.familyEmail || !payload.familyEmail.includes('@'))) {
        return { success: true, email_status: 'skipped_no_email', missingFamilyEmail: true };
      }

      if (!payload.demoMode && !isOnlineFn()) {
        enqueueOfflineSummary(payload);
        return { success: true, email_status: 'queued_offline', queued: true };
      }

      if (!fetchFn) {
        enqueueOfflineSummary(payload);
        return { success: false, email_status: 'queued_offline', queued: true };
      }

      try {
        const headers = await getHeadersFn({ 'Content-Type': 'application/json' });
        const resp = await fetchFn(`${getApiBase()}/api/triage/family-summary`, {
          method: 'POST',
          headers,
          body: JSON.stringify(payload)
        });
        if (!resp || !resp.ok) {
          enqueueOfflineSummary(payload);
          return { success: false, email_status: 'queued_offline', queued: true };
        }
        const json = await resp.json().catch(() => ({}));
        if (!payload.demoMode && (json.email_status === 'sent' || json.email_status === 'skipped_smtp_unconfigured' || json.email_status === 'simulated_demo_safe')) {
          sentSessionKeys.add(dedupeKey);
          lastSentByBucket[bucket] = nowMs;
        } else if (!payload.demoMode && json.email_status === 'cooldown_active') {
          lastSentByBucket[bucket] = nowMs;
        }
        return json;
      } catch (_) {
        enqueueOfflineSummary(payload);
        return { success: false, email_status: 'queued_offline', queued: true };
      }
    }

    async function finalizeConsultation(session, overrideOpts) {
      if (!session) return null;
      const opts = overrideOpts || {};
      const disposition = session.disposition || 'mild';

      if (disposition === 'mild') {
        const record = saveSessionRecord(session, 'skipped_mild');
        return {
          disposition: 'mild',
          email_status: 'skipped_mild',
          recheckScheduled: null,
          record
        };
      }

      const contact = readFamilyContactFromStorage(storage);
      const demo = Boolean(opts.demoMode !== undefined ? opts.demoMode : isDemoMode());
      const payload = buildFamilySummaryPayload(session, {
        nowMs: nowFn(),
        patientName: opts.patientName || getPatientName(),
        familyEmail: opts.familyEmail !== undefined ? opts.familyEmail : contact.email,
        familyPhone: opts.familyPhone !== undefined ? opts.familyPhone : contact.phone,
        urgency: disposition === 'severe' ? 'urgent' : 'routine',
        demoMode: demo
      });

      const recheck = disposition === 'moderate' ? scheduleRecheckForSession(session) : null;
      const sendRes = await sendSummaryPayload(payload);
      const statusStr = sendRes.email_status || 'unknown';
      const record = saveSessionRecord(session, statusStr);

      return {
        disposition,
        email_status: statusStr,
        missingFamilyEmail: Boolean(sendRes.missingFamilyEmail),
        queued: Boolean(sendRes.queued),
        cooldown_remaining_s: sendRes.cooldown_remaining_s || 0,
        recheckScheduled: recheck,
        record
      };
    }

    async function flushPendingSummaries() {
      if (!isOnlineFn()) return { flushed: 0, remaining: getPendingSummaries().length };
      const queue = readJsonStorage(storage, STORAGE_KEYS.PENDING_SUMMARIES, []);
      if (!Array.isArray(queue) || queue.length === 0) return { flushed: 0, remaining: 0 };

      const remaining = [];
      let flushed = 0;
      for (const item of queue) {
        if (!item || !item.payload) continue;
        const res = await sendSummaryPayload(item.payload);
        if (res && !res.queued) {
          flushed += 1;
        } else {
          remaining.push({ ...item, attempts: (item.attempts || 1) + 1 });
        }
      }
      writeJsonStorage(storage, STORAGE_KEYS.PENDING_SUMMARIES, remaining);
      return { flushed, remaining: remaining.length };
    }

    function getDueRechecks() {
      const nowMs = nowFn();
      const list = readJsonStorage(storage, STORAGE_KEYS.PENDING_RECHECKS, []);
      if (!Array.isArray(list)) return [];
      return list.filter(r => r && r.status === 'pending' && Number(r.scheduledForMs) <= nowMs);
    }

    function fastForwardOrSeedRecheckForDemo(defaultSymptom) {
      const nowMs = nowFn();
      const list = readJsonStorage(storage, STORAGE_KEYS.PENDING_RECHECKS, []);
      const safeList = Array.isArray(list) ? list : [];
      const pending = safeList.find(r => r && r.status === 'pending');
      if (pending) {
        pending.scheduledForMs = nowMs - 1000;
        writeJsonStorage(storage, STORAGE_KEYS.PENDING_RECHECKS, safeList);
        return pending;
      }
      const seeded = {
        id: `recheck_demo_${nowMs}`,
        sessionId: `demo_session_${nowMs}`,
        chiefSymptom: defaultSymptom || 'Fever',
        disposition: 'moderate',
        scheduledForMs: nowMs - 1000,
        createdAt: new Date(nowMs - RECHECK_DELAY_MS).toISOString(),
        status: 'pending',
        resolvedAt: null,
        outcome: null
      };
      safeList.unshift(seeded);
      writeJsonStorage(storage, STORAGE_KEYS.PENDING_RECHECKS, safeList);
      return seeded;
    }

    async function resolveRecheck(recheckId, outcome, resolveOpts) {
      const nowMs = nowFn();
      const opts = resolveOpts || {};
      const cleanOutcome = String(outcome || '').toLowerCase();
      const list = readJsonStorage(storage, STORAGE_KEYS.PENDING_RECHECKS, []);
      const safeList = Array.isArray(list) ? list : [];
      const entry = safeList.find(r => r && r.id === recheckId) || safeList.find(r => r && r.status === 'pending');
      if (!entry) return { ok: false, error: 'Recheck not found' };

      entry.status = cleanOutcome;
      entry.outcome = cleanOutcome;
      entry.resolvedAt = new Date(nowMs).toISOString();
      writeJsonStorage(storage, STORAGE_KEYS.PENDING_RECHECKS, safeList);

      if (cleanOutcome === 'better') {
        return {
          ok: true,
          outcome: 'better',
          escalated: false,
          message: `Glad to hear your ${entry.chiefSymptom} is better! This follow-up has been marked resolved.`
        };
      }

      const contact = readFamilyContactFromStorage(storage);
      const demo = Boolean(opts.demoMode !== undefined ? opts.demoMode : isDemoMode());

      if (cleanOutcome === 'same') {
        const samePayload = {
          sessionId: `${entry.sessionId}_recheck_same`,
          patientName: opts.patientName || getPatientName(),
          familyEmail: opts.familyEmail !== undefined ? opts.familyEmail : contact.email,
          familyPhone: opts.familyPhone !== undefined ? opts.familyPhone : contact.phone,
          chiefSymptom: `${entry.chiefSymptom} (persisting after 4-6h)`,
          severity: 'moderate',
          duration: '4-6h follow-up unchanged',
          associatedFlags: ['persistent_symptoms'],
          disposition: 'moderate',
          homeMonitoringSteps: [
            'Symptoms unchanged after 4–6 hours — schedule a doctor consultation within 24 hours.',
            'Continue hydration and monitor for any red-flag escalation.'
          ],
          urgency: 'routine',
          timestamp: new Date(nowMs).toISOString(),
          demoMode: demo
        };
        const emailRes = await sendSummaryPayload(samePayload);
        return {
          ok: true,
          outcome: 'same',
          escalated: false,
          email_status: emailRes.email_status,
          message: `Since ${entry.chiefSymptom} is unchanged, we recommend scheduling a doctor consultation.`
        };
      }

      // 'worse' -> immediately upgrade risk, email family urgently, prompt urgent doctor/SOS
      const urgentPayload = {
        sessionId: `${entry.sessionId}_recheck_worse`,
        patientName: opts.patientName || getPatientName(),
        familyEmail: opts.familyEmail !== undefined ? opts.familyEmail : contact.email,
        familyPhone: opts.familyPhone !== undefined ? opts.familyPhone : contact.phone,
        chiefSymptom: `${entry.chiefSymptom} (WORSENED at 4-6h follow-up)`,
        severity: 'severe',
        duration: 'Worsened over 4-6h',
        associatedFlags: ['worsening_on_recheck'],
        disposition: 'severe',
        homeMonitoringSteps: [
          'Patient reported symptoms worsened on 4–6h re-check.',
          'Seek urgent physician evaluation or call 108 / 112 immediately.'
        ],
        urgency: 'urgent',
        timestamp: new Date(nowMs).toISOString(),
        demoMode: demo
      };
      const urgentRes = await sendSummaryPayload(urgentPayload);
      return {
        ok: true,
        outcome: 'worse',
        escalated: true,
        upgradedDisposition: 'severe',
        email_status: urgentRes.email_status,
        message: `🚨 Symptoms worsened (${entry.chiefSymptom}). Family alerted urgently — please consult a doctor immediately or call 108.`
      };
    }

    function getSessions() {
      const list = readJsonStorage(storage, STORAGE_KEYS.SESSIONS, []);
      return Array.isArray(list) ? list : [];
    }

    function getPendingSummaries() {
      const list = readJsonStorage(storage, STORAGE_KEYS.PENDING_SUMMARIES, []);
      return Array.isArray(list) ? list : [];
    }

    function getPendingRechecks() {
      const list = readJsonStorage(storage, STORAGE_KEYS.PENDING_RECHECKS, []);
      return Array.isArray(list) ? list : [];
    }

    return {
      finalizeConsultation,
      flushPendingSummaries,
      getDueRechecks,
      fastForwardOrSeedRecheckForDemo,
      resolveRecheck,
      getSessions,
      getPendingSummaries,
      getPendingRechecks,
      scheduleRecheckForSession
    };
  }

  // ── Browser UI Controller ──
  function initBrowserController() {
    if (typeof document === 'undefined' || typeof window === 'undefined') return null;

    const fsm = createTriageFsm();
    const isDemoUrl = () => {
      try {
        return new URLSearchParams(window.location.search || '').get('demo') === '1';
      } catch (_) {
        return false;
      }
    };

    const coordinator = createConsultationCoordinator({
      isDemoMode: () => false, // Always honor user's configured email if set, or skip cleanly
      getPatientName: () => {
        const el = document.getElementById('profileName');
        const txt = el ? String(el.textContent || '').trim() : '';
        if (txt && txt !== 'Loading...' && txt !== 'Guest User') return txt;
        return 'Patient';
      }
    });

    let inactivityTimer = null;

    function esc(v) {
      if (typeof globalScope.sanitizeHTML === 'function') return globalScope.sanitizeHTML(v);
      return String(v ?? '')
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
    }

    function formatMd(text) {
      if (typeof globalScope.formatBotMarkdown === 'function') return globalScope.formatBotMarkdown(text);
      return esc(text).replace(/\*\*([^*\n]+?)\*\*/g, '<strong>$1</strong>').replace(/\n/g, '<br>');
    }

    function clearInactivityTimer() {
      if (inactivityTimer) {
        clearTimeout(inactivityTimer);
        inactivityTimer = null;
      }
    }

    function armInactivityAutoEval() {
      clearInactivityTimer();
      inactivityTimer = setTimeout(() => {
        const s = fsm.getSession();
        if (s && s.state === STATES.DISPOSITION_READY) {
          endConsultation({ trigger: 'inactivity_auto_eval' });
        }
      }, INACTIVITY_AUTO_EVAL_MS);
    }

    function updateToolbarUI() {
      const endBtn = document.getElementById('endConsultationBtn');
      const startBtn = document.getElementById('loopTriageStartBtn');
      const demoRecheckBtn = document.getElementById('demoSimulateRecheckBtn');
      const s = fsm.getSession();

      if (endBtn) {
        const canEnd = Boolean(s && s.state !== STATES.IDLE && s.state !== STATES.CLOSED);
        endBtn.style.display = canEnd ? 'inline-flex' : 'none';
      }
      if (startBtn) {
        const active = Boolean(s && (s.state === STATES.PROBING_SEVERITY || s.state === STATES.PROBING_ASSOCIATED));
        startBtn.textContent = active ? '🩺 Triage Active' : '🩺 Loop Triage';
      }
      if (demoRecheckBtn) {
        demoRecheckBtn.style.display = isDemoUrl() ? 'inline-flex' : 'none';
      }
    }

    function appendToChat(el) {
      const chatWin = document.getElementById('chatWindow');
      if (!chatWin) return;
      chatWin.appendChild(el);
      chatWin.scrollTop = chatWin.scrollHeight;
    }

    function renderUserBubble(text) {
      const div = document.createElement('div');
      div.className = 'user-msg';
      div.textContent = text;
      appendToChat(div);
    }

    function showMissingFamilyEmailBanner() {
      if (document.getElementById('loopTriageMissingEmailBanner')) return;
      const banner = document.createElement('div');
      banner.id = 'loopTriageMissingEmailBanner';
      banner.className = 'bot-msg';
      banner.style.cssText = 'border-left:4px solid #f59e0b; background:#fffbeb; color:#92400e; padding:10px 14px; border-radius:10px; margin-top:6px; display:flex; align-items:center; justify-content:space-between; gap:10px; flex-wrap:wrap;';
      banner.innerHTML = `
        <span>👪 <strong>No family email configured.</strong> Add a family email so moderate consultations can notify your caregiver automatically.</span>
        <span style="display:flex; gap:6px;">
          <button type="button" id="loopTriageAddFamilyBtn" style="padding:5px 10px; border-radius:8px; border:1px solid #d97706; background:#fff; color:#92400e; font-weight:700; cursor:pointer;">Add Family Email</button>
          <button type="button" id="loopTriageDismissEmailBannerBtn" style="padding:5px 8px; border-radius:8px; border:1px solid #cbd5e1; background:#fff; color:#475569; cursor:pointer;">Dismiss</button>
        </span>
      `;
      appendToChat(banner);
      const addBtn = banner.querySelector('#loopTriageAddFamilyBtn');
      const dismissBtn = banner.querySelector('#loopTriageDismissEmailBannerBtn');
      if (addBtn) {
        addBtn.onclick = () => {
          if (typeof globalScope.toggleFamilyContactPanel === 'function') {
            globalScope.toggleFamilyContactPanel();
          }
          const emailInput = document.getElementById('familyContactEmailInput');
          if (emailInput) emailInput.focus();
        };
      }
      if (dismissBtn) {
        dismissBtn.onclick = () => banner.remove();
      }
    }

    function renderProbingCard(result) {
      const card = document.createElement('div');
      card.className = 'bot-msg loop-triage-card';
      card.style.cssText = 'border-left:4px solid #2563eb; background:#eff6ff; color:#1e3a8a; padding:12px 14px; border-radius:10px; margin-top:6px;';
      card.innerHTML = `
        <div style="font-size:0.75rem; font-weight:700; color:#1d4ed8; margin-bottom:6px; letter-spacing:0.4px;">🩺 LOOP TRIAGE · CLINICAL CHECK</div>
        <div class="loop-triage-question">${formatMd(result.question)}</div>
        <div class="loop-triage-chips" style="display:flex; flex-wrap:wrap; gap:6px; margin-top:10px;"></div>
      `;
      const chipsWrap = card.querySelector('.loop-triage-chips');
      (result.chips || []).forEach(chipLabel => {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'loop-triage-chip';
        btn.textContent = chipLabel;
        btn.style.cssText = 'padding:6px 12px; border-radius:999px; border:1px solid #3b82f6; background:#ffffff; color:#1e3a8a; font-size:0.82rem; font-weight:600; cursor:pointer;';
        btn.onclick = () => {
          card.querySelectorAll('.loop-triage-chip').forEach(b => { b.disabled = true; b.style.opacity = '0.6'; });
          submitTriageReply(chipLabel);
        };
        chipsWrap.appendChild(btn);
      });
      appendToChat(card);
    }

    function renderDispositionCard(result) {
      const s = result.session || fsm.getSession();
      const disp = result.disposition;
      const isMod = disp === 'moderate';
      const palette = isMod
        ? { border: '#f59e0b', bg: '#fffbeb', fg: '#78350f', badgeBg: '#d97706', label: 'MODERATE · HOME MONITORING + FAMILY ALERT ELIGIBLE' }
        : { border: '#10b981', bg: '#f0fdf4', fg: '#064e3b', badgeBg: '#059669', label: 'MILD · SELF-CARE ONLY' };

      const stepsList = (result.homeMonitoringSteps || []).map(st => `<li>${esc(st)}</li>`).join('');
      const card = document.createElement('div');
      card.className = 'bot-msg loop-triage-disposition-card';
      card.dataset.disposition = disp;
      card.style.cssText = `border-left:4px solid ${palette.border}; background:${palette.bg}; color:${palette.fg}; padding:14px; border-radius:10px; margin-top:6px;`;
      card.innerHTML = `
        <span style="display:inline-block; background:${palette.badgeBg}; color:#fff; font-size:0.72rem; font-weight:700; padding:3px 10px; border-radius:999px; margin-bottom:8px;">${palette.label}</span>
        <div style="font-weight:700; margin-bottom:6px;">Clinical Disposition Summary (${esc(s?.slots?.chiefSymptomLabel || 'Symptom Check')})</div>
        <div style="font-size:0.86rem; margin-bottom:6px;">
          Severity: <strong>${esc(s?.slots?.severity || disp)}</strong>
          ${s?.slots?.temperatureF != null ? ` · Temp: <strong>${s.slots.temperatureF.toFixed(1)}°F</strong>` : ''}
          ${s?.slots?.duration ? ` · Duration: <strong>${esc(s.slots.duration)}</strong>` : ''}
        </div>
        <ul style="margin:6px 0 10px 18px; padding:0; font-size:0.86rem;">${stepsList}</ul>
        <div style="display:flex; gap:8px; flex-wrap:wrap; align-items:center;">
          <button type="button" class="loop-triage-end-inline-btn" style="padding:7px 14px; border-radius:8px; border:none; background:#1d4ed8; color:#fff; font-weight:700; cursor:pointer; font-size:0.84rem;">✅ End Consultation</button>
          <span style="font-size:0.78rem; opacity:0.85;">${isMod ? 'Family summary & 4h re-check will be scheduled on end (or after 3 min inactivity).' : 'Saved locally to history (no family email sent).'}</span>
        </div>
      `;
      const endInline = card.querySelector('.loop-triage-end-inline-btn');
      if (endInline) {
        endInline.onclick = () => endConsultation({ trigger: 'inline_button' });
      }
      appendToChat(card);
      armInactivityAutoEval();
    }

    async function handleSevereEscalation(result) {
      clearInactivityTimer();
      const s = result.session || fsm.getSession();
      const card = document.createElement('div');
      card.className = 'bot-msg loop-triage-emergency-card';
      card.style.cssText = 'border-left:4px solid #dc2626; background:#fef2f2; color:#7f1d1d; padding:14px; border-radius:10px; margin-top:6px;';
      card.innerHTML = `
        <span style="display:inline-block; background:#dc2626; color:#fff; font-size:0.72rem; font-weight:700; padding:3px 10px; border-radius:999px; margin-bottom:8px;">CRITICAL / EMERGENCY · MODULE 0 SHORT-CIRCUIT</span>
        <div style="font-weight:700; margin-bottom:8px;">${formatMd(result.advice)}</div>
        <div style="display:flex; gap:8px; flex-wrap:wrap;">
          <a href="tel:108" style="display:inline-block; padding:8px 14px; border-radius:8px; background:#dc2626; color:#fff; font-weight:700; text-decoration:none; font-size:0.85rem;">🚑 Call 108 Now</a>
          <button type="button" class="loop-triage-open-sos-btn" style="padding:8px 14px; border-radius:8px; border:1px solid #dc2626; background:#fff; color:#b91c1c; font-weight:700; cursor:pointer; font-size:0.85rem;">🚨 Open SOS Modal</button>
        </div>
      `;
      const sosBtn = card.querySelector('.loop-triage-open-sos-btn');
      if (sosBtn) {
        sosBtn.onclick = () => {
          if (typeof globalScope.triggerSOSModal === 'function') {
            globalScope.triggerSOSModal(result.advice);
          }
        };
      }
      appendToChat(card);

      if (typeof globalScope.triggerSOSModal === 'function') {
        globalScope.triggerSOSModal(result.advice);
      }

      // Severe escalates immediately without waiting for chat end
      await coordinator.finalizeConsultation(s);
      updateToolbarUI();
    }

    async function renderRecheckCard(recheckEntry) {
      if (!recheckEntry) return;
      const existing = document.getElementById(`loopRecheckCard_${recheckEntry.id}`);
      if (existing) return;

      const card = document.createElement('div');
      card.id = `loopRecheckCard_${recheckEntry.id}`;
      card.className = 'bot-msg loop-triage-recheck-card';
      card.style.cssText = 'border-left:4px solid #7c3aed; background:#f5f3ff; color:#4c1d95; padding:14px; border-radius:10px; margin-top:6px;';
      card.innerHTML = `
        <div style="font-size:0.74rem; font-weight:700; color:#6d28d9; margin-bottom:6px;">⏱️ 4–6 HOUR FOLLOW-UP CHECK</div>
        <div style="font-weight:700; margin-bottom:10px;">Earlier you reported <strong>${esc(recheckEntry.chiefSymptom)}</strong>. How are you feeling now?</div>
        <div class="loop-recheck-actions" style="display:flex; gap:8px; flex-wrap:wrap;">
          <button type="button" data-outcome="better" style="padding:7px 14px; border-radius:8px; border:1px solid #059669; background:#ecfdf5; color:#065f46; font-weight:700; cursor:pointer;">✅ Better</button>
          <button type="button" data-outcome="same" style="padding:7px 14px; border-radius:8px; border:1px solid #d97706; background:#fffbeb; color:#92400e; font-weight:700; cursor:pointer;">➖ Same</button>
          <button type="button" data-outcome="worse" style="padding:7px 14px; border-radius:8px; border:1px solid #dc2626; background:#fef2f2; color:#991b1b; font-weight:700; cursor:pointer;">🚨 Worse</button>
        </div>
        <div class="loop-recheck-status" style="margin-top:8px; font-size:0.85rem;"></div>
      `;
      const statusEl = card.querySelector('.loop-recheck-status');
      card.querySelectorAll('button[data-outcome]').forEach(btn => {
        btn.onclick = async () => {
          card.querySelectorAll('button[data-outcome]').forEach(b => { b.disabled = true; b.style.opacity = '0.6'; });
          const outcome = btn.getAttribute('data-outcome');
          const res = await coordinator.resolveRecheck(recheckEntry.id, outcome);
          if (statusEl) {
            statusEl.innerHTML = formatMd(res.message || 'Follow-up updated.');
          }
          if (outcome === 'worse') {
            card.style.borderLeftColor = '#dc2626';
            card.style.background = '#fef2f2';
            card.style.color = '#7f1d1d';
            if (typeof globalScope.triggerSOSModal === 'function') {
              globalScope.triggerSOSModal(res.message);
            }
          }
        };
      });
      appendToChat(card);
    }

    async function endConsultation(opts) {
      clearInactivityTimer();
      const s = fsm.getSession();
      if (!s || s.state === STATES.IDLE || s.state === STATES.CLOSED) return null;

      // If still probing when user clicks End Consultation, synthesize current disposition safely
      if (s.state === STATES.PROBING_SEVERITY || s.state === STATES.PROBING_ASSOCIATED) {
        s.disposition = computeDisposition(s.slots);
        s.homeMonitoringSteps = buildHomeMonitoringSteps(s.disposition, s.slots);
      }

      const outcome = await coordinator.finalizeConsultation(s, opts);
      fsm.markClosed(outcome ? outcome.email_status : 'closed');
      updateToolbarUI();

      const note = document.createElement('div');
      note.className = 'bot-msg loop-triage-closed-note';
      note.style.cssText = 'border-left:4px solid #0284c7; background:#f0f9ff; color:#0c4a6e; padding:10px 14px; border-radius:10px; margin-top:6px; font-size:0.88rem;';
      if (outcome && outcome.disposition === 'mild') {
        note.textContent = '✅ Consultation ended. Mild symptoms saved quietly to your local history (no family email sent).';
      } else if (outcome && outcome.queued) {
        note.textContent = '✅ Consultation ended. Offline mode detected — family summary queued and will auto-send when back online. 4h re-check scheduled.';
      } else if (outcome && outcome.missingFamilyEmail) {
        note.textContent = '✅ Consultation ended & 4h re-check scheduled. Add a family email below to enable caregiver alerts.';
        showMissingFamilyEmailBanner();
      } else if (outcome && outcome.email_status === 'cooldown_active') {
        note.textContent = `✅ Consultation ended & 4h re-check scheduled. Family email throttled by 5-minute anti-spam cooldown (${outcome.cooldown_remaining_s}s remaining).`;
      } else {
        note.textContent = `✅ Consultation ended (${outcome?.disposition || 'moderate'}). Family summary status: ${outcome?.email_status || 'saved'}. 4h re-check scheduled.`;
      }
      appendToChat(note);
      return outcome;
    }

    async function submitTriageReply(text) {
      const clean = String(text || '').trim();
      if (!clean) return { handled: false };
      renderUserBubble(clean);
      const result = fsm.handleTurn(clean);
      if (!result.handled) return result;
      if (result.state === STATES.ESCALATED_SOS) {
        await handleSevereEscalation(result);
      } else if (result.state === STATES.DISPOSITION_READY) {
        renderDispositionCard(result);
      } else {
        renderProbingCard(result);
      }
      updateToolbarUI();
      return result;
    }

    /**
     * Called by sendMessage() in frontend/index.html BEFORE /api/chat.
     * Returns { handled: true } when Loop Triage owns the turn locally.
     */
    async function onChatSubmit(userText) {
      const clean = String(userText || '').trim();
      if (!clean) return { handled: false };

      const cur = fsm.getSession();
      const inActiveLoop = Boolean(cur && (cur.state === STATES.PROBING_SEVERITY || cur.state === STATES.PROBING_ASSOCIATED));

      if (inActiveLoop) {
        clearInactivityTimer();
        const result = fsm.handleTurn(clean);
        if (result.state === STATES.ESCALATED_SOS) {
          await handleSevereEscalation(result);
        } else if (result.state === STATES.DISPOSITION_READY) {
          renderDispositionCard(result);
        } else {
          renderProbingCard(result);
        }
        updateToolbarUI();
        return { handled: true, result };
      }

      // Turn 0: Module 0 always screens first
      const m0 = screenModule0RedFlags(clean, null);
      if (m0.triggered) {
        const result = fsm.start(clean);
        await handleSevereEscalation(result);
        return { handled: true, result };
      }

      // Turn 0: Module 1 active symptom starts deterministic local loop triage
      const detected = detectProbingSymptom(clean);
      if (detected) {
        const result = fsm.start(clean);
        if (result.handled) {
          if (result.state === STATES.ESCALATED_SOS) {
            await handleSevereEscalation(result);
          } else {
            renderProbingCard(result);
          }
          updateToolbarUI();
          return { handled: true, result };
        }
      }

      return { handled: false };
    }

    function startManualTriage(symptomText) {
      const promptText = symptomText || 'I want a clinical symptom check (fever, headache, dizziness, numbness, vomiting, or weakness)';
      const cur = fsm.getSession();
      if (!cur || cur.state === STATES.CLOSED || cur.state === STATES.IDLE) {
        const res = fsm.start('fever', { chiefSymptom: 'symptom', chiefSymptomLabel: 'Active Symptom Check' });
        if (res.handled) {
          renderProbingCard({
            question: 'Started **Loop Triage** (NHS Pathways safety check). Select or type your main symptom and severity/duration:',
            chips: [
              'Fever · Moderate (101.5°F / 1–3 days)',
              'Headache · Mild (<24 hours)',
              'Dizziness · Moderate (1–3 days)',
              'Post-fever weakness · Mild (<24 hours)'
            ]
          });
          fsm.reset();
          updateToolbarUI();
        }
      } else {
        onChatSubmit(promptText);
      }
    }

    function checkAndRenderDueRechecks() {
      const due = coordinator.getDueRechecks();
      for (const item of due) {
        renderRecheckCard(item);
      }
    }

    function simulateSixHourFollowUp() {
      const s = fsm.getSession();
      const chief = (s && s.slots && s.slots.chiefSymptomLabel) || 'Fever';
      const entry = coordinator.fastForwardOrSeedRecheckForDemo(chief);
      renderRecheckCard(entry);
      return entry;
    }

    function handleHealthwatchAnomaly(evt) {
      const detail = evt && evt.detail;
      if (!detail || !detail.level) return;
      if (Number(detail.level) === 1) {
        const reason = detail.reason || 'Elevated vitals';
        const cur = fsm.getSession();
        if (!cur || cur.state === STATES.IDLE || cur.state === STATES.CLOSED) {
          const card = document.createElement('div');
          card.className = 'bot-msg loop-triage-event-prompt';
          card.style.cssText = 'border-left:4px solid #f59e0b; background:#fffbeb; color:#78350f; padding:12px 14px; border-radius:10px; margin-top:6px;';
          card.innerHTML = `
            <div style="font-weight:700; margin-bottom:6px;">⌚ HealthWatch Notice: ${esc(reason)}</div>
            <div style="font-size:0.86rem; margin-bottom:8px;">Would you like to run a quick 2-step Loop Triage symptom check?</div>
            <button type="button" class="loop-triage-hw-start-btn" style="padding:6px 12px; border-radius:8px; border:1px solid #d97706; background:#fff; color:#92400e; font-weight:700; cursor:pointer;">🩺 Start Symptom Check</button>
          `;
          const btn = card.querySelector('.loop-triage-hw-start-btn');
          if (btn) {
            btn.onclick = () => submitTriageReply(`I have ${reason}`);
          }
          appendToChat(card);
        }
      }
    }

    function handleNeuroscoreDecline(evt) {
      const detail = evt && evt.detail ? evt.detail : {};
      const reason = detail.reason || 'NeuroScore decline detected';
      const card = document.createElement('div');
      card.className = 'bot-msg loop-triage-neuro-prompt';
      card.style.cssText = 'border-left:4px solid #7c3aed; background:#f5f3ff; color:#4c1d95; padding:12px 14px; border-radius:10px; margin-top:6px;';
      card.innerHTML = `
        <div style="font-weight:700; margin-bottom:6px;">🧠 NeuroScore Trend Alert: ${esc(reason)}</div>
        <div style="font-size:0.86rem; margin-bottom:8px;">Let's check for any accompanying neurological symptoms (dizziness, headache, numbness, confusion).</div>
        <button type="button" class="loop-triage-ns-start-btn" style="padding:6px 12px; border-radius:8px; border:1px solid #7c3aed; background:#fff; color:#5b21b6; font-weight:700; cursor:pointer;">🩺 Check Symptoms Now</button>
      `;
      const btn = card.querySelector('.loop-triage-ns-start-btn');
      if (btn) {
        btn.onclick = () => submitTriageReply('I am feeling dizziness and weakness');
      }
      appendToChat(card);
    }

    function bindEvents() {
      window.addEventListener('online', () => {
        coordinator.flushPendingSummaries();
      });
      window.addEventListener('healthwatch:anomaly', handleHealthwatchAnomaly);
      window.addEventListener('neuroscore:decline', handleNeuroscoreDecline);

      const startBtn = document.getElementById('loopTriageStartBtn');
      if (startBtn) startBtn.onclick = () => startManualTriage();

      const endBtn = document.getElementById('endConsultationBtn');
      if (endBtn) endBtn.onclick = () => endConsultation({ trigger: 'toolbar_button' });

      const demoRecheckBtn = document.getElementById('demoSimulateRecheckBtn');
      if (demoRecheckBtn) demoRecheckBtn.onclick = () => simulateSixHourFollowUp();

      updateToolbarUI();
      checkAndRenderDueRechecks();
      if (typeof navigator === 'undefined' || navigator.onLine !== false) {
        coordinator.flushPendingSummaries();
      }
    }

    if (document.readyState === 'loading') {
      document.addEventListener('DOMContentLoaded', bindEvents);
    } else {
      bindEvents();
    }

    const controller = {
      onChatSubmit,
      submitTriageReply,
      startManualTriage,
      endConsultation,
      simulateSixHourFollowUp,
      checkAndRenderDueRechecks,
      getSession: () => fsm.getSession(),
      resetSession: () => { clearInactivityTimer(); fsm.reset(); updateToolbarUI(); },
      coordinator,
      fsm
    };

    globalScope.LoopTriage = controller;
    return controller;
  }

  return {
    STORAGE_KEYS,
    STATES,
    COOLDOWN_MS,
    INACTIVITY_AUTO_EVAL_MS,
    RECHECK_DELAY_MS,
    screenModule0RedFlags,
    detectProbingSymptom,
    extractSeverityAndDuration,
    extractAssociatedFlags,
    computeDisposition,
    createTriageFsm,
    createConsultationCoordinator,
    buildFamilySummaryPayload,
    initBrowserController
  };
}));
