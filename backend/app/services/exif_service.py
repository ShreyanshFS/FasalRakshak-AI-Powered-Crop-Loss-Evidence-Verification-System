"""
Compares a photo's own metadata (EXIF) with what the claim says.

Many phones and browsers strip this metadata, so a photo without it is normal and is
not flagged. EXIF can also be edited, so a match proves nothing; only a mismatch is
useful, as a prompt for the official to look closer.
"""
from __future__ import annotations

import io
import math
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from PIL import ExifTags, Image

MAX_DISTANCE_KM = 5.0
MAX_AGE = timedelta(days=7)
IST = timezone(timedelta(hours=5, minutes=30))  # EXIF times carry no zone; claims are from India


@dataclass
class PhotoMetadata:
    latitude: float | None = None
    longitude: float | None = None
    taken_at: datetime | None = None


def _degrees(parts, ref: str) -> float:
    degrees, minutes, seconds = (float(p) for p in parts)
    value = degrees + minutes / 60 + seconds / 3600
    return -value if ref in ("S", "W") else value


def read_metadata(image_bytes: bytes) -> PhotoMetadata:
    """Reads location and time taken. Missing or damaged values are left as None."""
    found = PhotoMetadata()
    try:
        exif = Image.open(io.BytesIO(image_bytes)).getexif()
        gps = exif.get_ifd(ExifTags.IFD.GPSInfo)
        details = exif.get_ifd(ExifTags.IFD.Exif)
    except Exception:  # Pillow raises many types for damaged EXIF
        return found
    try:
        lat = _degrees(gps[ExifTags.GPS.GPSLatitude], gps[ExifTags.GPS.GPSLatitudeRef])
        lon = _degrees(gps[ExifTags.GPS.GPSLongitude], gps[ExifTags.GPS.GPSLongitudeRef])
        if math.isfinite(lat) and math.isfinite(lon) and (lat, lon) != (0.0, 0.0):
            found.latitude, found.longitude = lat, lon
    except (KeyError, TypeError, ValueError, ZeroDivisionError):
        pass
    try:
        taken = datetime.strptime(details[ExifTags.Base.DateTimeOriginal], "%Y:%m:%d %H:%M:%S")
        found.taken_at = taken.replace(tzinfo=IST)
    except (KeyError, TypeError, ValueError):
        pass
    return found


def distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = (math.sin((p2 - p1) / 2) ** 2
         + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2)
    return 6371 * 2 * math.asin(math.sqrt(a))


def find_mismatches(
    photo: PhotoMetadata, lat: float, lon: float, incident_time: datetime
) -> list[tuple[str, str]]:
    """Returns (flag_type, reason) pairs."""
    problems = []
    if photo.latitude is not None and photo.longitude is not None:
        km = distance_km(photo.latitude, photo.longitude, lat, lon)
        if km > MAX_DISTANCE_KM:
            problems.append(("photo_location_mismatch", (
                f"The photo's own GPS data is {km:.0f} km from the claimed location.")))
    if photo.taken_at is not None and photo.taken_at < incident_time - MAX_AGE:
        problems.append(("photo_date_mismatch", (
            f"The photo's own data says it was taken on {photo.taken_at:%d %b %Y}, "
            f"more than {MAX_AGE.days} days before the reported damage.")))
    return problems
