"""
Weather Correlation Service — per ARCHITECTURE.md & ML_SPECIFICATION.md.
Fetches historical meteorological data from the Open-Meteo Archive API
for the exact farm GPS coordinates and incident date.

Derives a weather anomaly score (0.0–100.0) by comparing actual weather
values against empirical thresholds for each incident type.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime

import httpx

from app.config import settings

# ── Per-incident-type thresholds that indicate a weather event is consistent
# with the reported loss cause.  The 8 canonical types match the farmer dropdown
# and GIS Map legend.  Legacy labels are kept as aliases for backward compat.
_THRESHOLDS: dict[str, dict[str, float]] = {
    # ── Canonical 8 ──
    "Flood":                       {"rainfall_mm": 20.0, "wind_speed_kmh": 0.0},
    "Drought":                     {"rainfall_mm": 0.0,  "wind_speed_kmh": 0.0},   # inverted (low rain = high score)
    "Pest Outbreak":               {"rainfall_mm": 0.0,  "wind_speed_kmh": 0.0},
    "Hail":                        {"rainfall_mm": 5.0,  "wind_speed_kmh": 40.0},
    "Fire":                        {"rainfall_mm": 0.0,  "wind_speed_kmh": 10.0},  # high temp focus
    "Frost":                       {"rainfall_mm": 0.0,  "wind_speed_kmh": 0.0},   # inverted (low temp = high score)
    "Cyclone":                     {"rainfall_mm": 30.0, "wind_speed_kmh": 60.0},
    "Landslide":                   {"rainfall_mm": 25.0, "wind_speed_kmh": 0.0},
    # ── Legacy aliases (existing reports still match) ──
    "Inundation / Flood":          {"rainfall_mm": 20.0, "wind_speed_kmh": 0.0},
    "Unseasonal Heavy Rainfall":   {"rainfall_mm": 15.0, "wind_speed_kmh": 0.0},
    "Hailstorm":                   {"rainfall_mm": 5.0,  "wind_speed_kmh": 40.0},
    "Drought / Water Stress":      {"rainfall_mm": 0.0,  "wind_speed_kmh": 0.0},
    "default":                     {"rainfall_mm": 5.0,  "wind_speed_kmh": 15.0},
}


class WeatherUnavailable(Exception):
    """Open-Meteo has no reading for this place and date."""


@dataclass
class WeatherResult:
    rainfall_mm: float
    max_temperature: float
    min_temperature: float
    wind_speed_kmh: float
    event_type: str
    anomaly_score: float   # 0.0–100.0
    source: str
    timestamp: datetime


def _derive_event_type(rainfall: float, wind: float, temp: float, min_temp: float) -> str:
    if rainfall > 50:
        return "Extreme Rainfall / Flood"
    if rainfall > 20:
        return "Heavy Rainfall"
    if wind > 60:
        return "Severe Windstorm"
    if wind > 40:
        return "Hailstorm / Storm"
    if rainfall < 1 and temp > 38:
        return "Drought / Heat Stress"
    if min_temp < 2:
        return "Frost / Cold Snap"
    return "Normal / Mild"


def _compute_anomaly_score(
    incident_type: str,
    rainfall: float,
    wind: float,
    temp: float,
    min_temp: float,
) -> float:
    """
    Computes 0–100 weather anomaly correlation score.
    Score reflects how well the observed weather supports the reported incident type.
    """
    thresholds = _THRESHOLDS.get(incident_type, _THRESHOLDS["default"])

    # Drought is inverse — low rainfall should score high
    if "Drought" in incident_type:
        rain_score = max(0.0, 100.0 - (rainfall / 5.0) * 100.0)
        wind_score = 50.0  # irrelevant for drought
        return round(min(100.0, (rain_score * 0.8) + (wind_score * 0.2)), 2)

    # Frost is inverse — low temperature should score high. Frost forms overnight,
    # so this uses the day's minimum: -5°C or colder scores 100, 5°C or warmer 0.
    if "Frost" in incident_type:
        temp_score = max(0.0, 100.0 - ((min_temp - (-5.0)) / 10.0) * 100.0)
        return round(min(100.0, max(0.0, temp_score)), 2)

    # Fire — high temp + low rainfall = high score
    if "Fire" in incident_type:
        temp_score = min(100.0, max(0.0, (temp - 30.0) / 15.0 * 100.0))
        rain_penalty = min(50.0, rainfall * 5.0)  # rain reduces fire risk
        return round(min(100.0, max(0.0, temp_score - rain_penalty)), 2)

    rain_thresh = thresholds["rainfall_mm"]
    wind_thresh = thresholds["wind_speed_kmh"]

    rain_score = min(100.0, (rainfall / max(rain_thresh, 1.0)) * 100.0) if rain_thresh > 0 else 50.0
    wind_score = min(100.0, (wind / max(wind_thresh, 1.0)) * 100.0) if wind_thresh > 0 else 50.0

    # Weighted combination based on incident type dominance
    if wind_thresh > rain_thresh:
        score = (wind_score * 0.65) + (rain_score * 0.35)
    else:
        score = (rain_score * 0.65) + (wind_score * 0.35)

    return round(min(100.0, score), 2)


async def fetch_weather_correlation(
    lat: float,
    lon: float,
    incident_date: date,
    incident_type: str,
) -> WeatherResult:
    """
    Queries Open-Meteo Historical Archive API.
    Returns rainfall (mm), max temp (°C), max wind speed (km/h), and derived anomaly score.
    """
    date_str = incident_date.strftime("%Y-%m-%d")
    params = {
        "latitude": lat,
        "longitude": lon,
        "start_date": date_str,
        "end_date": date_str,
        "daily": "rain_sum,temperature_2m_max,temperature_2m_min,wind_speed_10m_max",
        "timezone": "auto",
    }

    async with httpx.AsyncClient(timeout=8.0) as client:
        resp = await client.get(settings.open_meteo_base_url, params=params)
        resp.raise_for_status()
        data = resp.json()

    daily = data.get("daily", {})
    readings = [
        (daily.get(key) or [None])[0]
        for key in ("rain_sum", "temperature_2m_max", "temperature_2m_min", "wind_speed_10m_max")
    ]
    if any(value is None for value in readings):
        # Guessing here would give the claim a made-up weather score.
        raise WeatherUnavailable(f"No Open-Meteo data for {lat}, {lon} on {date_str}")
    rainfall, temp, min_temp, wind = map(float, readings)

    event_type = _derive_event_type(rainfall, wind, temp, min_temp)
    anomaly_score = _compute_anomaly_score(incident_type, rainfall, wind, temp, min_temp)

    return WeatherResult(
        rainfall_mm=round(rainfall, 2),
        max_temperature=round(temp, 1),
        min_temperature=round(min_temp, 1),
        wind_speed_kmh=round(wind, 2),
        event_type=event_type,
        anomaly_score=anomaly_score,
        source="Open-Meteo Historical Archive API",
        timestamp=datetime(incident_date.year, incident_date.month, incident_date.day),
    )
