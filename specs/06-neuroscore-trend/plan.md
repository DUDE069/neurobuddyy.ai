# Plan 06: NeuroScore Longitudinal Trajectory & Sparkline Architecture

## Architecture Decisions
1. **Zero-Dependency Modular Engine (`frontend/js/neuro_trend.js`)**
   - Exported via UMD-safe IIFE (`window.NeuroScoreTrend` in browser, `module.exports` in Node) so Python `unittest` + Node `vm`/`require` tests and live browser pages run the exact same code.
   - Pure mathematical & storage functions separated from DOM rendering:
     - `normalizeEntry(raw)`
     - `mergeAndDeduplicateHistory(firestoreEntries, localEntries, latestFallback)`
     - `loadLocalHistory()`, `appendLocalHistory(entry, maxEntries = 100)`
     - `analyzeNeuroScoreTrend(entries)` -> `{ state, badgeColor, latest, baseline, deltaPct, consecutiveDrops, streakDropPct, windowSize, insight, alert, entries, timestamp }`
     - `buildSparklineSvg(entries, analysis, options)` & `renderNeuroTrendWidget(containerEl, entries, options)`
     - `loadDemoSeries(kind)` (`'improving'` | `'declining'`)
2. **Offline Mirroring (`frontend/neuroscore_assessment.html`)**
   - Capture Firestore `docRef.id` from `saveNeuroScoreToFirestore(result)` when online so cloud + local records share canonical IDs.
   - In `displayResults(result)`, preserve `latestNeuroScore` and append the timestamped assessment object (`{ id, score, category, domains, risk_flags, timestamp, source }`) to `localStorage['nb_neuroscore_history']`, capped at 100 chronological entries.
3. **Panel & Modal Integration (`frontend/index.html`)**
   - Load `<script src="/js/neuro_trend.js"></script>` and add `#neuroTrendWidgetMount` in `#neuroHistoryPanel` and `#patientNeuroTrendMount` in `#patientHistoryModal`.
   - Upgrade `openNeuroHistoryPanel()` to open offline-first (never blocked by `alert()` when offline or in `?demo=1`), merge Firestore `neuroscores` with `nb_neuroscore_history`, render the SVG sparkline widget, and render merged timeline items.
   - Upgrade `loadPatientHistoryData()` to also render the merged NeuroScore Trend Widget into `#patientNeuroTrendMount`.
   - Expose `window.openTeleconsultationHub()` so the 1-click **"Consult Doctor Now"** CTA cleanly closes history overlays and expands `#doctorListContainer` on both desktop and 360px mobile.
4. **Service Worker Shell Sync (`frontend/sw.js` & `frontend/service-worker.js`)**
   - Add `'/js/neuro_trend.js'` to `SHELL_ASSETS` and bump `CACHE_VERSION` from `'3.1.2'` to `'3.1.3'` in both identical SW files (and sync `test_offline_chatbot_pwa.py` version assertion).

## Verification Plan
- `tests/test_neuroscore_trend.py`: Node unit tests covering 0/1 entry (`Baseline Established`), improving (`[60, 64, 68, 76]`), stable (`[78, 80, 77, 79]`), declining >=15% (`[84, 82, 80, 66]`), 2-drop >=10% & `< 45` critical floor, Firestore + `localStorage` deduplication, 100-entry cap, and SVG DOM + `neuroscore:decline` event emission.
- Full existing `unittest` discovery + `py_compile` across Python files.
- Live Flask + Headless Chrome CDP E2E at `1280x800` desktop and `360x800` mobile verifying non-zero SVG bounding box, interactive hover/tap tooltip, `neuroscore:decline` emission on `?demo=1` declining scenario, 0 console errors, and 0 failed requests.
