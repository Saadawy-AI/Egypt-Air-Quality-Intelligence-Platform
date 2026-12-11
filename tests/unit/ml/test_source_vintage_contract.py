import unittest

from ml.evaluation.source_vintage_contract import (
    operational_predictor_eligibility,
    validate_source_vintage_record,
)


def base_record():
    return {
        "source_name": "open_meteo_air_quality",
        "source_product": "CAMS Global via Open-Meteo API",
        "source_cohort_id": "om-aq-cycle-20261210",
        "source_record_id": "row-001",
        "target_semantics": "forecast_pollutant_output",
        "record_role": "predictor",
        "pollutant_code": "PM25",
        "value": 12.5,
        "unit": "ug/m3",
        "valid_time_utc": "2026-12-10T12:00:00Z",
        "retrieved_at_utc": "2026-12-10T05:00:00Z",
        "prediction_origin_utc": "2026-12-10T06:00:00Z",
        "forecast_initialization_utc": "2026-12-10T00:00:00Z",
        "forecast_lead_hours": 12,
        "available_at_utc": "2026-12-10T05:30:00Z",
        "availability_verified": True,
        "model_code": "cams_global",
        "model_run_id": "cams-global-20261210T0000Z",
        "quality_status": "qualified",
        "spatial_support_type": "provider_location_point",
        "governorate_code": "C",
        "lineage": {
            "manifest_id": "manifest-001",
            "raw_sha256": "a" * 64,
            "transformation_version": "v1",
        },
    }


class SourceVintageContractTests(unittest.TestCase):
    def test_qualified_forecast_predictor_passes_operational_track(self):
        normalized = validate_source_vintage_record(
            base_record(), modeling_track="operational_forecast"
        )
        self.assertEqual(
            normalized["operational_eligibility"]["status"], "PIT_ELIGIBLE"
        )

    def test_latest_metadata_not_bound_to_response_is_blocked(self):
        item = base_record()
        item["availability_verified"] = False
        result = operational_predictor_eligibility(item)
        self.assertFalse(result["eligible"])
        self.assertIn(
            "provider/observation availability is not verified", result["reasons"]
        )

    def test_availability_after_origin_is_blocked(self):
        item = base_record()
        item["available_at_utc"] = "2026-12-10T06:01:00Z"
        result = operational_predictor_eligibility(item)
        self.assertFalse(result["eligible"])
        self.assertTrue(
            any(
                "later than prediction origin" in reason for reason in result["reasons"]
            )
        )

    def test_forecast_run_id_is_required_for_operational_predictor(self):
        item = base_record()
        item["model_run_id"] = None
        result = operational_predictor_eligibility(item)
        self.assertFalse(result["eligible"])
        self.assertTrue(any("model_run_id" in reason for reason in result["reasons"]))

    def test_lead_must_match_initialization_and_valid_time(self):
        item = base_record()
        item["forecast_lead_hours"] = 24
        result = operational_predictor_eligibility(item)
        self.assertFalse(result["eligible"])
        self.assertTrue(any("does not match" in reason for reason in result["reasons"]))

    def test_reanalysis_is_not_operational_predictor(self):
        item = base_record()
        item.update(
            {
                "target_semantics": "reanalysis_weather_output",
                "variable_code": "t2m",
                "model_code": "cams_eac4",
            }
        )
        result = operational_predictor_eligibility(item)
        self.assertFalse(result["eligible"])
        self.assertTrue(
            any("not allowed operationally" in reason for reason in result["reasons"])
        )

    def test_operational_labels_must_be_station_observations(self):
        item = base_record()
        item["record_role"] = "label"
        with self.assertRaisesRegex(ValueError, "independent station_observation"):
            validate_source_vintage_record(item, modeling_track="operational_forecast")

    def test_station_predictor_cannot_use_future_measurement(self):
        item = base_record()
        item.update(
            {
                "source_name": "openaq",
                "source_product": "OpenAQ PM2.5 sensor",
                "target_semantics": "station_observation",
                "station_id": "sensor-1",
                "averaging_period": "1h",
                "spatial_support_type": "station_point",
                "forecast_initialization_utc": None,
                "forecast_lead_hours": None,
                "model_code": None,
                "model_run_id": None,
                "valid_time_utc": "2026-12-10T07:00:00Z",
            }
        )
        result = operational_predictor_eligibility(item)
        self.assertFalse(result["eligible"])
        self.assertTrue(
            any("valid time is later" in reason for reason in result["reasons"])
        )

    def test_reanalysis_research_requires_reanalysis_target(self):
        item = base_record()
        item.update(
            {
                "target_semantics": "reanalysis_pollutant_output",
                "record_role": "label",
                "model_code": "cams_eac4",
                "spatial_support_type": "governorate_aggregate",
            }
        )
        normalized = validate_source_vintage_record(
            item, modeling_track="reanalysis_research"
        )
        self.assertEqual(normalized["target_semantics"], "reanalysis_pollutant_output")

    def test_forecast_emulation_is_not_station_truth(self):
        item = base_record()
        item["record_role"] = "label"
        normalized = validate_source_vintage_record(
            item, modeling_track="forecast_emulation_research"
        )
        self.assertEqual(normalized["target_semantics"], "forecast_pollutant_output")

    def test_missing_raw_checksum_is_rejected(self):
        item = base_record()
        item["lineage"]["raw_sha256"] = "not-a-hash"
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            validate_source_vintage_record(item)

    def test_timezone_naive_record_is_rejected(self):
        item = base_record()
        item["retrieved_at_utc"] = "2026-12-10T05:00:00"
        with self.assertRaisesRegex(ValueError, "timezone offset"):
            validate_source_vintage_record(item)

    def test_eac4_trace_gas_cannot_be_operational_predictor(self):
        item = base_record()
        item.update(
            {
                "target_semantics": "reanalysis_trace_gas_output",
                "variable_code": "no2",
                "model_code": "cams_eac4",
                "model_level": 60,
                "pollutant_code": None,
                "forecast_initialization_utc": None,
                "forecast_lead_hours": None,
                "model_run_id": None,
            }
        )
        with self.assertRaisesRegex(ValueError, "not allowed operationally"):
            validate_source_vintage_record(item, modeling_track="operational_forecast")

    def test_eac4_trace_gas_is_allowed_as_reanalysis_research_predictor(self):
        item = base_record()
        item.update(
            {
                "target_semantics": "reanalysis_trace_gas_output",
                "variable_code": "no2",
                "model_code": "cams_eac4",
                "model_level": 60,
                "pollutant_code": None,
                "forecast_initialization_utc": None,
                "forecast_lead_hours": None,
                "model_run_id": None,
            }
        )
        normalized = validate_source_vintage_record(
            item, modeling_track="reanalysis_research"
        )
        self.assertEqual(normalized["model_level"], 60)


if __name__ == "__main__":
    unittest.main()
