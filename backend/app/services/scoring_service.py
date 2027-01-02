"""
Composite AI Confidence Scoring Engine — per ML_SPECIFICATION.md §3:

    Confidence Score = 0.25 × Q + 0.35 × V + 0.25 × W + 0.15 × A

Where:
  Q — Quality Score (0–100): image blur / exposure (from Laplacian variance).
  V — Vision Confidence (0–100): CV model classification confidence × 100.
  W — Weather Correlation Score (0–100): Open-Meteo anomaly score.
  A — Integrity Score: 100 if no duplicate/fraud flag, 0 if flagged.

While no trained damage model is configured there is no V. The other three keep their
relative weights and are scaled up to 100%.
"""
from __future__ import annotations

from dataclasses import dataclass

from app.config import settings


@dataclass
class ScoreBreakdown:
    quality_score: float       # Q: 0–100
    vision_confidence: float | None  # V: 0–100, None if not assessed
    weather_correlation: float # W: 0–100
    integrity_score: float     # A: 0 or 100
    composite_score: float     # final 0–100


def compute_confidence(
    quality_score: float,
    vision_confidence_0_to_1: float | None,
    weather_anomaly_score: float,
    has_duplicate_flag: bool,
) -> ScoreBreakdown:
    """
    Applies the formula from ML_SPECIFICATION.md exactly:
      Confidence = 0.25*Q + 0.35*V + 0.25*W + 0.15*A

    Args:
        quality_score:              Laplacian-derived quality (0–100).
        vision_confidence_0_to_1:   PyTorch softmax output (0.0–1.0), or None.
        weather_anomaly_score:      Open-Meteo correlation (0–100).
        has_duplicate_flag:         True if pHash duplicate was detected.

    Returns:
        ScoreBreakdown with all four component scores and composite.
    """
    Q = float(max(0.0, min(100.0, quality_score)))
    W = float(max(0.0, min(100.0, weather_anomaly_score)))
    A = 0.0 if has_duplicate_flag else 100.0

    if vision_confidence_0_to_1 is None:
        V = None
        composite = ((0.25 * Q) + (0.25 * W) + (0.15 * A)) / 0.65
    else:
        V = round(max(0.0, min(100.0, vision_confidence_0_to_1 * 100.0)), 2)
        composite = (0.25 * Q) + (0.35 * V) + (0.25 * W) + (0.15 * A)
    composite = round(min(100.0, max(0.0, composite)), 2)

    return ScoreBreakdown(
        quality_score=round(Q, 2),
        vision_confidence=V,
        weather_correlation=round(W, 2),
        integrity_score=A,
        composite_score=composite,
    )


def derive_priority(composite_score: float, has_critical_flags: bool) -> str:
    """Derives claim priority from composite score and fraud flag presence."""
    if has_critical_flags:
        return "critical"
    if composite_score >= 80.0:
        return "high"
    if composite_score >= 55.0:
        return "medium"
    return "low"


SCORE_LABEL = (
    "Includes experimental damage AI"
    if settings.cv_weights_path
    else "Photo quality, weather and duplicate checks only"
)
