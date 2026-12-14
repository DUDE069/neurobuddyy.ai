"""Tests for NEUROBUDDYY.AI Offline Pack Builder, OfflineEngine, SpecKit Contracts, and PWA Upgrade."""

from __future__ import annotations

import gzip
import json
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from scripts.build_offline_pack import build_offline_pack

REPO_ROOT = Path(__file__).resolve().parent


class OfflinePackBuilderTests(unittest.TestCase):
    def test_generated_pack_and_meta_meet_size_and_sha256_contracts(self) -> None:
        pack_path = REPO_ROOT / "frontend" / "offline_qa_pack.json"
        meta_path = REPO_ROOT / "frontend" / "offline_pack_meta.json"
        self.assertTrue(pack_path.exists(), "frontend/offline_qa_pack.json must exist")
        self.assertTrue(meta_path.exists(), "frontend/offline_pack_meta.json must exist")

        raw = pack_path.read_bytes()
        meta_raw = meta_path.read_bytes()
        pack = json.loads(raw.decode("utf-8"))
        meta = json.loads(meta_raw.decode("utf-8"))

        self.assertLess(len(meta_raw), 200, "offline_pack_meta.json must be < 200 bytes")
        self.assertEqual(len(pack["version"]), 64, "version must be deterministic SHA-256 hex")
        self.assertEqual(meta["version"], pack["version"])
        self.assertEqual(meta["count"], len(pack["questions"]))
        self.assertIn("updated_at", meta)

        answers = pack["answers"]
        questions = pack["questions"]
        greetings = pack["greetings"]

        self.assertGreaterEqual(len(questions), 5000)
        self.assertLess(len(answers), len(questions), "Answers should be deduplicated")
        self.assertEqual(len(answers), len(set(answers)), "Each unique answer stored once")
        self.assertGreater(len(greetings), 0)

        sample = questions[0]
        self.assertEqual(len(sample), 3)
        self.assertIsInstance(sample[0], str)
        self.assertIsInstance(sample[1], int)
        self.assertIsInstance(sample[2], str)
        self.assertGreaterEqual(sample[1], 0)
        self.assertLess(sample[1], len(answers))

        self.assertNotIn(b"\n  ", raw)

        gz = gzip.compress(raw, compresslevel=9)
        self.assertLess(len(raw), 2.5 * 1024 * 1024, "Raw pack must stay < 2.5 MB")
        self.assertLess(len(gz), 600 * 1024, "Gzipped pack must stay < 600 KB")

    def test_auto_discovers_category5_and_updates_sha256_deterministically(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp) / "data"
            data_dir.mkdir()
            out_path = Path(tmp) / "offline_qa_pack.json"
            meta_path = Path(tmp) / "offline_pack_meta.json"

            (data_dir / "category1_questions.json").write_text(
                json.dumps({
                    "questions": [
                        {"id": 1, "question": "What is migraine?", "answer": "Shared neuro answer.", "category": "neuro"},
                        {"id": 2, "question": "Migraine causes?", "answer": "Shared neuro answer.", "category": "neuro"},
                    ]
                }),
                encoding="utf-8",
            )
            (data_dir / "greetings.json").write_text(
                json.dumps({"greetings": [{"id": 1, "patterns": ["hi", "hello"], "response": "Hi there!"}]}),
                encoding="utf-8",
            )

            stats_1 = build_offline_pack(data_dir=data_dir, output_path=out_path, meta_path=meta_path)
            stats_1b = build_offline_pack(data_dir=data_dir, output_path=out_path, meta_path=meta_path)
            self.assertEqual(stats_1.version, stats_1b.version, "SHA-256 version must be deterministic")

            (data_dir / "category5_questions.json").write_text(
                json.dumps({
                    "questions": [
                        {"id": 1, "question": "What is epilepsy?", "answer": "Seizure disorder answer.", "category": "cat5"},
                        {"id": 2, "question": "What triggers migraine?", "answer": "Shared neuro answer.", "category": "cat5"},
                    ]
                }),
                encoding="utf-8",
            )

            stats_2 = build_offline_pack(data_dir=data_dir, output_path=out_path, meta_path=meta_path)
            self.assertNotEqual(stats_1.version, stats_2.version, "Adding category5 must rotate SHA-256 version")
            self.assertEqual(stats_2.category_files, ["category1_questions.json", "category5_questions.json"])
            self.assertEqual(stats_2.total_questions, 4)
            self.assertEqual(stats_2.unique_answers, 2)
            self.assertEqual(stats_2.greeting_groups, 1)

            built = json.loads(out_path.read_text(encoding="utf-8"))
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            self.assertEqual(meta["version"], stats_2.version)
            self.assertEqual(meta["count"], 4)
            self.assertEqual(built["questions"][2], ["What is epilepsy?", 1, "cat5"])
            self.assertEqual(built["questions"][3], ["What triggers migraine?", 0, "cat5"])


class OfflineEngineAndPWATests(unittest.TestCase):
    def test_node_offline_engine_hinglish_contracts_and_meta_hash_sync(self) -> None:
        js_harness = r"""
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const OfflineEngine = require('./frontend/offline_engine.js');

const pack = JSON.parse(fs.readFileSync(path.join(process.cwd(), 'frontend', 'offline_qa_pack.json'), 'utf8'));
const status = OfflineEngine.loadPack(pack);
assert.strictEqual(status.ready, true);
assert.strictEqual(status.totalQuestions, pack.questions.length);

// 1. Greeting check
const greet = OfflineEngine.answer('yo');
assert.strictEqual(greet.ok, true);
assert.strictEqual(greet.source, 'offline_greeting');
assert.strictEqual(greet.is_emergency, false);
assert.strictEqual(OfflineEngine.checkGreeting('hi I have severe headache'), null);

// 2. Hinglish normalization + /api/get-suggestions + /api/get-answer parity
const bukharSug = OfflineEngine.getSuggestions('bukhar hai', 5);
assert.ok(Array.isArray(bukharSug.suggestions) && bukharSug.suggestions.length > 0);
assert.ok(bukharSug.suggestions.some(s => s.toLowerCase().includes('fever')));
assert.ok(bukharSug.elapsedMs < 30, `Expected <30ms, got ${bukharSug.elapsedMs}`);

const bukharAns = OfflineEngine.answer('bukhar hai');
assert.strictEqual(bukharAns.ok, true);
assert.ok(bukharAns.elapsedMs < 30, `Expected <30ms, got ${bukharAns.elapsedMs}`);

const strokeAns = OfflineEngine.answer('muh tedha ho gaya');
assert.strictEqual(strokeAns.is_emergency, true);
assert.strictEqual(strokeAns.triage_level, 'critical');
assert.strictEqual(strokeAns.symptom_key, 'stroke_sign');

const exactGetAns = OfflineEngine.getAnswer('What is the cerebrum?');
assert.ok(typeof exactGetAns.answer === 'string' && exactGetAns.answer.toLowerCase().includes('cerebrum'));

// 3. Typo tolerance
const typoSug = OfflineEngine.suggest('alzhimer', 5);
assert.ok(typoSug.suggestions.some(s => s.toLowerCase().includes('alzheimer')));

// 4. Verify meta-first SHA-256 sync & pending_sync_logs in IndexedDB v2 mock
(async () => {
  const code = fs.readFileSync(path.join(process.cwd(), 'frontend', 'offline_engine.js'), 'utf8');
  const stores = { qa_pack: {}, meta: {}, pending_sync_logs: [] };
  let packFetchCount = 0;
  let metaFetchCount = 0;
  let remoteVersion = 'sha256-v1';

  const makeReq = (fn) => {
    const req = { onsuccess: null, onerror: null, result: undefined };
    setTimeout(() => {
      req.result = fn();
      if (req.onsuccess) req.onsuccess({ target: req });
    }, 0);
    return req;
  };

  const sandbox = {
    console,
    navigator: {
      onLine: true,
      storage: { estimate: async () => ({ quota: 500 * 1024 * 1024, usage: 1024 }) }
    },
    performance,
    indexedDB: {
      open: () => {
        const req = { onupgradeneeded: null, onsuccess: null, onerror: null, result: null };
        const db = {
          objectStoreNames: { contains: () => true },
          createObjectStore: () => {},
          transaction: () => {
            const tx = {
              oncomplete: null,
              onerror: null,
              onabort: null,
              objectStore: (name) => ({
                get: (k) => makeReq(() => stores[name][k]),
                put: (v, k) => makeReq(() => { stores[name][k] = v; return k; }),
                add: (v) => makeReq(() => { const id = stores.pending_sync_logs.length + 1; stores.pending_sync_logs.push({ id, ...v }); return id; }),
                getAll: () => makeReq(() => stores.pending_sync_logs.slice()),
                delete: (id) => makeReq(() => { stores.pending_sync_logs = stores.pending_sync_logs.filter(x => x.id !== id); })
              })
            };
            setTimeout(() => { if (tx.oncomplete) tx.oncomplete(); }, 5);
            return tx;
          },
          close: () => {}
        };
        setTimeout(() => { req.result = db; if (req.onsuccess) req.onsuccess({ target: req }); }, 0);
        return req;
      }
    },
    fetch: async (url) => {
      if (url.includes('offline_pack_meta.json')) {
        metaFetchCount++;
        return { ok: true, json: async () => ({ version: remoteVersion, count: 1, updated_at: '2026-12-13T00:00:00Z' }) };
      }
      packFetchCount++;
      return {
        ok: true,
        json: async () => ({
          version: remoteVersion,
          answers: ['Ans A'],
          questions: [['What is migraine?', 0, 'neuro']],
          greetings: [[['hi'], 'Hello!']]
        })
      };
    },
    window: {}
  };
  sandbox.self = sandbox;
  vm.runInNewContext(code, sandbox);

  // Visit 1: downloads meta + pack
  await sandbox.OfflineEngine.init();
  assert.strictEqual(metaFetchCount, 1);
  assert.strictEqual(packFetchCount, 1);

  // Visit 2 (same SHA-256): checks meta ONLY, skips full pack download
  vm.runInNewContext(code, sandbox);
  await sandbox.OfflineEngine.init();
  assert.strictEqual(metaFetchCount, 2);
  assert.strictEqual(packFetchCount, 1, 'Must NOT re-download full pack when SHA-256 meta matches');

  // Visit 3 (new SHA-256): downloads updated pack automatically
  remoteVersion = 'sha256-v2';
  vm.runInNewContext(code, sandbox);
  const st3 = await sandbox.OfflineEngine.init();
  assert.strictEqual(st3.version, 'sha256-v2');
  assert.strictEqual(packFetchCount, 2);

  // Pending sync queue & flush
  await sandbox.OfflineEngine.logOfflineEvent({ type: 'offline_chat', query: 'bukhar hai', triage_level: 'moderate' });
  assert.strictEqual((await sandbox.OfflineEngine.getPendingSyncLogs()).length, 1);
  const flushed = await sandbox.OfflineEngine.flushPendingSyncLogs();
  assert.strictEqual(flushed.flushed, 1);
  assert.strictEqual((await sandbox.OfflineEngine.getPendingSyncLogs()).length, 0);

  console.log(JSON.stringify({ ok: true, metaFetchCount, packFetchCount }));
})();
"""
        proc = subprocess.run(
            ["node", "-e", js_harness],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(
            proc.returncode,
            0,
            f"Node verification failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}",
        )
        self.assertIn('"ok":true', proc.stdout)

    def test_sw_manifest_speckit_and_index_wiring(self) -> None:
        for spec_file in ["spec.md", "plan.md", "tasks.md", "contracts.md"]:
            self.assertTrue((REPO_ROOT / "specs" / "02-offline-pwa-sync" / spec_file).exists())

        sw_text = (REPO_ROOT / "frontend" / "sw.js").read_text(encoding="utf-8")
        legacy_sw_text = (REPO_ROOT / "frontend" / "service-worker.js").read_text(encoding="utf-8")
        self.assertEqual(sw_text, legacy_sw_text)
        self.assertRegex(sw_text, r"const CACHE_VERSION = '3\.[12]\.\d+';")
        self.assertIn("META_NETWORK_TIMEOUT_MS", sw_text)
        self.assertIn("{ ignoreSearch: true }", sw_text)
        self.assertIn("Promise.allSettled", sw_text)
        self.assertIn("skipWaiting()", sw_text)
        self.assertIn("clients.claim()", sw_text)
        # Critical regression guard: NEVER bypass same-origin production Render domain in EXTERNAL_PASSTHROUGH_PATTERNS
        ext_block_match = re.search(r"EXTERNAL_PASSTHROUGH_PATTERNS\s*=\s*\[([\s\S]*?)\];", sw_text)
        self.assertIsNotNone(ext_block_match)
        self.assertNotIn("onrender.com", ext_block_match.group(1))
        for token in ["/index.html", "/offline_engine.js", "/offline_qa_pack.json", "/offline_pack_meta.json", "/manifest.json", "2500"]:
            self.assertIn(token, sw_text)

        manifest = json.loads((REPO_ROOT / "frontend" / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["display"], "standalone")
        self.assertEqual(manifest["id"], "/")
        self.assertEqual(manifest["start_url"], "/")

        html_text = (REPO_ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
        self.assertIn("navigator.serviceWorker.register('/sw.js'", html_text)
        self.assertIn("updateViaCache: 'none'", html_text)
        self.assertIn("BACKEND_TIMEOUT_MS = 2500", html_text)
        self.assertIn("Offline Brain Ready", html_text)
        self.assertIn("Online · Offline Ready", html_text)
        self.assertIn("Install App (&lt; 3 MB)", html_text)

        for js_file in ["frontend/offline_engine.js", "frontend/sw.js", "frontend/service-worker.js"]:
            res = subprocess.run(["node", "--check", js_file], cwd=str(REPO_ROOT), capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, f"Syntax check failed for {js_file}: {res.stderr}")

    def test_flask_pwa_static_routes_parity(self) -> None:
        from backend.app import app as backend_app
        from api.index import app as api_app

        sw_text = (REPO_ROOT / "frontend" / "sw.js").read_text(encoding="utf-8")
        shell_match = re.search(r"const SHELL_ASSETS = \[([\s\S]*?)\];", sw_text)
        self.assertIsNotNone(shell_match)
        shell_assets = re.findall(r"'([^']+)'", shell_match.group(1))
        self.assertGreaterEqual(len(shell_assets), 10)
        manifest = json.loads((REPO_ROOT / "frontend" / "manifest.json").read_text(encoding="utf-8"))
        start_url = manifest["start_url"]

        expected = [
            ("/sw.js", "application/javascript"),
            ("/service-worker.js", "application/javascript"),
            ("/manifest.json", "manifest+json"),
            ("/offline_qa_pack.json", "application/json"),
            ("/offline_pack_meta.json", "application/json"),
        ]
        for app_name, flask_app in [("backend.app", backend_app), ("api.index", api_app)]:
            client = flask_app.test_client()
            for asset_path in shell_assets + [start_url]:
                r_shell = client.get(asset_path)
                try:
                    self.assertEqual(r_shell.status_code, 200, f"{app_name} SHELL/start_url GET {asset_path} returned {r_shell.status_code}")
                finally:
                    r_shell.close()
            for route, expected_mime in expected:
                resp = client.get(route)
                try:
                    self.assertEqual(resp.status_code, 200, f"{app_name} GET {route} returned {resp.status_code}")
                    ctype = resp.headers.get("Content-Type", "")
                    self.assertIn(expected_mime, ctype, f"{app_name} GET {route} Content-Type={ctype}")
                finally:
                    resp.close()
            # Confirm backend /api/health still returns 200
            health = client.get("/api/health")
            try:
                self.assertEqual(health.status_code, 200, f"{app_name} GET /api/health returned {health.status_code}")
            finally:
                health.close()


if __name__ == "__main__":
    unittest.main()
