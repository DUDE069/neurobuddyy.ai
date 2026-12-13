/**
 * NeuroBuddyy.AI — Longitudinal NeuroScore Trajectory Engine & Zero-Dependency SVG Sparkline
 *
 * Adapted from:
 *  - MPRT-WS Temporal Early Warning Trajectory Model (PMC10090377):
 *    Rolling 3–7 entry baseline SMA (excluding latest), percentage delta,
 *    consecutive-drop detector, and 4-state clinical classification.
 *  - @fnando/sparkline pure-SVG geometry pattern (0 KB external dependencies):
 *    Responsive <svg viewBox="0 0 320 96"> with threshold band, area gradient,
 *    polyline, spots, vertical interactive cursor, and hover/touch tooltip.
 */
(function (root, factory) {
  const api = factory(root);
  if (typeof module !== 'undefined' && module.exports) {
    module.exports = api;
  }
  if (root && typeof root === 'object') {
    root.NeuroScoreTrend = api;
  }
})(typeof window !== 'undefined' ? window : globalThis, function (globalObj) {
  'use strict';

  const STORAGE_KEY = 'nb_neuroscore_history';
  const LATEST_KEY = 'latestNeuroScore';
  const MAX_HISTORY_ENTRIES = 100;
  const CROSS_SOURCE_DEDUP_WINDOW_MS = 60 * 1000;
  const DECLINE_EVENT_NAME = 'neuroscore:decline';

  const STATE_META = {
    'Baseline Established': {
      tone: 'slate',
      accent: '#64748b',
      bg: '#f1f5f9',
      border: '#cbd5e1',
      text: '#334155'
    },
    'Improving': {
      tone: 'success',
      accent: '#16a34a',
      bg: '#dcfce7',
      border: '#86efac',
      text: '#166534'
    },
    'Stable': {
      tone: 'info',
      accent: '#2563eb',
      bg: '#dbeafe',
      border: '#93c5fd',
      text: '#1e40af'
    },
    'Declining Alert': {
      tone: 'danger',
      accent: '#dc2626',
      bg: '#fee2e2',
      border: '#fca5a5',
      text: '#991b1b'
    }
  };

  function escHtml(str) {
    if (globalObj && typeof globalObj.sanitizeHTML === 'function') {
      return globalObj.sanitizeHTML(str);
    }
    return String(str ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function parseTimestampMs(rawTs) {
    if (rawTs == null) return null;
    if (typeof rawTs === 'number' && Number.isFinite(rawTs)) {
      return rawTs;
    }
    if (typeof rawTs === 'object') {
      if (typeof rawTs.toDate === 'function') {
        const d = rawTs.toDate();
        return d instanceof Date && Number.isFinite(d.getTime()) ? d.getTime() : null;
      }
      if (typeof rawTs.seconds === 'number' && Number.isFinite(rawTs.seconds)) {
        return rawTs.seconds * 1000;
      }
      if (rawTs instanceof Date && Number.isFinite(rawTs.getTime())) {
        return rawTs.getTime();
      }
    }
    const parsed = Date.parse(String(rawTs));
    return Number.isFinite(parsed) ? parsed : null;
  }

  function normalizeDomains(rawDomains) {
    if (!rawDomains || typeof rawDomains !== 'object') return {};
    const out = {};
    for (const key of ['sleep', 'stress', 'focus', 'lifestyle', 'mental']) {
      const n = Number(rawDomains[key]);
      if (Number.isFinite(n)) {
        out[key] = Math.max(0, Math.min(20, Math.round(n * 10) / 10));
      }
    }
    return out;
  }

  function normalizeEntry(raw, fallbackIdx) {
    if (raw === null || raw === undefined) return null;
    if (typeof raw === 'number') {
      if (!Number.isFinite(raw)) return null;
      const baseMs = Date.now() + (typeof fallbackIdx === 'number' ? fallbackIdx * 1000 : 0);
      return {
        id: 'num_' + baseMs + '_' + (fallbackIdx || 0),
        score: Math.max(0, Math.min(100, Math.round(raw * 100) / 100)),
        category: '',
        domains: {},
        risk_flags: [],
        timestamp: new Date(baseMs).toISOString(),
        timestampMs: baseMs,
        source: 'local'
      };
    }
    if (typeof raw !== 'object') return null;

    const rawScore = raw.score !== undefined ? raw.score : raw.total_score;
    const scoreNum = Number(rawScore);
    if (!Number.isFinite(scoreNum)) return null;

    const tsMs = parseTimestampMs(raw.timestamp !== undefined ? raw.timestamp : raw.taken_at);
    const resolvedMs = tsMs !== null
      ? tsMs
      : (Date.now() + (typeof fallbackIdx === 'number' ? fallbackIdx * 1000 : 0));

    const score = Math.max(0, Math.min(100, Math.round(scoreNum * 100) / 100));
    const domains = normalizeDomains(raw.domains || raw.breakdown);
    const id = raw.id ? String(raw.id).trim() : ('local_' + resolvedMs + '_' + score);

    return {
      id,
      score,
      category: raw.category ? String(raw.category) : '',
      domains,
      risk_flags: Array.isArray(raw.risk_flags) ? raw.risk_flags.map(String) : [],
      timestamp: new Date(resolvedMs).toISOString(),
      timestampMs: resolvedMs,
      source: raw.source ? String(raw.source) : 'local'
    };
  }

  function getStorage(customStorage) {
    if (customStorage) return customStorage;
    try {
      if (globalObj && globalObj.localStorage) return globalObj.localStorage;
    } catch (_) {}
    return null;
  }

  function mergeEntryMetadata(existing, incoming) {
    const hasExistingDomains = existing.domains && Object.keys(existing.domains).length > 0;
    const hasIncomingDomains = incoming.domains && Object.keys(incoming.domains).length > 0;
    const preferredSource =
      (existing.source === 'firestore' && incoming.source !== 'firestore') ||
      (incoming.source === 'firestore' && existing.source !== 'firestore')
        ? 'firestore+local'
        : (incoming.source || existing.source);

    return {
      id: existing.id.startsWith('local_') && !incoming.id.startsWith('local_') ? incoming.id : existing.id,
      score: incoming.score,
      category: existing.category || incoming.category || '',
      domains: hasExistingDomains ? existing.domains : (hasIncomingDomains ? incoming.domains : {}),
      risk_flags: (existing.risk_flags && existing.risk_flags.length) ? existing.risk_flags : (incoming.risk_flags || []),
      timestamp: existing.timestampMs <= incoming.timestampMs ? existing.timestamp : incoming.timestamp,
      timestampMs: Math.min(existing.timestampMs, incoming.timestampMs),
      source: preferredSource
    };
  }

  function mergeAndDeduplicateHistory(firestoreEntries, localEntries, latestFallback) {
    const combined = [];
    const pushList = (list, defaultSource) => {
      if (!Array.isArray(list)) return;
      for (let i = 0; i < list.length; i++) {
        const item = list[i];
        const normalized = normalizeEntry(
          item && typeof item === 'object' && !item.source ? Object.assign({}, item, { source: defaultSource }) : item,
          i
        );
        if (normalized) combined.push(normalized);
      }
    };

    pushList(firestoreEntries, 'firestore');
    pushList(localEntries, 'local');

    if (latestFallback && typeof latestFallback === 'object') {
      const normalizedLatest = normalizeEntry(
        Object.assign({ id: 'latest_' + (parseTimestampMs(latestFallback.taken_at) || Date.now()), source: 'local' }, latestFallback),
        combined.length
      );
      if (normalizedLatest) combined.push(normalizedLatest);
    }

    const deduped = [];
    for (const candidate of combined) {
      let matchedIdx = -1;
      for (let i = 0; i < deduped.length; i++) {
        const existing = deduped[i];
        if (candidate.id && existing.id && candidate.id === existing.id) {
          matchedIdx = i;
          break;
        }
        const sameScore = existing.score === candidate.score;
        const tsDiff = Math.abs(existing.timestampMs - candidate.timestampMs);
        const crossSource =
          (existing.source === 'firestore' && candidate.source !== 'firestore') ||
          (candidate.source === 'firestore' && existing.source !== 'firestore');
        if (sameScore && ((crossSource && tsDiff <= CROSS_SOURCE_DEDUP_WINDOW_MS) || tsDiff === 0)) {
          matchedIdx = i;
          break;
        }
      }
      if (matchedIdx >= 0) {
        deduped[matchedIdx] = mergeEntryMetadata(deduped[matchedIdx], candidate);
      } else {
        deduped.push(candidate);
      }
    }

    deduped.sort((a, b) => a.timestampMs - b.timestampMs);
    if (deduped.length > MAX_HISTORY_ENTRIES) {
      return deduped.slice(deduped.length - MAX_HISTORY_ENTRIES);
    }
    return deduped;
  }

  function serializeForStorage(entries) {
    return entries.map((e) => ({
      id: e.id,
      score: e.score,
      category: e.category || '',
      domains: e.domains || {},
      risk_flags: e.risk_flags || [],
      timestamp: e.timestamp,
      source: e.source || 'local'
    }));
  }

  function loadLocalHistory(customStorage) {
    const storage = getStorage(customStorage);
    if (!storage) return [];
    let rawHistory = [];
    let latestFallback = null;
    try {
      const parsed = JSON.parse(storage.getItem(STORAGE_KEY) || '[]');
      if (Array.isArray(parsed)) rawHistory = parsed;
    } catch (_) {}
    try {
      const latestParsed = JSON.parse(storage.getItem(LATEST_KEY) || 'null');
      if (latestParsed && typeof latestParsed === 'object') latestFallback = latestParsed;
    } catch (_) {}

    return mergeAndDeduplicateHistory([], rawHistory, latestFallback);
  }

  function saveLocalHistory(entries, customStorage) {
    const storage = getStorage(customStorage);
    const cleaned = mergeAndDeduplicateHistory([], entries, null);
    if (storage) {
      try {
        storage.setItem(STORAGE_KEY, JSON.stringify(serializeForStorage(cleaned)));
      } catch (_) {}
    }
    return cleaned;
  }

  function appendLocalHistory(rawEntry, customStorage) {
    const existing = loadLocalHistory(customStorage);
    const normalized = normalizeEntry(rawEntry, existing.length);
    if (!normalized) return existing;
    const merged = mergeAndDeduplicateHistory([], existing.concat([normalized]), null);
    return saveLocalHistory(merged, customStorage);
  }

  /**
   * MPRT-WS Temporal Early Warning Trajectory Model (PMC10090377)
   */
  function analyzeNeuroScoreTrend(rawEntries) {
    const normalized = [];
    if (Array.isArray(rawEntries)) {
      for (let i = 0; i < rawEntries.length; i++) {
        const entry = normalizeEntry(rawEntries[i], i);
        if (entry) normalized.push(entry);
      }
    }
    normalized.sort((a, b) => a.timestampMs - b.timestampMs);

    const n = normalized.length;
    const latestTimestamp = n > 0 ? normalized[n - 1].timestamp : new Date().toISOString();

    if (n === 0) {
      return {
        state: 'Baseline Established',
        badgeTone: 'slate',
        latest: null,
        baseline: null,
        deltaPct: 0,
        consecutiveDrops: 0,
        streakDropPct: 0,
        windowSize: 0,
        alert: false,
        insight: 'No NeuroScore check-ins yet. Complete your first wellness self-check to establish a baseline.',
        entries: [],
        timestamp: latestTimestamp
      };
    }

    if (n === 1) {
      const only = normalized[0];
      return {
        state: 'Baseline Established',
        badgeTone: 'slate',
        latest: only.score,
        baseline: only.score,
        deltaPct: 0,
        consecutiveDrops: 0,
        streakDropPct: 0,
        windowSize: 1,
        alert: false,
        insight: `Baseline established at ${only.score}/100. Complete one more check-in to unlock longitudinal trajectory tracking.`,
        entries: normalized,
        timestamp: latestTimestamp
      };
    }

    const latest = normalized[n - 1].score;
    const priorEntries = normalized.slice(0, n - 1);
    const windowEntries = priorEntries.slice(-7);
    const sum = windowEntries.reduce((acc, item) => acc + item.score, 0);
    const rawBaseline = sum / windowEntries.length;
    const baseline = Math.round(rawBaseline * 100) / 100;

    const rawDeltaPct = rawBaseline > 0
      ? ((latest - rawBaseline) / rawBaseline) * 100
      : (latest > 0 ? 100 : 0);
    const deltaPct = Math.round(rawDeltaPct * 100) / 100;

    let consecutiveDrops = 0;
    for (let i = n - 1; i >= 1; i--) {
      if (normalized[i].score < normalized[i - 1].score) {
        consecutiveDrops += 1;
      } else {
        break;
      }
    }

    const streakStartScore = consecutiveDrops > 0
      ? normalized[n - 1 - consecutiveDrops].score
      : latest;
    const streakDropPct = (consecutiveDrops > 0 && streakStartScore > 0)
      ? Math.round(((streakStartScore - latest) / streakStartScore) * 10000) / 100
      : 0;

    const isDecline =
      deltaPct <= -15 ||
      (consecutiveDrops >= 2 && streakDropPct >= 10) ||
      latest < 45;

    let state = 'Stable';
    let badgeTone = 'info';
    let alert = false;
    let insight = '';

    if (isDecline) {
      state = 'Declining Alert';
      badgeTone = 'danger';
      alert = true;
      if (deltaPct <= -15) {
        insight = `Score dropped ${Math.abs(deltaPct).toFixed(1)}% vs. your ${windowEntries.length}-check baseline (${baseline.toFixed(1)} → ${latest}) — neurologist consultation recommended.`;
      } else if (consecutiveDrops >= 2 && streakDropPct >= 10) {
        insight = `Score declined across ${consecutiveDrops} consecutive checks (-${streakDropPct.toFixed(1)}% streak, ${streakStartScore} → ${latest}) — neurologist consultation recommended.`;
      } else {
        insight = `NeuroScore fell below the critical wellness floor (${latest}/100) — neurologist consultation recommended.`;
      }
    } else if (deltaPct >= 5) {
      state = 'Improving';
      badgeTone = 'success';
      insight = `Score improved +${deltaPct.toFixed(1)}% vs. your ${windowEntries.length}-check baseline (${baseline.toFixed(1)} → ${latest}). Keep up your brain-wellness routine.`;
    } else {
      state = 'Stable';
      badgeTone = 'info';
      const sign = deltaPct >= 0 ? '+' : '';
      insight = `Score is stable (${sign}${deltaPct.toFixed(1)}% vs. your ${windowEntries.length}-check baseline of ${baseline.toFixed(1)}).`;
    }

    return {
      state,
      badgeTone,
      latest,
      baseline,
      deltaPct,
      consecutiveDrops,
      streakDropPct,
      windowSize: windowEntries.length,
      alert,
      insight,
      entries: normalized,
      timestamp: latestTimestamp
    };
  }

  function buildDeclineEventDetail(analysis) {
    return {
      latest: analysis.latest,
      baseline: analysis.baseline,
      deltaPct: analysis.deltaPct,
      consecutiveDrops: analysis.consecutiveDrops,
      state: analysis.state,
      entries: analysis.entries,
      timestamp: analysis.timestamp
    };
  }

  function dispatchDeclineEvent(analysis, targetWindow) {
    if (!analysis || analysis.state !== 'Declining Alert') return null;
    const win = targetWindow || globalObj;
    const detail = buildDeclineEventDetail(analysis);
    const CE = (win && typeof win.CustomEvent === 'function')
      ? win.CustomEvent
      : (typeof CustomEvent === 'function' ? CustomEvent : null);
    if (win && typeof win.dispatchEvent === 'function' && CE) {
      win.dispatchEvent(new CE(DECLINE_EVENT_NAME, { detail }));
    }
    return detail;
  }

  function formatPointDate(isoStr) {
    try {
      const d = new Date(isoStr);
      if (!Number.isFinite(d.getTime())) return String(isoStr || '');
      return d.toLocaleDateString(undefined, { month: 'short', day: 'numeric' }) +
        ' ' + d.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' });
    } catch (_) {
      return String(isoStr || '');
    }
  }

  function formatDomainsSummary(domains) {
    if (!domains || typeof domains !== 'object') return '';
    const labels = [
      ['sleep', 'Sleep'],
      ['stress', 'Stress'],
      ['focus', 'Focus'],
      ['lifestyle', 'Lifestyle'],
      ['mental', 'Mental']
    ];
    const parts = [];
    for (const [k, label] of labels) {
      if (domains[k] !== undefined && domains[k] !== null) {
        parts.push(`${label} ${domains[k]}/20`);
      }
    }
    return parts.join(' · ');
  }

  /**
   * @fnando/sparkline pure inline SVG geometry builder
   */
  function buildSparklineGeometry(entries, analysis) {
    const width = 320;
    const height = 96;
    const padX = 14;
    const padTop = 12;
    const padBottom = 14;
    const plotW = width - padX * 2;
    const plotH = height - padTop - padBottom;

    if (!entries || entries.length === 0) {
      return {
        width,
        height,
        padX,
        padTop,
        padBottom,
        points: [],
        linePath: '',
        fillPath: '',
        baselineY: null,
        bandTopY: padTop + plotH * 0.25,
        bandHeight: plotH * 0.5
      };
    }

    const scores = entries.map((e) => e.score);
    if (analysis && analysis.baseline !== null) scores.push(analysis.baseline);
    let minVal = Math.min.apply(null, scores);
    let maxVal = Math.max.apply(null, scores);

    // Ensure readable dynamic vertical span (at least 24 pts) within [0, 100]
    const mid = (minVal + maxVal) / 2;
    if (maxVal - minVal < 24) {
      minVal = Math.max(0, mid - 12);
      maxVal = Math.min(100, mid + 12);
    } else {
      minVal = Math.max(0, minVal - 5);
      maxVal = Math.min(100, maxVal + 5);
    }
    if (maxVal <= minVal) maxVal = Math.min(100, minVal + 20);

    const toY = (val) => {
      const ratio = (val - minVal) / (maxVal - minVal);
      return Math.round((padTop + plotH * (1 - ratio)) * 100) / 100;
    };

    const points = entries.map((entry, idx) => {
      const x = entries.length === 1
        ? width / 2
        : Math.round((padX + (idx / (entries.length - 1)) * plotW) * 100) / 100;
      const y = toY(entry.score);
      return { x, y, entry, index: idx };
    });

    const linePath = points
      .map((p, idx) => `${idx === 0 ? 'M' : 'L'} ${p.x} ${p.y}`)
      .join(' ');

    const baselineBottomY = padTop + plotH;
    const fillPath = points.length >= 2
      ? `${linePath} L ${points[points.length - 1].x} ${baselineBottomY} L ${points[0].x} ${baselineBottomY} Z`
      : '';

    const baselineY = (analysis && analysis.baseline !== null) ? toY(analysis.baseline) : null;
    const warnThresholdVal = (analysis && analysis.baseline !== null) ? analysis.baseline * 0.85 : 45;
    const upperBandVal = (analysis && analysis.baseline !== null) ? Math.min(100, analysis.baseline * 1.05) : 100;
    const bandTopY = toY(Math.min(maxVal, upperBandVal));
    const bandBotY = toY(Math.max(minVal, warnThresholdVal));

    return {
      width,
      height,
      padX,
      padTop,
      padBottom,
      points,
      linePath,
      fillPath,
      baselineY,
      bandTopY,
      bandHeight: Math.max(4, Math.round((bandBotY - bandTopY) * 100) / 100)
    };
  }

  let _svgUid = 0;

  function buildSparklineSvgHtml(entries, analysis) {
    const meta = STATE_META[analysis.state] || STATE_META['Baseline Established'];
    const geom = buildSparklineGeometry(entries, analysis);
    const uid = 'nbSparkGrad_' + (++_svgUid);
    const ariaLabel = analysis.latest !== null
      ? `NeuroScore trajectory sparkline: ${analysis.state}, latest ${analysis.latest} out of 100 across ${entries.length} check-ins`
      : 'NeuroScore trajectory sparkline: no entries yet';

    if (entries.length === 0) {
      return `
        <svg class="nb-trend-svg" viewBox="0 0 ${geom.width} ${geom.height}" role="img" aria-label="${escHtml(ariaLabel)}">
          <line x1="14" y1="48" x2="306" y2="48" stroke="#cbd5e1" stroke-width="1.5" stroke-dasharray="4 4"></line>
          <text x="160" y="42" text-anchor="middle" fill="#64748b" font-size="11" font-family="inherit">Complete check-ins to chart your trajectory</text>
        </svg>
      `;
    }

    const spotsHtml = geom.points.map((p, idx) => {
      const isLast = idx === geom.points.length - 1;
      const r = isLast ? 4.5 : 3.2;
      return `<circle class="nb-spark-spot" data-index="${idx}" cx="${p.x}" cy="${p.y}" r="${r}" fill="${isLast ? meta.accent : '#ffffff'}" stroke="${meta.accent}" stroke-width="2" tabindex="0" aria-label="Score ${escHtml(p.entry.score)} on ${escHtml(formatPointDate(p.entry.timestamp))}"></circle>`;
    }).join('');

    const baselineLine = geom.baselineY !== null
      ? `<line class="nb-spark-baseline" x1="${geom.padX}" y1="${geom.baselineY}" x2="${geom.width - geom.padX}" y2="${geom.baselineY}" stroke="#94a3b8" stroke-width="1" stroke-dasharray="3 3"></line>`
      : '';

    return `
      <svg class="nb-trend-svg" viewBox="0 0 ${geom.width} ${geom.height}" role="img" aria-label="${escHtml(ariaLabel)}">
        <defs>
          <linearGradient id="${uid}" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="${meta.accent}" stop-opacity="0.28"></stop>
            <stop offset="100%" stop-color="${meta.accent}" stop-opacity="0.02"></stop>
          </linearGradient>
        </defs>
        <rect class="nb-spark-band" x="${geom.padX}" y="${geom.bandTopY}" width="${geom.width - geom.padX * 2}" height="${geom.bandHeight}" rx="3" fill="${meta.accent}" fill-opacity="0.06"></rect>
        ${baselineLine}
        ${geom.fillPath ? `<path class="nb-spark-fill" d="${geom.fillPath}" fill="url(#${uid})"></path>` : ''}
        ${geom.points.length >= 2 ? `<path class="nb-spark-line" d="${geom.linePath}" fill="none" stroke="${meta.accent}" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"></path>` : ''}
        <line class="nb-spark-cursor" x1="0" y1="${geom.padTop}" x2="0" y2="${geom.height - geom.padBottom}" stroke="${meta.accent}" stroke-width="1.2" stroke-dasharray="2 2" style="opacity:0;pointer-events:none;"></line>
        <circle class="nb-spark-active-spot" cx="0" cy="0" r="6" fill="none" stroke="${meta.accent}" stroke-width="2" style="opacity:0;pointer-events:none;"></circle>
        ${spotsHtml}
      </svg>
    `;
  }

  function ensureTrendStyles() {
    if (typeof document === 'undefined' || !document.head) return;
    if (document.getElementById('nb-neuro-trend-styles')) return;
    const style = document.createElement('style');
    style.id = 'nb-neuro-trend-styles';
    style.textContent = `
      .nb-trend-card {
        background: #ffffff;
        border: 1px solid #e2e8f0;
        border-radius: 14px;
        padding: 12px 14px;
        margin-bottom: 12px;
        box-shadow: 0 4px 14px rgba(15, 23, 42, 0.06);
        font-family: inherit;
        color: #0f172a;
        box-sizing: border-box;
        width: 100%;
        min-width: 0;
      }
      .nb-trend-header {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 8px;
        flex-wrap: wrap;
        margin-bottom: 8px;
      }
      .nb-trend-title {
        font-weight: 700;
        font-size: 0.9rem;
        color: #1e293b;
        margin: 0;
      }
      .nb-trend-badge {
        font-size: 0.74rem;
        font-weight: 700;
        padding: 3px 9px;
        border-radius: 999px;
        border: 1px solid transparent;
        white-space: nowrap;
      }
      .nb-trend-svg-wrap {
        position: relative;
        width: 100%;
        background: #f8fafc;
        border: 1px solid #e2e8f0;
        border-radius: 10px;
        padding: 6px 4px 4px 4px;
        box-sizing: border-box;
        touch-action: pan-y;
      }
      .nb-trend-svg {
        width: 100%;
        height: auto;
        display: block;
        overflow: visible;
        cursor: crosshair;
      }
      .nb-spark-spot {
        cursor: pointer;
        transition: r 0.12s ease;
      }
      .nb-spark-tooltip {
        margin-top: 6px;
        padding: 6px 8px;
        border-radius: 8px;
        background: #0f172a;
        color: #f8fafc;
        font-size: 0.76rem;
        line-height: 1.35;
        display: none;
        word-break: break-word;
      }
      .nb-spark-tooltip.visible {
        display: block;
      }
      .nb-trend-stats {
        display: grid;
        grid-template-columns: repeat(3, minmax(0, 1fr));
        gap: 6px;
        margin-top: 8px;
      }
      .nb-trend-stat {
        background: #f8fafc;
        border: 1px solid #e2e8f0;
        border-radius: 8px;
        padding: 6px 8px;
        text-align: center;
      }
      .nb-trend-stat-label {
        font-size: 0.68rem;
        color: #64748b;
        text-transform: uppercase;
        letter-spacing: 0.03em;
      }
      .nb-trend-stat-val {
        font-size: 0.88rem;
        font-weight: 700;
        color: #0f172a;
        margin-top: 1px;
      }
      .nb-trend-insight {
        margin-top: 8px;
        padding: 8px 10px;
        border-radius: 9px;
        font-size: 0.8rem;
        line-height: 1.4;
        border-left: 3px solid #64748b;
        background: #f8fafc;
        color: #334155;
      }
      .nb-consult-doctor-btn {
        margin-top: 9px;
        width: 100%;
        padding: 9px 12px;
        border: none;
        border-radius: 9px;
        background: linear-gradient(135deg, #dc2626, #b91c1c);
        color: #ffffff;
        font-weight: 700;
        font-size: 0.84rem;
        cursor: pointer;
        display: flex;
        align-items: center;
        justify-content: center;
        gap: 6px;
        box-shadow: 0 3px 10px rgba(220, 38, 38, 0.28);
      }
      .nb-consult-doctor-btn:hover {
        filter: brightness(1.06);
      }
      .nb-trend-demo-bar {
        margin-top: 9px;
        padding-top: 8px;
        border-top: 1px dashed #cbd5e1;
        display: flex;
        flex-wrap: wrap;
        gap: 6px;
      }
      .nb-trend-demo-btn {
        flex: 1 1 120px;
        padding: 6px 8px;
        border-radius: 8px;
        border: 1px solid #cbd5e1;
        background: #f8fafc;
        color: #1e293b;
        font-size: 0.74rem;
        font-weight: 600;
        cursor: pointer;
      }
      .nb-trend-demo-btn:hover {
        background: #eef2ff;
        border-color: #818cf8;
      }
      .nb-trend-demo-btn.decline {
        border-color: #fca5a5;
        background: #fef2f2;
        color: #991b1b;
      }
      [data-theme="dark"] .nb-trend-card {
        background: #1e293b;
        border-color: #334155;
        color: #f1f5f9;
      }
      [data-theme="dark"] .nb-trend-title,
      [data-theme="dark"] .nb-trend-stat-val {
        color: #f8fafc;
      }
      [data-theme="dark"] .nb-trend-svg-wrap,
      [data-theme="dark"] .nb-trend-stat,
      [data-theme="dark"] .nb-trend-insight {
        background: #0f172a;
        border-color: #334155;
        color: #e2e8f0;
      }
    `;
    document.head.appendChild(style);
  }

  function isDemoEnabled(options) {
    if (options && typeof options.showDemoControls === 'boolean') {
      return options.showDemoControls;
    }
    try {
      const search = (globalObj && globalObj.location && globalObj.location.search) || '';
      const params = new URLSearchParams(search);
      return params.get('demo') === '1' || params.get('demo') === 'true';
    } catch (_) {
      return false;
    }
  }

  function buildDemoEntries(kind) {
    const now = Date.now();
    const dayMs = 24 * 60 * 60 * 1000;
    const specs = kind === 'declining'
      ? [
          { score: 85, category: 'Excellent Brain Wellness', sleep: 18, stress: 17, focus: 17, lifestyle: 17, mental: 16 },
          { score: 84, category: 'Good Brain Wellness', sleep: 17, stress: 17, focus: 17, lifestyle: 17, mental: 16 },
          { score: 82, category: 'Good Brain Wellness', sleep: 17, stress: 16, focus: 17, lifestyle: 16, mental: 16 },
          { score: 80, category: 'Good Brain Wellness', sleep: 16, stress: 16, focus: 16, lifestyle: 16, mental: 16 },
          { score: 65, category: 'Fair Brain Wellness', sleep: 12, stress: 12, focus: 13, lifestyle: 14, mental: 14 }
        ]
      : [
          { score: 60, category: 'Fair Brain Wellness', sleep: 11, stress: 12, focus: 12, lifestyle: 12, mental: 13 },
          { score: 64, category: 'Fair Brain Wellness', sleep: 12, stress: 13, focus: 13, lifestyle: 13, mental: 13 },
          { score: 68, category: 'Fair Brain Wellness', sleep: 14, stress: 13, focus: 14, lifestyle: 13, mental: 14 },
          { score: 72, category: 'Good Brain Wellness', sleep: 15, stress: 14, focus: 15, lifestyle: 14, mental: 14 },
          { score: 79, category: 'Good Brain Wellness', sleep: 16, stress: 16, focus: 16, lifestyle: 15, mental: 16 }
        ];

    return specs.map((s, i) => ({
      id: `demo_${kind}_${i + 1}`,
      score: s.score,
      category: s.category,
      domains: {
        sleep: s.sleep,
        stress: s.stress,
        focus: s.focus,
        lifestyle: s.lifestyle,
        mental: s.mental
      },
      risk_flags: kind === 'declining' && i === specs.length - 1
        ? ['Significant drop from baseline — review sleep & stress load']
        : [],
      timestamp: new Date(now - (specs.length - 1 - i) * dayMs).toISOString(),
      source: 'demo'
    }));
  }

  function loadDemoSeries(kind, customStorage) {
    const entries = buildDemoEntries(kind === 'declining' ? 'declining' : 'improving');
    const saved = saveLocalHistory(entries, customStorage);
    const storage = getStorage(customStorage);
    if (storage && saved.length > 0) {
      const latest = saved[saved.length - 1];
      try {
        storage.setItem(LATEST_KEY, JSON.stringify({
          total_score: latest.score,
          category: latest.category,
          risk_flags: latest.risk_flags || [],
          taken_at: latest.timestamp
        }));
      } catch (_) {}
    }
    return saved;
  }

  function attachSparklineInteractivity(cardEl, entries, analysis) {
    if (!cardEl || !entries || entries.length === 0) return;
    const svg = cardEl.querySelector('.nb-trend-svg');
    const tooltip = cardEl.querySelector('.nb-spark-tooltip');
    const cursor = cardEl.querySelector('.nb-spark-cursor');
    const activeSpot = cardEl.querySelector('.nb-spark-active-spot');
    const spots = Array.from(cardEl.querySelectorAll('.nb-spark-spot'));
    if (!svg || !tooltip || spots.length === 0) return;

    const showPoint = (idx) => {
      const clampedIdx = Math.max(0, Math.min(entries.length - 1, idx));
      const entry = entries[clampedIdx];
      const spot = spots[clampedIdx];
      if (!entry || !spot) return;
      const cx = spot.getAttribute('cx');
      const cy = spot.getAttribute('cy');
      if (cursor) {
        cursor.setAttribute('x1', cx);
        cursor.setAttribute('x2', cx);
        cursor.style.opacity = '1';
      }
      if (activeSpot) {
        activeSpot.setAttribute('cx', cx);
        activeSpot.setAttribute('cy', cy);
        activeSpot.style.opacity = '1';
      }
      const domText = formatDomainsSummary(entry.domains);
      tooltip.innerHTML =
        `<strong>${escHtml(entry.score)}/100</strong>` +
        (entry.category ? ` · ${escHtml(entry.category)}` : '') +
        `<div style="opacity:0.85;">${escHtml(formatPointDate(entry.timestamp))}</div>` +
        (domText ? `<div style="opacity:0.9;margin-top:2px;">${escHtml(domText)}</div>` : '');
      tooltip.classList.add('visible');
    };

    const pickNearestFromClientX = (clientX) => {
      if (typeof svg.getBoundingClientRect !== 'function') return entries.length - 1;
      const rect = svg.getBoundingClientRect();
      if (!rect || rect.width <= 0) return entries.length - 1;
      const relX = ((clientX - rect.left) / rect.width) * 320;
      let bestIdx = 0;
      let bestDist = Infinity;
      for (let i = 0; i < spots.length; i++) {
        const sx = parseFloat(spots[i].getAttribute('cx') || '0');
        const dist = Math.abs(sx - relX);
        if (dist < bestDist) {
          bestDist = dist;
          bestIdx = i;
        }
      }
      return bestIdx;
    };

    spots.forEach((spot, idx) => {
      spot.addEventListener('mouseenter', () => showPoint(idx));
      spot.addEventListener('focus', () => showPoint(idx));
      spot.addEventListener('click', () => showPoint(idx));
    });

    svg.addEventListener('mousemove', (ev) => {
      showPoint(pickNearestFromClientX(ev.clientX));
    });
    svg.addEventListener('touchstart', (ev) => {
      if (ev.touches && ev.touches[0]) {
        showPoint(pickNearestFromClientX(ev.touches[0].clientX));
      }
    }, { passive: true });
    svg.addEventListener('touchmove', (ev) => {
      if (ev.touches && ev.touches[0]) {
        showPoint(pickNearestFromClientX(ev.touches[0].clientX));
      }
    }, { passive: true });

    // Show latest point summary initially when 1+ entries exist
    if (analysis && analysis.entries && analysis.entries.length > 0) {
      showPoint(entries.length - 1);
    }
  }

  function renderNeuroTrendWidget(containerEl, rawEntries, options) {
    const opts = options || {};
    ensureTrendStyles();
    const analysis = analyzeNeuroScoreTrend(rawEntries);
    const meta = STATE_META[analysis.state] || STATE_META['Baseline Established'];
    const showDemo = isDemoEnabled(opts);

    const deltaDisplay = analysis.entries.length >= 2
      ? `${analysis.deltaPct >= 0 ? '+' : ''}${analysis.deltaPct.toFixed(1)}%`
      : '--';
    const baselineDisplay = analysis.baseline !== null ? analysis.baseline.toFixed(1) : '--';
    const latestDisplay = analysis.latest !== null ? `${analysis.latest}/100` : '--';

    const consultCtaHtml = analysis.state === 'Declining Alert'
      ? `<button type="button" class="nb-consult-doctor-btn" data-action="consult-doctor">🩺 Consult Doctor Now</button>`
      : '';

    const demoBarHtml = showDemo
      ? `
        <div class="nb-trend-demo-bar" role="group" aria-label="NeuroScore Trajectory Demo Controls">
          <button type="button" class="nb-trend-demo-btn" data-demo-action="improving">📈 Load Improving Demo</button>
          <button type="button" class="nb-trend-demo-btn decline" data-demo-action="declining">📉 Load Declining -20% Demo</button>
        </div>
      `
      : '';

    const html = `
      <div class="nb-trend-card" data-trend-state="${escHtml(analysis.state)}">
        <div class="nb-trend-header">
          <h4 class="nb-trend-title">📈 NeuroScore Trajectory</h4>
          <span class="nb-trend-badge" style="background:${meta.bg};color:${meta.text};border-color:${meta.border};">${escHtml(analysis.state)}</span>
        </div>
        <div class="nb-trend-svg-wrap">
          ${buildSparklineSvgHtml(analysis.entries, analysis)}
          <div class="nb-spark-tooltip" role="status" aria-live="polite"></div>
        </div>
        <div class="nb-trend-stats">
          <div class="nb-trend-stat">
            <div class="nb-trend-stat-label">Latest</div>
            <div class="nb-trend-stat-val">${escHtml(latestDisplay)}</div>
          </div>
          <div class="nb-trend-stat">
            <div class="nb-trend-stat-label">Baseline (${analysis.windowSize})</div>
            <div class="nb-trend-stat-val">${escHtml(baselineDisplay)}</div>
          </div>
          <div class="nb-trend-stat">
            <div class="nb-trend-stat-label">Delta</div>
            <div class="nb-trend-stat-val" style="color:${meta.text};">${escHtml(deltaDisplay)}</div>
          </div>
        </div>
        <div class="nb-trend-insight" style="border-left-color:${meta.accent};background:${meta.bg};color:${meta.text};">
          ${escHtml(analysis.insight)}
        </div>
        ${consultCtaHtml}
        ${demoBarHtml}
      </div>
    `;

    if (containerEl) {
      containerEl.innerHTML = html;
      const cardEl = containerEl.querySelector('.nb-trend-card');
      attachSparklineInteractivity(cardEl, analysis.entries, analysis);

      const consultBtn = containerEl.querySelector('[data-action="consult-doctor"]');
      if (consultBtn) {
        consultBtn.addEventListener('click', (ev) => {
          if (ev && typeof ev.stopPropagation === 'function') ev.stopPropagation();
          if (typeof opts.onConsultDoctor === 'function') {
            opts.onConsultDoctor(analysis);
          } else if (globalObj && typeof globalObj.openTeleconsultationHub === 'function') {
            globalObj.openTeleconsultationHub();
          } else if (globalObj && typeof globalObj.toggleDoctorModalMobileSafe === 'function') {
            globalObj.toggleDoctorModalMobileSafe();
          }
        });
      }

      containerEl.querySelectorAll('[data-demo-action]').forEach((btn) => {
        btn.addEventListener('click', () => {
          const kind = btn.getAttribute('data-demo-action');
          const demoEntries = loadDemoSeries(kind, opts.storage);
          if (typeof opts.onHistoryUpdated === 'function') {
            opts.onHistoryUpdated(demoEntries);
          } else {
            renderNeuroTrendWidget(containerEl, demoEntries, opts);
          }
        });
      });
    }

    if (opts.emitEvent !== false && analysis.state === 'Declining Alert') {
      dispatchDeclineEvent(analysis, opts.targetWindow);
    }

    return analysis;
  }

  return {
    STORAGE_KEY,
    LATEST_KEY,
    MAX_HISTORY_ENTRIES,
    DECLINE_EVENT_NAME,
    STATE_META,
    normalizeEntry,
    mergeAndDeduplicateHistory,
    loadLocalHistory,
    saveLocalHistory,
    appendLocalHistory,
    analyzeNeuroScoreTrend,
    buildDeclineEventDetail,
    dispatchDeclineEvent,
    buildSparklineGeometry,
    buildSparklineSvgHtml,
    buildDemoEntries,
    loadDemoSeries,
    renderNeuroTrendWidget
  };
});
