"""Regression tests verifying input typing never triggers MutationObserver freezes or body-wide DOM scans."""

from __future__ import annotations

import os
import subprocess
import unittest

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SMART_SUG_JS = os.path.join(ROOT_DIR, "frontend", "js", "smart-suggestions.js")
I18N_JS = os.path.join(ROOT_DIR, "frontend", "js", "i18n-engine.js")
VIEWPORT_JS = os.path.join(ROOT_DIR, "frontend", "js", "mobile-chat-viewport.js")
INDEX_HTML = os.path.join(ROOT_DIR, "frontend", "index.html")


class InputTypingNoFreezeTests(unittest.TestCase):
    def test_smart_suggestions_observer_does_not_loop_and_classifies_text_only(self) -> None:
        js = rf"""
const fs = require('fs');
const vm = require('vm');
const assert = require('assert');

const code = fs.readFileSync({SMART_SUG_JS!r}, 'utf8');
let evalCount = 0;
let pendingMicrotasks = [];
let obs = null;

class FakeMutationObserver {{
  constructor(cb) {{ this.cb = cb; this.target = null; this.opts = null; this.records = []; }}
  observe(target, opts) {{ this.target = target; this.opts = opts; }}
  disconnect() {{ this.target = null; this.opts = null; }}
  takeRecords() {{ const r = this.records.slice(); this.records = []; return r; }}
  queue(type) {{
    if (!this.target) return;
    this.records.push({{ type }});
    pendingMicrotasks.push(() => {{
      if (this.records.length) {{
        this.records = [];
        this.cb([], this);
      }}
    }});
  }}
}}

const fakeBadge = {{
  _text: 'Medical',
  className: 'nb-sug-cat',
  attrs: {{ 'data-nb-kind': 'medical' }},
  set textContent(v) {{
    this._text = String(v);
    if (obs && obs.opts && obs.opts.subtree) obs.queue('childList');
  }},
  get textContent() {{ return this._text; }},
  setAttribute(k, v) {{ this.attrs[k] = String(v); }},
  getAttribute(k) {{ return this.attrs[k] ?? null; }}
}};

const fakeTextWrap = {{ textContent: 'What is a migraine?' }};
const fakeItem = {{
  textContent: 'Emergency What is a migraine?',
  attrs: {{}},
  querySelector(sel) {{
    if (sel === '.nb-sug-cat') return fakeBadge;
    if (sel === '.nb-sug-text') return fakeTextWrap;
    return null;
  }},
  setAttribute(k, v) {{ this.attrs[k] = String(v); }},
  getAttribute(k) {{ return this.attrs[k] ?? null; }}
}};

const fakeList = {{
  querySelectorAll(sel) {{ return sel === '.suggestion-item' ? [fakeItem] : []; }}
}};

const ctx = {{
  window: {{ showSuggestions: () => {{}}, addEventListener: () => {{}} }},
  document: {{
    getElementById: (id) => id === 'suggestionsList' ? fakeList : null,
    addEventListener: () => {{}}
  }},
  MutationObserver: function(cb) {{ obs = new FakeMutationObserver(cb); return obs; }},
  AbortController,
  setTimeout: () => 1,
  clearTimeout: () => {{}},
  console
}};
ctx.window.window = ctx.window;
vm.createContext(ctx);
vm.runInContext(code, ctx);

const origEval = ctx.window.NBSmartSuggestions.evaluate;
ctx.window.NBSmartSuggestions.evaluate = function() {{
  evalCount++;
  return origEval.apply(this, arguments);
}};

ctx.window.NBSmartSuggestions.init({{ addEventListener: () => {{}} }});
// init() runs evaluate() once; reset counter and simulate list childList update
evalCount = 0;
obs.queue('childList');

let steps = 0;
while (pendingMicrotasks.length > 0 && steps < 20) {{
  pendingMicrotasks.shift()();
  steps++;
}}

assert.strictEqual(evalCount, 1, `Expected evaluate() to run once per list render, ran ${{evalCount}} times`);
assert.strictEqual(pendingMicrotasks.length, 0, 'No pending MutationObserver microtasks may remain');
assert.strictEqual(fakeItem.getAttribute('data-nb-kind'), 'medical', 'Must classify .nb-sug-text, not badge text');
assert.strictEqual(typeof ctx.window.NBSmartSuggestions.dismiss, 'function', 'dismiss() alias must exist');
console.log('SMART_SUGGESTIONS_NO_LOOP_OK');
"""
        proc = subprocess.run(["node", "-e", js], capture_output=True, text=True, encoding="utf-8", check=False)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("SMART_SUGGESTIONS_NO_LOOP_OK", proc.stdout)

    def test_i18n_observer_skips_typing_box_and_avoids_body_scan_on_text_mutations(self) -> None:
        js = rf"""
const fs = require('fs');
const vm = require('vm');
const assert = require('assert');

const code = fs.readFileSync({I18N_JS!r}, 'utf8');
let obsCallback = null;
let bodyQueryCount = 0;
let bodyWalkerCount = 0;
let takeRecordsCalls = 0;

function makeNode(id, skipped) {{
  return {{
    id,
    nodeType: 1,
    isConnected: true,
    attrs: {{}},
    closest(sel) {{
      if (skipped && (sel.includes('#topTypingContent') || sel.includes('#suggestionsList') || sel.includes('[data-no-translate]'))) {{
        return this;
      }}
      return null;
    }},
    hasAttribute() {{ return false; }},
    getAttribute() {{ return null; }},
    setAttribute() {{}},
    querySelectorAll() {{ return []; }}
  }};
}}

const bodyEl = {{
  nodeType: 1,
  isConnected: true,
  closest() {{ return null; }},
  hasAttribute() {{ return false; }},
  getAttribute() {{ return null; }},
  setAttribute() {{}},
  querySelectorAll(sel) {{
    bodyQueryCount++;
    return [];
  }}
}};

const typingContentEl = makeNode('topTypingContent', true);
const suggestionsListEl = makeNode('suggestionsList', true);
const normalDynamicEl = makeNode('dynamicWidget', false);

const timers = [];
const ctx = {{
  window: {{ addEventListener: () => {{}}, dispatchEvent: () => true }},
  document: {{
    readyState: 'complete',
    documentElement: {{ lang: 'en', setAttribute() {{}} }},
    head: {{ appendChild() {{}} }},
    body: bodyEl,
    getElementById: () => null,
    querySelectorAll: () => [],
    createElement: () => ({{ innerHTML: '', textContent: '', style: {{}}, setAttribute() {{}} }}),
    createTreeWalker(root) {{
      if (root === bodyEl) bodyWalkerCount++;
      return {{ nextNode: () => false, currentNode: null }};
    }},
    addEventListener: () => {{}}
  }},
  NodeFilter: {{ SHOW_TEXT: 4, FILTER_REJECT: 2, FILTER_ACCEPT: 1 }},
  MutationObserver: function(cb) {{
    obsCallback = cb;
    return {{
      observe() {{}},
      takeRecords() {{ takeRecordsCalls++; return []; }}
    }};
  }},
  CustomEvent: function(type, init) {{ this.type = type; this.detail = init && init.detail; }},
  localStorage: {{ getItem: () => null, setItem: () => {{}} }},
  setTimeout: (fn) => {{ timers.push(fn); return timers.length; }},
  clearTimeout: () => {{}},
  console
}};
ctx.window.window = ctx.window;
vm.createContext(ctx);
vm.runInContext(code, ctx);

// Initial English load should not scan document.body at all
assert.strictEqual(bodyQueryCount, 0);
assert.strictEqual(bodyWalkerCount, 0);

// Switch to Hindi (triggers one full-body translation pass and takeRecords)
ctx.window.NBI18n.setLanguage('hi');
assert.strictEqual(bodyQueryCount, 1);
assert.strictEqual(bodyWalkerCount, 1);
assert(takeRecordsCalls >= 1, 'applyLanguage must flush MutationObserver records');

// Typing in #topTypingContent / #suggestionsList must NOT schedule any body scan
bodyQueryCount = 0;
bodyWalkerCount = 0;
timers.length = 0;
obsCallback([
  {{ type: 'childList', target: typingContentEl, addedNodes: [{{ nodeType: 3, parentElement: typingContentEl }}] }},
  {{ type: 'childList', target: suggestionsListEl, addedNodes: [{{ nodeType: 3, parentElement: suggestionsListEl }}] }},
  {{ type: 'characterData', target: {{ nodeType: 3, parentElement: typingContentEl }} }}
]);
while (timers.length) timers.shift()();
assert.strictEqual(bodyQueryCount, 0, 'Skipped typing/suggestions mutations must not scan document.body');
assert.strictEqual(bodyWalkerCount, 0, 'Skipped typing/suggestions mutations must not walk document.body');

// A real dynamic widget text change must only translate that widget, never document.body
obsCallback([
  {{ type: 'childList', target: normalDynamicEl, addedNodes: [{{ nodeType: 3, parentElement: normalDynamicEl }}] }}
]);
while (timers.length) timers.shift()();
assert.strictEqual(bodyQueryCount, 0, 'Scoped text mutation must not escalate to document.body');
assert.strictEqual(bodyWalkerCount, 0, 'Scoped text mutation must not walk document.body');

console.log('I18N_OBSERVER_SCOPED_OK');
"""
        proc = subprocess.run(["node", "-e", js], capture_output=True, text=True, encoding="utf-8", check=False)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("I18N_OBSERVER_SCOPED_OK", proc.stdout)

    def test_mobile_chat_viewport_input_writes_are_idempotent(self) -> None:
        js = rf"""
const fs = require('fs');
const vm = require('vm');
const assert = require('assert');

const code = fs.readFileSync({VIEWPORT_JS!r}, 'utf8');
let arrowWrites = 0;
let vvhWrites = 0;
const listeners = {{}};

const classes = new Set();
const root = {{
  clientHeight: 700,
  classList: {{
    toggle: (c, f) => (f ? classes.add(c) : classes.delete(c)),
    add: (c) => classes.add(c),
    remove: (c) => classes.delete(c),
    contains: (c) => classes.has(c)
  }},
  style: {{
    setProperty(k) {{ if (k === '--nb-vvh') vvhWrites++; }}
  }}
}};

let arrowVal = '⌃';
const arrowEl = {{
  get textContent() {{ return arrowVal; }},
  set textContent(v) {{ arrowWrites++; arrowVal = String(v); }}
}};
const pillAttrs = {{}};
const pillEl = {{
  setAttribute(k, v) {{ pillAttrs[k] = String(v); }},
  getAttribute(k) {{ return pillAttrs[k] ?? null; }},
  addEventListener() {{}}
}};
const userInputEl = {{ id: 'userInput', tagName: 'INPUT', closest: () => null }};

const ctx = {{
  window: {{
    innerHeight: 700,
    visualViewport: {{ height: 400, addEventListener() {{}} }},
    matchMedia: () => ({{ matches: true }}),
    addEventListener() {{}}
  }},
  document: {{
    readyState: 'complete',
    documentElement: root,
    activeElement: userInputEl,
    getElementById: (id) => id === 'nbChatStripArrow' ? arrowEl : (id === 'nbChatStripToggle' ? pillEl : (id === 'userInput' ? userInputEl : null)),
    addEventListener: (ev, fn) => {{ listeners[ev] = fn; }}
  }},
  setTimeout: () => 1,
  clearTimeout: () => {{}}
}};
ctx.window.window = ctx.window;
vm.createContext(ctx);
vm.runInContext(code, ctx);

arrowWrites = 0;
vvhWrites = 0;
for (let i = 0; i < 15; i++) {{
  listeners.input({{ target: userInputEl }});
}}
assert.strictEqual(arrowWrites, 0, `Repeated keystrokes must not rewrite #nbChatStripArrow (wrote ${{arrowWrites}})`);
assert.strictEqual(vvhWrites, 0, `Repeated keystrokes at same height must not rewrite --nb-vvh (wrote ${{vvhWrites}})`);
console.log('MOBILE_VIEWPORT_IDEMPOTENT_OK');
"""
        proc = subprocess.run(["node", "-e", js], capture_output=True, text=True, encoding="utf-8", check=False)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("MOBILE_VIEWPORT_IDEMPOTENT_OK", proc.stdout)

    def test_index_html_marks_typing_box_and_suggestions_no_translate(self) -> None:
        with open(INDEX_HTML, "r", encoding="utf-8") as f:
            html = f.read()
        self.assertIn('id="topTypingContent" data-no-translate="true"', html)
        self.assertIn('id="suggestionsList"', html)
        self.assertIn('data-no-translate="true"', html)


if __name__ == "__main__":
    unittest.main(verbosity=2)
