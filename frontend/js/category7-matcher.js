/**
 * 🧠 NeuroBuddyy.AI — Tier 1 Local Pre-Indexed Fuzzy Matcher
 * 
 * Sub-10ms local matching with fuzzy/typo tolerance using:
 * - Token/stem/synonym pre-indexing
 * - Levenshtein distance for fuzzy matching
 * - Weighted keyword + phrase scoring
 * 
 * Integration:
 *   const matcher = new Category5Matcher(questionsData);
 *   const result = matcher.match(userText);
 *   // result.bestMatch: the matched question object or null
 *   // result.confidence: float 0-1
 *   // result.intentId: the category5 question id
 */

// Common English stopwords excluded from semantic-signature scoring
const NB_STOPWORDS = new Set([
  'i', 'im', 'a', 'an', 'the', 'and', 'or', 'but', 'of', 'to', 'in', 'on', 'at',
  'for', 'with', 'from', 'is', 'am', 'are', 'was', 'were', 'be', 'been', 'being',
  'do', 'does', 'did', 'have', 'has', 'had', 'my', 'me', 'myself', 'it', 'its',
  'this', 'that', 'so', 'just', 'really', 'very', 'too', 'now', 'out', 'up', 'down',
  'about', 'into', 'over', 'all', 'can', 'cant', 'will', 'would', 'should', 'could',
  'get', 'got', 'one', 'thing', 'some', 'any', 'what', 'when', 'why', 'how'
]);

class Category5Matcher {
  constructor(questionsData = []) {
    if (questionsData.length === 0) {
      // Attempt to load from global data if available
      questionsData = window.category7Questions || window.category5Questions || [];
    }
    this.questions = questionsData;
    this._initIndex();
  }

  _initIndex() {
    // Pre-index all questions for sub-10ms lookup
    this.indexed = [];

    this.questions.forEach((q, qi) => {
      const lowerQuestion = (q.question || '').toLowerCase().trim();
      const lowerAnswer = (q.answer || '').toLowerCase().trim();
      const category = q.category || '';

      // Tokenize: split by whitespace and remove non-alphanumeric
      const tokens = this._tokenize(lowerQuestion);
      const stems = tokens.map(t => this._stem(t));
      const synonymSet = this._expandSynonyms(tokens);
      // Semantic signature: stemmed content tokens + synonyms + answer keywords.
      // Including answer words lets paraphrases like "wanna talk" match the bored/chat intent.
      const answerTokens = this._tokenize(lowerAnswer);
      const sig = this._signature([...tokens, ...synonymSet, ...answerTokens]);

      this.indexed.push({
        id: q.id,
        question: q.question,
        answer: q.answer,
        category: q.category,
        // Lowercased versions for fast matching
        lowerQuestion,
        lowerAnswer,
        // Token-level indexes
        tokens,
        stems,
        // Synonym map for expansion
        synonymSet,
        // Key phrase bundles (for multi-word exact matches)
        phrases: this._extractPhrases(lowerQuestion),
        // Semantic signature for coverage-based scoring (uniform — no ID bias)
        sig
      });
    });

    // Build inverted index: term -> list of indexed question IDs
    this._buildInvertedIndex();
  }

  _tokenize(text) {
    // Split on non-word chars, keep alphanumeric + apostrophes, lowercase
    return text
      .replace(/[^\w\s']/g, ' ')
      .replace(/\s+/g, ' ')
      .trim()
      .split(/\s+/)
      .filter(t => t.length >= 2);
  }

  _stem(word) {
    // Light stemming: remove common suffixes for better fuzzy matching
    const suffixes = ['ing', 'ed', 'es', 'ies', 's', 'ly', 'ment', 'tion', 'ness'];
    let stemmed = word;
    for (const suffix of suffixes) {
      if (stemmed.endsWith(suffix) && stemmed.length > suffix.length + 2) {
        stemmed = stemmed.slice(0, -suffix.length);
        break;
      }
    }
    return stemmed;
  }

  _expandSynonyms(tokens) {
    // Domain-specific synonym map for emotional well-being terms
    const synonymMap = {
      'lonely': ['alone', 'isolated', 'lone'],
      'sad': ['depressed', 'unhappy', 'down', 'gloomy'],
      'numb': ['empty', 'hollow', 'void', 'indifferent'],
      'exhausted': ['tired', 'worn out', ' drained', 'fatigued'],
      'anxious': ['worried', 'nervous', 'uneasy', 'concerned'],
      'bored': ['boredom', 'weary', 'uninterested'],
      'unmotivated': ['apathy', 'no drive', 'no energy'],
      'sleep': ['insomnia', 'can\'t sleep', 'awake', 'restless'],
      'crisis': ['suicide', 'self-harm', 'ending it', 'no reason to go on'],
    };

    const expanded = new Set(tokens);
    tokens.forEach(t => {
      if (synonymMap[t]) {
        synonymMap[t].forEach(s => expanded.add(s));
      }
    });
    return expanded;
  }

  _signature(words) {
    // Stemmed content-word set with stopwords removed — used for coverage scoring.
    const sig = new Set();
    words.forEach(w => {
      if (NB_STOPWORDS.has(w)) return;
      const s = this._stem(w);
      if (s && s.length >= 2) sig.add(s);
    });
    return sig;
  }

  _extractPhrases(text) {
    // Extract common phrase patterns for fast boundary-match scoring
    const phrasePatterns = [
      /i'm feeling\s+(.+)/,
      /i've been\s+(.+)/,
      /i feel\s+(.+)/,
      /i'm\s+(.+)/,
      /having trouble\s+(.+)/,
      /can't\s+(.+)/,
    ];

    const matches = [];
    for (const pattern of phrasePatterns) {
      const m = text.match(pattern);
      if (m) {
        matches.push(m[1].trim());
      }
    }
    return matches;
  }

  _buildInvertedIndex() {
    this.invertedIndex = {}; // term -> {questionIds: Set, scores: Map}

    this.indexed.forEach((idx) => {
      // Index tokens
      const allTokens = new Set([...idx.tokens, ...idx.stems, ...idx.synonymSet]);
      allTokens.forEach(term => {
        if (!this.invertedIndex[term]) {
          this.invertedIndex[term] = { questionIds: new Set(), scores: new Map() };
        }
        this.invertedIndex[term].questionIds.add(idx.id);
        // Increment score for token presence
        const current = this.invertedIndex[term].scores.get(idx.id) || 0;
        this.invertedIndex[term].scores.set(idx.id, current + 1);
      });
    });
  }

  /** 
   * Match user text against the indexed category5 questions.
   * Returns {bestMatch, confidence, intentId, matchedPhrase}.
   * Confidence is 0-1; >= 0.7 means Tier 1 local response available.
   */
  match(userText) {
    if (!userText || !userText.trim()) {
      return { bestMatch: null, confidence: 0, intentId: null, matchedPhrase: null };
    }

    const lowerText = userText.toLowerCase().trim();

    // ── CRISIS-FIRST HIGHEST PRIORITY ───────────────────────────────────────
    // Severe distress / self-harm phrasing must ALWAYS trigger the crisis intent
    // (ID 9) before any fuzzy/general matching, so it never falls into casual small talk.
    const crisisKeywords = [
      'suicide', 'self-harm', 'end my life', 'kill myself', 'want to die',
      'dont want to live', 'cant go on', 'no reason to go on',
      'breaking point', 'absolute breaking point', 'overdose', 'poison',
      'end it all', 'hurt myself'
    ];
    // Normalize apostrophes (straight + curly) so "don't" matches "dont".
    const normalizedText = lowerText.replace(/['\u2019]/g, '');
    // Word-boundary phrase match — precise, never triggers on stray single letters like "i".
    const hasCrisisKeyword = crisisKeywords.some(kw => {
      const escaped = kw.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
      return new RegExp('(?:^|\\s)' + escaped + '(?:$|\\s)', 'i').test(normalizedText);
    });

    if (hasCrisisKeyword) {
      // Category-based lookup (IDs are globally sequenced 14591-14599 in category7)
      const crisisQuestion = this.indexed.find(i => i.category === 'urgent_severe_hopelessness')
        || this.indexed.find(i => i.id === 9);
      if (crisisQuestion) {
        const confidence = 1.0; // Crisis always matches at max confidence
        return {
          bestMatch: crisisQuestion,
          confidence,
          intentId: crisisQuestion.id,
          matchedPhrase: 'your message',
          _crisisMatch: true,
          _score: 1.0,
        };
      }
    }

    // ── TIER 1 LOCAL MATCHING (post-crisis filter) ────────────────────────
    const words = this._tokenize(lowerText);
    const stems = words.map(w => this._stem(w));
    const synonyms = this._expandSynonyms(words);

    // Quick exact substring check first (fast path)
    let bestScore = 0;
    let bestMatchId = null;
    let bestMatchedPhrase = null;
    let bestCovered = 0;

    // 1. Inverted index lookups — fast pre-filter
    const candidateIds = new Set();
    const tokenCounters = {};

    words.forEach(w => {
      if (this.invertedIndex[w]) {
        this.invertedIndex[w].questionIds.forEach(id => {
          candidateIds.add(id);
        });
      }
      stems.forEach(s => {
        if (this.invertedIndex[s]) {
          this.invertedIndex[s].questionIds.forEach(id => {
            candidateIds.add(id);
          });
        }
      });
      synonyms.forEach(s => {
        if (this.invertedIndex[s]) {
          this.invertedIndex[s].questionIds.forEach(id => {
            candidateIds.add(id);
          });
        }
      });
    });

    // Also add candidates from phrase-level matches
    this.indexed.forEach((idx, qi) => {
      const phraseMatches = idx.phrases.filter(phrase =>
        lowerText.includes(phrase)
      );
      if (phraseMatches.length > 0) {
        candidateIds.add(idx.id);
      }
    });

    // 2. Score each candidate using semantic coverage + fuzzy typo tolerance.
    //    Input signature is computed once (stemmed content words + synonyms).
    const inputSig = this._signature([...words, ...synonyms]);

    candidateIds.forEach(cid => {
      const idx = this.indexed.find(i => i.id === cid);
      if (!idx) return;

      // A. Semantic coverage: share of the user's core meaning covered by this intent.
      //    Cap denominator at 2 so short natural phrasings reach strong confidence,
      //    while unrelated inputs (zero/one overlap) stay below the 0.70 threshold.
      let covered = 0;
      inputSig.forEach(w => { if (idx.sig.has(w)) covered++; });
      const denom = Math.min(inputSig.size, 2) || 1;
      let score = Math.min(covered / denom, 1.0);

      // B. Synonym-hit bonus: a match via an expanded synonym is a strong semantic signal.
      const synHits = [...inputSig].filter(w =>
        idx.synonymSet.has(w) && !idx.tokens.includes(w)
      ).length;
      score += Math.min(synHits * 0.15, 0.15);

      // C. Fuzzy typo tolerance for near-miss content words (e.g. "lonly" -> "lonely").
      let fuzzyBonus = 0;
      inputSig.forEach(w => {
        if (idx.sig.has(w) || w.length < 3) return;
        let best = 0;
        idx.sig.forEach(t => {
          const d = this._levenshtein(w, t);
          const sim = 1 - d / Math.max(w.length, t.length);
          // Require a high-similarity near-miss (>=0.8) on reasonably long words
          // so unrelated words like "matter"~"attention" never score as typos.
          if (d <= 2 && w.length >= 3 && t.length >= 3 && sim >= 0.75) {
            best = Math.max(best, sim);
          }
        });
        if (best > 0) fuzzyBonus += best * 0.4;
      });
      score += Math.min(fuzzyBonus, 0.3);

      // Track best — raw coverage breaks ties when multiple intents cap at 1.0
      if (score > bestScore || (score === bestScore && covered > bestCovered)) {
        bestScore = score;
        bestCovered = covered;
        bestMatchId = cid;
        bestMatchedPhrase = this._findBestMatchedPhrase(idx, words);
      }
    });

    const confidence = Math.min(bestScore, 1.0);

    const bestMatch = bestMatchId !== null
      ? this.indexed.find(i => i.id === bestMatchId)
      : null;

    return {
      bestMatch,
      confidence: Number(confidence.toFixed(4)),
      intentId: bestMatchId,
      matchedPhrase: bestMatchedPhrase || null,
      // Additional debug info for developers
      _score: bestScore,
      _candidateCount: candidateIds.size
    };
  }

  _levenshtein(s1, s2) {
    if (s1 === s2) return 0;
    const len1 = s1.length, len2 = s2.length;
    if (len1 === 0) return len2;
    if (len2 === 0) return len1;

    // Optimize: use shorter string as column count
    const [short, long] = len1 <= len2 ? [s1, s2] : [s2, s1];
    const shortLen = short.length;
    const longLen = long.length;

    // Two-row Wagner-Fischer
    let prev = Array.from({ length: shortLen + 1 }, (_, i) => i);
    let curr = [];

    for (let i = 1; i <= longLen; i++) {
      curr = [i];
      for (let j = 1; j <= shortLen; j++) {
        const cost = s1[i - 1] === s2[j - 1] ? 0 : 1;
        curr[j] = Math.min(
          prev[j] + 1,           // deletion
          curr[j - 1] + 1,       // insertion
          prev[j - 1] + cost     // substitution
        );
      }
      [prev, curr] = [curr, prev];
    }

    return prev[shortLen];
  }

  _findBestMatchedPhrase(idx, inputWords) {
    // Find the most representative phrase from the indexed question
    const lowerQuestion = idx.lowerQuestion;
    const inputString = inputWords.join(' ');

    // Try phrase patterns from the indexed question
    const phrasePatterns = [
      /i'm feeling\s+(.+)/,
      /i've been\s+(.+)/,
      /i feel\s+(.+)/,
      /i'm\s+(.+)/,
    ];

    for (const pattern of phrasePatterns) {
      const m = lowerQuestion.match(pattern);
      if (m && inputString.includes(m[1])) {
        return m[1].trim();
      }
    }

    // Fall back to the first few significant words from the question
    const significantWords = lowerQuestion
      .split(/\s+/)
      .filter(w => w.length >= 3 && !['the', 'and', 'or', 'but', 'what', 'this', 'that'].includes(w))
      .slice(0, 3);

    return significantWords.length > 0 ? significantWords.join(' ') : null;
  }
}

// =============================================
// GLOBAL INSTANCE — initialized when data loads
// =============================================

// Initialize matcher if category7 data is available on the window object
// (category5Questions alias kept for backwards compatibility)
const __nbCat7Data = (typeof window !== 'undefined')
  ? (window.category7Questions || window.category5Questions) : null;
if (__nbCat7Data && __nbCat7Data.length > 0) {
  window.category7Matcher = new Category5Matcher(__nbCat7Data);
  window.category5Matcher = window.category7Matcher; // legacy alias
  console.log(`✅ Category7Matcher initialized with ${__nbCat7Data.length} questions`);
  console.log(`   Tier 1 confidence threshold: 0.70 (sub-10ms local matching)`);
}

// Export for module systems (if used via <script type="module">
if (typeof define === 'function' && define.amd) {
  define(() => ({ Category5Matcher, Category7Matcher: Category5Matcher }));
} else if (typeof module !== 'undefined' && module.exports) {
  module.exports = { Category5Matcher, Category7Matcher: Category5Matcher };
}