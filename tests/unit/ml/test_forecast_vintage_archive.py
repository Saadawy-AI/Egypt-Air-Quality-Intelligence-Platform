import base64
import hashlib
import json
import tempfile
import unittest

from ml.evaluation.forecast_vintage_archive import build_snapshot, write_snapshot


def record():
    return {
        "source": "open_meteo_air_quality",
        "governorate": "Cairo",
        "latitude": 30.0,
        "longitude": 31.0,
        "endpoint": "https://example.invalid/v1/air-quality",
        "request_parameters": {"timezone": "UTC", "forecast_days": 7},
        "retrieved_at_utc": "2026-12-09T10:00:00Z",
        "provider_model_metadata": {
            "metadata_status": "available",
            "metadata_binding_status": "latest_model_metadata_not_bound_to_individual_response",
            "provider_run_initialisation_utc": "2026-12-09T00:00:00Z",
            "provider_run_available_at_utc": "2026-12-09T06:00:00Z",
        },
        "data": {
            "hourly": {
                "time": ["2026-12-09T00:00", "2026-12-09T01:00"],
                "pm2_5": [10.0, 11.0],
            }
        },
    }


class ForecastVintageArchiveTests(unittest.TestCase):
    def test_builds_snapshot_and_hash(self):
        snapshot = build_snapshot(record(), "run-001")
        self.assertEqual(snapshot["valid_time_count"], 2)
        self.assertEqual(len(snapshot["response_content_sha256"]), 64)
        self.assertEqual(snapshot["snapshot_schema_version"], "1.3")
        self.assertFalse(snapshot["point_in_time_eligible"])
        self.assertIn(
            "provider_run_metadata_not_bound_to_exact_response",
            snapshot["point_in_time_block_reasons"],
        )

    def test_pit_eligible_requires_exact_response_bound_run_metadata(self):
        item = record()
        raw_body = b'{"forecast":"cams"}'
        item["raw_response_body_base64"] = base64.b64encode(raw_body).decode("ascii")
        item["response_metadata"] = {
            "binding_status": "bound_to_exact_http_response",
            "http_status": 200,
            "response_received_at_utc": "2026-12-09T10:00:00Z",
            "response_body_sha256": hashlib.sha256(raw_body).hexdigest(),
            "response_body_bytes": len(raw_body),
        }
        item["provider_model_metadata"] = {
            "metadata_status": "available",
            "metadata_binding_status": "bound_to_response",
            "provider_model_code": "cams_global",
            "provider_run_id": "cams-run-20261209T0000Z",
            "provider_run_initialisation_utc": "2026-12-09T00:00:00Z",
            "provider_run_available_at_utc": "2026-12-09T06:00:00Z",
        }
        snapshot = build_snapshot(item, "run-002")
        self.assertTrue(snapshot["point_in_time_eligible"])
        self.assertEqual(snapshot["point_in_time_block_reasons"], [])
        self.assertEqual(snapshot["prediction_origin_utc"], "2026-12-09T10:00:00Z")
        self.assertEqual(
            snapshot["raw_response_body_sha256"],
            hashlib.sha256(raw_body).hexdigest(),
        )
        self.assertEqual(snapshot["raw_response_body_bytes"], len(raw_body))
        self.assertEqual(
            snapshot["raw_response_body_base64"],
            base64.b64encode(raw_body).decode("ascii"),
        )

    def test_raw_http_response_hash_is_required_for_pit_eligibility(self):
        item = record()
        item["response_metadata"] = {
            "binding_status": "bound_to_exact_http_response",
            "http_status": 200,
        }
        item["provider_model_metadata"] = {
            "metadata_status": "available",
            "metadata_binding_status": "bound_to_response",
            "provider_run_id": "cams-run-20261209T0000Z",
            "provider_run_initialisation_utc": "2026-12-09T00:00:00Z",
            "provider_run_available_at_utc": "2026-12-09T06:00:00Z",
        }
        snapshot = build_snapshot(item, "run-raw-hash-missing")
        self.assertFalse(snapshot["point_in_time_eligible"])
        self.assertIn(
            "raw_http_response_body_hash_missing",
            snapshot["point_in_time_block_reasons"],
        )

    def test_blocks_provider_run_available_after_response_retrieval(self):
        item = record()
        item["response_metadata"] = {"binding_status": "bound_to_exact_http_response"}
        item["provider_model_metadata"] = {
            "metadata_status": "available",
            "metadata_binding_status": "bound_to_response",
            "provider_run_id": "cams-run-late",
            "provider_run_initialisation_utc": "2026-12-09T00:00:00Z",
            "provider_run_available_at_utc": "2026-12-09T11:00:00Z",
        }
        snapshot = build_snapshot(item, "run-003")
        self.assertFalse(snapshot["point_in_time_eligible"])
        self.assertIn(
            "provider_run_became_available_after_response_retrieval",
            snapshot["point_in_time_block_reasons"],
        )

    def test_requires_timezone_aware_retrieval(self):
        item = record()
        item["retrieved_at_utc"] = "2026-12-09T10:00:00"
        with self.assertRaises(ValueError):
            build_snapshot(item, "run-001")

    def test_rejects_duplicate_valid_times(self):
        item = record()
        item["data"]["hourly"]["time"] = [
            "2026-12-09T00:00",
            "2026-12-09T00:00",
        ]
        with self.assertRaises(ValueError):
            build_snapshot(item, "run-001")

    def test_writes_immutable_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            first = write_snapshot(record(), tmp, "run-001")
            second = write_snapshot(record(), tmp, "run-001")
            self.assertEqual(first, second)
            saved = json.loads(first.read_text(encoding="utf-8"))
            self.assertEqual(saved["snapshot_schema_version"], "1.3")
            self.assertEqual(saved["governorate"], "Cairo")

    def test_requires_request_parameters(self):
        item = record()
        item["request_parameters"] = None
        with self.assertRaises(ValueError):
            build_snapshot(item, "run-001")

    def test_pit_uses_exact_http_response_received_time_not_later_parse_time(self):
        item = record()
        raw_body = b'{"forecast":"cams"}'
        item["raw_response_body_base64"] = base64.b64encode(raw_body).decode("ascii")
        item["retrieved_at_utc"] = "2026-12-09T10:01:00Z"
        item["response_metadata"] = {
            "binding_status": "bound_to_exact_http_response",
            "http_status": 200,
            "response_received_at_utc": "2026-12-09T10:00:00Z",
            "response_body_sha256": hashlib.sha256(raw_body).hexdigest(),
            "response_body_bytes": len(raw_body),
        }
        item["provider_model_metadata"] = {
            "metadata_status": "available",
            "metadata_binding_status": "bound_to_response",
            "provider_run_id": "cams-run-late-availability",
            "provider_run_initialisation_utc": "2026-12-09T00:00:00Z",
            "provider_run_available_at_utc": "2026-12-09T10:00:30Z",
        }

        snapshot = build_snapshot(item, "run-http-received-time")

        self.assertEqual(snapshot["retrieved_at_utc"], "2026-12-09T10:00:00Z")
        self.assertEqual(
            snapshot["source_record_retrieved_at_utc"],
            "2026-12-09T10:01:00Z",
        )
        self.assertFalse(snapshot["point_in_time_eligible"])
        self.assertIn(
            "provider_run_became_available_after_response_retrieval",
            snapshot["point_in_time_block_reasons"],
        )


if __name__ == "__main__":
    unittest.main()
