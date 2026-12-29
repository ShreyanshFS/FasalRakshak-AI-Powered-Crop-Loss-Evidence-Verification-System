"""Evidence review priority. Missing measurements carry no weight."""
from __future__ import annotations

import io
from dataclasses import dataclass

@dataclass
class ScoreBreakdown:
    quality_score: float          # Q: 0–100
    weather_correlation: float | None    # W: 0–100
    integrity_score: float        # A: 0 or 100
    ndvi_damage_score: float | None  # N: 0–100, None if no drone reading
    ndvi_is_proxy: bool           # True if N came from an RGB-only proxy
                                   # (e.g. VARI) rather than real NIR-based
                                   # NDVI. Always False when ndvi_damage_score
                                   # is None. Officials reviewing a report
                                   # should treat a proxy score as a rougher
                                   # approximation than true NDVI.
    composite_score: float        # final 0–100


def _ndvi_to_damage_score(ndvi_score: float) -> float:
    """
    Converts a raw NDVI reading (-1.0 to 1.0) into a 0-100 "damage
    corroboration" score, where lower NDVI (stressed/sparse/absent
    vegetation) yields a HIGHER score.

    Clamps input to [-1.0, 1.0] first in case of sensor noise, then
    maps linearly: NDVI -1.0 -> 100, NDVI +1.0 -> 0.
    """
    clamped = max(-1.0, min(1.0, ndvi_score))
    return round(((1.0 - clamped) / 2.0) * 100.0, 2)


def compute_rgb_vari(image_bytes: bytes) -> float:
    """
    Computes the mean VARI (Visible Atmospherically Resistant Index) over
    an ordinary RGB image — the RGB-only proxy vegetation index chosen for
    Phase E per the NDVI approach decision (see module docstring).

    VARI = (G - R) / (G + R - B), averaged over all pixels. Shares NDVI's
    direction (higher = healthier/greener vegetation) and typically falls
    in a similar numeric range, so its output can be passed directly as
    `ndvi_score` to compute_confidence() — but callers MUST also set
    ndvi_is_proxy=True, since this is an approximation, not true NDVI.

    This is intentionally dependency-light (PIL + a plain Python loop over
    a downsampled pixel grid, no numpy/cv2 requirement beyond what PIL
    already needs) since it only needs to run once per drone image.

    Raises ValueError if the image can't be decoded — callers should catch
    this the same way they already handle invalid uploads elsewhere.
    """
    from PIL import Image

    image = Image.open(io.BytesIO(image_bytes)).convert("RGB")

    # Downsample for speed — a coarse grid is plenty for a scene-level
    # vegetation-greenness estimate; no need to touch every pixel of a
    # multi-megapixel drone photo.
    max_dim = 256
    image.thumbnail((max_dim, max_dim))

    pixels = list(image.getdata())
    if not pixels:
        raise ValueError("Image contains no pixel data.")

    total = 0.0
    count = 0
    for r, g, b in pixels:
        denom = (g + r - b)
        if denom == 0:
            continue  # skip degenerate pixels (avoids division by zero)
        total += (g - r) / denom
        count += 1

    if count == 0:
        # Every pixel was degenerate (e.g. a flat/blank image) — treat as
        # neutral rather than raising, since this is a soft signal, not a
        # required field.
        return 0.0

    mean_vari = total / count
    return max(-1.0, min(1.0, mean_vari))


def compute_confidence(
    quality_score: float,
    weather_anomaly_score: float | None,
    has_duplicate_flag: bool,
    ndvi_score: float | None = None,
    ndvi_is_proxy: bool = False,
) -> ScoreBreakdown:
    quality = max(0.0, min(100.0, quality_score))
    integrity = 0.0 if has_duplicate_flag else 100.0
    # Preserve relative weights of measured signals. RGB proxies are informational only.
    signals = [(quality, 25), (integrity, 15)]
    if weather_anomaly_score is not None:
        signals.append((weather_anomaly_score, 25))
    damage = None
    if ndvi_score is not None and not ndvi_is_proxy:
        damage = _ndvi_to_damage_score(ndvi_score)
        signals.append((damage, 20))
    composite = sum(value * weight for value, weight in signals) / sum(w for _, w in signals)
    return ScoreBreakdown(quality, weather_anomaly_score, integrity, damage,
                          ndvi_is_proxy, round(composite, 2))


def derive_priority(composite_score: float, has_critical_flags: bool) -> str:
    """Derives claim priority from composite score and fraud flag presence."""
    if has_critical_flags:
        return "critical"
    if composite_score >= 80.0:
        return "high"
    if composite_score >= 55.0:
        return "medium"
    return "low"
