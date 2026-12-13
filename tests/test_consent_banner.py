"""Tests for GDPR/DPDP pre-registration consent banner (`frontend/js/consent_banner.js`)."""

import json
import subprocess
import unittest
from pathlib import Path

import api.index as api_mod

REPO_ROOT = Path(__file__).resolve().parent.parent


class ConsentBannerTests(unittest.TestCase):
    def test_consent_banner_js_syntax_and_flask_serving(self) -> None:
        js_path = REPO_ROOT / "frontend" / "js" / "consent_banner.js"
        self.assertTrue(js_path.exists())

        proc = subprocess.run(
            ["node", "--check", str(js_path)],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

        html_text = (REPO_ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
        self.assertIn('/js/consent_banner.js', html_text)

        client = api_mod.app.test_client()
        resp = client.get("/js/consent_banner.js")
        try:
            self.assertEqual(resp.status_code, 200)
            self.assertIn("javascript", resp.headers.get("Content-Type", ""))
            self.assertIn("nb_dpdp_consent_v1", resp.get_data(as_text=True))
        finally:
            resp.close()

    def test_consent_banner_behavior_no_preconsent_storage_or_cookies(self) -> None:
        node_test = r"""
const fs = require('fs');
const vm = require('vm');
const assert = require('assert');

const code = fs.readFileSync('frontend/js/consent_banner.js', 'utf8');
const storage = {};
const appendedHead = [];
const appendedBody = [];
let privacyOpened = null;

function makeEl(tag) {
  const listeners = {};
  return {
    tagName: tag.toUpperCase(),
    id: '',
    innerHTML: '',
    textContent: '',
    style: {},
    parentNode: null,
    attributes: {},
    childrenById: {},
    setAttribute(k, v) { this.attributes[k] = v; },
    addEventListener(evt, fn) { listeners[evt] = fn; },
    trigger(evt, evObj) { if (listeners[evt]) listeners[evt](evObj || { preventDefault(){} }); },
    querySelector(sel) {
      if (!this._buttons) {
        this._buttons = {
          '#nbConsentAcceptBtn': makeEl('button'),
          '#nbConsentEssentialBtn': makeEl('button'),
          '#nbConsentPrivacyLink': makeEl('a'),
        };
      }
      return this._buttons[sel] || null;
    },
    appendChild(child) { child.parentNode = this; appendedBody.push(child); }
  };
}

let currentBanner = null;
const doc = {
  cookie: '',
  readyState: 'complete',
  head: { appendChild(c) { appendedHead.push(c); } },
  body: {
    appendChild(c) {
      c.parentNode = doc.body;
      appendedBody.push(c);
      if (c.id === 'nbConsentBanner') currentBanner = c;
    },
    removeChild(c) {
      if (currentBanner === c) currentBanner = null;
      c.parentNode = null;
    }
  },
  documentElement: { appendChild(c) { appendedHead.push(c); } },
  createElement(tag) { return makeEl(tag); },
  getElementById(id) {
    if (id === 'nbConsentBanner') return currentBanner;
    if (id === 'nbConsentBannerStyle') return appendedHead.find(e => e.id === id) || null;
    return null;
  },
  addEventListener() {}
};

const ctx = {
  document: doc,
  localStorage: {
    getItem(k) { return Object.prototype.hasOwnProperty.call(storage, k) ? storage[k] : null; },
    setItem(k, v) { storage[k] = String(v); },
    removeItem(k) { delete storage[k]; }
  },
  showOfficialModal(tab) { privacyOpened = tab; }
};
ctx.window = ctx;
vm.runInNewContext(code, ctx);

// Before consent: 0 cookies, 0 consent storage, banner rendered fixed-position
assert.strictEqual(doc.cookie, '');
assert.strictEqual(ctx.localStorage.getItem('nb_dpdp_consent_v1'), null);
assert.ok(currentBanner, 'Banner must render before consent');
assert.ok(appendedHead.some(s => s.textContent.includes('position: fixed')), 'Banner must be fixed-position for 0 CLS');

// Privacy link opens Official Portal Privacy tab
const privLink = currentBanner.querySelector('#nbConsentPrivacyLink');
privLink.trigger('click');
assert.strictEqual(privacyOpened, 'privacy');

// Accept consent stores nb_dpdp_consent_v1 and removes banner without setting cookies
const acceptBtn = currentBanner.querySelector('#nbConsentAcceptBtn');
acceptBtn.trigger('click');
assert.strictEqual(doc.cookie, '');
assert.strictEqual(currentBanner, null);
const saved = JSON.parse(ctx.localStorage.getItem('nb_dpdp_consent_v1'));
assert.strictEqual(saved.version, 1);
assert.strictEqual(saved.status, 'accepted');
assert.strictEqual(saved.dpdp_act_2023, true);

// Re-rendering after consent must not show banner
assert.strictEqual(ctx.nbConsentBanner.render(), null);
console.log(JSON.stringify({ ok: true, saved }));
"""
        proc = subprocess.run(
            ["node", "-e", node_test],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        payload = json.loads(proc.stdout.strip().splitlines()[-1])
        self.assertTrue(payload["ok"])


if __name__ == "__main__":
    unittest.main()
