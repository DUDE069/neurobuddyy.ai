"""Automated tests for dual-provider Hospital Location & Coordinate Verification System."""

import argparse
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.abspath("."))

import api.index as api_module
import backend.app as backend_module
from services.hospital_store import HospitalStore, build_search_query
from services.locationResolver import LocationResolver, haversine_km, is_within_bounding_box
from services.mapsUrl import build_directions_url, build_google_maps_url
from scripts.sync_hospital_coords import (
    export_baseline_json,
    extract_baseline_hospitals,
    run_sync,
    seed_baseline_hospitals,
)


def _mock_response(status_code: int, json_body: dict):
    resp = MagicMock()
    resp.status_code = status_code
    resp.content = b"1"
    resp.text = str(json_body)
    resp.json.return_value = json_body
    return resp


class LocationResolverTests(unittest.TestCase):
    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self._tmpdir.name, "test_hospitals.db")
        self.store = HospitalStore(db_path=self.db_path)
        self.resolver = LocationResolver(store=self.store, delay_ms=0)

    def tearDown(self):
        self._tmpdir.cleanup()

    def test_bounding_box_and_haversine(self):
        ok, err = is_within_bounding_box(26.1445, 91.7362, state="Assam")
        self.assertTrue(ok, err)

        bad_india, _ = is_within_bounding_box(51.5074, -0.1278, state="Assam")
        self.assertFalse(bad_india)

        bad_state, msg = is_within_bounding_box(28.6139, 77.2090, state="Assam")
        self.assertFalse(bad_state)
        self.assertIn("Assam", msg)

        d = haversine_km(26.1445, 91.7362, 26.1450, 91.7368)
        self.assertLess(d, 0.2)

    def test_google_and_mappls_agreement_marks_verified(self):
        env = {"GOOGLE_PLACES_API_KEY": "fake-g-key", "MAPPLS_ACCESS_TOKEN": "fake-m-token"}

        def fake_request(method, url, **kwargs):
            if "places.googleapis.com" in url:
                return _mock_response(200, {
                    "places": [{
                        "id": "ChIJ_TEST_PLACE_123",
                        "displayName": {"text": "Agia Civil Hospital"},
                        "formattedAddress": "Agia, Goalpara, Assam 783120, India",
                        "location": {"latitude": 26.1010, "longitude": 90.5610},
                        "googleMapsUri": "https://maps.google.com/?cid=12345",
                        "primaryType": "hospital",
                        "businessStatus": "OPERATIONAL",
                    }]
                })
            return _mock_response(200, {
                "copResults": {
                    "eLoc": "MAPPLS123",
                    "formattedAddress": "Agia, Goalpara, Assam",
                    "latitude": 26.1025,
                    "longitude": 90.5620,
                }
            })

        with patch.dict(os.environ, env), patch("services.locationResolver.requests.request", side_effect=fake_request):
            res = self.resolver.resolve_location(
                "Civil Hospital near Agia, Goalpara, Assam",
                name="Civil Hospital",
                town="Agia",
                district="Goalpara",
                state="Assam",
            )

        self.assertTrue(res["is_verified"])
        self.assertFalse(res["needs_review"])
        self.assertEqual(res["coord_source"], "google_places_verified")
        self.assertEqual(res["place_id"], "ChIJ_TEST_PLACE_123")
        self.assertEqual(res["mappls_eloc"], "MAPPLS123")
        self.assertGreaterEqual(res["confidence_score"], 85)
        self.assertIn("api=1", res["maps_url"])
        self.assertIn("query_place_id=ChIJ_TEST_PLACE_123", res["maps_url"])
        self.assertNotIn("/@", res["maps_url"])

        # Subsequent call hits DB/memory cache without calling external APIs
        with patch("services.locationResolver.requests.request", side_effect=AssertionError("Should not call live API on cache hit")):
            cached = self.resolver.resolve_location("  civil hospital near agia, goalpara, assam ")
        self.assertEqual(cached["place_id"], "ChIJ_TEST_PLACE_123")
        self.assertIn(cached["cache_hit"], ("memory", "db_query_cache", "db_hospital"))

    def test_divergence_over_1_5km_flags_needs_review_and_respects_lock(self):
        env = {"GOOGLE_PLACES_API_KEY": "fake-g-key", "MAPPLS_ACCESS_TOKEN": "fake-m-token"}

        def fake_divergent(method, url, **kwargs):
            if "places.googleapis.com" in url:
                return _mock_response(200, {
                    "places": [{
                        "id": "ChIJ_DIV",
                        "displayName": {"text": "District Hospital"},
                        "formattedAddress": "Goalpara, Assam",
                        "location": {"latitude": 26.1600, "longitude": 90.6200},
                        "primaryType": "hospital",
                        "businessStatus": "OPERATIONAL",
                    }]
                })
            return _mock_response(200, {
                "copResults": {"eLoc": "DIV001", "latitude": 26.2500, "longitude": 90.7500}
            })

        with patch.dict(os.environ, env), patch("services.locationResolver.requests.request", side_effect=fake_divergent):
            res = self.resolver.resolve_and_validate(
                name="District Hospital",
                district="Goalpara",
                state="Assam",
            )
        self.assertFalse(res["is_verified"])
        self.assertTrue(res["needs_review"])
        self.assertIn("divergence", res["review_reason"].lower())
        self.assertIn("26.160000", res["review_reason"])
        self.assertIn("26.250000", res["review_reason"])

        # Immutable lock rule: verified record cannot be overwritten without force=True
        q = build_search_query("Locked Hospital", district="Kamrup", state="Assam")
        first_save = self.store.save_resolved_hospital({
            "name": "Locked Hospital",
            "district": "Kamrup",
            "state": "Assam",
            "search_query": q,
            "latitude": 26.1445,
            "longitude": 91.7362,
            "place_id": "ChIJ_LOCKED",
            "coord_source": "google_places_verified",
            "confidence_score": 98,
            "is_verified": True,
        })
        self.assertTrue(first_save["saved"])

        blocked_save = self.store.save_resolved_hospital({
            "name": "Locked Hospital",
            "search_query": q,
            "latitude": 26.9999,
            "longitude": 91.9999,
            "is_verified": False,
        }, force=False)
        self.assertFalse(blocked_save["saved"])
        self.assertTrue(blocked_save["locked"])
        self.assertAlmostEqual(self.store.get_by_search_query(q)["latitude"], 26.1445, places=4)

        forced_save = self.store.save_resolved_hospital({
            "name": "Locked Hospital",
            "search_query": q,
            "latitude": 26.1500,
            "longitude": 91.7400,
            "place_id": "ChIJ_FORCED",
            "coord_source": "google_places_verified",
            "confidence_score": 99,
            "is_verified": True,
        }, force=True)
        self.assertTrue(forced_save["saved"])
        self.assertEqual(self.store.get_by_search_query(q)["place_id"], "ChIJ_FORCED")

    def test_closed_or_generic_google_falls_back_to_mappls(self):
        env = {"GOOGLE_PLACES_API_KEY": "fake-g-key", "MAPPLS_ACCESS_TOKEN": "fake-m-token"}

        def fake_fallback(method, url, **kwargs):
            if "places.googleapis.com" in url:
                return _mock_response(200, {
                    "places": [{
                        "id": "ChIJ_CENTROID",
                        "displayName": {"text": "Agia"},
                        "formattedAddress": "Agia, Assam",
                        "location": {"latitude": 26.1000, "longitude": 90.5600},
                        "primaryType": "locality",
                        "businessStatus": "OPERATIONAL",
                    }]
                })
            return _mock_response(200, {
                "copResults": {
                    "eLoc": "ELOC_PHC_1",
                    "formattedAddress": "Agia PHC, Goalpara, Assam",
                    "latitude": 26.1021,
                    "longitude": 90.5633,
                }
            })

        with patch.dict(os.environ, env), patch("services.locationResolver.requests.request", side_effect=fake_fallback):
            res = self.resolver.resolve_and_validate(
                name="Agia PHC",
                town="Agia",
                district="Goalpara",
                state="Assam",
            )
        self.assertEqual(res["coord_source"], "mappls_fallback")
        self.assertEqual(res["mappls_eloc"], "ELOC_PHC_1")
        self.assertIsNone(res["place_id"])
        self.assertIn("api=1&query=26.1021,90.5633", res["maps_url"])

    def test_maps_url_and_directions_builders_python_and_js(self):
        # 1. With place_id
        u1 = build_google_maps_url({
            "name": "Test Hospital",
            "formatted_address": "Guwahati, Assam",
            "place_id": "ChIJ123",
            "latitude": 26.1,
            "longitude": 91.7,
        })
        self.assertIn("https://www.google.com/maps/search/?api=1", u1)
        self.assertIn("query_place_id=ChIJ123", u1)

        # 2. Fallback 1: google_maps_uri without place_id
        u2 = build_google_maps_url({
            "name": "Test Hospital",
            "google_maps_uri": "https://maps.google.com/?cid=999",
            "latitude": 26.1,
            "longitude": 91.7,
        })
        self.assertEqual(u2, "https://maps.google.com/?cid=999")

        # 3. Fallback 2: Mappls-only coords
        u3 = build_google_maps_url({
            "name": "Rural PHC",
            "latitude": 26.1021,
            "longitude": 90.5633,
        })
        self.assertEqual(u3, "https://www.google.com/maps/search/?api=1&query=26.1021,90.5633")

        d1 = build_directions_url({"name": "Test Hospital", "place_id": "ChIJ123"})
        self.assertIn("destination_place_id=ChIJ123", d1)
        self.assertIn("travelmode=driving", d1)

        # Verify JS buildGoogleMapsUrl & buildDirectionsUrl inside frontend/js/hospital_locator.js
        js_check = r"""
const fs = require('fs');
const vm = require('vm');
const assert = require('assert');
const src = fs.readFileSync('frontend/js/hospital_locator.js', 'utf8');
const start = src.indexOf('function buildGoogleMapsUrl(hospital)');
const end = src.indexOf('function loadDistricts()', start);
assert(start !== -1 && end !== -1);
const fnCode = src.slice(start, end);
const ctx = { encodeURIComponent, String };
vm.createContext(ctx);
vm.runInContext(fnCode, ctx);
const r1 = ctx.buildGoogleMapsUrl({ hospital: 'Agia Hospital', formatted_address: 'Assam', place_id: 'PID99' });
assert(r1.includes('api=1') && r1.includes('query_place_id=PID99'));
const r2 = ctx.buildGoogleMapsUrl({ hospital: 'Agia Hospital', google_maps_uri: 'https://maps.google.com/?cid=7' });
assert.strictEqual(r2, 'https://maps.google.com/?cid=7');
const r3 = ctx.buildGoogleMapsUrl({ hospital: 'Agia Hospital', coordinates: { lat: 26.1, lng: 90.5 } });
assert.strictEqual(r3, 'https://www.google.com/maps/search/?api=1&query=26.1,90.5');
const d = ctx.buildDirectionsUrl({ hospital: 'Agia Hospital', place_id: 'PID99' });
assert(d.includes('destination_place_id=PID99'));
"""
        proc = subprocess.run(["node", "-e", js_check], capture_output=True, text=True, check=False)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_cli_dry_run_does_not_write_db_and_exports_review_csv(self):
        csv_name = os.path.join(self._tmpdir.name, "review_out.csv")
        ns = argparse.Namespace(
            dry_run=True,
            limit=5,
            force=False,
            refresh_place_ids=False,
            seed_existing=False,
            query=["Civil Hospital near Agia, Goalpara, Assam"],
            delay_ms=0,
            db_path=self.db_path,
            review_csv=csv_name,
        )
        with patch.dict(os.environ, {"GOOGLE_PLACES_API_KEY": "", "MAPPLS_ACCESS_TOKEN": ""}):
            rc = run_sync(ns)
        self.assertEqual(rc, 0)
        self.assertEqual(self.store.list_unverified(), [])
        self.assertTrue(os.path.exists(csv_name))

    def test_place_id_refresh_preserves_verified_coordinates(self):
        q = build_search_query("Verified Center", district="Kamrup", state="Assam")
        saved = self.store.save_resolved_hospital({
            "name": "Verified Center",
            "district": "Kamrup",
            "state": "Assam",
            "search_query": q,
            "latitude": 26.1445,
            "longitude": 91.7362,
            "place_id": "OLD_PID",
            "coord_source": "google_places_verified",
            "confidence_score": 95,
            "is_verified": True,
        })
        hid = saved["record"]["id"]
        updated = self.store.refresh_place_id_only(hid, "NEW_PID")
        self.assertEqual(updated["place_id"], "NEW_PID")
        self.assertAlmostEqual(updated["latitude"], 26.1445, places=4)
        self.assertTrue(updated["is_verified"])

    def test_baseline_seeding_on_empty_hospital_store_and_sync_cli(self):
        # 1. Fresh HospitalStore auto-seeds verified Assam + major Indian neurology centers when empty
        self.assertGreaterEqual(self.store.count_hospitals(), 30)
        required_centers = [
            ("Goalpara Civil Hospital - Neurology Department", "Goalpara", "Assam"),
            ("Gauhati Medical College Hospital - Neurology Department", "Guwahati", "Assam"),
            ("Jorhat Medical College - Neurology Department", "Jorhat", "Assam"),
            ("Assam Medical College - Neurology Department", "Dibrugarh", "Assam"),
            ("Silchar Medical College - Neurology Department", "Cachar", "Assam"),
            ("AIIMS Delhi - Neurosciences Centre", "South Delhi", "Delhi"),
            ("NIMHANS - Neurosciences Centre", "Bangalore Urban", "Karnataka"),
        ]
        for name, district, state in required_centers:
            rec = self.store.find_by_name_and_area(name, district=district, state=state)
            self.assertIsNotNone(rec, f"Expected seeded baseline hospital: {name}")
            self.assertTrue(rec["is_verified"], f"Expected is_verified=True for {name}")
            self.assertEqual(rec["coord_source"], "manual_verified")
            ok_bbox, bbox_err = is_within_bounding_box(rec["latitude"], rec["longitude"], state=state)
            self.assertTrue(ok_bbox, f"Baseline out of bounds for {name}: {bbox_err}")

        # 2. Idempotent when table already has > 0 rows
        self.assertEqual(self.store.seed_baseline_if_empty(), 0)

        # 3. Calling HospitalStore(seed_if_empty=False) starts empty and seeds on explicit sync
        empty_db = os.path.join(self._tmpdir.name, "manual_seed.db")
        manual_store = HospitalStore(db_path=empty_db, seed_if_empty=False)
        self.assertEqual(manual_store.count_hospitals(), 0)
        ns = argparse.Namespace(
            dry_run=False,
            limit=None,
            force=False,
            refresh_place_ids=False,
            seed_existing=False,
            seed_baseline=True,
            export_baseline=False,
            query=None,
            delay_ms=0,
            db_path=empty_db,
            review_csv=os.path.join(self._tmpdir.name, "unused_review.csv"),
        )
        with patch.dict(os.environ, {"GOOGLE_PLACES_API_KEY": "", "MAPPLS_ACCESS_TOKEN": ""}):
            rc = run_sync(ns)
        self.assertEqual(rc, 0)
        self.assertEqual(manual_store.count_hospitals(), len(extract_baseline_hospitals()))
        self.assertEqual(seed_baseline_hospitals(manual_store, only_if_empty=True), 0)

    def test_flask_endpoints_never_expose_api_keys(self):
        for app_obj in (api_module.app, backend_module.app):
            client = app_obj.test_client()
            with patch.dict(os.environ, {"GOOGLE_PLACES_API_KEY": "SECRET_G_KEY", "MAPPLS_ACCESS_TOKEN": "SECRET_M_TOKEN"}):
                with patch("services.locationResolver.requests.request", return_value=_mock_response(200, {"places": []})):
                    resp = client.get("/api/hospitals/resolve?query=Civil+Hospital+near+Agia,+Goalpara,+Assam")
            self.assertEqual(resp.status_code, 200)
            body = resp.get_data(as_text=True)
            self.assertNotIn("SECRET_G_KEY", body)
            self.assertNotIn("SECRET_M_TOKEN", body)


if __name__ == "__main__":
    unittest.main(verbosity=2)
