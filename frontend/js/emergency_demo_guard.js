/**
 * NEUROBUDDYY.AI — Safe-Demo Emergency Dispatch Guard (`NBEmergencyDemoGuard`)
 *
 * Industry-standard dry-run / sandbox interceptor (Stripe Test Mode + Twilio Sandbox pattern):
 *  - Fails closed: SAFE_DEMO_MODE defaults to `true` unless the backend `/api/health`
 *    explicitly reports `emergency_live_dispatch === true`.
 *  - Intercepts ALL `<a href="tel:...">` and `<a href="sms:...">` clicks in capture phase,
 *    wraps `window.open('tel:...' / 'sms:...')`, and provides `simulateAction(...)` for
 *    programmatic SOS triggers (such as the 10s SOS countdown modal).
 *  - Renders the responsive, high-contrast `#nbDemoDispatchModal` simulation overlay.
 *
 * CSP-safe, zero external dependencies, UMD compatible (Browser + Node/VM tests).
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory(root);
  } else {
    const guard = factory(root);
    root.NBEmergencyDemoGuard = guard;
    if (typeof document !== 'undefined') {
      guard.install();
    }
  }
}(typeof self !== 'undefined' ? self : (typeof window !== 'undefined' ? window : globalThis), function (globalScope) {
  'use strict';

  const MODAL_ID = 'nbDemoDispatchModal';
  const STYLE_ID = 'nbDemoDispatchModalStyles';
  const MODAL_DISCLAIMER =
    'This platform is running in safe demonstration mode. No real ambulance, hospital, SMS, or email was contacted. If this is a real medical emergency, please dial 108 manually on your phone.';

  let safeDemoMode = true;
  let installed = false;
  let callDurationTimer = null;
  let simulationHistory = [];
  let originalWindowOpen = null;

  function esc(val) {
    if (typeof globalScope.sanitizeHTML === 'function') {
      return globalScope.sanitizeHTML(val);
    }
    return String(val == null ? '' : val)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function formatTimeStamp(dateObj) {
    const d = dateObj || new Date();
    const pad = (n) => String(n).padStart(2, '0');
    return `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
  }

  function formatElapsed(sec) {
    const s = Math.max(0, Number(sec) || 0);
    const mins = Math.floor(s / 60);
    const rem = s % 60;
    return `${String(mins).padStart(2, '0')}:${String(rem).padStart(2, '0')}`;
  }

  function parseJsonStorage(key) {
    try {
      const stor = globalScope.localStorage || (typeof localStorage !== 'undefined' ? localStorage : null);
      if (!stor || typeof stor.getItem !== 'function') return null;
      const raw = stor.getItem(key);
      return raw ? JSON.parse(raw) : null;
    } catch (_) {
      return null;
    }
  }

  function safeDecode(raw, plusAsSpace) {
    if (!raw) return '';
    const str = plusAsSpace ? String(raw).replace(/\+/g, ' ') : String(raw);
    try {
      return decodeURIComponent(str);
    } catch (_) {
      return str;
    }
  }

  function parseEmergencyUri(rawUri) {
    const raw = String(rawUri || '').trim();
    if (!raw) return null;

    if (/^tel:/i.test(raw)) {
      const target = safeDecode(raw.slice(4), false).trim() || '108';
      const isEmergencyNum = target === '108' || target === '112' || target === '911';
      return {
        kind: isEmergencyNum ? 'call' : 'phone_call',
        uri: raw,
        target,
        label: isEmergencyNum ? `${target} National Emergency Ambulance` : target,
        body: ''
      };
    }

    if (/^sms:/i.test(raw)) {
      const rest = raw.slice(4);
      const qIdx = rest.indexOf('?');
      const target = safeDecode(qIdx === -1 ? rest : rest.slice(0, qIdx), false).trim() || 'Emergency Contact';
      let body = '';
      if (qIdx !== -1) {
        const query = rest.slice(qIdx + 1);
        const match = query.match(/(?:^|&)body=([^&]*)/i);
        if (match && match[1] != null) {
          body = safeDecode(match[1], true);
        }
      }
      return {
        kind: 'sms',
        uri: raw,
        target,
        label: `Emergency SMS to ${target}`,
        body
      };
    }

    return null;
  }

  function gatherContextPreview(action) {
    const savedLoc = parseJsonStorage('userLocation');
    const savedHospRaw = parseJsonStorage('nearestHospital');
    const savedHosp = Array.isArray(savedHospRaw) ? savedHospRaw[0] : savedHospRaw;
    const savedContact = parseJsonStorage('emergencyContact');
    const latestVitals = action.vitals || globalScope.nbLatestVitalsSnapshot || null;
    const latestNeuro = parseJsonStorage('latestNeuroScore');

    const hospitalName =
      action.hospitalName ||
      (savedHosp && (savedHosp.hospital || savedHosp.name)) ||
      (savedLoc && savedLoc.district ? `Nearest Emergency Hospital (${savedLoc.district})` : 'Nearest Emergency Hospital (Demo Preview)');

    let gpsText = 'Location not captured yet';
    const gps = action.gps || (latestVitals && latestVitals.gps) || null;
    if (gps && typeof gps.lat === 'number' && typeof gps.lng === 'number') {
      gpsText = `${gps.lat.toFixed(5)}, ${gps.lng.toFixed(5)}${gps.label ? ` (${gps.label})` : ''}`;
    } else if (latestVitals && typeof latestVitals.lat === 'number' && typeof latestVitals.lng === 'number') {
      gpsText = `${latestVitals.lat.toFixed(5)}, ${latestVitals.lng.toFixed(5)}`;
    } else if (savedLoc && (savedLoc.area || savedLoc.district || savedLoc.state)) {
      gpsText = [savedLoc.area, savedLoc.district, savedLoc.state].filter(Boolean).join(', ');
    }

    const vitalsParts = [];
    if (latestVitals) {
      if (latestVitals.tempF != null) vitalsParts.push(`Temp ${Number(latestVitals.tempF).toFixed(1)}°F`);
      else if (latestVitals.tempC != null) vitalsParts.push(`Temp ${Number(latestVitals.tempC).toFixed(1)}°C`);
      if (latestVitals.bpm > 0) vitalsParts.push(`Pulse ${latestVitals.bpm} BPM`);
      if (latestVitals.spo2 != null) vitalsParts.push(`SpO2 ${latestVitals.spo2}%`);
    }
    if (latestNeuro && latestNeuro.total_score != null) {
      vitalsParts.push(`NeuroScore ${latestNeuro.total_score}/100`);
    }

    return {
      hospitalName,
      gpsText,
      patientSummary: vitalsParts.length ? vitalsParts.join(' · ') : 'Emergency SOS / Clinical Triage Trigger',
      contactName: savedContact && savedContact.name ? savedContact.name : '',
      contactPhone: savedContact && savedContact.phone ? savedContact.phone : ''
    };
  }

  function ensureModalStyles(doc) {
    if (!doc || !doc.head || doc.getElementById(STYLE_ID)) return;
    const style = doc.createElement('style');
    style.id = STYLE_ID;
    style.textContent = `
      #${MODAL_ID} {
        position: fixed;
        inset: 0;
        z-index: 100050;
        background: rgba(15, 23, 42, 0.84);
        backdrop-filter: blur(6px);
        display: flex;
        align-items: center;
        justify-content: center;
        padding: 12px;
        box-sizing: border-box;
      }
      #${MODAL_ID} .nb-demo-card {
        background: #ffffff;
        color: #0f172a;
        border-radius: 18px;
        width: 100%;
        max-width: 500px;
        max-height: 92vh;
        overflow-y: auto;
        box-shadow: 0 24px 64px rgba(0, 0, 0, 0.45);
        border: 2px solid #f59e0b;
        font-family: 'Noto Sans', system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
        box-sizing: border-box;
      }
      #${MODAL_ID} .nb-demo-banner {
        background: linear-gradient(135deg, #1e293b 0%, #0f172a 100%);
        color: #ffffff;
        padding: 18px 20px;
        text-align: center;
        border-bottom: 3px solid #f59e0b;
      }
      #${MODAL_ID} .nb-demo-badge {
        display: inline-block;
        background: #fef3c7;
        color: #92400e;
        border: 1px solid #f59e0b;
        font-size: 0.72rem;
        font-weight: 800;
        letter-spacing: 0.04em;
        padding: 4px 10px;
        border-radius: 999px;
        margin-bottom: 10px;
      }
      #${MODAL_ID} .nb-demo-pulse-icon {
        width: 58px;
        height: 58px;
        margin: 0 auto 10px;
        border-radius: 50%;
        background: rgba(239, 68, 68, 0.2);
        border: 2px solid #f87171;
        display: flex;
        align-items: center;
        justify-content: center;
        font-size: 1.7rem;
        animation: nbDemoPulse 1.4s ease-in-out infinite;
      }
      #${MODAL_ID} .nb-demo-body {
        padding: 16px 18px 18px;
        font-size: 0.9rem;
        line-height: 1.45;
      }
      #${MODAL_ID} .nb-demo-preview {
        background: #f8fafc;
        border: 1px solid #cbd5e1;
        border-radius: 10px;
        padding: 12px;
        margin-bottom: 12px;
      }
      #${MODAL_ID} .nb-demo-row {
        margin-bottom: 6px;
        word-break: break-word;
      }
      #${MODAL_ID} .nb-demo-row:last-child {
        margin-bottom: 0;
      }
      #${MODAL_ID} .nb-demo-sms-box {
        margin-top: 8px;
        padding: 8px 10px;
        background: #ffffff;
        border: 1px dashed #94a3b8;
        border-radius: 8px;
        font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
        font-size: 0.78rem;
        color: #1e293b;
        white-space: pre-wrap;
        word-break: break-word;
      }
      #${MODAL_ID} .nb-demo-log {
        background: #0f172a;
        color: #e2e8f0;
        border-radius: 10px;
        padding: 10px 12px;
        font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
        font-size: 0.76rem;
        line-height: 1.5;
        margin-bottom: 14px;
      }
      #${MODAL_ID} .nb-demo-log-line {
        color: #86efac;
      }
      #${MODAL_ID} .nb-demo-close-btn {
        width: 100%;
        padding: 13px 16px;
        border: none;
        border-radius: 10px;
        background: linear-gradient(135deg, #2563eb 0%, #1d4ed8 100%);
        color: #ffffff;
        font-size: 0.98rem;
        font-weight: 800;
        cursor: pointer;
      }
      #${MODAL_ID} .nb-demo-close-btn:hover {
        filter: brightness(1.06);
      }
      #${MODAL_ID} .nb-demo-disclaimer {
        margin-top: 12px;
        font-size: 0.76rem;
        color: #475569;
        background: #fffbeb;
        border-left: 3px solid #f59e0b;
        padding: 8px 10px;
        border-radius: 6px;
        text-align: left;
      }
      @keyframes nbDemoPulse {
        0%, 100% { transform: scale(1); box-shadow: 0 0 0 0 rgba(248, 113, 113, 0.55); }
        50% { transform: scale(1.06); box-shadow: 0 0 0 12px rgba(248, 113, 113, 0); }
      }
    `;
    doc.head.appendChild(style);
  }

  function clearSimulationTimer() {
    if (callDurationTimer) {
      clearInterval(callDurationTimer);
      callDurationTimer = null;
    }
  }

  function closeModal() {
    clearSimulationTimer();
    const doc = globalScope.document || (typeof document !== 'undefined' ? document : null);
    if (!doc) return;
    const existing = doc.getElementById(MODAL_ID);
    if (existing && typeof existing.remove === 'function') {
      existing.remove();
    }
  }

  function buildSimulationHeadline(action, ctx) {
    if (action.kind === 'sms') {
      return `Simulating Emergency SMS Preview to ${action.target || 'Emergency Contact'}...`;
    }
    if (action.kind === 'hospital_call') {
      return `Simulating Hospital Call to ${action.hospitalName || action.label || ctx.hospitalName}...`;
    }
    if (action.kind === 'family_call') {
      return `Simulating Family Emergency Call to ${action.label || action.target || 'Family Contact'}...`;
    }
    if (action.target === '108' || action.target === '112') {
      return `Simulating Emergency Call to ${action.target} Ambulance...`;
    }
    return `Simulating Emergency Call to ${action.label || action.target || 'Emergency Dispatch'}...`;
  }

  function renderSimulationModal(action, ctx) {
    const doc = globalScope.document || (typeof document !== 'undefined' ? document : null);
    if (!doc || !doc.body || typeof doc.createElement !== 'function') return;

    closeModal();
    ensureModalStyles(doc);

    const isSms = action.kind === 'sms';
    const iconChar = isSms ? '💬' : (action.kind === 'hospital_call' ? '🏥' : '📞');
    const headline = buildSimulationHeadline(action, ctx);
    const nowStr = formatTimeStamp(new Date());
    const targetDisplay = action.label && action.target && !String(action.label).includes(action.target)
      ? `${action.label} (${action.target})`
      : (action.label || action.target || '108 Ambulance');

    const payloadPreview = action.body
      ? action.body
      : `Simulated ${isSms ? 'SMS' : 'Voice'} Channel: ${action.uri || 'tel:' + (action.target || '108')}`;

    const firstLogLabel = isSms
      ? `[Simulated] Emergency SMS Preview Ready · 00:00`
      : `[Simulated] ${action.target || '108'} Call Connected · 00:01`;

    const modal = doc.createElement('div');
    modal.id = MODAL_ID;
    modal.setAttribute('role', 'dialog');
    modal.setAttribute('aria-modal', 'true');
    modal.setAttribute('aria-labelledby', 'nbDemoDispatchTitle');
    modal.innerHTML = `
      <div class="nb-demo-card">
        <div class="nb-demo-banner">
          <div class="nb-demo-badge">DEMO SIMULATION — NO REAL CALL OR OFFICIAL ALERT SENT</div>
          <div class="nb-demo-pulse-icon" aria-hidden="true">${iconChar}</div>
          <h2 id="nbDemoDispatchTitle" style="margin:0; font-size:1.15rem; font-weight:800; color:#ffffff; line-height:1.35;">${esc(headline)}</h2>
        </div>
        <div class="nb-demo-body">
          <div class="nb-demo-preview">
            <div class="nb-demo-row"><strong>Target:</strong> ${esc(targetDisplay)}</div>
            <div class="nb-demo-row"><strong>Hospital Context:</strong> ${esc(ctx.hospitalName)}</div>
            <div class="nb-demo-row"><strong>GPS / Location:</strong> ${esc(ctx.gpsText)}</div>
            <div class="nb-demo-row"><strong>Patient / Vitals:</strong> ${esc(ctx.patientSummary)}</div>
            <div class="nb-demo-sms-box">${esc(payloadPreview)}</div>
          </div>

          <div id="nbDemoDispatchLog" class="nb-demo-log">
            <div id="nbDemoPrimaryLogLine" class="nb-demo-log-line">[${esc(nowStr)}] ${esc(firstLogLabel)}</div>
            <div>[${esc(nowStr)}] [Simulated] Hospital Dispatch Preview Ready</div>
            <div>[${esc(nowStr)}] [Simulated] Family Alert Preview Ready</div>
          </div>

          <button type="button" id="nbDemoDispatchCloseBtn" class="nb-demo-close-btn">End Simulation / Close</button>

          <div class="nb-demo-disclaimer">${esc(MODAL_DISCLAIMER)}</div>
        </div>
      </div>
    `;

    doc.body.appendChild(modal);

    const closeBtn = doc.getElementById('nbDemoDispatchCloseBtn');
    if (closeBtn) {
      closeBtn.onclick = closeModal;
      if (typeof closeBtn.focus === 'function') {
        try { closeBtn.focus(); } catch (_) {}
      }
    }
    modal.onclick = function (e) {
      if (e && e.target === modal) closeModal();
    };

    if (!isSms && typeof setInterval === 'function') {
      let elapsedSec = 1;
      callDurationTimer = setInterval(function () {
        elapsedSec += 1;
        const logLine = doc.getElementById('nbDemoPrimaryLogLine');
        if (!logLine) {
          clearSimulationTimer();
          return;
        }
        logLine.textContent = `[${nowStr}] [Simulated] ${action.target || '108'} Call Connected · ${formatElapsed(elapsedSec)}`;
      }, 1000);
    }
  }

  function normalizeAction(actionOrUri) {
    if (typeof actionOrUri === 'string') {
      const parsed = parseEmergencyUri(actionOrUri);
      if (parsed) return parsed;
      return {
        kind: 'dispatch',
        uri: actionOrUri,
        target: actionOrUri,
        label: actionOrUri,
        body: ''
      };
    }
    const base = Object.assign({}, actionOrUri || {});
    if (base.uri && (!base.target || !base.kind)) {
      const parsed = parseEmergencyUri(base.uri);
      if (parsed) {
        base.kind = base.kind || parsed.kind;
        base.target = base.target || parsed.target;
        base.label = base.label || parsed.label;
        base.body = base.body || parsed.body;
      }
    }
    base.kind = base.kind || 'call';
    base.target = base.target || '108';
    base.label = base.label || base.target;
    base.body = base.body || '';
    return base;
  }

  function simulateAction(actionOrUri) {
    const action = normalizeAction(actionOrUri);
    const ctx = gatherContextPreview(action);
    const entry = Object.assign({}, action, {
      hospitalName: ctx.hospitalName,
      gpsText: ctx.gpsText,
      patientSummary: ctx.patientSummary,
      timestamp: new Date().toISOString()
    });
    simulationHistory.push(entry);
    if (simulationHistory.length > 50) simulationHistory = simulationHistory.slice(-50);

    renderSimulationModal(action, ctx);

    if (typeof globalScope.dispatchEvent === 'function' && typeof globalScope.CustomEvent === 'function') {
      try {
        globalScope.dispatchEvent(new globalScope.CustomEvent('nb:demo-dispatch-simulated', { detail: entry }));
      } catch (_) {}
    }

    return {
      intercepted: true,
      simulated: true,
      dispatch_mode: 'demo_safe',
      action: entry
    };
  }

  function findAnchorWithHref(target) {
    let cur = target;
    while (cur) {
      if (cur.tagName && String(cur.tagName).toUpperCase() === 'A') {
        return cur;
      }
      cur = cur.parentElement || cur.parentNode || null;
    }
    return null;
  }

  function handleDocumentClick(event) {
    if (!safeDemoMode || !event) return;
    const anchor = (event.target && typeof event.target.closest === 'function')
      ? event.target.closest('a[href]')
      : findAnchorWithHref(event.target);
    if (!anchor) return;

    const rawHref = (typeof anchor.getAttribute === 'function' ? anchor.getAttribute('href') : null) || anchor.href || '';
    const trimmed = String(rawHref).trim();
    if (!/^(tel|sms):/i.test(trimmed)) return;

    if (typeof event.preventDefault === 'function') event.preventDefault();
    if (typeof event.stopPropagation === 'function') event.stopPropagation();
    if (typeof event.stopImmediatePropagation === 'function') event.stopImmediatePropagation();

    const parsed = parseEmergencyUri(trimmed) || { kind: 'call', uri: trimmed, target: '108' };
    const ds = anchor.dataset || {};
    const customLabel = ds.nbDispatchLabel || (typeof anchor.getAttribute === 'function' ? anchor.getAttribute('data-nb-dispatch-label') : '');
    const customKind = ds.nbDispatchKind || (typeof anchor.getAttribute === 'function' ? anchor.getAttribute('data-nb-dispatch-kind') : '');
    const customHospital = ds.nbHospitalName || (typeof anchor.getAttribute === 'function' ? anchor.getAttribute('data-nb-hospital-name') : '');
    const anchorText = (anchor.textContent || '').replace(/\s+/g, ' ').trim();

    if (customKind) parsed.kind = customKind;
    else if (parsed.kind !== 'sms' && anchor.id === 'vitalsCallFamilyLink') parsed.kind = 'family_call';

    if (customLabel) parsed.label = customLabel;
    else if (anchorText && parsed.target !== '108' && parsed.target !== '112' && parsed.kind !== 'sms') {
      parsed.label = anchorText;
    }
    if (customHospital) parsed.hospitalName = customHospital;
    parsed.source = anchor.id || 'anchor_click';

    simulateAction(parsed);
  }

  function handleDocumentKeydown(event) {
    if (event && event.key === 'Escape') {
      closeModal();
    }
  }

  async function syncWithBackendHealth(baseUrl) {
    const fetchFn = globalScope.fetch || (typeof fetch === 'function' ? fetch : null);
    if (!fetchFn) return safeDemoMode;
    try {
      const rootUrl = baseUrl !== undefined
        ? String(baseUrl)
        : (typeof globalScope.BACKEND_URL === 'string' ? globalScope.BACKEND_URL : '');
      const resp = await fetchFn(`${rootUrl}/api/health`, { method: 'GET' });
      if (resp && resp.ok) {
        const data = await resp.json().catch(() => null);
        if (data && data.emergency_live_dispatch === true) {
          safeDemoMode = false;
        } else {
          safeDemoMode = true;
        }
      }
    } catch (_) {
      safeDemoMode = true;
    }
    return safeDemoMode;
  }

  function install() {
    if (installed) return;
    installed = true;

    const doc = globalScope.document || (typeof document !== 'undefined' ? document : null);
    if (doc && typeof doc.addEventListener === 'function') {
      doc.addEventListener('click', handleDocumentClick, true);
      doc.addEventListener('keydown', handleDocumentKeydown, false);
    }

    if (typeof globalScope.open === 'function') {
      originalWindowOpen = globalScope.open;
      globalScope.open = function (url) {
        if (safeDemoMode && typeof url === 'string' && /^(tel|sms):/i.test(url.trim())) {
          simulateAction(url.trim());
          return null;
        }
        return originalWindowOpen.apply(globalScope, arguments);
      };
    }

    if (doc) {
      if (doc.readyState === 'loading' && typeof doc.addEventListener === 'function') {
        doc.addEventListener('DOMContentLoaded', function () {
          syncWithBackendHealth();
        });
      } else {
        syncWithBackendHealth();
      }
    }
  }

  return {
    get SAFE_DEMO_MODE() { return safeDemoMode; },
    isSafeDemoActive: function () { return Boolean(safeDemoMode); },
    setSafeDemoMode: function (enabled) {
      safeDemoMode = Boolean(enabled);
      return safeDemoMode;
    },
    syncWithBackendHealth: syncWithBackendHealth,
    parseEmergencyUri: parseEmergencyUri,
    simulateAction: simulateAction,
    closeModal: closeModal,
    install: install,
    handleDocumentClick: handleDocumentClick,
    getSimulationHistory: function () { return simulationHistory.slice(); },
    resetHistory: function () { simulationHistory = []; }
  };
}));
