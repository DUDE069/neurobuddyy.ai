/**
 * mobile-chat-viewport.js
 * Anti-squeeze mobile chat viewport controller.
 * - Syncs --nb-vvh / --vvh to visualViewport height (keyboard-aware).
 * - Auto-minimizes the status/vitals/consultation strip when the keyboard opens
 *   or the chat input is focused/typed into; restores on close/blur unless the
 *   user manually pinned it minimized.
 * - Manual tap toggle + vertical touch swipe/drag on the corner pill.
 * - Exposes window.NBChatViewport for the suggestion dismiss hook and Session 1.
 *
 * DOM hooks (index.html): #nbChatStripToggle, #nbChatStripDot, #nbChatStripArrow,
 * #vitalsDashboard, #chatToolbarBar, #aiModeStatusPill, #userInput,
 * #suggestionsBox, #suggestionsList.
 */
(function () {
  'use strict';

  var root = document.documentElement;
  var INPUT_ID = 'userInput';
  var PILL_ID = 'nbChatStripToggle';
  var DOT_ID = 'nbChatStripDot';
  var ARROW_ID = 'nbChatStripArrow';
  var STATUS_PILL_ID = 'aiModeStatusPill';
  var SUGGESTIONS_ID = 'suggestionsBox';
  var KB_THRESHOLD = 150; // px shrink vs layout viewport => keyboard likely open
  var BLUR_RESTORE_DELAY = 140; // ms; avoids flicker when focus moves within composer

  var state = {
    keyboardOpen: false,
    minimized: false,
    userPinnedMin: false,
    userPinnedExpanded: false,
    blurTimer: null,
    maxSeenHeight: 0,
    lastVvhPx: ''
  };

  function $(id) { return document.getElementById(id); }

  function isMobile() {
    return window.matchMedia('(max-width: 768px)').matches;
  }

  function getViewportHeight() {
    if (window.visualViewport && typeof window.visualViewport.height === 'number') {
      return window.visualViewport.height;
    }
    return window.innerHeight || root.clientHeight || 0;
  }

  function syncVvh() {
    var h = getViewportHeight();
    if (h > 0) {
      var px = h + 'px';
      if (px !== state.lastVvhPx) {
        state.lastVvhPx = px;
        root.style.setProperty('--nb-vvh', px);
        root.style.setProperty('--vvh', px); // keep legacy consumers in sync
      }
      if (h > state.maxSeenHeight) state.maxSeenHeight = h;
    }
    return h;
  }

  function measureKeyboardOpen() {
    var vv = window.visualViewport;
    var layoutH = window.innerHeight || root.clientHeight || 0;
    var vvH = vv ? vv.height : layoutH;
    // Track the largest seen height as the "no keyboard" baseline for this viewport.
    if (vvH > state.maxSeenHeight) state.maxSeenHeight = vvH;
    var baseline = Math.max(layoutH, state.maxSeenHeight);
    var shrink = baseline - vvH;
    // Also treat as open when focused input is inside chat and shrink is modest but real.
    var active = document.activeElement;
    var inputFocused = isChatInput(active);
    return shrink > KB_THRESHOLD || (inputFocused && shrink > 80);
  }

  function isChatInput(el) {
    if (!el) return false;
    if (el.id === INPUT_ID) return true;
    // Composer may use contenteditable in some modes; keep narrow.
    if (el.closest && el.closest('#chatSearchBar')) {
      var tag = (el.tagName || '').toLowerCase();
      return tag === 'input' || tag === 'textarea' || el.isContentEditable;
    }
    return false;
  }

  function setMinimized(minimized, reason) {
    var next = !!minimized;
    if (state.minimized === next && root.classList.contains('nb-status-minimized') === next) {
      return;
    }
    state.minimized = next;
    root.classList.toggle('nb-status-minimized', state.minimized);
    // The pill is the manual toggle; keep it visible on mobile at all times (CSS).
    updatePill();
  }

  function expand(manual) {
    if (manual) {
      state.userPinnedExpanded = true;
      state.userPinnedMin = false;
    }
    setMinimized(false, manual ? 'manual-expand' : 'auto-expand');
  }

  function minimize(manual) {
    if (manual) {
      state.userPinnedMin = true;
      state.userPinnedExpanded = false;
    }
    setMinimized(true, manual ? 'manual-minimize' : 'auto-minimize');
  }

  function toggle() {
    if (state.minimized) expand(true);
    else minimize(true);
  }

  function applyKeyboardState(open) {
    var wasOpen = state.keyboardOpen;
    state.keyboardOpen = !!open;
    root.classList.toggle('nb-kbd-open', state.keyboardOpen);

    if (state.keyboardOpen) {
      // Auto-minimize on keyboard open unless user explicitly expanded during this open.
      if (!state.userPinnedExpanded) {
        minimize(false);
      }
    } else {
      // Keyboard closed: allow future auto-minimize, and restore unless user pinned minimized.
      state.userPinnedExpanded = false;
      if (!state.userPinnedMin) {
        expand(false);
      }
    }
    // If state didn't change but we got a signal, still ensure minimization on focus.
    if (state.keyboardOpen && wasOpen && !state.userPinnedExpanded && !state.minimized) {
      minimize(false);
    }
  }

  function handleViewportChange() {
    syncVvh();
    if (!isMobile()) {
      // Never force-minimize on desktop.
      root.classList.remove('nb-kbd-open');
      state.keyboardOpen = false;
      return;
    }
    var open = measureKeyboardOpen();
    applyKeyboardState(open);
  }

  function handleFocusIn(e) {
    if (!isMobile()) return;
    if (!isChatInput(e.target)) return;
    clearBlurTimer();
    // Immediate visualViewport sync + minimize.
    syncVvh();
    state.keyboardOpen = true;
    root.classList.add('nb-kbd-open');
    if (!state.userPinnedExpanded) {
      minimize(false);
    }
    // Re-measure after keyboard animation settles (iOS/Android).
    setTimeout(handleViewportChange, 60);
    setTimeout(handleViewportChange, 220);
  }

  function handleInput(e) {
    if (!isMobile()) return;
    if (!isChatInput(e.target)) return;
    clearBlurTimer();
    syncVvh();
    if (!state.keyboardOpen) {
      state.keyboardOpen = measureKeyboardOpen() || true; // typing implies active keyboard intent
      root.classList.add('nb-kbd-open');
    }
    if (!state.userPinnedExpanded && !state.minimized) {
      minimize(false);
    }
  }

  function clearBlurTimer() {
    if (state.blurTimer) {
      clearTimeout(state.blurTimer);
      state.blurTimer = null;
    }
  }

  function handleFocusOut(e) {
    if (!isMobile()) return;
    if (!isChatInput(e.target)) return;
    clearBlurTimer();
    state.blurTimer = setTimeout(function () {
      state.blurTimer = null;
      var active = document.activeElement;
      // If focus moved to another chat input, keep minimized state logic.
      if (isChatInput(active)) return;
      syncVvh();
      var open = measureKeyboardOpen();
      applyKeyboardState(open);
    }, BLUR_RESTORE_DELAY);
  }

  function updatePill() {
    var pill = $(PILL_ID);
    var dot = $(DOT_ID);
    var arrow = $(ARROW_ID);
    var nextArrow = state.minimized ? '⌄' : '⌃';
    if (arrow && arrow.textContent !== nextArrow) arrow.textContent = nextArrow;

    if (pill) {
      var expandedStr = state.minimized ? 'false' : 'true';
      if (pill.getAttribute('aria-expanded') !== expandedStr) {
        pill.setAttribute('aria-expanded', expandedStr);
      }
      var t = getI18n(state.minimized ? 'nb_status_expand' : 'nb_status_minimize',
        state.minimized ? 'Expand status & consultation bar' : 'Minimize status bar');
      if (pill.getAttribute('aria-label') !== t) pill.setAttribute('aria-label', t);
      if (pill.getAttribute('title') !== t) pill.setAttribute('title', t);
    }

    if (dot) {
      var statusPill = $(STATUS_PILL_ID);
      var cls = (statusPill && statusPill.className) || '';
      var online = cls.indexOf('ai-status-online') !== -1;
      var offline = cls.indexOf('ai-status-offline') !== -1;
      dot.classList.toggle('is-online', online);
      dot.classList.toggle('is-offline', offline && !online);
    }
  }

  function getI18n(key, fallback) {
    try {
      if (window.NBI18n && typeof window.NBI18n.t === 'function') {
        var v = window.NBI18n.t(key);
        if (v && v !== key) return v;
      }
    } catch (_) {}
    return fallback;
  }

  function dismissSuggestions() {
    var box = $(SUGGESTIONS_ID);
    var list = document.getElementById('suggestionsList');
    if (list) list.innerHTML = '';
    if (box) {
      box.classList.remove('active');
      // Remove any inline override so the next render can re-activate the box.
      box.style.removeProperty('display');
    }
    var input = $(INPUT_ID);
    if (input) {
      input.setAttribute('aria-expanded', 'false');
      input.setAttribute('aria-activedescendant', '');
    }
    try {
      if (window.NBSmartSuggestions && typeof window.NBSmartSuggestions.dismiss === 'function') {
        window.NBSmartSuggestions.dismiss();
      }
    } catch (_) {}
  }

  // --- Vertical touch swipe/drag on the pill (toggle) ---
  function bindPillGestures() {
    var pill = $(PILL_ID);
    if (!pill || pill.__nbBound) return;
    pill.__nbBound = true;

    var startY = 0;
    var startX = 0;
    var lastY = 0;
    var dragging = false;
    var moved = false;
    var pointerId = null;

    function onDown(e) {
      if (e.pointerType === 'mouse' && e.button !== 0) return;
      dragging = true;
      moved = false;
      startY = e.clientY;
      startX = e.clientX;
      lastY = e.clientY;
      pointerId = e.pointerId;
      try { pill.setPointerCapture(e.pointerId); } catch (_) {}
    }

    function onMove(e) {
      if (!dragging) return;
      if (pointerId !== null && e.pointerId !== pointerId) return;
      var dy = e.clientY - startY;
      var dx = e.clientX - startX;
      if (Math.abs(dy) > 8 && Math.abs(dy) > Math.abs(dx)) {
        moved = true;
        lastY = e.clientY;
        // Prevent any accidental scroll/selection while swiping the pill.
        e.preventDefault();
      }
    }

    function finish(e) {
      if (!dragging) return;
      if (pointerId !== null && e.pointerId !== pointerId) return;
      var dy = (typeof e.clientY === 'number' ? e.clientY : lastY) - startY;
      var dx = (typeof e.clientX === 'number' ? e.clientX : startX) - startX;
      dragging = false;
      try { if (pointerId !== null) pill.releasePointerCapture(pointerId); } catch (_) {}
      pointerId = null;

      var verticalSwipe = moved && Math.abs(dy) > 18 && Math.abs(dy) > Math.abs(dx);
      if (verticalSwipe) {
        // Swipe up (negative dy) => minimize; swipe down (positive dy) => expand/peek.
        if (dy < -18) minimize(true);
        else if (dy > 18) expand(true);
        return;
      }
      // Otherwise treat as tap/click toggle.
      toggle();
    }

    function onCancel(e) {
      if (pointerId !== null && e.pointerId !== pointerId) return;
      dragging = false;
      moved = false;
      pointerId = null;
    }

    // Pointer Events unify mouse/touch/pen; touch-action:none on pill prevents scroll conflict.
    pill.addEventListener('pointerdown', onDown, { passive: true });
    pill.addEventListener('pointermove', onMove, { passive: false });
    pill.addEventListener('pointerup', finish, { passive: true });
    pill.addEventListener('pointercancel', onCancel, { passive: true });
    // Prevent synthetic click double-toggle on some browsers.
    pill.addEventListener('click', function (e) { e.preventDefault(); }, { passive: false });
  }

  function observeStatusPill() {
    var status = $(STATUS_PILL_ID);
    if (!status || typeof MutationObserver === 'undefined') return;
    var obs = new MutationObserver(function () { updatePill(); });
    obs.observe(status, { attributes: true, attributeFilter: ['class'] });
  }

  function bind() {
    syncVvh();

    if (window.visualViewport) {
      window.visualViewport.addEventListener('resize', handleViewportChange, { passive: true });
      window.visualViewport.addEventListener('scroll', handleViewportChange, { passive: true });
    }
    window.addEventListener('resize', handleViewportChange, { passive: true });
    window.addEventListener('orientationchange', function () {
      state.maxSeenHeight = 0;
      setTimeout(handleViewportChange, 60);
      setTimeout(handleViewportChange, 250);
    }, { passive: true });

    document.addEventListener('focusin', handleFocusIn, true);
    document.addEventListener('focusout', handleFocusOut, true);
    document.addEventListener('input', handleInput, true);

    bindPillGestures();
    observeStatusPill();
    updatePill();
    handleViewportChange();
  }

  function init() {
    bind();
    // Re-bind pill if DOM was hydrated late.
    setTimeout(bindPillGestures, 0);
    setTimeout(handleViewportChange, 100);
  }

  // Public API (Session 1 hook / inline onclick for dismiss).
  window.NBChatViewport = {
    dismissSuggestions: dismissSuggestions,
    expand: function () { expand(true); },
    minimize: function () { minimize(true); },
    toggle: toggle,
    sync: handleViewportChange
  };

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init, { once: true });
  } else {
    init();
  }
})();
