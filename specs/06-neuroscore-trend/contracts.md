# Contracts 06: Storage Schema, Trajectory Model & CustomEvent Contract

## 1. `localStorage['nb_neuroscore_history']` Entry Schema
JSON array of chronological or timestamped NeuroScore entries, capped at `100` most recent entries:
```ts
interface NeuroScoreHistoryEntry {
  id: string; // Firestore doc ID or deterministic local ID ('local_<ms>_<rand>')
  score: number; // Integer/float 0..100
  category?: string; // e.g., "Good Brain Wellness"
  domains: {
    sleep?: number;     // 0..20
    stress?: number;    // 0..20
    focus?: number;     // 0..20
    lifestyle?: number; // 0..20
    mental?: number;    // 0..20
  };
  risk_flags?: string[];
  timestamp: string; // ISO-8601 UTC timestamp
  source: 'local' | 'firestore' | 'firestore+local' | 'demo';
}
```

### Deduplication Contract (`mergeAndDeduplicateHistory`)
1. Normalize both Firestore `neuroscores` docs (`score ?? total_score`, `breakdown ?? domains`, `timestamp.toDate()` -> ISO) and local `nb_neuroscore_history` (plus `latestNeuroScore` fallback if missing).
2. Deduplicate entries sharing the same non-empty `id` (merging richer `domains`/`category` metadata).
3. Deduplicate cross-source (`firestore` vs `local`) entries without matching IDs when `Math.abs(tsA - tsB) <= 60000` ms AND `Number(a.score) === Number(b.score)`.
4. Sort ascending by timestamp, cap to the most recent `100` entries.

## 2. Rolling Baseline SMA & Trajectory Classifier Contract
```ts
interface NeuroScoreTrendAnalysis {
  state: 'Baseline Established' | 'Improving' | 'Stable' | 'Declining Alert';
  latest: number | null;
  baseline: number | null;       // Mean of prior 3..7 entries (1..7 when 2<=n<=3)
  deltaPct: number;              // ((latest - baseline) / baseline) * 100, rounded to 2 decimals
  consecutiveDrops: number;      // Count of back-to-back declining entries ending at latest
  streakDropPct: number;         // Percentage drop across consecutiveDrops streak
  windowSize: number;            // Number of prior entries used in baseline (0..7)
  alert: boolean;                // true iff state === 'Declining Alert'
  insight: string;               // Plain-English clinical summary
  entries: NeuroScoreHistoryEntry[];
  timestamp: string;             // ISO-8601 UTC timestamp
}
```
### Exact Thresholds
- `entries.length < 2` -> `'Baseline Established'`, `alert: false`.
- `entries.length >= 2`:
  - `Declining Alert`: `deltaPct <= -15` OR (`consecutiveDrops >= 2 && streakDropPct >= 10`) OR `latest < 45`.
  - `Improving`: not `Declining Alert` AND `deltaPct >= 5`.
  - `Stable`: not `Declining Alert` AND `-15 < deltaPct < 5`.

## 3. Browser `CustomEvent` Contract (`window` -> `'neuroscore:decline'`)
Dispatched whenever `state === 'Declining Alert'`:
```js
window.dispatchEvent(new CustomEvent('neuroscore:decline', {
  detail: {
    latest,
    baseline,
    deltaPct,
    consecutiveDrops,
    state,
    entries,
    timestamp
  }
}));
```
