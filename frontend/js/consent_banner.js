/**
 * NeuroBuddyy.AI — Lightweight GDPR / DPDP Act 2023 Pre-Registration Consent Notice
 * - Stores explicit user consent in localStorage (`nb_dpdp_consent_v1`)
 * - Sets 0 cookies before or after consent
 * - Fixed-position floating notice (0 document layout shift / CLS = 0)
 * - Links directly to the Official Portal Privacy tab (`showOfficialModal('privacy')`)
 */
(function (global) {
  'use strict';

  const CONSENT_STORAGE_KEY = 'nb_dpdp_consent_v1';
  const BANNER_ID = 'nbConsentBanner';
  const STYLE_ID = 'nbConsentBannerStyle';

  function getConsent() {
    try {
      const raw = global.localStorage && global.localStorage.getItem(CONSENT_STORAGE_KEY);
      if (!raw) return null;
      const parsed = JSON.parse(raw);
      if (parsed && parsed.version === 1 && parsed.dpdp_act_2023 === true) {
        return parsed;
      }
    } catch (_) {
      // Ignore storage access or malformed JSON errors
    }
    return null;
  }

  function saveConsent(status) {
    const mode = status === 'essential_only' ? 'essential_only' : 'accepted';
    const record = {
      version: 1,
      status: mode,
      essential: true,
      preferences: mode === 'accepted',
      dpdp_act_2023: true,
      gdpr_notice: true,
      timestamp: new Date().toISOString()
    };
    try {
      if (global.localStorage) {
        global.localStorage.setItem(CONSENT_STORAGE_KEY, JSON.stringify(record));
      }
    } catch (_) {
      // Graceful fallback if storage is restricted
    }
    removeBanner();
    return record;
  }

  function clearConsent() {
    try {
      if (global.localStorage) {
        global.localStorage.removeItem(CONSENT_STORAGE_KEY);
      }
    } catch (_) {}
  }

  function openPrivacyTab() {
    if (typeof global.showOfficialModal === 'function') {
      global.showOfficialModal('privacy');
      return true;
    }
    if (typeof global.showPrivacyModal === 'function') {
      global.showPrivacyModal();
      return true;
    }
    const privacyBtn = global.document && global.document.getElementById('tabBtn-privacy');
    if (privacyBtn && typeof privacyBtn.click === 'function') {
      privacyBtn.click();
      return true;
    }
    return false;
  }

  function removeBanner() {
    const doc = global.document;
    if (!doc) return;
    const el = doc.getElementById(BANNER_ID);
    if (el && el.parentNode) {
      el.parentNode.removeChild(el);
    }
  }

  function ensureStyles(doc) {
    if (doc.getElementById(STYLE_ID)) return;
    const style = doc.createElement('style');
    style.id = STYLE_ID;
    style.textContent = [
      '#' + BANNER_ID + ' {',
      '  position: fixed;',
      '  right: 16px;',
      '  bottom: 84px;',
      '  width: min(390px, calc(100vw - 24px));',
      '  z-index: 9500;',
      '  background: rgba(255, 255, 255, 0.98);',
      '  color: #1e293b;',
      '  border: 1px solid #cbd5e1;',
      '  border-left: 4px solid #2563eb;',
      '  border-radius: 12px;',
      '  box-shadow: 0 12px 32px rgba(15, 23, 42, 0.16);',
      '  padding: 12px 14px;',
      '  font-family: inherit;',
      '  font-size: 0.82rem;',
      '  line-height: 1.45;',
      '  box-sizing: border-box;',
      '}',
      '[data-theme="dark"] #' + BANNER_ID + ' {',
      '  background: rgba(15, 23, 42, 0.97);',
      '  color: #e2e8f0;',
      '  border-color: #334155;',
      '  border-left-color: #3b82f6;',
      '  box-shadow: 0 12px 32px rgba(0, 0, 0, 0.45);',
      '}',
      '#' + BANNER_ID + ' .nb-consent-header {',
      '  display: flex;',
      '  align-items: center;',
      '  justify-content: space-between;',
      '  gap: 8px;',
      '  margin-bottom: 5px;',
      '  font-weight: 700;',
      '  font-size: 0.86rem;',
      '  color: #0f172a;',
      '}',
      '[data-theme="dark"] #' + BANNER_ID + ' .nb-consent-header {',
      '  color: #f8fafc;',
      '}',
      '#' + BANNER_ID + ' .nb-consent-text {',
      '  margin: 0 0 10px 0;',
      '  color: #475569;',
      '}',
      '[data-theme="dark"] #' + BANNER_ID + ' .nb-consent-text {',
      '  color: #cbd5e1;',
      '}',
      '#' + BANNER_ID + ' .nb-consent-actions {',
      '  display: flex;',
      '  flex-wrap: wrap;',
      '  align-items: center;',
      '  gap: 8px;',
      '}',
      '#' + BANNER_ID + ' .nb-consent-btn-primary {',
      '  background: #2563eb;',
      '  color: #ffffff;',
      '  border: none;',
      '  border-radius: 7px;',
      '  padding: 6px 12px;',
      '  font-size: 0.8rem;',
      '  font-weight: 600;',
      '  cursor: pointer;',
      '}',
      '#' + BANNER_ID + ' .nb-consent-btn-primary:hover {',
      '  background: #1d4ed8;',
      '}',
      '#' + BANNER_ID + ' .nb-consent-btn-secondary {',
      '  background: #f1f5f9;',
      '  color: #334155;',
      '  border: 1px solid #cbd5e1;',
      '  border-radius: 7px;',
      '  padding: 6px 10px;',
      '  font-size: 0.78rem;',
      '  font-weight: 600;',
      '  cursor: pointer;',
      '}',
      '[data-theme="dark"] #' + BANNER_ID + ' .nb-consent-btn-secondary {',
      '  background: #1e293b;',
      '  color: #e2e8f0;',
      '  border-color: #475569;',
      '}',
      '#' + BANNER_ID + ' .nb-consent-link {',
      '  color: #2563eb;',
      '  font-weight: 600;',
      '  text-decoration: underline;',
      '  font-size: 0.78rem;',
      '  margin-left: auto;',
      '  cursor: pointer;',
      '}',
      '[data-theme="dark"] #' + BANNER_ID + ' .nb-consent-link {',
      '  color: #60a5fa;',
      '}',
      '@media (max-width: 520px) {',
      '  #' + BANNER_ID + ' {',
      '    left: 12px;',
      '    right: 12px;',
      '    bottom: 76px;',
      '    width: auto;',
      '  }',
      '}'
    ].join('\n');
    (doc.head || doc.documentElement).appendChild(style);
  }

  function render() {
    const doc = global.document;
    if (!doc || !doc.body) return null;
    if (getConsent()) return null;
    if (doc.getElementById(BANNER_ID)) return doc.getElementById(BANNER_ID);

    ensureStyles(doc);

    const banner = doc.createElement('aside');
    banner.id = BANNER_ID;
    banner.setAttribute('role', 'region');
    banner.setAttribute('aria-label', 'Privacy and Local Storage Consent Notice');
    banner.innerHTML = [
      '<div class="nb-consent-header">',
      '  <span>🔒 Privacy &amp; Storage Notice (DPDP Act 2023)</span>',
      '</div>',
      '<p class="nb-consent-text">',
      '  Educational prototype with <strong>0 tracking cookies</strong>. Essential browser storage is used only for offline Q&amp;A packs, selected hospital area, and your session state.',
      '</p>',
      '<div class="nb-consent-actions">',
      '  <button type="button" id="nbConsentAcceptBtn" class="nb-consent-btn-primary">Accept &amp; Continue</button>',
      '  <button type="button" id="nbConsentEssentialBtn" class="nb-consent-btn-secondary">Essential Only</button>',
      '  <a href="#privacy" id="nbConsentPrivacyLink" class="nb-consent-link">Privacy Policy</a>',
      '</div>'
    ].join('');

    const acceptBtn = banner.querySelector('#nbConsentAcceptBtn');
    const essentialBtn = banner.querySelector('#nbConsentEssentialBtn');
    const privacyLink = banner.querySelector('#nbConsentPrivacyLink');

    if (acceptBtn) {
      acceptBtn.addEventListener('click', function () {
        saveConsent('accepted');
      });
    }
    if (essentialBtn) {
      essentialBtn.addEventListener('click', function () {
        saveConsent('essential_only');
      });
    }
    if (privacyLink) {
      privacyLink.addEventListener('click', function (ev) {
        if (ev && typeof ev.preventDefault === 'function') ev.preventDefault();
        openPrivacyTab();
      });
    }

    doc.body.appendChild(banner);
    return banner;
  }

  function init() {
    if (!global.document) return;
    if (global.document.readyState === 'loading') {
      global.document.addEventListener('DOMContentLoaded', render, { once: true });
    } else {
      render();
    }
  }

  global.nbConsentBanner = {
    key: CONSENT_STORAGE_KEY,
    getConsent: getConsent,
    saveConsent: saveConsent,
    clearConsent: clearConsent,
    openPrivacyTab: openPrivacyTab,
    render: render
  };

  init();
})(typeof window !== 'undefined' ? window : globalThis);
