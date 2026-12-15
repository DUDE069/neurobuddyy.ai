/**
 * NeuroBuddyy.AI — Modular Teleconsultation Upgrade (Pillar 7)
 * - MoHFW Telemedicine Practice Guidelines (2020) & eSanjeevani 3-Tier RMP Directory
 * - Explicit Patient Consent & Identification Check
 * - Read-only Pre-Call Patient Brief (NB_PATIENT_BRIEF via PeerJS DataChannel + Firestore fallback)
 * - RTCPeerConnection.getStats() 2000ms Adaptive Bitrate & Audio-Only Low Data State Machine
 */
(function (global) {
  'use strict';

  const RMP_TIERS = Object.freeze({
    all: {
      id: 'all',
      pillLabel: 'All',
      tierLabel: 'All Registered Medical Practitioners',
      feeLabel: '₹0 – ₹499'
    },
    tier1: {
      id: 'tier1',
      pillLabel: 'Free Govt/PHC RMP',
      tierLabel: 'Tier 1: Govt / PHC / Community Volunteer RMP',
      description: 'Primary triage, red-flag screening & referral guidance',
      feeInr: 0,
      feeLabel: 'Free (₹0)',
      badgeBg: '#dcfce7',
      badgeColor: '#166534'
    },
    tier2: {
      id: 'tier2',
      pillLabel: 'Low-Cost ₹49–₹149 MBBS RMP',
      tierLabel: 'Tier 2: Verified Junior MBBS / General RMP',
      description: 'General follow-ups & routine neurology screening',
      feeInr: 99,
      feeLabel: '₹49–₹149',
      badgeBg: '#dbeafe',
      badgeColor: '#1e40af'
    },
    tier3: {
      id: 'tier3',
      pillLabel: 'Neurologist Specialist',
      tierLabel: 'Tier 3: Verified Neurologist (MD/DM Hub)',
      description: 'Escalated NeuroScore & complex neurological cases',
      feeInr: 399,
      feeLabel: '₹299–₹499',
      badgeBg: '#ede9fe',
      badgeColor: '#5b21b6'
    }
  });

  const DEMO_RMP_SEED_DOCTORS = Object.freeze([
    {
      id: 'demo-rmp-tier1-phc-01',
      name: 'Dr. Ananya Das',
      specialty: 'PHC Medical Officer (Primary Triage)',
      tier: 'tier1',
      feeInr: 0,
      feeLabel: 'Free (₹0)',
      qualification: 'MBBS (Govt PHC / Community Volunteer RMP)',
      rmpRegistrationNo: 'ASSAM-PHC-DEMO-101',
      languages: ['English', 'Assamese', 'Hindi'],
      status: 'available',
      verified: false,
      isDemoSeed: true
    },
    {
      id: 'demo-rmp-tier2-mbbs-01',
      name: 'Dr. Rohan Sharma',
      specialty: 'Junior MBBS / General RMP',
      tier: 'tier2',
      feeInr: 99,
      feeLabel: '₹99 (₹49–₹149)',
      qualification: 'MBBS, General RMP (Routine Neurology Screening)',
      rmpRegistrationNo: 'NMC-MBBS-DEMO-204',
      languages: ['English', 'Hindi', 'Bengali'],
      status: 'available',
      verified: false,
      isDemoSeed: true
    },
    {
      id: 'demo-rmp-tier2-mbbs-02',
      name: 'Dr. Priya Kulkarni',
      specialty: 'General Medicine RMP',
      tier: 'tier2',
      feeInr: 149,
      feeLabel: '₹149 (₹49–₹149)',
      qualification: 'MBBS, Primary Neuro Follow-up RMP',
      rmpRegistrationNo: 'MMC-MBBS-DEMO-218',
      languages: ['English', 'Hindi', 'Marathi'],
      status: 'engaged',
      verified: false,
      isDemoSeed: true
    },
    {
      id: 'demo-rmp-tier3-neuro-01',
      name: 'Dr. Meera Nair',
      specialty: 'Neurologist (MD/DM Hub)',
      tier: 'tier3',
      feeInr: 399,
      feeLabel: '₹399 (₹299–₹499)',
      qualification: 'MD, DM (Neurology) — Specialist Hub',
      rmpRegistrationNo: 'NMC-DM-NEURO-DEMO-309',
      languages: ['English', 'Hindi', 'Malayalam'],
      status: 'available',
      verified: false,
      isDemoSeed: true
    }
  ]);

  const CALL_QUALITY_STATES = Object.freeze({
    HD_VIDEO: 'HD_VIDEO',
    LOW_BITRATE_VIDEO: 'LOW_BITRATE_VIDEO',
    AUDIO_ONLY_LOW_DATA: 'AUDIO_ONLY_LOW_DATA'
  });

  const CALL_QUALITY_LABELS = Object.freeze({
    HD_VIDEO: 'HD Video',
    LOW_BITRATE_VIDEO: 'Low-Bitrate Video',
    AUDIO_ONLY_LOW_DATA: 'Audio-Only Low Data'
  });

  const MOHFW_CONSENT_TEXT = 'I consent to avail teleconsultation with a Registered Medical Practitioner';

  function esc(str) {
    if (typeof global.sanitizeHTML === 'function') return global.sanitizeHTML(str);
    return String(str == null ? '' : str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function safeJsonParse(raw, fallback) {
    try {
      if (!raw || typeof raw !== 'string') return fallback;
      const parsed = JSON.parse(raw);
      return parsed == null ? fallback : parsed;
    } catch (_) {
      return fallback;
    }
  }

  function inferDoctorTier(doctor) {
    if (!doctor || typeof doctor !== 'object') return 'tier2';
    const rawTier = String(doctor.tier || '').toLowerCase().trim();
    if (rawTier === 'tier1' || rawTier === '1') return 'tier1';
    if (rawTier === 'tier2' || rawTier === '2') return 'tier2';
    if (rawTier === 'tier3' || rawTier === '3') return 'tier3';

    if (typeof doctor.feeInr === 'number') {
      if (doctor.feeInr === 0) return 'tier1';
      if (doctor.feeInr >= 200) return 'tier3';
      return 'tier2';
    }

    const combined = `${doctor.specialty || ''} ${doctor.qualification || ''} ${doctor.name || ''}`.toLowerCase();
    if (/(neurolog|neurosurg|neurophys|neurorad|psychiatr|\bdm\b|specialist)/.test(combined)) {
      return 'tier3';
    }
    if (/(phc|govt|government|volunteer|community|free)/.test(combined)) {
      return 'tier1';
    }
    return 'tier2';
  }

  function nbT(key, fallback) {
    try {
      const v = global.NBI18n && typeof global.NBI18n.t === 'function' ? global.NBI18n.t(key) : null;
      return (v && v !== key) ? v : fallback;
    } catch (_) { return fallback; }
  }

  function isOfficialOwnerDoctor(d) {
    if (!d || typeof d !== 'object') return false;
    if (global.nbIsOfficialOwnerDoctor) { try { return !!global.nbIsOfficialOwnerDoctor(d); } catch (_) {} }
    if (d.isDemoSeed === true || d.isDemo === true || d.demoMode === true) return false;
    if (d.official === true || d.isOfficial === true || d.owner === true || d.isOwner === true) return true;
    return String(d.name || '').trim().toLowerCase() === 'ariyan abedin';
  }

  function doctorBadgeHtml(doctor, small) {
    const pad = small ? '1px 6px' : '2px 8px';
    const fs = small ? '0.68rem' : '0.75rem';
    const base = 'display:inline-block;margin-left:4px;padding:' + pad + ';border-radius:999px;font-size:' + fs + ';font-weight:700;';
    if (isOfficialOwnerDoctor(doctor)) {
      return '<span style="' + base + 'background:#2563eb;color:#ffffff;">' + esc(nbT('doctor_badge_official', 'Official · Owner')) + '</span>';
    }
    if (doctor && doctor.verified === true) {
      return '<span style="' + base + 'background:#dcfce7;color:#166534;">' + esc(nbT('doctor_badge_verified', 'Verified RMP')) + '</span>';
    }
    return '<span style="' + base + 'background:#fef3c7;color:#92400e;">' + esc(nbT('doctor_badge_demo', 'Demo · Test Clinician')) + '</span>';
  }

  function normalizeDoctorProfile(doctor) {
    const src = doctor && typeof doctor === 'object' ? doctor : {};
    const tier = inferDoctorTier(src);
    const tierMeta = RMP_TIERS[tier] || RMP_TIERS.tier2;
    const isVerified = src.verified === true;
    const feeInr = typeof src.feeInr === 'number' ? src.feeInr : tierMeta.feeInr;
    const feeLabel = src.feeLabel || (feeInr === 0 ? 'Free (₹0)' : tierMeta.feeLabel);
    const status = (src.status === 'available' || src.status === 'engaged') ? src.status : 'offline';
    const officialOwner = isOfficialOwnerDoctor(src);

    return {
      ...src,
      id: String(src.id || src.userId || src.rmpRegistrationNo || 'doc-unknown'),
      name: String(src.name || 'Clinician'),
      specialty: String(src.specialty || 'General Medicine RMP'),
      qualification: String(src.qualification || (tier === 'tier3' ? 'MD/DM Specialist' : tier === 'tier1' ? 'PHC / Community RMP' : 'MBBS / General RMP')),
      tier,
      tierLabel: tierMeta.tierLabel,
      feeInr,
      feeLabel,
      rmpRegistrationNo: String(src.rmpRegistrationNo || src.medicalLicense || (isVerified ? 'NMC-VERIFIED' : 'DEMO-RMP-SEED')),
      status,
      verified: isVerified,
      officialOwner,
      verificationBadge: officialOwner ? nbT('doctor_badge_official', 'Official · Owner') : (isVerified ? 'Verified RMP' : nbT('doctor_badge_demo', 'Demo · Test Clinician')),
      languages: Array.isArray(src.languages) ? src.languages : ['English', 'Hindi'],
      isDemoSeed: Boolean(src.isDemoSeed)
    };
  }

  function mergeDoctorsWithSeeds(firestoreDoctors) {
    const list = Array.isArray(firestoreDoctors) ? firestoreDoctors : [];
    const seenIds = new Set();
    const merged = [];

    for (const raw of list) {
      if (!raw || typeof raw !== 'object') continue;
      const norm = normalizeDoctorProfile(raw);
      if (!seenIds.has(norm.id)) {
        seenIds.add(norm.id);
        merged.push(norm);
      }
    }
    for (const seed of DEMO_RMP_SEED_DOCTORS) {
      const norm = normalizeDoctorProfile(seed);
      if (!seenIds.has(norm.id)) {
        seenIds.add(norm.id);
        merged.push(norm);
      }
    }
    return merged;
  }

  function filterDoctorsByTier(doctors, tierId, options) {
    const opts = options || {};
    const includeDemo = opts.includeDemo !== undefined ? Boolean(opts.includeDemo) : true;
    const activeTier = (tierId && RMP_TIERS[tierId]) ? tierId : 'all';
    const normalized = (Array.isArray(doctors) ? doctors : []).map(normalizeDoctorProfile);

    return normalized.filter(doc => {
      if (!includeDemo && doc.verified !== true) return false;
      if (activeTier !== 'all' && doc.tier !== activeTier) return false;
      return true;
    });
  }

  function validateMoHFWConsent(input) {
    const data = input && typeof input === 'object' ? input : {};
    const patientName = String(data.patientName || '').trim();
    const ageNum = Number(data.age);
    const consultationType = data.consultationType === 'followup' ? 'followup' : 'first';
    const consentGiven = data.consentGiven === true;

    const errors = [];
    if (patientName.length < 2) {
      errors.push('Please enter the patient full name (at least 2 characters).');
    }
    if (!Number.isFinite(ageNum) || ageNum < 1 || ageNum > 120) {
      errors.push('Please enter a valid patient age between 1 and 120.');
    }
    if (!consentGiven) {
      errors.push('Explicit MoHFW consent is required before initiating teleconsultation.');
    }

    return {
      valid: errors.length === 0,
      errors,
      record: {
        patientName,
        age: Number.isFinite(ageNum) ? Math.round(ageNum) : null,
        consultationType,
        consentGiven,
        consentText: MOHFW_CONSENT_TEXT,
        consentTimestamp: data.consentTimestamp || new Date().toISOString()
      }
    };
  }

  function computeNeuroScoreTrend(historyArr, latestObj) {
    const entries = Array.isArray(historyArr) ? historyArr : [];
    const numericScores = entries
      .map(item => {
        if (typeof item === 'number') return item;
        if (item && typeof item === 'object') {
          const val = item.total_score !== undefined ? item.total_score : item.score;
          return typeof val === 'number' ? val : Number(val);
        }
        return NaN;
      })
      .filter(n => Number.isFinite(n));

    if (numericScores.length >= 2) {
      const prev = numericScores[numericScores.length - 2];
      const curr = numericScores[numericScores.length - 1];
      const delta = curr - prev;
      if (delta >= 3) return 'Improving';
      if (delta <= -3) return 'Declining';
      return 'Stable';
    }
    if (latestObj && Number.isFinite(Number(latestObj.total_score !== undefined ? latestObj.total_score : latestObj.score))) {
      return 'Single Reading';
    }
    return 'No Prior Trend';
  }

  function readRecentChiefComplaint(explicitText) {
    if (explicitText && typeof explicitText === 'string' && explicitText.trim()) {
      return explicitText.trim().slice(0, 240);
    }
    try {
      if (typeof document !== 'undefined' && document.querySelectorAll) {
        const userMsgs = document.querySelectorAll('#chatWindow .user-msg');
        if (userMsgs && userMsgs.length > 0) {
          const lastEl = userMsgs[userMsgs.length - 1];
          const text = String(lastEl.textContent || '').replace(/\s+/g, ' ').trim();
          if (text) return text.slice(0, 240);
        }
      }
    } catch (_) {}
    return null;
  }

  function buildPatientBrief(options) {
    const opts = options && typeof options === 'object' ? options : {};
    const storage = opts.storage || (typeof localStorage !== 'undefined' ? localStorage : null);

    // Strictly READ-ONLY access to NeuroScore keys
    let latestRaw = null;
    let historyRaw = null;
    if (opts.latestNeuroScore !== undefined) {
      latestRaw = opts.latestNeuroScore;
    } else if (storage && typeof storage.getItem === 'function') {
      latestRaw = safeJsonParse(storage.getItem('latestNeuroScore'), null);
    }

    if (opts.neuroScoreHistory !== undefined) {
      historyRaw = opts.neuroScoreHistory;
    } else if (storage && typeof storage.getItem === 'function') {
      historyRaw = safeJsonParse(storage.getItem('nb_neuroscore_history'), []);
    }

    let neuroScore = null;
    if (latestRaw && typeof latestRaw === 'object') {
      const rawScore = latestRaw.total_score !== undefined ? latestRaw.total_score : latestRaw.score;
      const numeric = Number(rawScore);
      if (Number.isFinite(numeric)) {
        neuroScore = {
          score: numeric,
          category: String(latestRaw.category || 'Assessed'),
          trend: computeNeuroScoreTrend(historyRaw, latestRaw),
          takenAt: latestRaw.taken_at || latestRaw.takenAt || null,
          riskFlags: Array.isArray(latestRaw.risk_flags) ? latestRaw.risk_flags.slice(0, 5) : []
        };
      }
    }

    // Strictly READ-ONLY access to nbLatestVitalsSnapshot
    const vitalsSrc = opts.vitalsSnapshot !== undefined
      ? opts.vitalsSnapshot
      : (global.nbLatestVitalsSnapshot && typeof global.nbLatestVitalsSnapshot === 'object'
        ? global.nbLatestVitalsSnapshot
        : null);

    let vitals = null;
    if (vitalsSrc && typeof vitalsSrc === 'object') {
      const bpm = Number(vitalsSrc.bpm);
      const tempF = Number(vitalsSrc.tempF);
      const tempC = Number(vitalsSrc.tempC);
      const spo2 = Number(vitalsSrc.spo2);
      const hasAnyVital = Number.isFinite(bpm) || Number.isFinite(tempF) || Number.isFinite(tempC) || Number.isFinite(spo2);
      if (hasAnyVital) {
        vitals = {
          bpm: Number.isFinite(bpm) ? bpm : null,
          tempF: Number.isFinite(tempF) ? tempF : null,
          tempC: Number.isFinite(tempC) ? tempC : null,
          spo2: Number.isFinite(spo2) ? spo2 : null,
          finger: typeof vitalsSrc.finger === 'boolean' ? vitalsSrc.finger : null,
          capturedAt: vitalsSrc.receivedAtMs ? new Date(vitalsSrc.receivedAtMs).toISOString() : null
        };
      }
    }

    const consent = opts.consent && typeof opts.consent === 'object' ? opts.consent : {};
    const patientName = String(opts.patientName || consent.patientName || 'Patient').trim() || 'Patient';
    const rawAge = opts.age !== undefined ? opts.age : consent.age;
    const age = Number.isFinite(Number(rawAge)) ? Math.round(Number(rawAge)) : null;
    const consultationType = (opts.consultationType || consent.consultationType) === 'followup' ? 'followup' : 'first';

    return {
      type: 'NB_PATIENT_BRIEF',
      version: '1.0',
      generatedAt: opts.generatedAt || new Date().toISOString(),
      patient: {
        name: patientName,
        age,
        consultationType
      },
      consent: {
        given: consent.consentGiven !== undefined ? Boolean(consent.consentGiven) : Boolean(opts.consentGiven),
        timestamp: consent.consentTimestamp || opts.consentTimestamp || new Date().toISOString(),
        guideline: 'MoHFW Telemedicine Practice Guidelines 2020'
      },
      neuroScore,
      vitals,
      chiefComplaint: readRecentChiefComplaint(opts.chiefComplaint)
    };
  }

  function extractStatsEntries(statsReport) {
    if (!statsReport) return [];
    if (Array.isArray(statsReport)) return statsReport;
    if (typeof statsReport.forEach === 'function') {
      const list = [];
      statsReport.forEach(item => {
        if (item && typeof item === 'object') list.push(item);
      });
      return list;
    }
    if (typeof statsReport === 'object') {
      return Object.values(statsReport).filter(v => v && typeof v === 'object');
    }
    return [];
  }

  function pickPreferredStat(entries, typeName) {
    const matching = entries.filter(e => e && e.type === typeName);
    if (matching.length === 0) return null;
    const videoMatch = matching.find(e => e.kind === 'video' || e.mediaType === 'video');
    return videoMatch || matching[0];
  }

  function analyzeStatsSnapshot(statsReport, prevSnapshot) {
    const entries = extractStatsEntries(statsReport);
    const remoteInbound = pickPreferredStat(entries, 'remote-inbound-rtp');
    const inbound = pickPreferredStat(entries, 'inbound-rtp');
    const activePair = entries.find(
      e => e && e.type === 'candidate-pair' && (e.state === 'succeeded' || e.nominated === true)
    );

    const source = inbound || remoteInbound || {};
    const curSsrc = source.ssrc !== undefined ? source.ssrc : (remoteInbound && remoteInbound.ssrc !== undefined ? remoteInbound.ssrc : null);
    const curLostRaw = Number(source.packetsLost);
    const curRecvRaw = Number(source.packetsReceived);
    const hasCounterStats = Number.isFinite(curLostRaw) && Number.isFinite(curRecvRaw);

    let ssrcReset = false;
    let deltaLost = 0;
    let deltaReceived = 0;

    if (hasCounterStats) {
      if (
        prevSnapshot &&
        prevSnapshot.hasCounterStats &&
        ((prevSnapshot.ssrc !== null && curSsrc !== null && String(prevSnapshot.ssrc) !== String(curSsrc)) ||
          curRecvRaw < prevSnapshot.packetsReceived ||
          curLostRaw < prevSnapshot.packetsLost)
      ) {
        // SSRC reset or new stream counter reset to 0: establish fresh baseline without false loss spike
        ssrcReset = true;
        deltaLost = 0;
        deltaReceived = Math.max(0, curRecvRaw);
      } else if (prevSnapshot && prevSnapshot.hasCounterStats) {
        // Guard against negative packetsLost deltas caused by duplicate packets
        deltaLost = Math.max(0, curLostRaw - prevSnapshot.packetsLost);
        deltaReceived = Math.max(0, curRecvRaw - prevSnapshot.packetsReceived);
      } else {
        deltaLost = Math.max(0, curLostRaw);
        deltaReceived = Math.max(0, curRecvRaw);
      }
    }

    let packetLossPct = 0;
    if (ssrcReset) {
      packetLossPct = 0;
    } else if (hasCounterStats && (deltaReceived + deltaLost) > 0) {
      packetLossPct = (deltaLost / (deltaReceived + deltaLost)) * 100;
    } else if (remoteInbound && Number.isFinite(Number(remoteInbound.fractionLost))) {
      packetLossPct = Math.max(0, Math.min(100, Number(remoteInbound.fractionLost) * 100));
    }

    if (!ssrcReset && remoteInbound && Number.isFinite(Number(remoteInbound.fractionLost))) {
      const fracPct = Math.max(0, Math.min(100, Number(remoteInbound.fractionLost) * 100));
      if (!hasCounterStats || (deltaReceived === 0 && deltaLost === 0)) {
        packetLossPct = fracPct;
      } else {
        packetLossPct = Math.max(packetLossPct, fracPct);
      }
    }

    let rttMs = null;
    if (remoteInbound && Number.isFinite(Number(remoteInbound.roundTripTime))) {
      rttMs = Math.round(Number(remoteInbound.roundTripTime) * 1000);
    } else if (activePair && Number.isFinite(Number(activePair.currentRoundTripTime))) {
      rttMs = Math.round(Number(activePair.currentRoundTripTime) * 1000);
    }

    let jitterMs = null;
    const jitterSrc = remoteInbound && Number.isFinite(Number(remoteInbound.jitter))
      ? remoteInbound.jitter
      : (inbound && Number.isFinite(Number(inbound.jitter)) ? inbound.jitter : null);
    if (jitterSrc !== null) {
      jitterMs = Math.round(Number(jitterSrc) * 1000 * 10) / 10;
    }

    return {
      packetLossPct: Math.round(Math.max(0, packetLossPct) * 100) / 100,
      rttMs,
      jitterMs,
      ssrcReset,
      deltaLost,
      deltaReceived,
      nextSnapshot: {
        ssrc: curSsrc,
        hasCounterStats,
        packetsLost: Number.isFinite(curLostRaw) ? curLostRaw : 0,
        packetsReceived: Number.isFinite(curRecvRaw) ? curRecvRaw : 0,
        timestamp: Date.now()
      }
    };
  }

  async function applyVideoSenderParameters(pc, config) {
    if (!pc || typeof pc.getSenders !== 'function') return false;
    const cfg = config || {};
    const senders = pc.getSenders() || [];
    const videoSender = senders.find(s => s && s.track && s.track.kind === 'video');
    if (!videoSender || typeof videoSender.getParameters !== 'function' || typeof videoSender.setParameters !== 'function') {
      return false;
    }

    const params = videoSender.getParameters() || {};
    if (!Array.isArray(params.encodings) || params.encodings.length === 0) {
      params.encodings = [{}];
    }
    if (cfg.maxBitrate !== undefined) {
      if (cfg.maxBitrate === null) {
        delete params.encodings[0].maxBitrate;
      } else {
        params.encodings[0].maxBitrate = cfg.maxBitrate;
      }
    }
    if (cfg.scaleResolutionDownBy !== undefined) {
      params.encodings[0].scaleResolutionDownBy = cfg.scaleResolutionDownBy;
    }
    if (cfg.degradationPreference !== undefined) {
      params.degradationPreference = cfg.degradationPreference;
    }

    await videoSender.setParameters(params);
    return true;
  }

  function setOutboundVideoEnabled(stream, enabled) {
    if (!stream || typeof stream.getVideoTracks !== 'function') return false;
    const tracks = stream.getVideoTracks() || [];
    tracks.forEach(track => {
      track.enabled = Boolean(enabled);
    });
    return tracks.length > 0;
  }

  function createCallStatsMonitor(options) {
    const opts = options || {};
    const pollIntervalMs = opts.pollIntervalMs || 2000;
    const getPeerConnection = opts.getPeerConnection || (() => opts.peerConnection || null);
    const getLocalStream = opts.getLocalStream || (() => opts.localStream || null);
    const onStateChange = typeof opts.onStateChange === 'function' ? opts.onStateChange : (() => {});
    const onStatsUpdate = typeof opts.onStatsUpdate === 'function' ? opts.onStatsUpdate : (() => {});

    let state = opts.initialAudioOnly ? CALL_QUALITY_STATES.AUDIO_ONLY_LOW_DATA : CALL_QUALITY_STATES.HD_VIDEO;
    let manualAudioOnly = Boolean(opts.initialAudioOnly);
    let autoDegradedAudioOnly = false;
    let consecutiveModerate = 0;
    let consecutiveSevere = 0;
    let prevSnapshot = null;
    let timerId = null;

    function transition(nextState, reason, metrics) {
      const prevState = state;
      state = nextState;
      onStateChange({
        prevState,
        state: nextState,
        label: CALL_QUALITY_LABELS[nextState],
        reason: reason || '',
        autoSwitchedToAudio: autoDegradedAudioOnly,
        manualAudioOnly,
        metrics: metrics || null
      });
    }

    async function step(mockStatsReport) {
      const pc = getPeerConnection();
      const stream = getLocalStream();

      if (manualAudioOnly) {
        setOutboundVideoEnabled(stream, false);
        if (state !== CALL_QUALITY_STATES.AUDIO_ONLY_LOW_DATA) {
          transition(CALL_QUALITY_STATES.AUDIO_ONLY_LOW_DATA, 'manual_audio_only', null);
        }
        return { state, manualAudioOnly: true, autoSwitchedToAudio: false, metrics: null };
      }

      let rawStats = mockStatsReport;
      if (!rawStats && pc && typeof pc.getStats === 'function') {
        rawStats = await pc.getStats();
      }
      if (!rawStats) {
        return { state, manualAudioOnly, autoSwitchedToAudio: autoDegradedAudioOnly, metrics: null };
      }

      const metrics = analyzeStatsSnapshot(rawStats, prevSnapshot);
      prevSnapshot = metrics.nextSnapshot;
      onStatsUpdate({ state, label: CALL_QUALITY_LABELS[state], metrics });

      const isSevere = metrics.packetLossPct > 10 || (metrics.rttMs !== null && metrics.rttMs > 550);
      const isModerate = metrics.packetLossPct > 5 || (metrics.rttMs !== null && metrics.rttMs > 350);

      if (isSevere) {
        consecutiveSevere += 1;
        consecutiveModerate += 1;
      } else if (isModerate) {
        consecutiveSevere = 0;
        consecutiveModerate += 1;
      } else {
        consecutiveSevere = 0;
        consecutiveModerate = 0;
      }

      if (consecutiveSevere >= 2 && state !== CALL_QUALITY_STATES.AUDIO_ONLY_LOW_DATA) {
        autoDegradedAudioOnly = true;
        setOutboundVideoEnabled(stream, false);
        transition(CALL_QUALITY_STATES.AUDIO_ONLY_LOW_DATA, 'severe_network_degradation', metrics);
      } else if (consecutiveModerate >= 2 && state === CALL_QUALITY_STATES.HD_VIDEO) {
        await applyVideoSenderParameters(pc, {
          maxBitrate: 180000,
          scaleResolutionDownBy: 2,
          degradationPreference: 'maintain-framerate'
        }).catch(() => false);
        transition(CALL_QUALITY_STATES.LOW_BITRATE_VIDEO, 'moderate_network_degradation', metrics);
      }

      return { state, manualAudioOnly, autoSwitchedToAudio: autoDegradedAudioOnly, metrics };
    }

    async function setManualAudioOnly(enabled) {
      manualAudioOnly = Boolean(enabled);
      autoDegradedAudioOnly = false;
      consecutiveModerate = 0;
      consecutiveSevere = 0;
      const stream = getLocalStream();
      const pc = getPeerConnection();

      if (manualAudioOnly) {
        setOutboundVideoEnabled(stream, false);
        transition(CALL_QUALITY_STATES.AUDIO_ONLY_LOW_DATA, 'manual_audio_only', null);
      } else {
        setOutboundVideoEnabled(stream, true);
        await applyVideoSenderParameters(pc, {
          maxBitrate: null,
          scaleResolutionDownBy: 1,
          degradationPreference: 'balanced'
        }).catch(() => false);
        transition(CALL_QUALITY_STATES.HD_VIDEO, 'manual_restore_video', null);
      }
      return state;
    }

    async function restoreVideo() {
      return setManualAudioOnly(false);
    }

    function start() {
      stop();
      if (manualAudioOnly) {
        setOutboundVideoEnabled(getLocalStream(), false);
        transition(CALL_QUALITY_STATES.AUDIO_ONLY_LOW_DATA, 'manual_audio_only', null);
      } else {
        transition(state, 'monitor_started', null);
      }
      timerId = setInterval(() => {
        step().catch(() => {});
      }, pollIntervalMs);
    }

    function stop() {
      if (timerId) {
        clearInterval(timerId);
        timerId = null;
      }
    }

    return {
      getState: () => state,
      isManualAudioOnly: () => manualAudioOnly,
      isAutoAudioOnly: () => autoDegradedAudioOnly,
      step,
      setManualAudioOnly,
      restoreVideo,
      start,
      stop
    };
  }

  // ========== BROWSER UI INTEGRATION (NO-OP IN NODE) ==========
  const uiState = {
    activeTier: 'all',
    preferredAudioOnly: false,
    latestConsent: null,
    latestBrief: null,
    receivedDoctorBrief: null,
    activeMonitor: null
  };

  function renderTierFilterPills(container) {
    const bar = document.createElement('div');
    bar.id = 'nbRmpTierFilterBar';
    bar.setAttribute('role', 'tablist');
    bar.setAttribute('aria-label', 'Filter doctors by MoHFW RMP Tier');
    bar.style.cssText = 'display:flex;flex-wrap:wrap;gap:6px;margin-bottom:10px;';

    ['all', 'tier1', 'tier2', 'tier3'].forEach(tierKey => {
      const meta = RMP_TIERS[tierKey];
      const active = uiState.activeTier === tierKey;
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'nb-tier-pill';
      btn.setAttribute('data-tier', tierKey);
      btn.setAttribute('aria-pressed', active ? 'true' : 'false');
      btn.textContent = meta.pillLabel;
      btn.style.cssText = active
        ? 'padding:6px 10px;border-radius:999px;border:1px solid #2563eb;background:#2563eb;color:#ffffff;font-size:0.74rem;font-weight:700;cursor:pointer;'
        : 'padding:6px 10px;border-radius:999px;border:1px solid #cbd5e1;background:#f8fafc;color:#334155;font-size:0.74rem;font-weight:600;cursor:pointer;';
      btn.addEventListener('click', () => {
        uiState.activeTier = tierKey;
        if (typeof global.displayDoctors === 'function') {
          global.displayDoctors(global._lastLoadedDoctors || []);
        }
      });
      bar.appendChild(btn);
    });
    container.appendChild(bar);
  }

  function renderPatientBriefHtml(brief) {
    if (!brief) {
      return '<p style="margin:0;color:#64748b;font-size:0.8rem;">No clinical brief captured yet.</p>';
    }
    const ns = brief.neuroScore;
    const vitals = brief.vitals;
    const nsText = ns
      ? `${esc(ns.score)}/100 (${esc(ns.category)}) • Trend: <strong>${esc(ns.trend)}</strong>`
      : 'Not yet assessed';
    const vitalsParts = [];
    if (vitals) {
      if (vitals.bpm !== null) vitalsParts.push(`Pulse ${esc(vitals.bpm)} BPM`);
      if (vitals.tempF !== null) vitalsParts.push(`Temp ${esc(vitals.tempF)}°F`);
      else if (vitals.tempC !== null) vitalsParts.push(`Temp ${esc(vitals.tempC)}°C`);
      if (vitals.spo2 !== null) vitalsParts.push(`SpO₂ ${esc(vitals.spo2)}%`);
    }
    const vitalsText = vitalsParts.length > 0 ? vitalsParts.join(' • ') : 'No live wearable snapshot';
    const complaintText = brief.chiefComplaint ? esc(brief.chiefComplaint) : 'No prior chat complaint recorded';
    const consultLabel = brief.patient?.consultationType === 'followup' ? 'Follow-up' : 'First Consultation';

    return `
      <div style="font-size:0.78rem;line-height:1.45;color:#1e293b;">
        <div><strong>Patient:</strong> ${esc(brief.patient?.name || 'Patient')}${brief.patient?.age ? ` (${esc(brief.patient.age)} yrs)` : ''} • <span>${esc(consultLabel)}</span></div>
        <div><strong>NeuroScore:</strong> ${nsText}</div>
        <div><strong>Wearable Vitals:</strong> ${vitalsText}</div>
        <div><strong>Chief Complaint:</strong> ${complaintText}</div>
        <div style="font-size:0.71rem;color:#047857;margin-top:4px;">✅ MoHFW Consent Recorded: ${esc(brief.consent?.timestamp || '')}</div>
      </div>
    `;
  }

  function updateCallQualityUI(update) {
    if (typeof document === 'undefined') return;
    const badge = document.getElementById('nbCallQualityBadge');
    const banner = document.getElementById('nbAdaptiveNetworkBanner');
    const audioBtn = document.getElementById('nbActiveCallAudioOnlyBtn');
    const remoteVideo = document.getElementById('remoteVideo');
    const localVideo = document.getElementById('localVideo');
    const audioIndicator = document.getElementById('audioOnlyIndicator');

    const st = update && update.state ? update.state : CALL_QUALITY_STATES.HD_VIDEO;
    const label = CALL_QUALITY_LABELS[st] || 'HD Video';

    if (badge) {
      let metricSuffix = '';
      if (update && update.metrics) {
        const parts = [];
        if (update.metrics.rttMs !== null) parts.push(`${update.metrics.rttMs}ms`);
        if (typeof update.metrics.packetLossPct === 'number') parts.push(`${update.metrics.packetLossPct}% loss`);
        if (parts.length > 0) metricSuffix = ` (${parts.join(' • ')})`;
      }
      badge.textContent = `${label}${metricSuffix}`;
      if (st === CALL_QUALITY_STATES.AUDIO_ONLY_LOW_DATA) {
        badge.style.background = '#f59e0b';
        badge.style.color = '#111827';
      } else if (st === CALL_QUALITY_STATES.LOW_BITRATE_VIDEO) {
        badge.style.background = '#3b82f6';
        badge.style.color = '#ffffff';
      } else {
        badge.style.background = '#10b981';
        badge.style.color = '#ffffff';
      }
    }

    if (audioBtn) {
      const isAudioOnly = st === CALL_QUALITY_STATES.AUDIO_ONLY_LOW_DATA;
      audioBtn.textContent = isAudioOnly ? '📹 Restore Video' : '📶 Audio-Only (Low Data)';
      audioBtn.setAttribute('aria-pressed', isAudioOnly ? 'true' : 'false');
      audioBtn.style.background = isAudioOnly ? '#f59e0b' : '#4b5563';
      audioBtn.style.color = isAudioOnly ? '#111827' : '#ffffff';
    }

    if (banner) {
      if (update && update.autoSwitchedToAudio && st === CALL_QUALITY_STATES.AUDIO_ONLY_LOW_DATA) {
        banner.style.display = 'flex';
      } else if (st !== CALL_QUALITY_STATES.AUDIO_ONLY_LOW_DATA) {
        banner.style.display = 'none';
      }
    }

    if (st === CALL_QUALITY_STATES.AUDIO_ONLY_LOW_DATA) {
      if (audioIndicator) audioIndicator.style.display = 'block';
      if (localVideo) localVideo.style.opacity = '0.2';
      if (remoteVideo && remoteVideo.style.display === 'none') {
        remoteVideo.style.display = 'none';
      }
    } else {
      if (audioIndicator && update?.reason === 'manual_restore_video') {
        audioIndicator.style.display = 'none';
      }
      if (localVideo) localVideo.style.opacity = '1';
    }
  }

  function renderDoctorBriefCard(brief) {
    if (typeof document === 'undefined' || !brief) return;
    uiState.receivedDoctorBrief = brief;

    const drawer = document.getElementById('nbCallPatientBriefDrawer');
    const drawerBody = document.getElementById('nbCallPatientBriefBody');
    if (drawer && drawerBody) {
      drawer.style.display = 'block';
      drawerBody.innerHTML = renderPatientBriefHtml(brief);
    }

    const chatWindow = document.getElementById('chatWindow');
    if (chatWindow && (localStorage.getItem('userMode') === 'doctor' || global.activePatient)) {
      let card = document.getElementById('nbDoctorBriefCard');
      if (!card) {
        card = document.createElement('div');
        card.id = 'nbDoctorBriefCard';
        card.style.cssText = 'background:#f8fafc;border:1px solid #cbd5e1;border-left:4px solid #2563eb;border-radius:10px;padding:10px 12px;margin-bottom:12px;';
        chatWindow.prepend(card);
      }
      card.innerHTML = `
        <details open>
          <summary style="cursor:pointer;font-weight:700;font-size:0.86rem;color:#1e3a8a;">📋 Patient Clinical Brief (Pre-Call Summary)</summary>
          <div style="margin-top:8px;">${renderPatientBriefHtml(brief)}</div>
        </details>
      `;
    }
  }

  function getWebRTCContext() {
    if (typeof global._nbGetWebRTCContext === 'function') {
      try {
        const ctx = global._nbGetWebRTCContext();
        if (ctx && typeof ctx === 'object') return ctx;
      } catch (_) {}
    }
    return {
      peer: global.peer || null,
      currentCall: global.currentCall || null,
      localStream: global.localStream || null
    };
  }

  function sendPatientBriefOverDataChannel(targetPeerId, brief) {
    try {
      const peerInstance = getWebRTCContext().peer;
      if (!peerInstance || peerInstance.destroyed || !targetPeerId || !brief) return false;
      const conn = peerInstance.connect(targetPeerId, { reliable: true });
      if (!conn || typeof conn.on !== 'function') return false;
      conn.on('open', () => {
        try {
          conn.send({ type: 'NB_PATIENT_BRIEF', payload: brief });
        } catch (_) {}
      });
      return true;
    } catch (_) {
      return false;
    }
  }

  function attachPeerDataChannelListener(peerInstance) {
    if (!peerInstance || peerInstance._nbBriefListenerAttached || typeof peerInstance.on !== 'function') return;
    peerInstance._nbBriefListenerAttached = true;
    peerInstance.on('connection', conn => {
      if (!conn || typeof conn.on !== 'function') return;
      conn.on('data', data => {
        if (data && data.type === 'NB_PATIENT_BRIEF' && data.payload) {
          renderDoctorBriefCard(data.payload);
        }
      });
    });
  }

  function initBrowserUpgrades() {
    if (typeof document === 'undefined' || typeof global === 'undefined') return;

    // 1. Upgrade displayDoctors with 3-tier RMP pills, transparent fees, and verified vs Demo badges
    global.displayDoctors = function upgradedDisplayDoctors(doctors) {
      const merged = mergeDoctorsWithSeeds(doctors);
      global._lastLoadedDoctors = merged;
      global._doctorsById = global._doctorsById || {};

      const doctorList = document.getElementById('doctorList');
      if (!doctorList) return;
      doctorList.innerHTML = '';

      renderTierFilterPills(doctorList);

      const hasVerified = merged.some(d => d.verified === true);
      if (!hasVerified && global._nbShowDemoDoctorsExplicit === undefined) {
        global._nbShowDemoDoctors = true;
      }

      const toggleWrap = document.createElement('label');
      toggleWrap.style.cssText = 'display:flex;align-items:center;gap:6px;font-size:0.78rem;color:#334155;padding:7px 10px;background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;margin-bottom:8px;cursor:pointer;';
      const chk = document.createElement('input');
      chk.type = 'checkbox';
      chk.id = 'nbShowDemoDoctorsToggle';
      chk.checked = Boolean(global._nbShowDemoDoctors);
      chk.addEventListener('change', () => {
        global._nbShowDemoDoctors = chk.checked;
        global._nbShowDemoDoctorsExplicit = chk.checked;
        global.displayDoctors(global._lastLoadedDoctors);
      });
      const txtSpan = document.createElement('span');
      txtSpan.textContent = 'Show Demo / Test Clinicians (live testing)';
      toggleWrap.appendChild(chk);
      toggleWrap.appendChild(txtSpan);
      doctorList.appendChild(toggleWrap);

      const visibleDoctors = filterDoctorsByTier(merged, uiState.activeTier, {
        includeDemo: Boolean(global._nbShowDemoDoctors)
      });

      if (!visibleDoctors.length) {
        const emptyDiv = document.createElement('div');
        emptyDiv.style.cssText = 'text-align:center;color:#475569;padding:14px;font-size:0.84rem;background:#f8fafc;border-radius:8px;';
        emptyDiv.innerHTML = !global._nbShowDemoDoctors
          ? '<p style="margin:0 0 8px;">No verified clinicians are currently online for this tier.</p><button type="button" id="nbEnableDemoDocsBtn" style="padding:6px 12px;background:#f59e0b;color:#fff;border:none;border-radius:6px;font-weight:700;cursor:pointer;font-size:0.78rem;">Show Demo Test Accounts</button>'
          : '<p style="margin:0;">No clinicians match this filter tier yet.</p>';
        doctorList.appendChild(emptyDiv);
        const demoBtn = document.getElementById('nbEnableDemoDocsBtn');
        if (demoBtn) {
          demoBtn.addEventListener('click', () => {
            global._nbShowDemoDoctors = true;
            global._nbShowDemoDoctorsExplicit = true;
            global.displayDoctors(global._lastLoadedDoctors);
          });
        }
        return;
      }

      visibleDoctors.forEach(doctor => {
        global._doctorsById[doctor.id] = doctor;
        const tierMeta = RMP_TIERS[doctor.tier] || RMP_TIERS.tier2;
        const statusClass = doctor.status === 'available' ? 'status-available' :
          doctor.status === 'engaged' ? 'status-engaged' : 'status-offline';
        const statusText = doctor.status === 'available' ? '✅ Available' :
          doctor.status === 'engaged' ? '🔴 Busy' : '🔘 Offline';

        const roleLabel = doctorBadgeHtml(doctor, true);

        const tierBadge = `<span style="display:inline-block;padding:2px 7px;border-radius:999px;background:${tierMeta.badgeBg};color:${tierMeta.badgeColor};font-size:0.68rem;font-weight:700;">${esc(doctor.feeLabel)} • ${esc(tierMeta.pillLabel)}</span>`;

        const card = document.createElement('div');
        card.className = 'doctor-card';
        card.setAttribute('data-rmp-tier', doctor.tier);
        card.innerHTML = `
          <div class="doctor-info">
            <div class="doctor-name">👨‍⚕️ ${esc(doctor.name)} ${roleLabel}</div>
            <div class="doctor-specialty">${esc(doctor.qualification)}</div>
            <div style="margin-top:4px;display:flex;flex-wrap:wrap;gap:4px;align-items:center;">${tierBadge}</div>
            <div style="font-size:0.74rem;color:#475569;margin-top:4px;">${statusText} • Reg: ${esc(doctor.rmpRegistrationNo)}</div>
          </div>
          <div class="${statusClass} status-indicator"></div>
        `;
        card.addEventListener('click', () => {
          if (typeof global.showDoctorConnectionModal === 'function') {
            global.showDoctorConnectionModal(doctor);
          }
        });
        doctorList.appendChild(card);
      });
    };

    // 2. Upgrade loadRealDoctors so guest/offline preview still shows the 3-tier RMP directory cleanly
    global.loadRealDoctors = async function upgradedLoadRealDoctors() {
      if (global.isLoadingDoctors) return;
      global.isLoadingDoctors = true;

      const doctorList = document.getElementById('doctorList');
      if (!doctorList) {
        global.isLoadingDoctors = false;
        return;
      }

      doctorList.innerHTML = '<div class="skeleton-pulse"></div><div class="skeleton-pulse"></div>';

      try {
        const user = global.firebaseAuth && global.firebaseAuth.currentUser;
        if (!user || !global.firebaseDB || !global.firestoreFunctions) {
          global.displayDoctors([]);
          return;
        }
        const { collection, getDocs } = global.firestoreFunctions;
        const querySnapshot = await getDocs(collection(global.firebaseDB, 'doctors'));
        const doctors = [];
        querySnapshot.forEach(doc => doctors.push({ id: doc.id, ...doc.data() }));
        global.displayDoctors(doctors);
      } catch (err) {
        console.warn('[Teleconsult] Firestore doctors fallback to demo RMP seeds:', err && err.message ? err.message : err);
        global.displayDoctors([]);
      } finally {
        global.isLoadingDoctors = false;
      }
    };

    // 3. Upgrade showDoctorConnectionModal with MoHFW Explicit Consent, Pre-Call Brief Preview & Audio-Only toggle
    global.showDoctorConnectionModal = function upgradedShowDoctorConnectionModal(rawDoctor) {
      const doctor = normalizeDoctorProfile(rawDoctor);
      const existing = document.getElementById('doctorConnectionModal');
      if (existing) existing.remove();

      const authUser = global.firebaseAuth && global.firebaseAuth.currentUser;
      const defaultName = (authUser && authUser.displayName) || localStorage.getItem('userName') || '';
      const defaultAge = localStorage.getItem('userAge') || '';
      const initialBrief = buildPatientBrief({
        patientName: defaultName || 'Patient',
        age: defaultAge || null,
        consultationType: 'first',
        consentGiven: false
      });

      const badgeHtml = doctorBadgeHtml(doctor);

      const isDemoDoctor = !doctor.officialOwner && doctor.verified !== true;
      const isGuestUser = !authUser;
      global._nbConsultDoctor = doctor;
      const stepsHtml = `
          <div class="nb-consult-steps">
            <div class="nb-consult-steps-title">${esc(nbT('consult_steps_title', 'Consultation Steps'))}</div>
            <ol>
              <li>${esc(nbT('consult_step1', 'Step 1: Review the doctor details and prepare your symptoms'))}</li>
              <li>${esc(isGuestUser ? nbT('consult_step2_guest', 'Step 2: Sign in to consult this doctor') : nbT('consult_step2_signed_in', 'Step 2: You are signed in — continue to connect'))}</li>
              <li>${esc(nbT('consult_step3', 'Step 3: Send the consultation request / connect directly'))}</li>
            </ol>
          </div>
          ${isDemoDoctor
            ? `<div class="nb-consult-notice nb-consult-notice--demo">${esc(nbT('consult_demo_notice', 'This is a demonstration profile and is not available for real consultations.'))}</div>`
            : (isGuestUser
              ? `<div class="nb-consult-notice nb-consult-notice--guest">${esc(nbT('consult_guest_notice', 'You are browsing as a guest. Sign in to send a consultation request.'))}<br><button type="button" class="nb-back-btn" id="connSignInBtn">${esc(nbT('btn_signin_to_consult', 'Sign In to Consult'))}</button></div>`
              : '')}`;

      const modalDiv = document.createElement('div');
      modalDiv.id = 'doctorConnectionModal';
      modalDiv.className = 'modal-overlay';
      modalDiv.style.display = 'flex';
      modalDiv.innerHTML = `
        <div class="modal-content" style="max-width: 500px; max-height: 92vh; overflow-y: auto;">
          <button type="button" class="nb-back-btn" id="backConnBtn" aria-label="${esc(nbT('back_to_doctors', 'Back to Doctors'))}" title="${esc(nbT('back_to_doctors', 'Back to Doctors'))}">${esc(nbT('btn_back_short', '← Back'))}</button>
          <button class="modal-close" id="closeConnModalBtn" type="button" aria-label="${esc(nbT('generic_close', 'Close'))}" title="${esc(nbT('generic_close', 'Close'))}">❌</button>
          <div style="text-align: center; padding: 8px 0 12px;">
            <div style="font-size: 2.5rem; margin-bottom: 6px;">👨‍⚕️</div>
            <h2 style="color: #2563eb; margin: 0;">MoHFW Teleconsultation Setup</h2>
            <p style="font-size:0.8rem;color:#64748b;margin:4px 0 0;">${esc(doctor.tierLabel)} • Fee: <strong>${esc(doctor.feeLabel)}</strong></p>
          </div>

          <div style="background: #f8fafc; border: 1px solid #e2e8f0; padding: 12px; border-radius: 10px; margin-bottom: 12px;">
            <div style="font-weight:700;color:#0f172a;font-size:1rem;">${esc(doctor.name)} ${badgeHtml}</div>
            <div style="font-size:0.84rem;color:#475569;margin-top:3px;">${esc(doctor.qualification)} • Reg: ${esc(doctor.rmpRegistrationNo)}</div>
          </div>

          ${stepsHtml}

          <div style="background:#ffffff;border:1px solid #cbd5e1;border-radius:10px;padding:12px;margin-bottom:12px;">
            <div style="font-weight:700;font-size:0.86rem;color:#1e3a8a;margin-bottom:8px;">🪪 Patient Identification & MoHFW Consent</div>
            <div style="display:grid;grid-template-columns:2fr 1fr;gap:8px;margin-bottom:8px;">
              <div>
                <label for="nbMohfwPatientName" style="display:block;font-size:0.75rem;font-weight:600;color:#334155;margin-bottom:3px;">Patient Full Name *</label>
                <input id="nbMohfwPatientName" type="text" value="${esc(defaultName)}" placeholder="e.g. Aarav Baruah" style="width:100%;padding:7px 9px;border:1px solid #cbd5e1;border-radius:7px;font-size:0.84rem;box-sizing:border-box;">
              </div>
              <div>
                <label for="nbMohfwPatientAge" style="display:block;font-size:0.75rem;font-weight:600;color:#334155;margin-bottom:3px;">Age *</label>
                <input id="nbMohfwPatientAge" type="number" min="1" max="120" value="${esc(defaultAge)}" placeholder="Age" style="width:100%;padding:7px 9px;border:1px solid #cbd5e1;border-radius:7px;font-size:0.84rem;box-sizing:border-box;">
              </div>
            </div>
            <div style="margin-bottom:8px;">
              <label for="nbMohfwConsultType" style="display:block;font-size:0.75rem;font-weight:600;color:#334155;margin-bottom:3px;">Consultation Type *</label>
              <select id="nbMohfwConsultType" style="width:100%;padding:7px 9px;border:1px solid #cbd5e1;border-radius:7px;font-size:0.84rem;">
                <option value="first">First Consultation</option>
                <option value="followup">Follow-up Consultation</option>
              </select>
            </div>
            <label style="display:flex;align-items:flex-start;gap:8px;font-size:0.78rem;color:#1e293b;cursor:pointer;background:#eff6ff;padding:8px;border-radius:7px;border:1px solid #bfdbfe;">
              <input type="checkbox" id="nbMohfwConsentCheckbox" style="margin-top:2px;flex-shrink:0;">
              <span>${esc(MOHFW_CONSENT_TEXT)}</span>
            </label>
          </div>

          <div id="nbPreCallBriefPreview" style="background:#f8fafc;border:1px solid #cbd5e1;border-radius:10px;padding:10px 12px;margin-bottom:12px;">
            <div style="font-weight:700;font-size:0.82rem;color:#0f172a;margin-bottom:5px;">📋 Auto Pre-Call Patient Brief Preview</div>
            <div id="nbPreCallBriefPreviewBody">${renderPatientBriefHtml(initialBrief)}</div>
          </div>

          <label style="display:flex;align-items:center;justify-content:space-between;gap:8px;font-size:0.8rem;color:#1e293b;background:#fefce8;border:1px solid #fde68a;border-radius:8px;padding:8px 10px;margin-bottom:12px;cursor:pointer;">
            <span><strong>📶 Audio-Only Mode (Low Data)</strong><br><span style="font-size:0.72rem;color:#78350f;">Saves rural 3G/4G bandwidth; keeps Opus voice clear</span></span>
            <input type="checkbox" id="nbPreCallAudioOnlyToggle" ${uiState.preferredAudioOnly ? 'checked' : ''}>
          </label>

          <div id="nbConnModalError" style="display:none;background:#fee2e2;color:#991b1b;border:1px solid #fecaca;border-radius:8px;padding:8px 10px;font-size:0.78rem;margin-bottom:10px;"></div>

          <div style="display: flex; gap: 10px;">
            <button id="cancelConnBtn" type="button" style="flex: 1; padding: 12px; background: #6b7280; color: white; border: none; border-radius: 8px; font-weight: bold; font-size: 0.95rem; cursor: pointer;">Cancel</button>
            <button id="confirmConnBtn" type="button" style="flex: 1; padding: 12px; background: linear-gradient(135deg, #10b981 0%, #059669 100%); color: white; border: none; border-radius: 8px; font-weight: bold; font-size: 0.95rem; cursor: pointer;">🔗 Connect Now</button>
          </div>
        </div>
      `;

      document.body.appendChild(modalDiv);

      const refreshBriefPreview = () => {
        const nameVal = document.getElementById('nbMohfwPatientName')?.value || 'Patient';
        const ageVal = document.getElementById('nbMohfwPatientAge')?.value || null;
        const typeVal = document.getElementById('nbMohfwConsultType')?.value || 'first';
        const consentVal = Boolean(document.getElementById('nbMohfwConsentCheckbox')?.checked);
        const preview = buildPatientBrief({
          patientName: nameVal,
          age: ageVal,
          consultationType: typeVal,
          consentGiven: consentVal
        });
        const body = document.getElementById('nbPreCallBriefPreviewBody');
        if (body) body.innerHTML = renderPatientBriefHtml(preview);
      };

      ['nbMohfwPatientName', 'nbMohfwPatientAge', 'nbMohfwConsultType', 'nbMohfwConsentCheckbox'].forEach(id => {
        const el = document.getElementById(id);
        if (el) el.addEventListener('input', refreshBriefPreview);
        if (el) el.addEventListener('change', refreshBriefPreview);
      });

      const audioToggle = document.getElementById('nbPreCallAudioOnlyToggle');
      if (audioToggle) {
        audioToggle.addEventListener('change', () => {
          uiState.preferredAudioOnly = audioToggle.checked;
        });
      }

      document.getElementById('closeConnModalBtn').onclick = () => modalDiv.remove();
      document.getElementById('cancelConnBtn').onclick = () => modalDiv.remove();
      const backBtn = modalDiv.querySelector('#backConnBtn');
      if (backBtn) backBtn.onclick = () => modalDiv.remove();
      const signInBtn = modalDiv.querySelector('#connSignInBtn');
      if (signInBtn) signInBtn.onclick = () => {
        modalDiv.remove();
        if (typeof global.showPatientLogin === 'function') global.showPatientLogin();
      };
      if (isDemoDoctor) {
        const cb = document.getElementById('confirmConnBtn');
        if (cb) { cb.disabled = true; cb.style.opacity = '0.55'; cb.style.cursor = 'not-allowed'; }
      }
      document.getElementById('confirmConnBtn').onclick = () => {
        const check = validateMoHFWConsent({
          patientName: document.getElementById('nbMohfwPatientName')?.value,
          age: document.getElementById('nbMohfwPatientAge')?.value,
          consultationType: document.getElementById('nbMohfwConsultType')?.value,
          consentGiven: document.getElementById('nbMohfwConsentCheckbox')?.checked
        });

        const errBox = document.getElementById('nbConnModalError');
        if (!check.valid) {
          if (errBox) {
            errBox.style.display = 'block';
            errBox.textContent = check.errors.join(' ');
          }
          return;
        }
        if (errBox) errBox.style.display = 'none';

        uiState.latestConsent = check.record;
        uiState.latestBrief = buildPatientBrief({
          patientName: check.record.patientName,
          age: check.record.age,
          consultationType: check.record.consultationType,
          consent: check.record
        });
        uiState.preferredAudioOnly = Boolean(document.getElementById('nbPreCallAudioOnlyToggle')?.checked);
        global._nbLatestPatientBrief = uiState.latestBrief;
        global._nbPreferredAudioOnly = uiState.preferredAudioOnly;

        if (doctor.peerId) {
          sendPatientBriefOverDataChannel(doctor.peerId, uiState.latestBrief);
        }

        const currentUser = global.firebaseAuth && global.firebaseAuth.currentUser;
        if (!currentUser) {
          if (errBox) {
            errBox.style.display = 'block';
            errBox.style.background = '#eff6ff';
            errBox.style.color = '#1e3a8a';
            errBox.style.borderColor = '#bfdbfe';
            errBox.textContent = 'MoHFW consent & Pre-Call Brief prepared. Please sign in as a patient to send this consultation request to a live clinician.';
          }
          return;
        }

        if (typeof global.confirmDoctorConnection === 'function') {
          global.confirmDoctorConnection(doctor.id, doctor.name, doctor.specialty, doctor.userId || doctor.id);
        }
      };
    };

    // 4. Wrap confirmDoctorConnection so Firestore patientRequests carries patientBrief + MoHFW consent
    if (typeof global.confirmDoctorConnection === 'function') {
      const origConfirm = global.confirmDoctorConnection;
      global.confirmDoctorConnection = async function wrappedConfirmDoctorConnection(doctorId, doctorName, doctorSpecialty, doctorUid) {
        await origConfirm(doctorId, doctorName, doctorSpecialty, doctorUid);
        try {
          const reqId = sessionStorage.getItem('activeRequestId');
          if (reqId && global.firebaseDB && global.firestoreFunctions && uiState.latestBrief) {
            const { doc, updateDoc } = global.firestoreFunctions;
            await updateDoc(doc(global.firebaseDB, 'patientRequests', reqId), {
              patientBrief: uiState.latestBrief,
              mohfwConsent: uiState.latestConsent,
              preferredCallMode: uiState.preferredAudioOnly ? 'audio_only' : 'auto'
            });
          }
        } catch (_) {}
      };
    }

    // 5. Wrap startDoctorChat so doctor immediately sees collapsible Patient Clinical Brief (Firestore fallback)
    if (typeof global.startDoctorChat === 'function') {
      const origStartDoctorChat = global.startDoctorChat;
      global.startDoctorChat = function wrappedStartDoctorChat(patient) {
        origStartDoctorChat(patient);
        if (patient && patient.patientBrief) {
          renderDoctorBriefCard(patient.patientBrief);
        } else if (patient) {
          renderDoctorBriefCard(buildPatientBrief({
            patientName: patient.patientName || 'Patient',
            age: patient.age || null,
            chiefComplaint: patient.message || null,
            consentGiven: true
          }));
        }
      };
    }

    // 6. Attach DataChannel listener to PeerJS initialization & reinit
    if (typeof global.initializePeerJS === 'function') {
      const origInitPeer = global.initializePeerJS;
      global.initializePeerJS = async function wrappedInitPeer(userId) {
        const res = await origInitPeer(userId);
        const peerObj = getWebRTCContext().peer;
        if (peerObj) attachPeerDataChannelListener(peerObj);
        return res;
      };
    }
    if (typeof global.reinitializePeerIfNeeded === 'function') {
      const origReinit = global.reinitializePeerIfNeeded;
      global.reinitializePeerIfNeeded = async function wrappedReinitPeer() {
        const id = await origReinit();
        const peerObj = getWebRTCContext().peer;
        if (peerObj) attachPeerDataChannelListener(peerObj);
        return id;
      };
    }

    // 7. Wire getStats() Adaptive Call Monitor into handleRemoteStream + endCall + Manual Audio-Only / Restore buttons
    function ensureCallMonitorRunning() {
      if (uiState.activeMonitor) {
        uiState.activeMonitor.stop();
      }
      uiState.activeMonitor = createCallStatsMonitor({
        pollIntervalMs: 2000,
        initialAudioOnly: uiState.preferredAudioOnly,
        getPeerConnection: () => {
          const callObj = getWebRTCContext().currentCall;
          return (callObj && callObj.peerConnection) || null;
        },
        getLocalStream: () => getWebRTCContext().localStream || null,
        onStateChange: updateCallQualityUI,
        onStatsUpdate: ({ state, metrics }) => {
          updateCallQualityUI({ state, metrics, autoSwitchedToAudio: uiState.activeMonitor?.isAutoAudioOnly() });
        }
      });
      uiState.activeMonitor.start();
    }

    if (typeof global.handleRemoteStream === 'function') {
      const origHandleRemote = global.handleRemoteStream;
      global.handleRemoteStream = function wrappedHandleRemoteStream(stream, callType) {
        origHandleRemote(stream, callType);
        ensureCallMonitorRunning();
        if (uiState.receivedDoctorBrief) {
          renderDoctorBriefCard(uiState.receivedDoctorBrief);
        }
      };
    }

    if (typeof global.endCall === 'function') {
      const origEndCall = global.endCall;
      global.endCall = async function wrappedEndCall() {
        await origEndCall();
        if (uiState.activeMonitor) {
          uiState.activeMonitor.stop();
          uiState.activeMonitor = null;
        }
        const banner = document.getElementById('nbAdaptiveNetworkBanner');
        if (banner) banner.style.display = 'none';
      };
    }

    global.nbToggleAudioOnlyMode = async function nbToggleAudioOnlyMode() {
      uiState.preferredAudioOnly = !uiState.preferredAudioOnly;
      global._nbPreferredAudioOnly = uiState.preferredAudioOnly;
      if (uiState.activeMonitor) {
        await uiState.activeMonitor.setManualAudioOnly(uiState.preferredAudioOnly);
      } else {
        setOutboundVideoEnabled(getWebRTCContext().localStream, !uiState.preferredAudioOnly);
        updateCallQualityUI({
          state: uiState.preferredAudioOnly ? CALL_QUALITY_STATES.AUDIO_ONLY_LOW_DATA : CALL_QUALITY_STATES.HD_VIDEO,
          manualAudioOnly: uiState.preferredAudioOnly,
          autoSwitchedToAudio: false,
          reason: uiState.preferredAudioOnly ? 'manual_audio_only' : 'manual_restore_video'
        });
      }
    };

    global.nbRestoreCallVideo = async function nbRestoreCallVideo() {
      uiState.preferredAudioOnly = false;
      global._nbPreferredAudioOnly = false;
      if (uiState.activeMonitor) {
        await uiState.activeMonitor.restoreVideo();
      } else {
        setOutboundVideoEnabled(getWebRTCContext().localStream, true);
        updateCallQualityUI({
          state: CALL_QUALITY_STATES.HD_VIDEO,
          manualAudioOnly: false,
          autoSwitchedToAudio: false,
          reason: 'manual_restore_video'
        });
      }
    };

    const initialPeer = getWebRTCContext().peer;
    if (initialPeer) {
      attachPeerDataChannelListener(initialPeer);
    }
  }

  const api = {
    RMP_TIERS,
    DEMO_RMP_SEED_DOCTORS,
    CALL_QUALITY_STATES,
    CALL_QUALITY_LABELS,
    MOHFW_CONSENT_TEXT,
    inferDoctorTier,
    normalizeDoctorProfile,
    mergeDoctorsWithSeeds,
    filterDoctorsByTier,
    validateMoHFWConsent,
    computeNeuroScoreTrend,
    buildPatientBrief,
    analyzeStatsSnapshot,
    applyVideoSenderParameters,
    createCallStatsMonitor,
    sendPatientBriefOverDataChannel,
    renderDoctorBriefCard,
    updateCallQualityUI
  };

  if (typeof module !== 'undefined' && module.exports) {
    module.exports = api;
  }
  global.NeuroTeleconsult = api;

  if (typeof document !== 'undefined') {
    if (typeof global.displayDoctors === 'function' || document.readyState !== 'loading') {
      initBrowserUpgrades();
    } else {
      document.addEventListener('DOMContentLoaded', initBrowserUpgrades);
    }
  }
})(typeof window !== 'undefined' ? window : globalThis);
