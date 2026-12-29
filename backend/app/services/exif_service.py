"""
Phase H — EXIF Geotag Verification.

Extracts GPS coordinates from JPEG/PNG EXIF metadata (H.1), compares them
against the farmer-reported farm location using a great-circle distance check
(H.2, same pattern as geo_queries.py / ST_DWithin), and returns a typed result
that the caller uses to write the appropriate AnomalyFlag (H.3).

No new dependency is introduced: Pillow (PIL) is already in pyproject.toml and
imported in reports.py.  PIL.ExifTags ships with every Pillow release.
"""
from __future__ import annotations

import io
import logging
import math
from dataclasses import dataclass, field
from enum import Enum

from PIL import ExifTags, Image

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Public types
# ---------------------------------------------------------------------------


class ExifGeoStatus(str, Enum):
    """Outcome of a single EXIF geotag check."""

    MATCH     = "match"       # EXIF GPS present and within tolerance
    MISMATCH  = "mismatch"    # EXIF GPS present but too far from farm
    NO_GPS    = "no_gps"      # EXIF GPS absent (stripped or never written)
    PARSE_ERR = "parse_error" # GPS tags present but malformed


@dataclass(slots=True)
class ExifGeoResult:
    """Returned by ``check_exif_geotag``."""

    status: ExifGeoStatus
    # Set when GPS data was successfully extracted (MATCH or MISMATCH)
    exif_lat: float | None = None
    exif_lng: float | None = None
    # Great-circle distance in km (MATCH or MISMATCH only)
    distance_km: float | None = None
    # Human-readable note suitable for AnomalyFlag.reason
    detail: str = field(default="")


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _dms_to_decimal(dms: tuple, ref: str) -> float:
    """
    Convert a (degrees, minutes, seconds) IFDRational tuple from PIL EXIF to a
    signed decimal degree.  ``ref`` is the hemisphere letter ('N','S','E','W').
    """
    deg, mins, sec = (float(v) for v in dms)
    decimal = deg + mins / 60.0 + sec / 3600.0
    if ref in ("S", "W"):
        decimal = -decimal
    return decimal


def _haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """
    Great-circle distance between two WGS-84 points in kilometres.

    Replicates the same real-world-distance semantics as the PostGIS
    ST_DWithin(geography, ...) calls in geo_queries.py without requiring a DB
    round-trip at upload time.
    """
    R = 6371.0  # Earth's mean radius in km
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lng2 - lng1)
    a = (
        math.sin(dphi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    )
    a = min(1.0, max(0.0, a))
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _extract_gps(image_bytes: bytes) -> tuple[float, float] | None:
    """
    Return (lat, lng) extracted from EXIF GPSInfo tags, or None if absent.

    Uses PIL.Image._getexif() (available in JPEG) and the standard ExifTags
    mapping to avoid hard-coding numeric tag IDs.  PNG/WebP images typically
    carry no EXIF at all; this is handled gracefully and logged at DEBUG level
    only — missing GPS is the common case for many phones and not an error.

    Raises ValueError/TypeError if GPS sub-IFD tags are present but malformed,
    so the caller can distinguish "no GPS" from "corrupt GPS".
    """
    try:
        img = Image.open(io.BytesIO(image_bytes))
        raw_exif = img._getexif()  # type: ignore[attr-defined]
    except Exception:
        # Non-JPEG format, or image with no EXIF block at all
        return None

    if not raw_exif:
        return None

    # Build tag-name → value mapping for the top-level EXIF IFD
    tag_map = {ExifTags.TAGS.get(k, k): v for k, v in raw_exif.items()}
    gps_info_raw = tag_map.get("GPSInfo")
    if not gps_info_raw:
        return None

    # GPSInfo is itself a dict keyed by GPS-specific tag IDs; map those too.
    gps_tags = {ExifTags.GPSTAGS.get(k, k): v for k, v in gps_info_raw.items()}

    lat_dms = gps_tags.get("GPSLatitude")
    lat_ref = gps_tags.get("GPSLatitudeRef")
    lng_dms = gps_tags.get("GPSLongitude")
    lng_ref = gps_tags.get("GPSLongitudeRef")

    if not all([lat_dms, lat_ref, lng_dms, lng_ref]):
        log.debug("GPSInfo block present but incomplete (lat or lng fields missing)")
        return None

    # Let conversion errors (malformed DMS rationals) propagate to the caller
    lat = _dms_to_decimal(lat_dms, lat_ref)
    lng = _dms_to_decimal(lng_dms, lng_ref)
    if lat_ref not in ("N", "S") or lng_ref not in ("E", "W"):
        raise ValueError("Invalid GPS hemisphere")
    if not (-90 <= lat <= 90 and -180 <= lng <= 180):
        raise ValueError("GPS coordinate out of range")
    return lat, lng


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def check_exif_geotag(
    image_bytes: bytes,
    farm_lat: float,
    farm_lng: float,
    tolerance_km: float,
) -> ExifGeoResult:
    """
    H.1 + H.2 + H.3: extract GPS EXIF, compare to farm location, return status.

    Parameters
    ----------
    image_bytes:   Raw bytes of the uploaded evidence image.
    farm_lat/lng:  Registered farm coordinates (from the form submission).
    tolerance_km:  Maximum acceptable distance — read from ``settings``, NOT a
                   magic number (H.2 requirement satisfied in config.py).

    Returns
    -------
    ExifGeoResult with a typed ``status`` and a human-readable ``detail``
    string.  The caller (reports.py) writes the AnomalyFlag row; this function
    has no DB dependency.
    """
    try:
        coords = _extract_gps(image_bytes)
    except (TypeError, ValueError, ZeroDivisionError) as exc:
        return ExifGeoResult(
            status=ExifGeoStatus.PARSE_ERR,
            detail=f"EXIF GPS tags present but could not be parsed: {exc}",
        )

    # H.3: GPS absent — flag as unverified location; do NOT silently accept.
    if coords is None:
        return ExifGeoResult(
            status=ExifGeoStatus.NO_GPS,
            detail=(
                "No GPS EXIF data found in the uploaded image. "
                "Location authenticity could not be verified automatically "
                "(common when photos are shared via messaging apps or taken "
                "on Wi-Fi-only devices that strip metadata). "
                "Manual field inspection is advised."
            ),
        )

    exif_lat, exif_lng = coords
    dist_km = _haversine_km(exif_lat, exif_lng, farm_lat, farm_lng)

    if dist_km <= tolerance_km:
        return ExifGeoResult(
            status=ExifGeoStatus.MATCH,
            exif_lat=exif_lat,
            exif_lng=exif_lng,
            distance_km=round(dist_km, 3),
            detail=(
                f"EXIF GPS ({exif_lat:.6f}, {exif_lng:.6f}) matches the reported farm "
                f"location within the {tolerance_km} km tolerance "
                f"(actual distance: {dist_km:.2f} km)."
            ),
        )

    return ExifGeoResult(
        status=ExifGeoStatus.MISMATCH,
        exif_lat=exif_lat,
        exif_lng=exif_lng,
        distance_km=round(dist_km, 3),
        detail=(
            f"EXIF GPS ({exif_lat:.6f}, {exif_lng:.6f}) is {dist_km:.2f} km from the "
            f"reported farm location — exceeds the {tolerance_km} km tolerance. "
            "Possible location fraud or photo taken from a different site."
        ),
    )
