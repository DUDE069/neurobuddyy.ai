"""
Autonomous Render Free-Tier Verification & Benchmark Suite (`scripts/benchmark_render_memory.py`).

Measures and gates:
1. BEFORE (naive dict+set loader) vs AFTER (QAStore deduplication) RSS & tracemalloc peak
   on 10,603+ Q&A entries in isolated subprocesses.
2. Cold-start load time (< 2.0 s) and post-load RSS (< 180 MB) of `api.index` & `backend.app`.
3. 200 sequential + concurrent requests across /api/get-suggestions and /api/get-answer:
   - 0 HTTP 5xx errors
   - /api/get-suggestions p95 < 25 ms
   - RSS growth < 5 MB across 200 requests
4. Gzip compression (Content-Encoding: gzip, >= 60% size reduction), ETag + 304 Not Modified,
   Cache-Control headers on offline_qa_pack.json & offline_pack_meta.json, and /healthz.
5. Dynamic glob discovery of category*_questions.json (including 5+ categories) without
   double-loading backend/data and api/data.
6. Backward-compatible response shapes & zero Python warnings/tracebacks.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import glob
import gzip
import json
import os
import re
import statistics
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch
import warnings

import psutil

os.environ.setdefault("DISABLE_LOCAL_ONNX", "true")
os.environ.setdefault("RENDER", "true")

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)


def _measure_isolated_before_after(target_count: int = 10605) -> dict:
    """Measure BEFORE (naive dict+set) vs AFTER (QAStore) in fresh Python processes."""
    common_setup = f"""
import gc, json, os, re, sys, time, tracemalloc, psutil
sys.path.insert(0, {REPO_ROOT!r})
proc = psutil.Process(os.getpid())
data_dir = os.path.join({REPO_ROOT!r}, 'backend', 'data')
raw_items = []
for f in sorted(os.listdir(data_dir)):
    if f.startswith('category') and f.endswith('_questions.json'):
        with open(os.path.join(data_dir, f), 'r', encoding='utf-8') as fp:
            raw_items.extend(json.load(fp).get('questions', []))
idx = 0
base_len = len(raw_items)
while len(raw_items) < {target_count}:
    src = raw_items[idx % base_len]
    raw_items.append({{
        'id': len(raw_items) + 1,
        'question': f"{{src.get('question', '')}} variant {{idx}}",
        'answer': src.get('answer', ''),
        'category': src.get('category', 'general'),
    }})
    idx += 1
gc.collect()
rss_base = proc.memory_info().rss / 1048576
tracemalloc.start()
t0 = time.perf_counter()
"""

    before_code = common_setup + """
questions_database = [dict(item) for item in raw_items]
unique_words = set()
questions_cleaned = []
for q in questions_database:
    db_question = q.get('question', '').lower().strip()
    db_clean = re.sub(r'[^\\w\\s]', '', db_question)
    q_words = db_clean.split()
    unique_words.update(q_words)
    questions_cleaned.append({
        'orig': q,
        'clean': db_clean,
        'words_set': set(q_words),
    })
unique_words = list(unique_words)
t1 = time.perf_counter()
cur, peak = tracemalloc.get_traced_memory()
rss_after = proc.memory_info().rss / 1048576
print(json.dumps({
    'count': len(questions_database),
    'load_ms': round((t1 - t0) * 1000, 2),
    'rss_delta_mb': round(rss_after - rss_base, 2),
    'rss_total_mb': round(rss_after, 2),
    'tm_cur_mb': round(cur / 1048576, 2),
    'tm_peak_mb': round(peak / 1048576, 2),
}))
"""

    after_code = common_setup + """
from services.qa_store import QAStore
store = QAStore()
store.load_from_records(raw_items)
del raw_items
gc.collect()
t1 = time.perf_counter()
cur, peak = tracemalloc.get_traced_memory()
rss_after = proc.memory_info().rss / 1048576
stats = store.memory_stats()
print(json.dumps({
    'count': len(store),
    'unique_answers': stats['unique_answers'],
    'load_ms': round((t1 - t0) * 1000, 2),
    'rss_delta_mb': round(rss_after - rss_base, 2),
    'rss_total_mb': round(rss_after, 2),
    'tm_cur_mb': round(cur / 1048576, 2),
    'tm_peak_mb': round(peak / 1048576, 2),
}))
"""

    before_out = subprocess.check_output([sys.executable, "-c", before_code], text=True)
    after_out = subprocess.check_output([sys.executable, "-c", after_code], text=True)
    return {
        "before": json.loads(before_out.strip().splitlines()[-1]),
        "after": json.loads(after_out.strip().splitlines()[-1]),
    }


def main() -> int:
    captured_warnings = []
    with warnings.catch_warnings(record=True) as wlog:
        warnings.simplefilter("always")

        # 1. BEFORE vs AFTER 10,605-entry subprocess memory benchmark
        ba = _measure_isolated_before_after(10605)

        # 2. Cold-start import & RSS measurement for api.index (production entrypoint)
        proc = psutil.Process(os.getpid())
        t_cold_0 = time.perf_counter()
        import api.index as api_mod
        t_cold_1 = time.perf_counter()
        cold_start_s = t_cold_1 - t_cold_0
        api_rss_mb = proc.memory_info().rss / 1048576

        # Also check backend.app compatibility
        import backend.app as backend_mod
        captured_warnings.extend(wlog)

    assert len(captured_warnings) == 0, f"Unexpected warnings: {[str(w.message) for w in captured_warnings]}"
    assert cold_start_s < 2.0, f"Cold start too slow: {cold_start_s:.3f}s"
    assert api_rss_mb < 180.0, f"RSS exceeded 180 MB target: {api_rss_mb:.2f} MB"

    # 3. Verify dynamic glob discovery (5+ files, single canonical folder)
    from services.qa_store import discover_question_files
    with tempfile.TemporaryDirectory() as tmp1, tempfile.TemporaryDirectory() as tmp2:
        for i in range(1, 6):
            with open(os.path.join(tmp1, f"category{i}_questions.json"), "w", encoding="utf-8") as fp:
                json.dump({"questions": []}, fp)
        with open(os.path.join(tmp2, "category1_questions.json"), "w", encoding="utf-8") as fp:
            json.dump({"questions": []}, fp)
        found = discover_question_files([tmp1, tmp2])
        assert len(found) == 5 and all(os.path.dirname(p) == tmp1 for p in found), found

    # 4. Verify /healthz endpoint
    api_client = api_mod.app.test_client()
    backend_client = backend_mod.app.test_client()
    for label, client in (("api.index", api_client), ("backend.app", backend_client)):
        hz = client.get("/healthz")
        assert hz.status_code == 200, f"{label} /healthz status={hz.status_code}"
        hz_json = hz.get_json()
        assert hz_json["ok"] is True
        assert hz_json["status"] == "ready"
        assert hz_json["questions_loaded"] == len(api_mod.qa_store)
        assert hz_json["unique_answers"] == len(api_mod.qa_store.answer_pool)
        assert isinstance(hz_json["rss_mb"], (int, float)) and hz_json["rss_mb"] < 180.0
        assert hz.headers.get("Cache-Control") == "no-store"

    # 5. Verify backward-compatible JSON keys on existing routes
    t_resp = api_client.get("/test").get_json()
    assert t_resp["total_questions"] == len(api_mod.qa_store)
    h_resp = backend_client.get("/api/health").get_json()
    assert h_resp["total_questions"] == len(backend_mod.qa_store)

    r_exact = api_client.post("/api/get-answer", json={"question": "What is the cerebrum?"}).get_json()
    assert "answer" in r_exact and "cerebrum" in r_exact["answer"].lower()
    r_exact_b = backend_client.post("/api/get-answer", json={"question": "What is the cerebrum?"}).get_json()
    assert "answer" in r_exact_b and "cerebrum" in r_exact_b["answer"].lower()

    # 6. Hammer /api/get-suggestions and /api/get-answer with 200 requests (100 seq + 100 concurrent)
    sample_queries = [
        "migraine",
        "hedache and seizur",
        "how to treat epilepsy",
        "dizziness nausea",
        "tension headache treatment",
        "brain tumor warning signs",
        "stroke symptoms",
        "cerebrum function",
    ]
    rss_before_load_test = proc.memory_info().rss / 1048576
    suggest_latencies = []
    answer_latencies = []
    errors_5xx = 0

    def _run_pair(idx: int):
        q = sample_queries[idx % len(sample_queries)]
        c = api_mod.app.test_client()
        t0 = time.perf_counter()
        rs = c.post("/api/get-suggestions", json={"text": q})
        t1 = time.perf_counter()
        ra = c.post("/api/get-answer", json={"question": q})
        t2 = time.perf_counter()
        return rs.status_code, (t1 - t0) * 1000.0, ra.status_code, (t2 - t1) * 1000.0

    # 50 sequential pairs (= 100 requests)
    for i in range(50):
        s_code, s_ms, a_code, a_ms = _run_pair(i)
        if s_code >= 500 or a_code >= 500:
            errors_5xx += 1
        suggest_latencies.append(s_ms)
        answer_latencies.append(a_ms)

    # 50 concurrent pairs (= 100 requests across 4 threads matching Gunicorn threads=4)
    with ThreadPoolExecutor(max_workers=4) as pool:
        for s_code, s_ms, a_code, a_ms in pool.map(_run_pair, range(50, 100)):
            if s_code >= 500 or a_code >= 500:
                errors_5xx += 1
            suggest_latencies.append(s_ms)
            answer_latencies.append(a_ms)

    rss_after_load_test = proc.memory_info().rss / 1048576
    rss_growth_mb = rss_after_load_test - rss_before_load_test

    suggest_latencies.sort()
    answer_latencies.sort()
    sug_p95 = suggest_latencies[int(0.95 * len(suggest_latencies))]
    sug_avg = statistics.mean(suggest_latencies)
    ans_p95 = answer_latencies[int(0.95 * len(answer_latencies))]
    ans_avg = statistics.mean(answer_latencies)

    assert errors_5xx == 0, f"Detected {errors_5xx} HTTP 5xx errors"
    assert sug_p95 < 25.0, f"/api/get-suggestions p95 {sug_p95:.2f} ms >= 25 ms"
    assert rss_growth_mb < 5.0, f"RSS growth {rss_growth_mb:.2f} MB >= 5 MB"

    # 7. Gzip compression (>= 60% reduction), ETag, 304 Not Modified, Cache-Control
    r_raw_html = api_client.get("/")
    r_gz_html = api_client.get("/", headers={"Accept-Encoding": "gzip"})
    assert r_gz_html.status_code == 200
    assert r_gz_html.headers.get("Content-Encoding") == "gzip"
    assert "Accept-Encoding" in r_gz_html.headers.get("Vary", "")
    html_reduction_pct = (1.0 - (len(r_gz_html.data) / len(r_raw_html.data))) * 100.0
    assert html_reduction_pct >= 60.0, f"HTML gzip reduction {html_reduction_pct:.1f}% < 60%"
    assert gzip.decompress(r_gz_html.data) == r_raw_html.data

    with tempfile.TemporaryDirectory() as tmp_pack_dir:
        pack_file = os.path.join(tmp_pack_dir, "offline_qa_pack.json")
        meta_file = os.path.join(tmp_pack_dir, "offline_pack_meta.json")
        with open(pack_file, "w", encoding="utf-8") as fp:
            json.dump({"questions": [{"q": f"neurology question {i}", "a": "Standard medical answer text."} for i in range(120)]}, fp)
        with open(meta_file, "w", encoding="utf-8") as fp:
            json.dump({"version": "1.0.0", "count": 120, "notes": "x" * 600}, fp)

        with patch("services.http_cache.find_offline_qa_pack", return_value=pack_file), \
             patch("services.http_cache.find_offline_pack_meta", return_value=meta_file):
            r_pack_raw = api_client.get("/offline_qa_pack.json")
            r_pack_gz = api_client.get("/offline_qa_pack.json", headers={"Accept-Encoding": "gzip"})
            try:
                assert r_pack_raw.status_code == 200 and r_pack_gz.status_code == 200
                assert r_pack_gz.headers.get("Content-Encoding") == "gzip"
                assert "max-age=86400" in r_pack_gz.headers.get("Cache-Control", "")
                etag = r_pack_gz.headers.get("ETag")
                assert etag, "Missing ETag on offline_qa_pack.json"
                pack_reduction_pct = (1.0 - (len(r_pack_gz.data) / len(r_pack_raw.data))) * 100.0
                assert pack_reduction_pct >= 60.0, f"Pack gzip reduction {pack_reduction_pct:.1f}% < 60%"

                r_pack_304 = api_client.get("/offline_qa_pack.json", headers={"If-None-Match": etag})
                assert r_pack_304.status_code == 304
                r_pack_304.close()
            finally:
                r_pack_raw.close()
                r_pack_gz.close()

            r_meta_gz = api_client.get("/offline_pack_meta.json", headers={"Accept-Encoding": "gzip"})
            try:
                assert r_meta_gz.status_code == 200
                assert r_meta_gz.headers.get("Content-Encoding") == "gzip"
                assert r_meta_gz.headers.get("Cache-Control") == "no-cache, max-age=0, must-revalidate"
                meta_etag = r_meta_gz.headers.get("ETag")
                assert meta_etag and meta_etag.startswith('W/"')
                r_meta_304 = api_client.get("/offline_pack_meta.json", headers={"If-None-Match": meta_etag})
                assert r_meta_304.status_code == 304
                assert r_meta_304.headers.get("Cache-Control") == "no-cache, max-age=0, must-revalidate"
                r_meta_304.close()
            finally:
                r_meta_gz.close()

    # Verify suffix-based Cache-Control matching across / and /static/data/ paths
    from flask import Response as _FlaskResp
    from services.http_cache import _apply_cache_control
    for test_path, expected_cc in [
        ("/offline_pack_meta.json", "no-cache, max-age=0, must-revalidate"),
        ("/static/data/offline_pack_meta.json", "no-cache, max-age=0, must-revalidate"),
        ("/offline_qa_pack.json", "public, max-age=86400, stale-while-revalidate=604800"),
        ("/static/data/offline_qa_pack.json", "public, max-age=86400, stale-while-revalidate=604800"),
        ("/sw.js", "no-cache, max-age=0, must-revalidate"),
        ("/static/data/sw.js", "no-cache, max-age=0, must-revalidate"),
        ("/service-worker.js", "no-cache, max-age=0, must-revalidate"),
        ("/static/data/service-worker.js", "no-cache, max-age=0, must-revalidate"),
    ]:
        probe = _FlaskResp(b"{}", status=200, mimetype="application/json")
        _apply_cache_control(probe, test_path, "application/json")
        assert probe.headers.get("Cache-Control") == expected_cc, (test_path, probe.headers.get("Cache-Control"))

    # Print full BEFORE/AFTER table & verification gates
    b, a = ba["before"], ba["after"]
    print("\n" + "=" * 78)
    print("NEUROBUDDYY.AI — RENDER FREE-TIER MEMORY & PERFORMANCE REPORT")
    print("=" * 78)
    print(f"{'Metric (10,605 Q&A Entries)':<38} | {'BEFORE (Naive)':>16} | {'AFTER (QAStore)':>16}")
    print("-" * 78)
    print(f"{'Q&A Index Load Time (ms)':<38} | {b['load_ms']:>16.2f} | {a['load_ms']:>16.2f}")
    print(f"{'Q&A Store RSS Delta (MB)':<38} | {b['rss_delta_mb']:>16.2f} | {a['rss_delta_mb']:>16.2f}")
    print(f"{'tracemalloc Current (MB)':<38} | {b['tm_cur_mb']:>16.2f} | {a['tm_cur_mb']:>16.2f}")
    print(f"{'tracemalloc Peak (MB)':<38} | {b['tm_peak_mb']:>16.2f} | {a['tm_peak_mb']:>16.2f}")
    print("=" * 78)
    print(f"Cold-start import (api.index)          : {cold_start_s:.3f} s  (target < 2.0 s)")
    print(f"Post-load api.index RSS                : {api_rss_mb:.2f} MB (target < 180 MB)")
    print(f"200-req /api/get-suggestions avg / p95 : {sug_avg:.2f} ms / {sug_p95:.2f} ms (target p95 < 25 ms)")
    print(f"200-req /api/get-answer      avg / p95 : {ans_avg:.2f} ms / {ans_p95:.2f} ms")
    print(f"200-req HTTP 5xx count                 : {errors_5xx}")
    print(f"200-req RSS growth                     : {rss_growth_mb:+.2f} MB (target < 5.0 MB)")
    print(f"Gzip payload reduction (HTML / Pack)   : {html_reduction_pct:.1f}% / {pack_reduction_pct:.1f}% (target >= 60%)")
    print(f"Python warnings captured               : {len(captured_warnings)}")
    print("SPECKIT CONVERGE GATE: PASS")
    print("=" * 78)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
