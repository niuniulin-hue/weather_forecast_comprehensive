import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import weather_forecast_comprehensive as weather_module
from weather_forecast_comprehensive import WeatherReport


class MockResponse:
    def __init__(self, payload=None):
        self.payload = payload or {
            "current": {"time": "2026-03-08T10:00"},
            "hourly": {"time": ["2026-03-08T10:00"]},
            "daily": {"time": ["2026-03-08"]},
        }

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


class WeatherReportTests(unittest.TestCase):
    def test_validate_request_args_rejects_out_of_range_days(self):
        report = WeatherReport()

        with self.assertRaises(ValueError):
            report._validate_request_args(0)

        with self.assertRaises(ValueError):
            report._validate_request_args(17)

    def test_get_hourly_start_index_uses_api_current_time(self):
        report = WeatherReport()
        report.data = {
            "current": {"time": "2026-03-08T10:00"},
            "hourly": {
                "time": [
                    "2026-03-08T08:00",
                    "2026-03-08T09:00",
                    "2026-03-08T10:00",
                    "2026-03-08T11:00",
                ]
            },
        }

        self.assertEqual(report._get_hourly_start_index(), 2)

    @patch("weather_forecast_comprehensive.requests.get")
    def test_fetch_data_uses_supported_daily_parameter(self, mock_get):
        mock_get.return_value = MockResponse()
        report = WeatherReport()

        report.fetch_data(days=7)

        first_call = mock_get.call_args_list[0]
        _, kwargs = first_call
        self.assertEqual(kwargs["params"]["forecast_days"], 7)
        self.assertIn("et0_fao_evapotranspiration", kwargs["params"]["daily"])
        self.assertNotIn("evapotranspiration_sum", kwargs["params"]["daily"])

    @patch("weather_forecast_comprehensive.requests.get")
    def test_fetch_data_merges_air_quality_data(self, mock_get):
        forecast_payload = {
            "current": {"time": "2026-03-08T10:00", "temperature_2m": 5},
            "hourly": {"time": ["2026-03-08T10:00"]},
            "daily": {"time": ["2026-03-08"]},
        }
        air_quality_payload = {
            "current": {"time": "2026-03-08T10:00", "european_aqi": 73, "pm2_5": 41.2, "pm10": 58.7},
            "current_units": {"european_aqi": "", "pm2_5": "μg/m³", "pm10": "μg/m³"},
        }
        mock_get.side_effect = [MockResponse(forecast_payload), MockResponse(air_quality_payload)]
        report = WeatherReport()

        data = report.fetch_data(days=7)

        self.assertEqual(mock_get.call_count, 2)
        self.assertIn("air_quality", data)
        self.assertEqual(data["air_quality"]["current"]["european_aqi"], 73)

    def test_generate_full_report_handles_partial_payload(self):
        report = WeatherReport()
        report.data = {
            "current": {
                "time": "2026-03-08T10:00",
                "temperature_2m": 4.2,
            },
            "daily": {
                "time": ["2026-03-08"],
                "weather_code": [3],
                "temperature_2m_max": [10],
                "temperature_2m_min": [2],
                "sunrise": ["2026-03-08T07:00"],
                "sunset": ["2026-03-08T19:00"],
            },
            "hourly": {
                "time": ["2026-03-08T10:00"],
                "weather_code": [3],
                "temperature_2m": [4],
            },
        }

        full_report = report.generate_full_report(days=1)

        self.assertIn("当前天气状况", full_report)
        self.assertIn("24 小时预报", full_report)
        self.assertNotIn("天气预报 (Next", full_report)
        self.assertIn("N/A", full_report)
        self.assertIn("🧥 天气较冷：建议穿厚外套", full_report)
        self.assertLess(full_report.index("重点预警"), full_report.index("当前天气状况"))

    def test_generate_daily_forecast_handles_shorter_series(self):
        report = WeatherReport()
        report.data = {
            "current": {"time": "2026-03-08T10:00"},
            "daily": {
                "time": ["2026-03-08", "2026-03-09"],
                "weather_code": [3],
                "temperature_2m_max": [10],
                "temperature_2m_min": [2],
                "sunrise": ["2026-03-08T07:00"],
                "sunset": ["2026-03-08T19:00"],
            }
        }

        daily_report = report.generate_daily_forecast(days=2)

        self.assertNotIn("2026-03-08", daily_report)
        self.assertIn("2026-03-09", daily_report)
        self.assertIn("N/A", daily_report)

    def test_generate_daily_forecast_skips_today_and_days_one_returns_empty(self):
        report = WeatherReport()
        report.data = {
            "current": {"time": "2026-03-08T10:00"},
            "daily": {
                "time": ["2026-03-08", "2026-03-09", "2026-03-10"],
                "weather_code": [1, 2, 3],
                "temperature_2m_max": [24, 25, 26],
                "temperature_2m_min": [16, 17, 18],
                "sunrise": ["2026-03-08T07:00", "2026-03-09T07:01", "2026-03-10T07:02"],
                "sunset": ["2026-03-08T19:00", "2026-03-09T19:01", "2026-03-10T19:02"],
                "precipitation_probability_max": [10, 20, 30],
                "precipitation_sum": [0.0, 0.1, 0.2],
                "wind_speed_10m_max": [20, 21, 22],
                "uv_index_max": [7.0, 6.0, 5.0],
            },
        }

        rows = report._build_daily_forecast_data(days=3)
        one_day_report = report.generate_daily_forecast(days=1)

        self.assertEqual([row["date"] for row in rows], ["2026-03-09", "2026-03-10"])
        self.assertEqual(one_day_report, "")

    def test_get_uv_level_classifies_boundary_value(self):
        report = WeatherReport()

        self.assertEqual(report.get_uv_level(7), ("高", "🟠", "High"))
        self.assertEqual(report.get_uv_level(2.5), ("低", "🟢", "Low"))
        self.assertEqual(report.get_uv_level(2.999999), ("低", "🟢", "Low"))
        self.assertEqual(report.get_uv_level(3), ("中等", "🟡", "Moderate"))

    def test_generate_full_report_includes_uv_labels(self):
        report = WeatherReport()
        report.data = {
            "current": {
                "time": "2026-03-08T10:00",
                "temperature_2m": 22,
                "uv_index": 7,
            },
            "daily": {
                "time": ["2026-03-08", "2026-03-09"],
                "weather_code": [1, 1],
                "temperature_2m_max": [24, 25],
                "temperature_2m_min": [16, 17],
                "sunrise": ["2026-03-08T07:00", "2026-03-09T07:01"],
                "sunset": ["2026-03-08T19:00", "2026-03-09T19:01"],
                "uv_index_max": [8, 9],
            },
            "hourly": {
                "time": ["2026-03-08T10:00"],
                "weather_code": [1],
                "temperature_2m": [22],
            },
        }

        full_report = report.generate_full_report(days=2)

        self.assertIn("☀️ UV 指数：7.0 🟠 高", full_report)
        self.assertIn("☀️ UV 指数：9.0 🔴 很高", full_report)

    def test_get_aqi_level_classifies_boundary_values(self):
        report = WeatherReport()

        self.assertEqual(report.get_aqi_level(20), ("优秀", "🟢", "Excellent"))
        self.assertEqual(report.get_aqi_level(21), ("良好", "🟡", "Good"))
        self.assertEqual(report.get_aqi_level(101), ("危险", "⚫", "Hazardous"))
        self.assertEqual(report.get_aqi_level(-1), ("未知", "⚪", "Unknown"))

    def test_generate_current_conditions_includes_real_air_quality(self):
        report = WeatherReport()
        report.data = {
            "current": {
                "time": "2026-03-08T10:00",
                "weather_code": 3,
                "temperature_2m": 4.2,
                "apparent_temperature": 1.0,
                "relative_humidity_2m": 85,
                "wind_speed_10m": 15,
                "wind_direction_10m": 210,
                "wind_gusts_10m": 28,
                "cloud_cover": 100,
                "precipitation": 0.0,
                "visibility": 12000,
                "dew_point_2m": 2.0,
                "uv_index": 1.2,
                "pressure_msl": 1012,
                "is_day": 1,
            },
            "air_quality": {
                "current": {"european_aqi": 73, "pm2_5": 41.2, "pm10": 58.7},
                "current_units": {"pm2_5": "μg/m³", "pm10": "μg/m³"},
            },
        }

        current_report = report.generate_current_conditions()

        self.assertIn("位置：43.65°, -79.38°, Toronto", current_report)
        self.assertIn("空气质量：73 🔴 较差", current_report)
        self.assertIn("PM2.5 / PM10：41.2 / 58.7 μg/m³", current_report)

    def test_generate_warnings_uses_real_air_quality(self):
        report = WeatherReport()
        report.data = {
            "current": {
                "weather_code": 1,
                "wind_speed_10m": 12,
                "wind_gusts_10m": 18,
                "pressure_msl": 1018,
                "uv_index": 3.5,
                "visibility": 12000,
            },
            "daily": {
                "precipitation_probability_max": [15],
                "precipitation_sum": [0.0],
                "wind_speed_10m_max": [18],
                "wind_gusts_10m_max": [24],
                "uv_index_max": [4.0],
            },
            "air_quality": {
                "current": {"european_aqi": 88, "pm2_5": 52.4, "pm10": 70.0},
                "current_units": {"pm2_5": "μg/m³", "pm10": "μg/m³"},
            },
        }

        warnings = report.generate_warnings()
        recommendations = report.generate_recommendations()

        self.assertIn("空气污染预警", warnings)
        self.assertIn("AQI 达到88", warnings)
        self.assertIn("空气质量很差", recommendations)

    def test_generate_warnings_highlights_multiple_hazards(self):
        report = WeatherReport()
        report.data = {
            "current": {
                "weather_code": 95,
                "wind_speed_10m": 55,
                "wind_gusts_10m": 78,
                "pressure_msl": 988,
                "uv_index": 9.2,
                "visibility": 2500,
            },
            "daily": {
                "precipitation_probability_max": [92],
                "precipitation_sum": [28],
                "wind_speed_10m_max": [58],
                "wind_gusts_10m_max": [82],
                "uv_index_max": [10],
            },
            "air_quality": {
                "current": {"european_aqi": 92, "pm2_5": 56.0, "pm10": 82.0},
                "current_units": {"pm2_5": "μg/m³", "pm10": "μg/m³"},
            },
        }

        warnings = report.generate_warnings()

        self.assertIn("重点预警", warnings)
        self.assertIn("强对流预警", warnings)
        self.assertIn("大风预警", warnings)
        self.assertIn("低气压预警", warnings)
        self.assertIn("强 UV 预警", warnings)
        self.assertIn("空气污染预警", warnings)
        self.assertIn("强降水预警", warnings)

    def test_generate_warnings_shows_clear_message_when_safe(self):
        report = WeatherReport()
        report.data = {
            "current": {
                "weather_code": 1,
                "wind_speed_10m": 12,
                "wind_gusts_10m": 18,
                "pressure_msl": 1018,
                "uv_index": 3.5,
                "visibility": 12000,
            },
            "daily": {
                "precipitation_probability_max": [15],
                "precipitation_sum": [0.0],
                "wind_speed_10m_max": [18],
                "wind_gusts_10m_max": [24],
                "uv_index_max": [4.0],
            },
        }

        warnings = report.generate_warnings()

        self.assertIn("当前无显著气象预警", warnings)

    def test_generate_air_pollutant_breakdown_lists_available_pollutants(self):
        report = WeatherReport()
        report.data = {
            "air_quality": {
                "current": {
                    "pm2_5": 41.2,
                    "pm10": 58.7,
                    "nitrogen_dioxide": 102.4,
                    "ozone": 181.0,
                },
                "current_units": {
                    "pm2_5": "μg/m³",
                    "pm10": "μg/m³",
                    "nitrogen_dioxide": "μg/m³",
                    "ozone": "μg/m³",
                },
            }
        }

        breakdown = report.generate_air_pollutant_breakdown()

        self.assertIn("污染物分项", breakdown)
        self.assertIn("PM2.5", breakdown)
        self.assertIn("NO₂", breakdown)
        self.assertIn("O₃", breakdown)
        self.assertNotIn("SO₂", breakdown)

    def test_generate_sensitive_groups_advisory_handles_risk_and_safe_cases(self):
        report = WeatherReport()
        report.data = {
            "air_quality": {
                "current": {
                    "european_aqi": 105,
                    "pm2_5": 39.0,
                    "ozone": 185.0,
                    "nitrogen_dioxide": 110.0,
                }
            }
        }

        advisory = report.generate_sensitive_groups_advisory()

        self.assertIn("敏感人群提示", advisory)
        self.assertIn("老人、儿童、孕妇及心肺疾病患者", advisory)
        self.assertIn("PM2.5 偏高", advisory)
        self.assertIn("臭氧偏高", advisory)
        self.assertIn("二氧化氮偏高", advisory)

        safe_report = WeatherReport()
        safe_report.data = {
            "air_quality": {
                "current": {
                    "european_aqi": 25,
                    "pm2_5": 4.0,
                    "ozone": 60.0,
                    "nitrogen_dioxide": 12.0,
                }
            }
        }

        safe_advisory = safe_report.generate_sensitive_groups_advisory()

        self.assertIn("当前对敏感人群影响较低", safe_advisory)

    def test_generate_json_report_starts_with_metadata(self):
        report = WeatherReport()
        report.data = {
            "current": {
                "time": "2026-03-08T10:00",
                "weather_code": 1,
                "temperature_2m": 22,
                "apparent_temperature": 21,
                "relative_humidity_2m": 45,
                "wind_speed_10m": 12,
                "wind_direction_10m": 180,
                "wind_gusts_10m": 18,
                "cloud_cover": 10,
                "precipitation": 0.0,
                "visibility": 15000,
                "dew_point_2m": 8,
                "uv_index": 5.5,
                "pressure_msl": 1015,
                "is_day": 1,
            },
            "daily": {
                "time": ["2026-03-08"],
                "weather_code": [1],
                "temperature_2m_max": [24],
                "temperature_2m_min": [16],
                "sunrise": ["2026-03-08T07:00"],
                "sunset": ["2026-03-08T19:00"],
                "precipitation_probability_max": [10],
                "precipitation_sum": [0.0],
                "wind_speed_10m_max": [20],
                "uv_index_max": [7.0],
            },
            "hourly": {
                "time": ["2026-03-08T10:00"],
                "weather_code": [1],
                "temperature_2m": [22],
                "apparent_temperature": [21],
                "precipitation_probability": [0],
                "wind_speed_10m": [12],
            },
            "air_quality": {
                "current": {"european_aqi": 25, "pm2_5": 4.7, "pm10": 4.8},
                "current_units": {"pm2_5": "μg/m³", "pm10": "μg/m³"},
            },
        }

        payload = report.generate_json_report(days=1)

        self.assertEqual(list(payload.keys())[0], "metadata")
        self.assertEqual(payload["metadata"]["available_formats"], ["txt", "md", "json", "imsg"])
        self.assertEqual(payload["metadata"]["location"]["city_name"], "Toronto")
        self.assertEqual(payload["metadata"]["location"]["label"], "43.65, -79.38, Toronto")
        self.assertIn("critical_alerts", payload)
        self.assertIn("current_conditions", payload)
        self.assertEqual(payload["daily_forecast"], [])

    def test_generate_markdown_report_omits_daily_section_when_days_is_one(self):
        report = WeatherReport()
        report.data = {
            "current": {
                "time": "2026-03-08T10:00",
                "weather_code": 1,
                "temperature_2m": 22,
                "apparent_temperature": 21,
                "relative_humidity_2m": 45,
                "wind_speed_10m": 12,
                "visibility": 15000,
                "uv_index": 5.5,
                "pressure_msl": 1015,
                "is_day": 1,
            },
            "daily": {
                "time": ["2026-03-08"],
                "weather_code": [1],
                "temperature_2m_max": [24],
                "temperature_2m_min": [16],
                "sunrise": ["2026-03-08T07:00"],
                "sunset": ["2026-03-08T19:00"],
                "precipitation_probability_max": [10],
                "precipitation_sum": [0.0],
                "wind_speed_10m_max": [20],
                "uv_index_max": [7.0],
            },
            "hourly": {
                "time": ["2026-03-08T10:00"],
                "weather_code": [1],
                "temperature_2m": [22],
                "apparent_temperature": [21],
                "precipitation_probability": [0],
                "wind_speed_10m": [12],
            },
        }

        markdown = report.generate_markdown_report(days=1)

        self.assertIn("- 位置: 43.65, -79.38, Toronto", markdown)
        self.assertNotIn("## 每日预报", markdown)
        self.assertIn("## 24 小时预报", markdown)

    def test_generate_imsg_report_includes_city_name_with_coordinates(self):
        report = WeatherReport()
        report.data = {
            "current": {
                "time": "2026-03-08T10:00",
                "weather_code": 1,
                "temperature_2m": 22,
                "apparent_temperature": 21,
                "relative_humidity_2m": 45,
                "wind_speed_10m": 12,
                "visibility": 15000,
                "uv_index": 5.5,
                "pressure_msl": 1015,
                "is_day": 1,
            },
            "daily": {
                "time": ["2026-03-08"],
                "weather_code": [1],
                "temperature_2m_max": [24],
                "temperature_2m_min": [16],
                "sunrise": ["2026-03-08T07:00"],
                "sunset": ["2026-03-08T19:00"],
                "precipitation_probability_max": [10],
                "precipitation_sum": [0.0],
                "wind_speed_10m_max": [20],
                "uv_index_max": [7.0],
            },
            "hourly": {
                "time": ["2026-03-08T10:00"],
                "weather_code": [1],
                "temperature_2m": [22],
                "apparent_temperature": [21],
                "precipitation_probability": [0],
                "wind_speed_10m": [12],
            },
        }

        imsg = report.generate_imsg_report(days=1)

        self.assertIn("📍 43.65, -79.38, Toronto", imsg)

    def test_save_reports_supports_all_and_single_formats(self):
        report = WeatherReport()
        report.data = {
            "current": {
                "time": "2026-03-08T10:00",
                "weather_code": 1,
                "temperature_2m": 22,
                "apparent_temperature": 21,
                "relative_humidity_2m": 45,
                "wind_speed_10m": 12,
                "wind_direction_10m": 180,
                "wind_gusts_10m": 18,
                "cloud_cover": 10,
                "precipitation": 0.0,
                "visibility": 15000,
                "dew_point_2m": 8,
                "uv_index": 5.5,
                "pressure_msl": 1015,
                "is_day": 1,
            },
            "daily": {
                "time": ["2026-03-08"],
                "weather_code": [1],
                "temperature_2m_max": [24],
                "temperature_2m_min": [16],
                "sunrise": ["2026-03-08T07:00"],
                "sunset": ["2026-03-08T19:00"],
                "precipitation_probability_max": [10],
                "precipitation_sum": [0.0],
                "wind_speed_10m_max": [20],
                "uv_index_max": [7.0],
            },
            "hourly": {
                "time": ["2026-03-08T10:00"],
                "weather_code": [1],
                "temperature_2m": [22],
                "apparent_temperature": [21],
                "precipitation_probability": [0],
                "wind_speed_10m": [12],
            },
            "air_quality": {
                "current": {"european_aqi": 25, "pm2_5": 4.7, "pm10": 4.8},
                "current_units": {"pm2_5": "μg/m³", "pm10": "μg/m³"},
            },
        }

        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir) / "weather_report"
            written_all = report.save_reports(str(base), report_format="all", days=1)
            self.assertTrue((Path(tmpdir) / "weather_report.txt").exists())
            self.assertTrue((Path(tmpdir) / "weather_report.md").exists())
            self.assertTrue((Path(tmpdir) / "weather_report.json").exists())
            self.assertTrue((Path(tmpdir) / "weather_report.imsg").exists())
            self.assertEqual(set(written_all.keys()), {"txt", "md", "json", "imsg"})

            json_payload = json.loads((Path(tmpdir) / "weather_report.json").read_text(encoding="utf-8"))
            self.assertEqual(list(json_payload.keys())[0], "metadata")

            md_base = Path(tmpdir) / "weather_only_md"
            written_md = report.save_reports(str(md_base), report_format="md", days=1)
            self.assertEqual(set(written_md.keys()), {"md"})
            self.assertTrue((Path(tmpdir) / "weather_only_md.md").exists())
            self.assertFalse((Path(tmpdir) / "weather_only_md.txt").exists())
            self.assertFalse((Path(tmpdir) / "weather_only_md.json").exists())

    def test_generate_full_report_box_lines_use_spaces_without_trailing_right_border(self):
        report = WeatherReport()
        report.data = {
            "current": {
                "time": "2026-03-08T10:00",
                "weather_code": 3,
                "temperature_2m": 4.2,
                "apparent_temperature": 1.0,
                "relative_humidity_2m": 85,
                "wind_speed_10m": 15,
                "wind_direction_10m": 210,
                "wind_gusts_10m": 28,
                "cloud_cover": 100,
                "precipitation": 0.0,
                "visibility": 12000,
                "dew_point_2m": 2.0,
                "uv_index": 1.2,
                "pressure_msl": 1012,
                "is_day": 1,
            },
            "daily": {
                "time": ["2026-03-08"],
                "weather_code": [3],
                "temperature_2m_max": [10],
                "temperature_2m_min": [2],
                "sunrise": ["2026-03-08T07:00"],
                "sunset": ["2026-03-08T19:00"],
            },
            "hourly": {
                "time": ["2026-03-08T10:00"],
                "weather_code": [3],
                "temperature_2m": [4],
            },
        }

        full_report = report.generate_full_report(days=1)
        box_content_lines = [line for line in full_report.splitlines() if line.startswith("║")]

        self.assertTrue(box_content_lines)
        self.assertNotIn("\t", full_report)
        self.assertTrue(all(not line.endswith("║") for line in box_content_lines))

    def test_generate_warnings_keeps_separator_content_and_bottom_on_separate_lines(self):
        report = WeatherReport()
        report.data = {
            "current": {
                "weather_code": 1,
                "wind_speed_10m": 12,
                "wind_gusts_10m": 18,
                "pressure_msl": 1018,
                "uv_index": 3.5,
                "visibility": 12000,
            },
            "daily": {
                "precipitation_probability_max": [15],
                "precipitation_sum": [0.0],
                "wind_speed_10m_max": [18],
                "wind_gusts_10m_max": [24],
                "uv_index_max": [4.0],
            },
        }

        warnings = report.generate_warnings()
        lines = warnings.splitlines()
        header_index = lines.index("╠══════════════════════════════════════════════════════════╣")

        self.assertEqual(lines[header_index + 1], "║  ✅ 当前无显著气象预警，请继续关注天气变化。             ")
        self.assertEqual(lines[header_index + 2], "╚══════════════════════════════════════════════════════════╝")

    @patch("weather_forecast_comprehensive.requests.get")
    def test_resolve_location_prefers_most_popular_match(self, mock_get):
        mock_get.return_value = MockResponse(
            {
                "results": [
                    {
                        "name": "Springfield",
                        "country": "United States",
                        "country_code": "US",
                        "latitude": 39.78,
                        "longitude": -89.64,
                        "timezone": "America/Chicago",
                        "population": 114394,
                        "feature_code": "PPLA",
                    },
                    {
                        "name": "Springfield",
                        "country": "United States",
                        "country_code": "US",
                        "latitude": 42.10,
                        "longitude": -72.59,
                        "timezone": "America/New_York",
                        "population": 155929,
                        "feature_code": "PPLA",
                    },
                ]
            }
        )
        report = WeatherReport()

        best_match = report.resolve_location("Springfield")

        self.assertEqual(best_match["latitude"], 42.10)
        self.assertEqual(report.lat, 42.10)
        self.assertEqual(report.lon, -72.59)
        self.assertEqual(report.city_name, "Springfield")
        self.assertEqual(report.timezone, "America/New_York")

    @patch("weather_forecast_comprehensive.requests.get")
    def test_resolve_location_filters_by_country_name_or_code(self, mock_get):
        mock_get.return_value = MockResponse(
            {
                "results": [
                    {
                        "name": "London",
                        "country": "United Kingdom",
                        "country_code": "GB",
                        "latitude": 51.51,
                        "longitude": -0.13,
                        "timezone": "Europe/London",
                        "population": 8961989,
                        "feature_code": "PPLC",
                    },
                    {
                        "name": "London",
                        "country": "Canada",
                        "country_code": "CA",
                        "latitude": 42.98,
                        "longitude": -81.25,
                        "timezone": "America/Toronto",
                        "population": 422324,
                        "feature_code": "PPLA2",
                    },
                ]
            }
        )
        report = WeatherReport()

        best_match = report.resolve_location("London", "CA")

        self.assertEqual(best_match["country_code"], "CA")
        self.assertEqual(report.country_name, "Canada")
        self.assertEqual(report.timezone, "America/Toronto")

    @patch.object(sys, "argv", ["weather_forecast_comprehensive.py", "--city", "London", "--country", "CA", "--days", "1", "--quiet"])
    @patch("weather_forecast_comprehensive.requests.get")
    def test_main_supports_city_and_country_args(self, mock_get):
        geocode_payload = {
            "results": [
                {
                    "name": "London",
                    "country": "Canada",
                    "country_code": "CA",
                    "latitude": 42.98,
                    "longitude": -81.25,
                    "timezone": "America/Toronto",
                    "population": 422324,
                    "feature_code": "PPLA2",
                }
            ]
        }
        forecast_payload = {
            "timezone": "America/Toronto",
            "current": {"time": "2026-03-08T10:00"},
            "hourly": {"time": ["2026-03-08T10:00"]},
            "daily": {"time": ["2026-03-08"]},
        }
        air_quality_payload = {
            "current": {"time": "2026-03-08T10:00", "european_aqi": 20},
            "current_units": {"european_aqi": ""},
        }
        mock_get.side_effect = [
            MockResponse(geocode_payload),
            MockResponse(forecast_payload),
            MockResponse(air_quality_payload),
        ]

        weather_module.main()

        geocode_call = mock_get.call_args_list[0]
        forecast_call = mock_get.call_args_list[1]
        self.assertEqual(geocode_call.kwargs["params"]["name"], "London")
        self.assertEqual(forecast_call.kwargs["params"]["latitude"], 42.98)
        self.assertEqual(forecast_call.kwargs["params"]["longitude"], -81.25)
        self.assertEqual(forecast_call.kwargs["params"]["timezone"], "America/Toronto")


if __name__ == "__main__":
    unittest.main()
