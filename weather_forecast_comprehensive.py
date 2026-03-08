#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
 Comprehensive Single-Day Weather Forecast Report
 Using Open-Meteo API (https://open-meteo.com/en/docs)
 
 Features:
 - Current weather conditions
 - Daily forecast (7 days)
 - Hourly forecast (24 hours)
 - Weather alerts and recommendations
 - Multiple output formats (text, markdown, JSON)
 - Real-time air quality summary

 Author: 妞妞 ai
 Created: 2026-03-08
"""

import requests
import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List
import sys
import unicodedata

# Configuration
DEFAULT_LAT = 43.65  # Toronto
DEFAULT_LON = -79.38
TIMEZONE = "America/Toronto"
TXT_BOX_INNER_WIDTH = 58


def safe_print(message: str) -> None:
    """Print text safely on terminals that cannot encode emoji or other Unicode chars."""
    try:
        print(message)
    except UnicodeEncodeError:
        encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
        text = f"{message}\n"
        if hasattr(sys.stdout, "buffer"):
            sys.stdout.buffer.write(text.encode(encoding, errors="replace"))
            sys.stdout.buffer.flush()
        else:
            sys.stdout.write(text.encode(encoding, errors="replace").decode(encoding))

# Weather code descriptions (WMO codes)
WEATHER_CODES = {
    0: ("晴朗", "☀️", "Clear sky"),
    1: ("大部晴朗", "🌤️", "Mainly clear"),
    2: ("晴间多云", "⛅", "Partly cloudy"),
    3: ("多云", "☁️", "Overcast"),
    45: ("有雾", "🌫️", "Fog"),
    48: ("雾凇", "🌫️", "Depositing rime fog"),
    51: ("毛毛雨", "🌧️", "Light drizzle"),
    53: ("中毛毛雨", "🌧️", "Moderate drizzle"),
    55: ("大毛毛雨", "🌧️", "Dense drizzle"),
    61: ("小雨", "☔", "Slight rain"),
    63: ("中雨", "☔", "Moderate rain"),
    65: ("大雨", "☔", "Heavy rain"),
    71: ("小雪", "❄️", "Slight snow fall"),
    73: ("中雪", "❄️", "Moderate snow fall"),
    75: ("大雪", "❄️", "Heavy snow fall"),
    77: ("雪粒", "❄️", "Snow grains"),
    80: ("小阵雨", "🌦️", "Slight rain showers"),
    81: ("中阵雨", "🌦️", "Moderate rain showers"),
    82: ("大阵雨", "⛈️", "Violent rain showers"),
    85: ("小阵雪", "❄️", "Slight snow showers"),
    86: ("大阵雪", "❄️", "Heavy snow showers"),
    95: ("雷暴", "⛈️", "Thunderstorm"),
    96: ("雷暴伴小冰雹", "⛈️", "Thunderstorm with slight hail"),
    99: ("雷暴伴大冰雹", "⛈️", "Thunderstorm with heavy hail"),
}

# Air quality index descriptions
AQI_LEVELS = (
    (21, ("优秀", "🟢", "Excellent")),
    (41, ("良好", "🟡", "Good")),
    (61, ("中等", "🟠", "Moderate")),
    (81, ("较差", "🔴", "Poor")),
    (101, ("很差", "🟣", "Very Poor")),
    (float("inf"), ("危险", "⚫", "Hazardous")),
)

UV_LEVELS = (
    (3, ("低", "🟢", "Low")),
    (6, ("中等", "🟡", "Moderate")),
    (8, ("高", "🟠", "High")),
    (11, ("很高", "🔴", "Very High")),
    (float("inf"), ("极高", "🟣", "Extreme")),
)

POLLUTANT_DISPLAY = (
    ("pm2_5", "PM2.5", "😷"),
    ("pm10", "PM10", "🌫️"),
    ("nitrogen_dioxide", "NO₂", "🚗"),
    ("ozone", "O₃", "☀️"),
    ("sulphur_dioxide", "SO₂", "🏭"),
    ("carbon_monoxide", "CO", "🔥"),
)


class WeatherReport:
    """Comprehensive weather forecast report generator."""
    
    def __init__(self, lat: float = DEFAULT_LAT, lon: float = DEFAULT_LON):
        self.lat = lat
        self.lon = lon
        self.base_url = "https://api.open-meteo.com/v1/forecast"
        self.air_quality_url = "https://air-quality-api.open-meteo.com/v1/air-quality"
        self.data = None

    @staticmethod
    def _parse_timestamp(timestamp: str) -> datetime:
        """Parse ISO timestamp strings returned by the API."""
        return datetime.fromisoformat(timestamp.replace("Z", "+00:00"))

    def _validate_request_args(self, days: int) -> int:
        """Validate request arguments before calling the API."""
        if not -90 <= self.lat <= 90:
            raise ValueError("Latitude must be between -90 and 90")
        if not -180 <= self.lon <= 180:
            raise ValueError("Longitude must be between -180 and 180")
        if not 1 <= days <= 16:
            raise ValueError("Forecast days must be between 1 and 16")
        return days

    def _get_hourly_start_index(self) -> int:
        """Find the first hourly forecast row that matches the API current time."""
        if not self.data:
            return 0

        hourly_times = self.data.get("hourly", {}).get("time", [])
        current_time = self.data.get("current", {}).get("time")

        if not hourly_times or not current_time:
            return 0

        if current_time in hourly_times:
            return hourly_times.index(current_time)

        current_dt = self._parse_timestamp(current_time)
        for index, hourly_time in enumerate(hourly_times):
            if self._parse_timestamp(hourly_time) >= current_dt:
                return index
        return 0

    def _fetch_air_quality_data(self) -> Dict:
        """Fetch current air-quality data from Open-Meteo."""
        params = {
            "latitude": self.lat,
            "longitude": self.lon,
            "current": "european_aqi,pm2_5,pm10,carbon_monoxide,nitrogen_dioxide,ozone,sulphur_dioxide",
            "timezone": TIMEZONE,
        }
        try:
            response = requests.get(self.air_quality_url, params=params, timeout=20)
            response.raise_for_status()
            return response.json()
        except requests.exceptions.RequestException as e:
            safe_print(f"⚠️ Air quality data unavailable: {e}")
            return {}

    def _get_air_quality_current(self) -> Dict:
        """Return current air-quality data if available."""
        if not self.data:
            return {}
        return self.data.get("air_quality", {}).get("current", {})

    def _get_air_quality_units(self) -> Dict:
        """Return air-quality units if available."""
        if not self.data:
            return {}
        return self.data.get("air_quality", {}).get("current_units", {})

    def _iter_available_pollutants(self):
        """Yield available pollutant display rows."""
        air_quality = self._get_air_quality_current()
        units = self._get_air_quality_units()
        for key, label, emoji in POLLUTANT_DISPLAY:
            value = air_quality.get(key)
            if self._is_number(value):
                unit = units.get(key, "")
                yield key, label, emoji, value, unit

    def fetch_data(self, days: int = 7) -> Dict:
        """
        Fetch comprehensive weather data from Open-Meteo API.
        
        Parameters:
            days: Number of forecast days (1-16)
        """
        days = self._validate_request_args(days)

        # Current weather parameters
        current_params = (
            "temperature_2m,relative_humidity_2m,apparent_temperature,"
            "weather_code,wind_speed_10m,wind_direction_10m,wind_gusts_10m,"
            "pressure_msl,precipitation,cloud_cover,visibility,"
            "dew_point_2m,uv_index,is_day"
        )
        
        # Hourly parameters
        hourly_params = (
            "temperature_2m,relative_humidity_2m,apparent_temperature,"
            "weather_code,precipitation_probability,precipitation,rain,showers,snowfall,"
            "wind_speed_10m,wind_direction_10m,wind_gusts_10m,"
            "pressure_msl,cloud_cover,visibility,uv_index,"
            "evapotranspiration,et0_fao_evapotranspiration,vapour_pressure_deficit,"
            "dew_point_2m,soil_temperature_0cm,soil_moisture_0_to_1cm"
        )
        
        # Daily parameters
        daily_params = (
            "temperature_2m_max,temperature_2m_min,apparent_temperature_max,apparent_temperature_min,"
            "sunrise,sunset,daylight_duration,sunshine_duration,"
            "uv_index_max,precipitation_sum,precipitation_hours,weather_code,"
            "rain_sum,showers_sum,snowfall_sum,precipitation_probability_max,"
            "wind_speed_10m_max,wind_gusts_10m_max,wind_direction_10m_dominant,"
            "shortwave_radiation_sum,et0_fao_evapotranspiration"
        )
        
        params = {
            "latitude": self.lat,
            "longitude": self.lon,
            "current": current_params,
            "hourly": hourly_params,
            "daily": daily_params,
            "timezone": TIMEZONE,
            "forecast_days": days,
            "wind_speed_unit": "kmh",
            "precipitation_unit": "mm",
            "temperature_unit": "celsius"
        }
        
        try:
            response = requests.get(self.base_url, params=params, timeout=30)
            response.raise_for_status()
            self.data = response.json()
            air_quality_data = self._fetch_air_quality_data()
            if air_quality_data:
                self.data["air_quality"] = air_quality_data
            return self.data
        except requests.exceptions.RequestException as e:
            safe_print(f"❌ Error fetching weather data: {e}")
            if getattr(e, "response", None) is not None and e.response.text:
                safe_print(f"🔎 API response: {e.response.text}")
            sys.exit(1)
    
    def get_weather_description(self, code: int) -> tuple:
        """Get weather description from WMO code."""
        return WEATHER_CODES.get(code, ("未知", "❓", "Unknown"))
    
    def get_aqi_level(self, aqi: int) -> tuple:
        """Get air quality level description."""
        if not self._is_number(aqi) or aqi < 0:
            return ("未知", "⚪", "Unknown")
        for upper_bound, level in AQI_LEVELS:
            if aqi < upper_bound:
                return level
        return ("未知", "⚪", "Unknown")

    def get_uv_level(self, uv_index: float) -> tuple:
        """Get UV index level description."""
        if not self._is_number(uv_index):
            return ("未知", "⚪", "Unknown")
        for upper_bound, level in UV_LEVELS:
            if uv_index < upper_bound:
                return level
        return ("未知", "⚪", "Unknown")

    @staticmethod
    def _is_number(value) -> bool:
        """Return True when value is a numeric type usable in comparisons/formatting."""
        return isinstance(value, (int, float)) and not isinstance(value, bool)

    @staticmethod
    def _format_value(value, fmt_spec: str = "", fallback: str = "N/A") -> str:
        """Format values safely for report output."""
        if value is None:
            return fallback
        if fmt_spec and WeatherReport._is_number(value):
            return format(value, fmt_spec)
        return str(value)

    @staticmethod
    def _get_series_value(section: Dict, key: str, index: int, default=None):
        """Safely read an indexed list item from an API section."""
        values = section.get(key)
        if isinstance(values, (list, tuple)) and 0 <= index < len(values):
            return values[index]
        return default

    @staticmethod
    def _format_time_label(timestamp: str, output_format: str = "%Y-%m-%d %H:%M:%S", fallback: str = "未知时间") -> str:
        """Format an API timestamp safely for display."""
        if not timestamp:
            return fallback
        try:
            return WeatherReport._parse_timestamp(timestamp).strftime(output_format)
        except ValueError:
            return str(timestamp)

    @staticmethod
    def _extract_clock_time(timestamp: str, fallback: str = "N/A") -> str:
        """Extract HH:MM from an ISO timestamp safely."""
        if not isinstance(timestamp, str) or not timestamp:
            return fallback
        if "T" in timestamp:
            return timestamp.split("T", 1)[1][:5]
        if len(timestamp) >= 5:
            return timestamp[-5:]
        return timestamp

    def _format_uv_value(self, uv_index, fmt_spec: str = ".1f") -> str:
        """Format UV index values with a risk label."""
        if not self._is_number(uv_index):
            return "N/A ⚪ 未知"
        uv_level, uv_emoji, _ = self.get_uv_level(uv_index)
        return f"{self._format_value(uv_index, fmt_spec)} {uv_emoji} {uv_level}"

    @staticmethod
    def _char_display_width(char: str) -> int:
        """Estimate monospace display width for text report alignment."""
        if char in {"\u200d", "\ufe0e", "\ufe0f"}:
            return 0
        if unicodedata.combining(char):
            return 0
        if unicodedata.category(char).startswith("C"):
            return 0
        if unicodedata.east_asian_width(char) in {"W", "F"}:
            return 2
        if unicodedata.category(char) == "So" and ord(char) >= 0x2600:
            return 2
        return 1

    @classmethod
    def _display_width(cls, text: str) -> int:
        """Return approximate monospace display width using spaces only."""
        return sum(cls._char_display_width(char) for char in text.expandtabs(4))

    @classmethod
    def _wrap_text_to_display_width(cls, text: str, width: int) -> List[str]:
        """Wrap text by approximate display width without using tabs."""
        normalized = text.expandtabs(4)
        if width <= 0:
            return [normalized]

        lines = []
        current_chars = []
        current_width = 0

        for char in normalized:
            if char == "\n":
                lines.append("".join(current_chars).rstrip())
                current_chars = []
                current_width = 0
                continue

            char_width = cls._char_display_width(char)
            if current_chars and current_width + char_width > width:
                lines.append("".join(current_chars).rstrip())
                current_chars = []
                current_width = 0
                if char == " ":
                    continue

            current_chars.append(char)
            current_width += char_width

        if current_chars or not lines:
            lines.append("".join(current_chars).rstrip())

        return lines

    @classmethod
    def _pad_text_to_display_width(cls, text: str, width: int, align: str = "left") -> str:
        """Pad text to a fixed display width using spaces only."""
        normalized = text.expandtabs(4)
        pad = max(width - cls._display_width(normalized), 0)

        if align == "center":
            left_pad = pad // 2
            right_pad = pad - left_pad
            return f"{' ' * left_pad}{normalized}{' ' * right_pad}"
        if align == "right":
            return f"{' ' * pad}{normalized}"
        return f"{normalized}{' ' * pad}"

    @classmethod
    def _box_top(cls) -> str:
        return f"╔{'═' * TXT_BOX_INNER_WIDTH}╗"

    @classmethod
    def _box_header_separator(cls) -> str:
        return f"╠{'═' * TXT_BOX_INNER_WIDTH}╣"

    @classmethod
    def _box_row_separator(cls) -> str:
        return f"╟{'─' * TXT_BOX_INNER_WIDTH}╢"

    @classmethod
    def _box_bottom(cls) -> str:
        return f"╚{'═' * TXT_BOX_INNER_WIDTH}╝"

    @classmethod
    def _box_line(cls, text: str = "", align: str = "left") -> str:
        """Render a fixed-width text line with a left border and space padding only."""
        return f"║{cls._pad_text_to_display_width(text, TXT_BOX_INNER_WIDTH, align)}"

    @classmethod
    def _box_paragraph(cls, text: str, prefix: str = "  ") -> List[str]:
        """Wrap paragraph content for a box while keeping a consistent left prefix."""
        available_width = max(TXT_BOX_INNER_WIDTH - cls._display_width(prefix), 1)
        wrapped_lines = cls._wrap_text_to_display_width(text, available_width)
        return [f"{prefix}{line}" for line in wrapped_lines]

    def _render_box(self, title: str, body_lines: List[str], row_separators: List[int] | None = None) -> str:
        """Render a full text report box with optional row separators."""
        separators = set(row_separators or [])
        lines = [self._box_top(), self._box_line(title, align="center"), self._box_header_separator()]

        for index, line in enumerate(body_lines):
            if index in separators:
                lines.append(self._box_row_separator())
            wrapped_lines = self._wrap_text_to_display_width(line, TXT_BOX_INNER_WIDTH)
            for wrapped_line in wrapped_lines:
                lines.append(self._box_line(wrapped_line))

        lines.append(self._box_bottom())
        return "\n" + "\n".join(lines) + "\n"

    def generate_current_conditions(self) -> str:
        """Generate current weather conditions report."""
        current = self._build_current_conditions_data()
        if not current:
            return "❌ No current weather data available"

        air_quality = current.get("air_quality", {})
        pm2_5 = air_quality.get("pm2_5")
        pm10 = air_quality.get("pm10")
        pm_unit = self._get_air_quality_units().get("pm2_5") or self._get_air_quality_units().get("pm10") or "μg/m³"

        return self._render_box(
            "🌡️ 当前天气状况 (Current Conditions)",
            [
                f"  📍 位置：{self.lat:.2f}°, {self.lon:.2f}°",
                f"  🕐 时间：{self._format_time_label(current.get('time'))} {TIMEZONE}",
                f"  {current.get('weather_emoji', '❓')} 天气：{current.get('weather', '未知')} (代码：{self._format_value(current.get('weather_code'))})",
                f"  🌡️ 温度：{self._format_value(current.get('temperature_c'), '.1f')}°C",
                f"  🤔 体感温度：{self._format_value(current.get('apparent_temperature_c'), '.1f')}°C",
                f"  💧 相对湿度：{self._format_value(current.get('relative_humidity_percent'))}%",
                f"  💨 风速：{self._format_value(current.get('wind_speed_kmh'))} km/h",
                f"  🌬️ 风向：{self._format_value(current.get('wind_direction_degrees'))}°",
                f"  💨 阵风：{self._format_value(current.get('wind_gusts_kmh'))} km/h",
                f"  ☁️ 云量：{self._format_value(current.get('cloud_cover_percent'))}%",
                f"  🌧️ 降水：{self._format_value(current.get('precipitation_mm'))} mm",
                f"  👁️ 能见度：{self._format_value(current.get('visibility_m'))} m",
                f"  😷 空气质量：{self._format_value(air_quality.get('european_aqi'), '.0f')} {air_quality.get('aqi_emoji', '⚪')} {air_quality.get('aqi_level', '未知')}",
                f"  🧪 PM2.5 / PM10：{self._format_value(pm2_5, '.1f')} / {self._format_value(pm10, '.1f')} {pm_unit}",
                f"  🔽 露点：{self._format_value(current.get('dew_point_c'), '.1f')}°C",
                f"  ☀️ UV 指数：{self._format_uv_value(current.get('uv_index'))}",
                f"  🎯 气压：{self._format_value(current.get('pressure_hpa'))} hPa",
                f"  {'☀️ 白天' if current.get('is_day') == 1 else '🌙 夜晚' if current.get('is_day') == 0 else '🕒 昼夜未知'}",
            ],
            row_separators=[2],
        )

    def generate_daily_forecast(self, days: int = 7) -> str:
        """Generate daily forecast report."""
        rows = self._build_daily_forecast_data(days)
        if not rows:
            return "❌ No daily forecast data available"

        body_lines = []
        row_separators = []
        for row in rows:
            row_separators.append(len(body_lines))
            body_lines.extend([
                f"  📆 {row['date']} ({str(row['weekday'])[:3]})",
                f"  {row['weather_emoji']} {row['weather']}",
                f"  🌡️ {self._format_value(row.get('temperature_min_c'), '.0f')}°C ~ {self._format_value(row.get('temperature_max_c'), '.0f')}°C {row.get('comfort', '数据不足')}",
                f"  💧 降水：{self._format_value(row.get('precipitation_mm'), '.1f')}mm ({self._format_value(row.get('precipitation_probability_percent'))}%)",
                f"  ☀️ 日出：{self._extract_clock_time(row.get('sunrise'))} | 日落：{self._extract_clock_time(row.get('sunset'))}",
                f"  💨 最大风速：{self._format_value(row.get('wind_speed_max_kmh'))} km/h",
                f"  ☀️ UV 指数：{self._format_uv_value(row.get('uv_index_max'))}",
            ])

        return self._render_box(
            f"📅 {days} 天天气预报 ({days}-Day Forecast)",
            body_lines,
            row_separators=row_separators,
        )

    def generate_hourly_forecast(self, hours: int = 24) -> str:
        """Generate hourly forecast for next 24 hours."""
        rows = self._build_hourly_forecast_data(hours)
        if not rows:
            return "❌ No hourly forecast data available"

        body_lines = ["  时间      温度   体感   降水%   风速   天气"]
        row_separators = [1]
        for row in rows:
            body_lines.append(
                f"  {row['clock_time']}   {self._format_value(row.get('temperature_c'), '5.0f'):>5}°  "
                f"{self._format_value(row.get('apparent_temperature_c'), '5.0f'):>5}°  "
                f"{self._format_value(row.get('precipitation_probability_percent'), '5.0f'):>5}%  "
                f"{self._format_value(row.get('wind_speed_kmh'), '5.0f'):>5}  "
                f"{row.get('weather_emoji', '❓')} {str(row.get('weather', '未知'))[:4]:<4}"
            )

        return self._render_box(
            "⏰ 24 小时预报 (24-Hour Forecast)",
            body_lines,
            row_separators=row_separators,
        )

    def _build_report_metadata(self, days: int, hours: int = 24) -> Dict[str, Any]:
        """Build metadata for structured report outputs."""
        return {
            "title": "Comprehensive Weather Forecast Report",
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            "timezone": TIMEZONE,
            "location": {
                "latitude": self.lat,
                "longitude": self.lon,
            },
            "forecast_days": days,
            "forecast_hours": hours,
            "available_formats": ["txt", "md", "json"],
            "data_sources": [
                "Open-Meteo Forecast API",
                "Open-Meteo Air Quality API",
            ],
            "sections": [
                "metadata",
                "critical_alerts",
                "current_conditions",
                "air_pollutant_breakdown",
                "sensitive_groups_advice",
                "daily_forecast",
                "hourly_forecast",
                "recommendations",
            ],
        }

    def _build_current_conditions_data(self) -> Dict[str, Any]:
        """Build structured current conditions data."""
        if not self.data or "current" not in self.data:
            return {}

        current = self.data["current"]
        air_quality = self._get_air_quality_current()
        weather_code = current.get("weather_code")
        weather_desc, weather_emoji, _ = self.get_weather_description(weather_code)
        aqi = air_quality.get("european_aqi")
        aqi_desc, aqi_emoji, _ = self.get_aqi_level(aqi) if self._is_number(aqi) else ("未知", "⚪", "Unknown")

        return {
            "time": current.get("time"),
            "weather_code": weather_code,
            "weather": weather_desc,
            "weather_emoji": weather_emoji,
            "temperature_c": current.get("temperature_2m"),
            "apparent_temperature_c": current.get("apparent_temperature"),
            "relative_humidity_percent": current.get("relative_humidity_2m"),
            "wind_speed_kmh": current.get("wind_speed_10m"),
            "wind_direction_degrees": current.get("wind_direction_10m"),
            "wind_gusts_kmh": current.get("wind_gusts_10m"),
            "cloud_cover_percent": current.get("cloud_cover"),
            "precipitation_mm": current.get("precipitation"),
            "visibility_m": current.get("visibility"),
            "dew_point_c": current.get("dew_point_2m"),
            "uv_index": current.get("uv_index"),
            "pressure_hpa": current.get("pressure_msl"),
            "is_day": current.get("is_day"),
            "air_quality": {
                "european_aqi": aqi,
                "aqi_level": aqi_desc,
                "aqi_emoji": aqi_emoji,
                "pm2_5": air_quality.get("pm2_5"),
                "pm10": air_quality.get("pm10"),
            },
        }

    def _build_warning_items(self) -> List[str]:
        """Build warning items for reuse across output formats."""
        if not self.data:
            return []

        current = self.data.get("current", {})
        daily = self.data.get("daily", {})
        air_quality = self._get_air_quality_current()
        warnings = []

        weather_code = current.get("weather_code")
        if weather_code in {95, 96, 99}:
            warnings.append("⛈️ 强对流预警：当前存在雷暴/冰雹风险，尽量避免外出")
        elif weather_code in {65, 75, 82, 86}:
            warnings.append("🌧️ 恶劣天气预警：当前降水或降雪较强，注意道路湿滑")

        wind_speed = current.get("wind_speed_10m")
        wind_gusts = current.get("wind_gusts_10m")
        daily_wind_max = self._get_series_value(daily, "wind_speed_10m_max", 0)
        daily_gust_max = self._get_series_value(daily, "wind_gusts_10m_max", 0)
        if any(
            self._is_number(value) and value >= threshold
            for value, threshold in (
                (wind_speed, 50),
                (wind_gusts, 70),
                (daily_wind_max, 55),
                (daily_gust_max, 75),
            )
        ):
            warnings.append("💨 大风预警：风力较强，注意高空坠物并减少户外停留")

        pressure = current.get("pressure_msl")
        if self._is_number(pressure) and pressure <= 1000:
            pressure_level = "强" if pressure <= 990 else "中"
            warnings.append(f"🌀 低气压预警：当前为{pressure_level}低压形势，天气可能快速变化")

        uv_current = current.get("uv_index")
        uv_daily_max = self._get_series_value(daily, "uv_index_max", 0)
        uv_peak = uv_current if self._is_number(uv_current) else uv_daily_max
        if self._is_number(uv_peak) and uv_peak >= 8:
            uv_desc, uv_emoji, _ = self.get_uv_level(uv_peak)
            warnings.append(
                f"☀️ 强 UV 预警：紫外线达到{self._format_value(uv_peak, '.1f')} {uv_emoji} {uv_desc}，务必做好防晒"
            )

        aqi = air_quality.get("european_aqi")
        pm2_5 = air_quality.get("pm2_5")
        if self._is_number(aqi) and aqi >= 61:
            aqi_desc, aqi_emoji, _ = self.get_aqi_level(aqi)
            warnings.append(
                f"😷 空气污染预警：AQI 达到{self._format_value(aqi, '.0f')} {aqi_emoji} {aqi_desc}，建议减少户外活动"
            )
        elif self._is_number(pm2_5) and pm2_5 >= 75:
            warnings.append(
                f"😷 颗粒物预警：PM2.5 达到{self._format_value(pm2_5, '.1f')} μg/m³，建议佩戴口罩"
            )

        visibility = current.get("visibility")
        if self._is_number(visibility) and visibility < 1000:
            warnings.append("🌫️ 低能见度预警：能见度极低，谨慎驾驶并注意交通安全")

        precip_prob = self._get_series_value(daily, "precipitation_probability_max", 0)
        precip_sum = self._get_series_value(daily, "precipitation_sum", 0)
        if (
            self._is_number(precip_prob)
            and self._is_number(precip_sum)
            and precip_prob >= 85
            and precip_sum >= 20
        ):
            warnings.append("☔ 强降水预警：今日降水概率和总量都较高，请提前做好出行安排")

        return warnings

    def _build_pollutant_rows(self) -> List[Dict[str, Any]]:
        """Build structured pollutant rows."""
        rows = []
        for key, label, emoji, value, unit in self._iter_available_pollutants():
            rows.append({
                "key": key,
                "label": label,
                "emoji": emoji,
                "value": value,
                "unit": unit,
            })
        return rows

    def _build_sensitive_groups_items(self) -> List[str]:
        """Build sensitive-groups advisory items."""
        air_quality = self._get_air_quality_current()
        aqi = air_quality.get("european_aqi")
        pm2_5 = air_quality.get("pm2_5")
        ozone = air_quality.get("ozone")
        no2 = air_quality.get("nitrogen_dioxide")

        advisory_items = []

        if self._is_number(aqi):
            if aqi >= 101:
                advisory_items.append("👶 老人、儿童、孕妇及心肺疾病患者尽量留在室内，避免运动")
            elif aqi >= 81:
                advisory_items.append("😷 敏感人群减少外出，必要时佩戴口罩并缩短户外停留时间")
            elif aqi >= 61:
                advisory_items.append("🏥 呼吸道敏感人群外出前留意症状变化，避免高强度活动")

        if self._is_number(pm2_5) and pm2_5 >= 35:
            advisory_items.append("🫁 PM2.5 偏高，哮喘和慢阻肺人群应随身携带常用药物")
        if self._is_number(ozone) and ozone >= 180:
            advisory_items.append("☀️ 臭氧偏高，儿童和户外工作者应避开午后长时间曝晒与运动")
        if self._is_number(no2) and no2 >= 100:
            advisory_items.append("🚗 二氧化氮偏高，靠近主干道活动的人群请减少暴露时间")

        return list(dict.fromkeys(advisory_items))

    def _build_daily_forecast_data(self, days: int = 7) -> List[Dict[str, Any]]:
        """Build structured daily forecast data."""
        if not self.data or "daily" not in self.data:
            return []

        daily = self.data["daily"]
        time_entries = daily.get("time") if isinstance(daily.get("time"), list) else []
        if not time_entries:
            return []

        rows = []
        for i in range(min(days, len(time_entries))):
            raw_date = time_entries[i]
            weather_code = self._get_series_value(daily, "weather_code", i)
            weather_desc, weather_emoji, _ = self.get_weather_description(weather_code)
            temp_max = self._get_series_value(daily, "temperature_2m_max", i)
            temp_min = self._get_series_value(daily, "temperature_2m_min", i)
            precip_prob = self._get_series_value(daily, "precipitation_probability_max", i)
            precipitation_sum = self._get_series_value(daily, "precipitation_sum", i)
            sunrise = self._get_series_value(daily, "sunrise", i)
            sunset = self._get_series_value(daily, "sunset", i)
            wind_speed_max = self._get_series_value(daily, "wind_speed_10m_max", i)
            uv_index_max = self._get_series_value(daily, "uv_index_max", i)

            if self._is_number(temp_max) and self._is_number(temp_min):
                avg_temp = (temp_max + temp_min) / 2
                if self._is_number(precip_prob) and 18 <= avg_temp <= 26 and precip_prob < 30:
                    comfort = "舒适"
                elif avg_temp > 28:
                    comfort = "炎热"
                elif avg_temp < 10:
                    comfort = "寒冷"
                elif self._is_number(precip_prob) and precip_prob > 60:
                    comfort = "多雨"
                else:
                    comfort = "一般"
            else:
                comfort = "数据不足"

            rows.append({
                "date": self._format_time_label(raw_date, "%Y-%m-%d", "未知日期"),
                "weekday": self._format_time_label(raw_date, "%A", "N/A"),
                "weather_code": weather_code,
                "weather": weather_desc,
                "weather_emoji": weather_emoji,
                "temperature_min_c": temp_min,
                "temperature_max_c": temp_max,
                "comfort": comfort,
                "precipitation_mm": precipitation_sum,
                "precipitation_probability_percent": precip_prob,
                "sunrise": sunrise,
                "sunset": sunset,
                "wind_speed_max_kmh": wind_speed_max,
                "uv_index_max": uv_index_max,
            })
        return rows

    def _build_hourly_forecast_data(self, hours: int = 24) -> List[Dict[str, Any]]:
        """Build structured hourly forecast data."""
        if not self.data or "hourly" not in self.data:
            return []

        hourly = self.data["hourly"]
        time_entries = hourly.get("time") if isinstance(hourly.get("time"), list) else []
        if not time_entries:
            return []

        start_index = self._get_hourly_start_index()
        rows = []
        for i in range(start_index, min(start_index + hours, len(time_entries))):
            weather_code = self._get_series_value(hourly, "weather_code", i)
            weather_desc, weather_emoji, _ = self.get_weather_description(weather_code)
            rows.append({
                "time": time_entries[i],
                "clock_time": self._extract_clock_time(time_entries[i], f"{i:02d}:00"),
                "weather_code": weather_code,
                "weather": weather_desc,
                "weather_emoji": weather_emoji,
                "temperature_c": self._get_series_value(hourly, "temperature_2m", i),
                "apparent_temperature_c": self._get_series_value(hourly, "apparent_temperature", i),
                "precipitation_probability_percent": self._get_series_value(hourly, "precipitation_probability", i),
                "wind_speed_kmh": self._get_series_value(hourly, "wind_speed_10m", i),
            })
        return rows

    def _build_recommendation_items(self) -> List[str]:
        """Build weather recommendations for reuse across output formats."""
        if not self.data:
            return []

        current = self.data.get("current", {})
        daily = self.data.get("daily", {})
        air_quality = self._get_air_quality_current()
        recommendations = []

        temp = current.get("temperature_2m")
        if self._is_number(temp) and temp > 30:
            recommendations.append("🥵 高温警报：避免户外活动，多喝水，注意防暑")
        elif self._is_number(temp) and temp < 0:
            recommendations.append("🥶 低温警报：注意保暖，预防冻伤")
        elif self._is_number(temp) and temp < 10:
            recommendations.append("🧥 天气较冷：建议穿厚外套")
        elif self._is_number(temp) and temp > 25:
            recommendations.append("👕 天气温暖：适合穿短袖")

        today_precip_prob = self._get_series_value(daily, "precipitation_probability_max", 0)
        if self._is_number(today_precip_prob) and today_precip_prob > 70:
            recommendations.append("☔ 降水概率高：出门记得带伞")
        elif self._is_number(today_precip_prob) and today_precip_prob > 40:
            recommendations.append("🌂 可能下雨：建议携带雨具")

        uv = current.get("uv_index")
        if self._is_number(uv) and uv >= 8:
            recommendations.append("☀️ UV 指数很高：涂抹防晒霜，戴帽子")
        elif self._is_number(uv) and uv >= 6:
            recommendations.append("☀️ UV 指数较高：注意防晒")

        wind = current.get("wind_speed_10m")
        if self._is_number(wind) and wind > 40:
            recommendations.append("💨 大风：注意高空坠物，避免户外活动")
        elif self._is_number(wind) and wind > 20:
            recommendations.append("🍃 有风：适合放风筝")

        aqi = air_quality.get("european_aqi")
        pm2_5 = air_quality.get("pm2_5")
        if self._is_number(aqi):
            aqi_desc, aqi_emoji, _ = self.get_aqi_level(aqi)
            if aqi >= 101:
                recommendations.append(f"😷 空气质量危险：AQI {aqi:.0f} {aqi_emoji} {aqi_desc}，尽量避免户外活动")
            elif aqi >= 81:
                recommendations.append(f"😷 空气质量很差：AQI {aqi:.0f} {aqi_emoji} {aqi_desc}，建议佩戴口罩")
            elif aqi >= 61:
                recommendations.append(f"😷 空气质量较差：AQI {aqi:.0f} {aqi_emoji} {aqi_desc}，敏感人群减少外出")
        elif self._is_number(pm2_5) and pm2_5 >= 35:
            recommendations.append(f"😷 PM2.5 偏高：当前 {pm2_5:.1f} μg/m³，外出建议佩戴口罩")

        visibility = current.get("visibility")
        if self._is_number(visibility) and visibility < 5000:
            recommendations.append("🌫️ 能见度低：注意交通安全")

        weather_code = current.get("weather_code")
        if weather_code in {95, 96, 99}:
            recommendations.append("⛈️ 雷暴风险：尽量避免空旷区域和临时避雨点")

        if not recommendations:
            recommendations.append("✅ 天气良好，适合户外活动！")

        return recommendations


    def generate_json_report(self, days: int = 7, hours: int = 24) -> Dict[str, Any]:
        """Generate a structured JSON report with metadata first."""
        if not self.data:
            self.fetch_data(days)

        return {
            "metadata": self._build_report_metadata(days, hours),
            "critical_alerts": self._build_warning_items(),
            "current_conditions": self._build_current_conditions_data(),
            "air_pollutant_breakdown": self._build_pollutant_rows(),
            "sensitive_groups_advice": self._build_sensitive_groups_items(),
            "daily_forecast": self._build_daily_forecast_data(days),
            "hourly_forecast": self._build_hourly_forecast_data(hours),
            "recommendations": self._build_recommendation_items(),
        }

    def generate_markdown_report(self, days: int = 7, hours: int = 24) -> str:
        """Generate a Markdown weather report."""
        payload = self.generate_json_report(days, hours)
        metadata = payload["metadata"]
        current = payload["current_conditions"]
        warnings = payload["critical_alerts"]
        pollutants = payload["air_pollutant_breakdown"]
        sensitive = payload["sensitive_groups_advice"]
        daily_rows = payload["daily_forecast"]
        hourly_rows = payload["hourly_forecast"]
        recommendations = payload["recommendations"]

        lines = [
            "# 综合天气预报",
            "",
            "## Metadata",
            f"- 生成时间: {metadata['generated_at']}",
            f"- 时区: {metadata['timezone']}",
            f"- 位置: {metadata['location']['latitude']:.2f}, {metadata['location']['longitude']:.2f}",
            f"- 预报天数: {metadata['forecast_days']}",
            f"- 预报小时数: {metadata['forecast_hours']}",
            f"- 输出格式: {', '.join(metadata['available_formats'])}",
            "",
            "## 重点预警",
        ]
        if warnings:
            lines.extend(f"- {item}" for item in warnings)
        else:
            lines.append("- 当前无显著气象预警，请继续关注天气变化。")

        lines.extend([
            "",
            "## 当前天气状况",
            "| 项目 | 值 |",
            "| --- | --- |",
            f"| 时间 | {current.get('time', 'N/A')} |",
            f"| 天气 | {current.get('weather_emoji', '❓')} {current.get('weather', '未知')} |",
            f"| 温度 | {self._format_value(current.get('temperature_c'), '.1f')} °C |",
            f"| 体感温度 | {self._format_value(current.get('apparent_temperature_c'), '.1f')} °C |",
            f"| 湿度 | {self._format_value(current.get('relative_humidity_percent'))}% |",
            f"| 风速 | {self._format_value(current.get('wind_speed_kmh'))} km/h |",
            f"| 能见度 | {self._format_value(current.get('visibility_m'))} m |",
            f"| 空气质量 | {self._format_value(current.get('air_quality', {}).get('european_aqi'), '.0f')} {current.get('air_quality', {}).get('aqi_emoji', '⚪')} {current.get('air_quality', {}).get('aqi_level', '未知')} |",
            f"| UV 指数 | {self._format_uv_value(current.get('uv_index'))} |",
            f"| 气压 | {self._format_value(current.get('pressure_hpa'))} hPa |",
            "",
            "## 污染物分项",
        ])
        if pollutants:
            lines.extend([
                "| 污染物 | 数值 | 单位 |",
                "| --- | --- | --- |",
            ])
            for row in pollutants:
                lines.append(f"| {row['emoji']} {row['label']} | {self._format_value(row['value'], '.1f')} | {row['unit']} |")
        else:
            lines.append("- 暂无可用污染物分项数据。")

        lines.extend(["", "## 敏感人群提示"])
        if sensitive:
            lines.extend(f"- {item}" for item in sensitive)
        else:
            lines.append("- 当前对敏感人群影响较低，常规防护即可。")

        lines.extend(["", "## 每日预报", "| 日期 | 天气 | 温度 | 降水 | 风速 | UV |", "| --- | --- | --- | --- | --- | --- |"])
        for row in daily_rows:
            lines.append(
                f"| {row['date']} | {row['weather_emoji']} {row['weather']} | "
                f"{self._format_value(row['temperature_min_c'], '.0f')}°C ~ {self._format_value(row['temperature_max_c'], '.0f')}°C | "
                f"{self._format_value(row['precipitation_mm'], '.1f')} mm ({self._format_value(row['precipitation_probability_percent'])}%) | "
                f"{self._format_value(row['wind_speed_max_kmh'])} km/h | {self._format_uv_value(row['uv_index_max'])} |"
            )

        lines.extend(["", "## 24 小时预报", "| 时间 | 温度 | 体感 | 降水概率 | 风速 | 天气 |", "| --- | --- | --- | --- | --- | --- |"])
        for row in hourly_rows:
            lines.append(
                f"| {row['clock_time']} | {self._format_value(row['temperature_c'], '.0f')}°C | "
                f"{self._format_value(row['apparent_temperature_c'], '.0f')}°C | "
                f"{self._format_value(row['precipitation_probability_percent'])}% | "
                f"{self._format_value(row['wind_speed_kmh'])} km/h | {row['weather_emoji']} {row['weather']} |"
            )

        lines.extend(["", "## 天气建议"])
        lines.extend(f"- {item}" for item in recommendations)
        return "\n".join(lines) + "\n"

    def generate_warnings(self) -> str:
        """Generate prominent warnings for severe or hazardous conditions."""
        warnings = self._build_warning_items()

        body_lines = []
        if warnings:
            for item in warnings:
                body_lines.extend(self._box_paragraph(item))
        else:
            body_lines.extend(self._box_paragraph("✅ 当前无显著气象预警，请继续关注天气变化。"))

        return self._render_box("⚠️ 重点预警 (Critical Alerts)", body_lines)

    def generate_air_pollutant_breakdown(self) -> str:
        """Generate a pollutant-by-pollutant breakdown section."""
        pollutant_rows = self._build_pollutant_rows()

        body_lines = []
        if pollutant_rows:
            for row in pollutant_rows:
                body_lines.append(
                    f"  {row['emoji']} {row['label']:<8}：{self._format_value(row['value'], '.1f')} {row['unit']}"
                )
        else:
            body_lines.extend(self._box_paragraph("ℹ️ 暂无可用污染物分项数据。"))

        return self._render_box("🧪 污染物分项 (Air Pollutant Breakdown)", body_lines)

    def generate_sensitive_groups_advisory(self) -> str:
        """Generate a dedicated advisory for sensitive groups."""
        advisory_items = self._build_sensitive_groups_items()

        body_lines = []
        if advisory_items:
            for item in advisory_items:
                body_lines.extend(self._box_paragraph(item))
        else:
            body_lines.extend(self._box_paragraph("✅ 当前对敏感人群影响较低，常规防护即可。"))

        return self._render_box("🫶 敏感人群提示 (Sensitive Groups Advice)", body_lines)

    def generate_recommendations(self) -> str:
        """Generate weather-based recommendations."""
        recommendations = self._build_recommendation_items()

        body_lines = []
        for rec in recommendations:
            body_lines.extend(self._box_paragraph(rec))

        return self._render_box("💡 天气建议 (Weather Recommendations)", body_lines)

    def generate_full_report(self, days: int = 7) -> str:
        """Generate complete weather report."""
        if not self.data:
            self.fetch_data(days)
        
        report = "\n" + "═" * 60 + "\n"
        report += f"🌦️  综合天气预报 - {datetime.now().strftime('%Y-%m-%d %H:%M')}\n"
        report += "═" * 60 + "\n"
        
        report += self.generate_warnings()
        report += self.generate_current_conditions()
        report += self.generate_air_pollutant_breakdown()
        report += self.generate_sensitive_groups_advisory()
        report += self.generate_daily_forecast(days)
        report += self.generate_hourly_forecast(24)
        report += self.generate_recommendations()
        
        return report

    def _resolve_output_targets(self, output: str, report_format: str) -> Dict[str, Path]:
        """Resolve output file paths for one or all report formats."""
        base_path = Path(output)
        if report_format == "all":
            stem = base_path.with_suffix("") if base_path.suffix.lower() in {".txt", ".md", ".json"} else base_path
            return {
                "txt": stem.with_suffix(".txt"),
                "md": stem.with_suffix(".md"),
                "json": stem.with_suffix(".json"),
            }

        target = base_path if base_path.suffix.lower() == f".{report_format}" else base_path.with_suffix(f".{report_format}")
        return {report_format: target}

    def save_json(self, filename: str) -> None:
        """Save raw weather data to JSON file."""
        if not self.data:
            safe_print("❌ No data to save")
            return
        
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(self.data, f, indent=2, ensure_ascii=False)
        safe_print(f"✅ Data saved to {filename}")

    def save_reports(self, output: str, report_format: str = "all", days: int = 7) -> Dict[str, str]:
        """Save report outputs in text, markdown, JSON, or all formats."""
        targets = self._resolve_output_targets(output, report_format)
        written = {}

        for fmt, path in targets.items():
            if fmt == "txt":
                content = self.generate_full_report(days)
                with open(path, 'w', encoding='utf-8') as f:
                    f.write(content)
            elif fmt == "md":
                content = self.generate_markdown_report(days)
                with open(path, 'w', encoding='utf-8') as f:
                    f.write(content)
            elif fmt == "json":
                content = self.generate_json_report(days)
                with open(path, 'w', encoding='utf-8') as f:
                    json.dump(content, f, indent=2, ensure_ascii=False)
            written[fmt] = str(path)

        if written:
            saved_list = ", ".join(f"{fmt}:{path}" for fmt, path in written.items())
            safe_print(f"✅ Report saved to {saved_list}")
        return written

    def save_report(self, filename: str, days: int = 7) -> None:
        """Save text report to file."""
        self.save_reports(filename, report_format="txt", days=days)


def main():
    """Main function."""
    import argparse
    
    parser = argparse.ArgumentParser(description="Comprehensive Weather Forecast Report")
    parser.add_argument("--lat", type=float, default=DEFAULT_LAT, help="Latitude")
    parser.add_argument("--lon", type=float, default=DEFAULT_LON, help="Longitude")
    parser.add_argument("--days", type=int, default=7, help="Forecast days (1-16)")
    parser.add_argument("--json", type=str, help="Save raw data to JSON file")
    parser.add_argument("--output", type=str, help="Save report file or base name")
    parser.add_argument("--format", choices=["all", "txt", "md", "json"], default="all", help="Report output format when used with --output")
    parser.add_argument("--quiet", action="store_true", help="Only save files, no console output")
    
    args = parser.parse_args()

    if not 1 <= args.days <= 16:
        parser.error("--days must be between 1 and 16")
    if not -90 <= args.lat <= 90:
        parser.error("--lat must be between -90 and 90")
    if not -180 <= args.lon <= 180:
        parser.error("--lon must be between -180 and 180")

    weather = WeatherReport(args.lat, args.lon)
    weather.fetch_data(args.days)
    
    if args.json:
        weather.save_json(args.json)
    
    if args.output:
        weather.save_reports(args.output, report_format=args.format, days=args.days)

    if not args.quiet:
        safe_print(weather.generate_full_report(args.days))


if __name__ == "__main__":
    main()
