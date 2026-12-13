"""
SpecKit Phase 4 Autonomous Verification Suite for Longitudinal NeuroScore Trend,
MPRT-WS Trajectory Model, @fnando/sparkline Pure-SVG Pattern, Deduplication, and SW Sync.
"""

import os
import subprocess
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))


class NeuroScoreTrendUnitTests(unittest.TestCase):
    def test_trajectory_model_dedup_svg_and_decline_event(self):
        js_harness = r"""
const assert = require('assert');
const trend = require('./frontend/js/neuro_trend.js');

// 1. 0 entries & 1 entry -> Baseline Established, no crash, no false alert
const emptyRes = trend.analyzeNeuroScoreTrend([]);
assert.strictEqual(emptyRes.state, 'Baseline Established');
assert.strictEqual(emptyRes.latest, null);
assert.strictEqual(emptyRes.baseline, null);
assert.strictEqual(emptyRes.deltaPct, 0);
assert.strictEqual(emptyRes.alert, false);

const singleRes = trend.analyzeNeuroScoreTrend([{ id: 's1', score: 74, timestamp: '2026-12-01T10:00:00Z' }]);
assert.strictEqual(singleRes.state, 'Baseline Established');
assert.strictEqual(singleRes.latest, 74);
assert.strictEqual(singleRes.baseline, 74);
assert.strictEqual(singleRes.deltaPct, 0);
assert.strictEqual(singleRes.alert, false);

// Single entry below 45 must still remain Baseline Established (no false alert on 1 point)
const singleLow = trend.analyzeNeuroScoreTrend([{ id: 's_low', score: 40, timestamp: '2026-12-01T10:00:00Z' }]);
assert.strictEqual(singleLow.state, 'Baseline Established');
assert.strictEqual(singleLow.alert, false);

// 2. Improving series ([60, 64, 68, 76]) -> Improving, deltaPct > 5, 0 decline events
let declineEvents = [];
const mockWindow = {
  CustomEvent: class CustomEvent {
    constructor(type, init) {
      this.type = type;
      this.detail = init && init.detail;
    }
  },
  dispatchEvent(ev) {
    if (ev.type === 'neuroscore:decline') declineEvents.push(ev.detail);
    return true;
  }
};

const improvingEntries = [60, 64, 68, 76].map((s, idx) => ({
  id: 'imp_' + idx,
  score: s,
  timestamp: new Date(1764547200000 + idx * 86400000).toISOString(),
  source: 'local'
}));
const impAnalysis = trend.analyzeNeuroScoreTrend(improvingEntries);
assert.strictEqual(impAnalysis.state, 'Improving');
assert.strictEqual(impAnalysis.latest, 76);
assert.strictEqual(impAnalysis.baseline, 64);
assert.strictEqual(impAnalysis.deltaPct, 18.75);
assert(impAnalysis.deltaPct > 5);
assert.strictEqual(impAnalysis.alert, false);
trend.dispatchDeclineEvent(impAnalysis, mockWindow);
assert.strictEqual(declineEvents.length, 0);

// 3. Stable series ([78, 80, 77, 79]) -> Stable, 0 decline events
const stableEntries = [78, 80, 77, 79].map((s, idx) => ({
  id: 'stb_' + idx,
  score: s,
  timestamp: new Date(1764547200000 + idx * 86400000).toISOString(),
  source: 'local'
}));
const stbAnalysis = trend.analyzeNeuroScoreTrend(stableEntries);
assert.strictEqual(stbAnalysis.state, 'Stable');
assert.strictEqual(stbAnalysis.latest, 79);
assert.strictEqual(stbAnalysis.baseline, 78.33);
assert.strictEqual(stbAnalysis.alert, false);
trend.dispatchDeclineEvent(stbAnalysis, mockWindow);
assert.strictEqual(declineEvents.length, 0);

// 4. Declining >=15% series ([84, 82, 80, 66]) -> Declining Alert, emits neuroscore:decline
const decliningEntries = [84, 82, 80, 66].map((s, idx) => ({
  id: 'dec_' + idx,
  score: s,
  timestamp: new Date(1764547200000 + idx * 86400000).toISOString(),
  source: 'local'
}));
const decAnalysis = trend.analyzeNeuroScoreTrend(decliningEntries);
assert.strictEqual(decAnalysis.state, 'Declining Alert');
assert.strictEqual(decAnalysis.latest, 66);
assert.strictEqual(decAnalysis.baseline, 82);
assert.strictEqual(decAnalysis.deltaPct, -19.51);
assert.strictEqual(decAnalysis.consecutiveDrops, 3);
assert.strictEqual(decAnalysis.alert, true);
trend.dispatchDeclineEvent(decAnalysis, mockWindow);
assert.strictEqual(declineEvents.length, 1);
assert.strictEqual(declineEvents[0].latest, 66);
assert.strictEqual(declineEvents[0].baseline, 82);
assert.strictEqual(declineEvents[0].deltaPct, -19.51);
assert.strictEqual(declineEvents[0].consecutiveDrops, 3);
assert.strictEqual(declineEvents[0].state, 'Declining Alert');
assert.strictEqual(declineEvents[0].entries.length, 4);
assert.strictEqual(typeof declineEvents[0].timestamp, 'string');

// 5. Consecutive drops >= 2 with total streak drop >= 10% ([80, 79, 75, 71])
const streakDecline = trend.analyzeNeuroScoreTrend([
  { id: 'sd1', score: 80, timestamp: '2026-12-01T10:00:00Z' },
  { id: 'sd2', score: 79, timestamp: '2026-12-02T10:00:00Z' },
  { id: 'sd3', score: 75, timestamp: '2026-12-03T10:00:00Z' },
  { id: 'sd4', score: 71, timestamp: '2026-12-04T10:00:00Z' }
]);
assert.strictEqual(streakDecline.state, 'Declining Alert');
assert.strictEqual(streakDecline.consecutiveDrops, 3);
assert(streakDecline.streakDropPct >= 10);

// 6. Critical floor (< 45) -> Declining Alert
const floorAlert = trend.analyzeNeuroScoreTrend([
  { id: 'fl1', score: 46, timestamp: '2026-12-01T10:00:00Z' },
  { id: 'fl2', score: 44, timestamp: '2026-12-02T10:00:00Z' }
]);
assert.strictEqual(floorAlert.state, 'Declining Alert');

// 7. Rolling 7-prior baseline excludes entries older than prior 7
const longSeries = [20, 20, 80, 80, 80, 80, 80, 80, 80, 80].map((s, idx) => ({
  id: 'long_' + idx,
  score: s,
  timestamp: new Date(1764547200000 + idx * 86400000).toISOString()
}));
const longRes = trend.analyzeNeuroScoreTrend(longSeries);
assert.strictEqual(longRes.windowSize, 7);
assert.strictEqual(longRes.baseline, 80);
assert.strictEqual(longRes.state, 'Stable');

// 8. Deduplication between Firestore + localStorage + latestNeuroScore fallback + 100 cap
const firestoreDocs = [
  { id: 'fs_1', score: 72, category: 'Good Brain Wellness', domains: { sleep: 15 }, timestamp: '2026-12-05T10:00:00.000Z', source: 'firestore' },
  { id: 'fs_2', score: 68, category: 'Fair Brain Wellness', timestamp: '2026-12-06T10:00:15.000Z', source: 'firestore' }
];
const localDocs = [
  { id: 'fs_1', score: 72, timestamp: '2026-12-05T10:00:00.000Z', source: 'firestore+local' }, // same id
  { id: 'local_abc', score: 68, domains: { sleep: 14, stress: 13 }, timestamp: '2026-12-06T10:00:00.000Z', source: 'local' }, // within 15s + same score
  { id: 'local_unique', score: 75, timestamp: '2026-12-07T10:00:00.000Z', source: 'local' }
];
const latestFallback = { total_score: 75, taken_at: '2026-12-07T10:00:00.000Z' };
const merged = trend.mergeAndDeduplicateHistory(firestoreDocs, localDocs, latestFallback);
assert.strictEqual(merged.length, 3, 'Expected exactly 3 deduplicated entries');
assert.strictEqual(merged[0].score, 72);
assert.strictEqual(merged[1].score, 68);
assert.strictEqual(merged[1].domains.sleep, 14);
assert.strictEqual(merged[2].score, 75);

// 100-entry cap check
const storeMap = {};
const fakeStorage = {
  getItem: (k) => storeMap[k] || null,
  setItem: (k, v) => { storeMap[k] = String(v); }
};
for (let i = 0; i < 115; i++) {
  trend.appendLocalHistory({
    id: 'cap_' + i,
    score: 50 + (i % 40),
    timestamp: new Date(1764547200000 + i * 60000).toISOString()
  }, fakeStorage);
}
const storedAfterCap = JSON.parse(storeMap[trend.STORAGE_KEY]);
assert.strictEqual(storedAfterCap.length, 100);
assert.strictEqual(storedAfterCap[0].id, 'cap_15');
assert.strictEqual(storedAfterCap[99].id, 'cap_114');

// 9. Pure SVG sparkline markup verification
const svgHtml = trend.buildSparklineSvgHtml(decAnalysis.entries, decAnalysis);
assert(svgHtml.includes('<svg'), 'Must output inline SVG');
assert(svgHtml.includes('viewBox="0 0 320 96"'));
assert(svgHtml.includes('nb-spark-fill'));
assert(svgHtml.includes('nb-spark-line'));
assert(svgHtml.includes('nb-spark-spot'));
assert(svgHtml.includes('nb-spark-cursor'));

console.log('NEURO_TREND_JS_OK');
"""
        proc = subprocess.run(
            ["node", "-e", js_harness],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("NEURO_TREND_JS_OK", proc.stdout)

    def test_specs_sw_shell_sync_and_static_serving(self):
        for name in ["spec.md", "plan.md", "tasks.md", "contracts.md"]:
            self.assertTrue((REPO_ROOT / "specs" / "06-neuroscore-trend" / name).exists())

        sw_text = (REPO_ROOT / "frontend" / "sw.js").read_text(encoding="utf-8")
        legacy_sw_text = (REPO_ROOT / "frontend" / "service-worker.js").read_text(encoding="utf-8")
        self.assertEqual(sw_text, legacy_sw_text)
        self.assertIn("'/js/neuro_trend.js'", sw_text)
        self.assertNotIn("const CACHE_VERSION = '3.1.2';", sw_text)

        assessment_html = (REPO_ROOT / "frontend" / "neuroscore_assessment.html").read_text(encoding="utf-8")
        self.assertIn("nb_neuroscore_history", assessment_html)
        self.assertIn("latestNeuroScore", assessment_html)
        self.assertIn("slice(-100)", assessment_html)

        index_html = (REPO_ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
        self.assertIn('<script src="/js/neuro_trend.js"></script>', index_html)
        self.assertIn('id="neuroTrendWidgetMount"', index_html)
        self.assertIn('id="patientNeuroTrendMount"', index_html)

        syntax = subprocess.run(
            ["node", "--check", "frontend/js/neuro_trend.js"],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(syntax.returncode, 0, syntax.stderr)

        import api.index as api_module
        client = api_module.app.test_client()
        resp = client.get("/js/neuro_trend.js")
        try:
            self.assertEqual(resp.status_code, 200)
            self.assertIn(b"NeuroScoreTrend", resp.data)
        finally:
            resp.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
