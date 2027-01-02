"""Weather scoring for a claim, using canned Open-Meteo replies."""
from datetime import date

import pytest

from app.services import weather_service
from app.services.weather_monitor_service import classify_forecast


def _reply(monkeypatch, **daily):
    class Response:
        def raise_for_status(self): ...
        def json(self):
            return {"daily": daily}

    class Client:
        def __init__(self, **_): ...
        async def __aenter__(self): return self
        async def __aexit__(self, *_): ...
        async def get(self, *_, **__): return Response()

    monkeypatch.setattr(weather_service.httpx, "AsyncClient", Client)


async def _score(incident):
    return await weather_service.fetch_weather_correlation(28.6, 77.2, date(2026, 1, 5), incident)


async def test_frost_night_with_mild_day_supports_frost_claim(monkeypatch):
    _reply(monkeypatch, rain_sum=[0.0], temperature_2m_max=[17.0],
           temperature_2m_min=[-1.0], wind_speed_10m_max=[8.0])
    result = await _score("Frost")
    assert result.anomaly_score >= 60
    assert result.event_type == "Frost / Cold Snap"


async def test_warm_night_does_not_support_frost_claim(monkeypatch):
    _reply(monkeypatch, rain_sum=[0.0], temperature_2m_max=[30.0],
           temperature_2m_min=[15.0], wind_speed_10m_max=[8.0])
    assert (await _score("Frost")).anomaly_score == 0


async def test_zero_degrees_is_a_reading_not_missing_data(monkeypatch):
    _reply(monkeypatch, rain_sum=[0.0], temperature_2m_max=[0.0],
           temperature_2m_min=[-6.0], wind_speed_10m_max=[0.0])
    result = await _score("Frost")
    assert (result.max_temperature, result.wind_speed_kmh) == (0.0, 0.0)


async def test_missing_readings_are_not_invented(monkeypatch):
    _reply(monkeypatch, rain_sum=[None], temperature_2m_max=[None],
           temperature_2m_min=[None], wind_speed_10m_max=[None])
    with pytest.raises(weather_service.WeatherUnavailable):
        await _score("Drought")


def test_monitor_sees_daily_flood_total_during_light_current_rain():
    signal = classify_forecast(
        {"rain": 0.1, "temperature_2m": 25, "wind_speed_10m": 5},
        {"rain_sum": [90.0], "temperature_2m_max": [29], "temperature_2m_min": [22],
         "wind_speed_10m_max": [12]},
    )
    assert signal.event_type == "Heavy Rainfall / Flood Risk"


def test_monitor_sees_overnight_frost_during_the_day():
    signal = classify_forecast(
        {"rain": 0, "temperature_2m": 16, "wind_speed_10m": 5},
        {"rain_sum": [0], "temperature_2m_max": [18], "temperature_2m_min": [-1],
         "wind_speed_10m_max": [9]},
    )
    assert signal.event_type == "Frost / Cold Snap Risk"
