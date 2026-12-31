"""
Pydantic schemas for GET /api/reports/geo-summary — GIS cluster endpoint.
"""
from __future__ import annotations

from app.services.scoring_service import SCORE_LABEL
from pydantic import BaseModel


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
    avg_confidence_score: float
    confidence_score_label: str = SCORE_LABEL
    weather: WeatherSummary
