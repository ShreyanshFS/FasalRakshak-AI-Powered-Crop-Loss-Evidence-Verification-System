"""
Pydantic schemas for GET /api/reports/geo-summary — GIS cluster endpoint.
"""
from __future__ import annotations

from pydantic import BaseModel, Field


class WeatherSummary(BaseModel):
    rainfall_mm: float | None = None
    max_temperature: float | None = None
    wind_speed_kmh: float | None = None
    anomaly_score: float | None = None
    event_type: str | None = None
    # Human-readable causality narrative generated server-side
    correlation_narrative: str


class GeoCluster(BaseModel):
    cluster_id: str          # "{district}::{village}"
    district: str
    village: str
    lat: float
    lng: float
    report_count: int
    dominant_incident_type: str
    # Legacy numeric contract. -1 means no historical observations.
    avg_confidence_score: float = Field(
        description="Historical claims only. -1 means unavailable.", deprecated=True
    )
    historical_count: int
    photo_checks: int
    integrity_checks: int
    weather_checks: int
    vegetation_checks: int
    manual_checks: int
    weather: WeatherSummary
