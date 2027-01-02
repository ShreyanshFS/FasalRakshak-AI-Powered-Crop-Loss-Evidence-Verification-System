"""Scoring without a damage model, and the photo metadata checks."""
import asyncio
from datetime import UTC, datetime

from PIL import ExifTags, Image

from app.services import cv_service, exif_service
from app.services.scoring_service import compute_confidence
from tests.helpers.photos import make_photo

INCIDENT = datetime(2026, 7, 15, tzinfo=UTC)


def _photo(lat=None, taken=None):
    exif = Image.Exif()
    if lat is not None:
        exif[ExifTags.IFD.GPSInfo] = {
            ExifTags.GPS.GPSLatitudeRef: "N", ExifTags.GPS.GPSLatitude: (lat, 54.0, 3.6),
            ExifTags.GPS.GPSLongitudeRef: "E", ExifTags.GPS.GPSLongitude: (75.0, 51.0, 26.28)}
    if taken:
        exif[ExifTags.IFD.Exif] = {ExifTags.Base.DateTimeOriginal: taken}
    return make_photo(1, exif)


def _flags(image):
    found = exif_service.find_mismatches(
        exif_service.read_metadata(image), 30.9010, 75.8573, INCIDENT)
    return [flag for flag, _ in found]


def test_matching_photo_is_not_flagged():
    assert _flags(_photo(30.0, "2026:07:15 09:00:00")) == []


def test_photo_from_elsewhere_is_flagged():
    assert _flags(_photo(28.0, "2026:07:15 09:00:00")) == ["photo_location_mismatch"]


def test_old_photo_is_flagged():
    assert _flags(_photo(30.0, "2025:07:15 09:00:00")) == ["photo_date_mismatch"]


def test_photo_without_metadata_is_not_flagged():
    assert _flags(make_photo(1)) == []


def test_untrained_model_makes_no_damage_claims():
    result = asyncio.run(cv_service.analyse_image(make_photo(1)))
    assert result.predicted_class is result.damage_percentage is result.vision_confidence is None
    assert result.quality_score > 0


def test_score_without_damage_model_still_spans_0_to_100():
    assert compute_confidence(100, None, 100, False).composite_score == 100
    assert compute_confidence(0, None, 0, True).composite_score == 0


def test_score_with_damage_model_uses_the_documented_weights():
    assert compute_confidence(100, 0.5, 100, False).composite_score == 82.5
