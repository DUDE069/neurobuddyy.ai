/**
 * NeuroBuddyy.AI - Smart Suggestion Engine
 * Global API: window.NBSmartSuggestions
 *
 * Works in two modes:
 *  A) In index.html (the inline suggestion engine already fetches and renders
 *     #suggestionsList): this module ENHANCES the existing dropdown without
 *     duplicating fetches or listeners:
 *       - category tags (Medical / Well-Being / About / Emergency), localized
 *       - typo-tolerant intent classification
 *       - keyboard/tap selection hooks (wraps window.selectSuggestion)
 *       - language-switch re-render (nb:language-change / nb:i18n-applied)
 *       - mobile auto-minimize through window.NBChatViewport
 *  B) Standalone (no inline engine): it renders its own debounced
 *     /api/suggestions requests with AbortController cancellation.
 *
 * Public API: init(inputElement, options), evaluate(), select(question),
 *             hide(), setLang(lang), escapeHtml(unsafe), classify(text)
 */

window.NBSmartSuggestions = {
  _initialized: false,
  _input: null,
  _lang: 'en',
  _abortController: null,
  _debounceTimer: null,
  _observer: null,
  _decorating: false,
  _standalone: false,
  _items: [],
  _selectedIndex: -1,

  init: function init(inputElement, options) {
    if (this._initialized) return this;
    if (!inputElement || typeof inputElement.addEventListener !== 'function') return this;
    this._initialized = true;
    this._input = inputElement;
    this._lang = (options && options.lang) ||
      (window.NBI18n && typeof window.NBI18n.getLanguage === 'function' ? window.NBI18n.getLanguage() : 'en');
    this._onLangChange = (options && options.onLangChange) || null;
    this._abortController = new AbortController();

    // Standalone only when the inline engine is not present.
    this._standalone = typeof window.showSuggestions !== 'function';

    this._onInputBound = this._onInput.bind(this);
    this._input.addEventListener('input', this._onInputBound);
    this._input.addEventListener('paste', this._onInputBound);

    this._initObserver();
    this._wrapSelection();

    var self = this;
    window.addEventListener('nb:language-change', function (e) {
      var lang = e && e.detail && (e.detail.uiLang || e.detail.mode);
      if (lang) self.setLang(lang);
    });
    window.addEventListener('nb:i18n-applied', function (e) {
      var lang = e && e.detail && e.detail.lang;
      if (lang) self.setLang(lang);
    });
    if (typeof this._onLangChange === 'function') {
      document.addEventListener('languagechange', this._onLangChange);
    }

    // Decorate anything already rendered.
    this.evaluate();
    return this;
  },

  // ── Category classification ──────────────────────────────────────────────
  classify: function classify(text) {
    var t = String(text || '').toLowerCase();
    if (/\b(emergency|chest pain|stroke|seizure|bleed|unconscious|faint|cant breathe|can't breathe|not breathing|suicide|self-harm|overdose|poison|108|112|accident|injury|জৰুৰী|আপাত|आपात|जरुरी)\b/.test(t)) return 'emergency';
    if (/\b(about|neurobudd|who are you|what is this|platform|feature|contact|privacy|policy|how to use|language|install|offline|app|support)\b/.test(t)) return 'about';
    if (/\b(stress|anxiety|anxious|depress|sleep|insomnia|mental|wellbeing|well-being|mindful|meditat|relax|mood|lonely|loneliness|burnout|breath|yoga|exercise|diet|nutrition|sad|tired|overwhelm|numb|panic)\b/.test(t)) return 'wellbeing';
    return 'medical';
  },

  badgeLabel: function badgeLabel(kind) {
    var fallback = { medical: 'Medical', wellbeing: 'Well-Being', about: 'About', emergency: 'Emergency' };
    var key = 'nb_sug_cat_' + kind;
    try {
      if (window.NBI18n && typeof window.NBI18n.t === 'function') {
        var v = window.NBI18n.t(key, this._lang);
        if (v && v !== key) return v;
      }
    } catch (_) {}
    return fallback[kind] || fallback.medical;
  },

  // ── Decorate rendered suggestion items ──────────────────────────────────
  evaluate: function evaluate() {
    var list = document.getElementById('suggestionsList');
    if (!list) return this;
    if (this._decorating) return this;
    var self = this;
    var wasObserving = Boolean(this._observer);
    if (wasObserving) {
      this._observer.disconnect();
    }
    this._decorating = true;
    try {
      var items = list.querySelectorAll('.suggestion-item');
      Array.prototype.forEach.call(items, function (item) {
        var textWrap = item.querySelector('.nb-sug-text');
        var kind = self.classify((textWrap ? textWrap.textContent : item.textContent) || '');
        var label = self.badgeLabel(kind);
        var nextBadgeClass = 'nb-sug-cat' + (kind === 'emergency' ? ' is-emergency' : '');
        var badge = item.querySelector('.nb-sug-cat');
        if (!badge) {
          badge = document.createElement('span');
          badge.className = nextBadgeClass;
          badge.setAttribute('aria-hidden', 'true');
          badge.setAttribute('data-nb-kind', kind);
          badge.textContent = label;
          item.appendChild(badge);
        } else {
          if (badge.textContent !== label) badge.textContent = label;
          if (badge.getAttribute('data-nb-kind') !== kind) badge.setAttribute('data-nb-kind', kind);
          if (badge.className !== nextBadgeClass) badge.className = nextBadgeClass;
        }
        if (item.getAttribute('data-nb-kind') !== kind) {
          item.setAttribute('data-nb-kind', kind);
        }
      });
    } finally {
      this._decorating = false;
      if (wasObserving && this._observer) {
        if (typeof this._observer.takeRecords === 'function') this._observer.takeRecords();
        this._observer.observe(list, { childList: true });
      }
    }
    return this;
  },

  // Kept for the documented API: debounced re-evaluation on typing.
  _evaluateDebounced: function _evaluateDebounced() {
    var self = this;
    clearTimeout(this._debounceTimer);
    this._debounceTimer = setTimeout(function () { self._onInput(); }, 120);
  },

  _onInput: function _onInput() {
    if (!this._standalone) return;
    var self = this;
    clearTimeout(this._debounceTimer);
    this._debounceTimer = setTimeout(function () {
      self._fetchSuggestions();
    }, 120);
  },

  _fetchSuggestions: function _fetchSuggestions() {
    var self = this;
    var q = this._input && this._input.value ? this._input.value.trim() : '';
    var list = document.getElementById('suggestionsList');
    var box = document.getElementById('suggestionsBox');
    if (!list || !box) return;
    if (q.length < 2) {
      list.innerHTML = '';
      box.classList.remove('active');
      return;
    }
    if (this._abortController) this._abortController.abort();
    this._abortController = new AbortController();
    var signal = this._abortController.signal;
    var base = (typeof window.BACKEND_URL === 'string' && window.BACKEND_URL) ? window.BACKEND_URL : '';
    fetch(base + '/api/suggestions?q=' + encodeURIComponent(q) + '&lang=' + encodeURIComponent(this._lang) + '&limit=6', {
      method: 'GET', headers: { Accept: 'application/json' }, signal: signal
    }).then(function (r) {
      if (!r.ok) throw new Error('HTTP ' + r.status);
      return r.json();
    }).then(function (data) {
      if (signal.aborted) return;
      self._renderStandalone(Array.isArray(data.suggestions) ? data.suggestions.slice(0, 6) : []);
    }).catch(function (err) {
      if (err && err.name === 'AbortError') return;
      if (signal.aborted) return;
      console.warn('[NBSmartSuggestions] fetch failed:', err && err.message);
    });
  },

  _renderStandalone: function _renderStandalone(suggestions) {
    var list = document.getElementById('suggestionsList');
    var box = document.getElementById('suggestionsBox');
    if (!list || !box) return;
    var self = this;
    list.innerHTML = '';
    this._items = suggestions;
    this._selectedIndex = -1;
    suggestions.forEach(function (question, idx) {
      var div = document.createElement('div');
      div.className = 'suggestion-item';
      div.id = 'suggestion-opt-' + idx;
      div.setAttribute('role', 'option');
      div.setAttribute('aria-selected', 'false');
      var textWrap = document.createElement('span');
      textWrap.className = 'nb-sug-text';
      textWrap.textContent = question;
      div.appendChild(textWrap);
      div.addEventListener('click', function () { self.select(question); });
      list.appendChild(div);
    });
    if (suggestions.length) {
      box.classList.add('active');
      box.style.display = '';
      this.evaluate();
    } else {
      box.classList.remove('active');
    }
  },

  // ── Selection ───────────────────────────────────────────────────────────
  select: function select(question) {
    if (typeof window.selectSuggestion === 'function') {
      window.selectSuggestion(question, true);
    } else if (this._input) {
      this._input.value = question;
      this._input.dispatchEvent(new Event('input', { bubbles: true }));
      this.hide();
    }
    this._afterSelection();
    return this;
  },

  _afterSelection: function _afterSelection() {
    try {
      var mobile = window.matchMedia && window.matchMedia('(max-width: 768px)').matches;
      if (mobile && window.NBChatViewport && typeof window.NBChatViewport.minimize === 'function') {
        window.NBChatViewport.minimize(); // auto-minimize on mobile after choosing
      }
    } catch (_) {}
  },

  // Keyboard selection (Enter) goes through window.selectSuggestion directly.
  _wrapSelection: function _wrapSelection() {
    var self = this;
    if (typeof window.selectSuggestion !== 'function' || window.selectSuggestion.__nbSmartWrapped) return;
    var orig = window.selectSuggestion;
    var wrapped = function (question, autoSubmit) {
      var out = orig.call(this, question, autoSubmit);
      if (autoSubmit) self._afterSelection();
      return out;
    };
    wrapped.__nbSmartWrapped = true;
    window.selectSuggestion = wrapped;
  },

  hide: function hide() {
    this._selectedIndex = -1;
    var box = document.getElementById('suggestionsBox');
    if (box) {
      box.classList.remove('active');
      box.style.display = '';
    }
    var input = this._input || document.getElementById('userInput');
    if (input) {
      input.setAttribute('aria-expanded', 'false');
      input.setAttribute('aria-activedescendant', '');
    }
    return this;
  },

  dismiss: function dismiss() {
    return this.hide();
  },

  setLang: function setLang(lang) {
    if (!lang || lang === 'auto') lang = 'en';
    this._lang = lang;
    this.evaluate();
    return this;
  },

  // ── Internals ───────────────────────────────────────────────────────────
  _initObserver: function _initObserver() {
    var list = document.getElementById('suggestionsList');
    if (!list || typeof MutationObserver === 'undefined') return;
    var self = this;
    this._observer = new MutationObserver(function () {
      if (self._decorating) return;
      self.evaluate();
    });
    this._observer.observe(list, { childList: true });
  },

  escapeHtml: function escapeHtml(unsafe) {
    if (unsafe == null) return '';
    return String(unsafe)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }
};
