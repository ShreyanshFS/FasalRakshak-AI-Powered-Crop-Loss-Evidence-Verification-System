"""Record independent observations for human review. Never infer claim validity."""
from __future__ import annotations

import io
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, computed_field

Check = Literal["photo_quality", "integrity", "weather", "vegetation", "location"]


class EvidenceChecks(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    version: int = 1
    photo_quality: float | None = Field(None, ge=0, le=100)
    integrity: Literal["duplicate", "no_duplicate_detected"] | None = None
    weather: float | None = Field(None, ge=0, le=100)
    vegetation: float | None = Field(None, ge=-1, le=1, description="Informational RGB VARI")
    errors: list[Check] = Field(default_factory=list)

    @computed_field
    @property
    def completed(self) -> int:
        return sum(value is not None for value in (
            self.photo_quality, self.integrity, self.weather, self.vegetation
        ))

    @computed_field
    @property
    def total(self) -> int:
        return 4

    @computed_field
    @property
    def manual_check_needed(self) -> bool:
        return bool(self.errors) or self.completed == 0

    def priority(self, critical: bool) -> str:
        if critical or self.integrity == "duplicate":
            return "critical"
        return "high" if self.manual_check_needed else "medium"

    def display_values(self) -> tuple:
        missing = "Unavailable"
        return (
            f"{self.completed}/{self.total}",
            self.photo_quality if self.photo_quality is not None else missing,
            {"duplicate": "Duplicate detected", "no_duplicate_detected": "No duplicate detected"}
            .get(self.integrity, missing),
            self.weather if self.weather is not None else missing,
            self.vegetation if self.vegetation is not None else missing,
        )


def report_checks(report) -> EvidenceChecks | None:
    # Missing snapshots are historical. Never infer successful checks from absent flags.
    if report.evidence_checks is None:
        return None
    return EvidenceChecks.model_validate(report.evidence_checks)


def review_priority(report, checks: EvidenceChecks | None) -> str:
    critical = any(flag.severity == "critical" or flag.flag_type == "image_duplicate"
                   for flag in report.anomaly_flags)
    if checks is None:
        return "critical" if critical else "medium"
    return checks.priority(critical)


def inbox_key(report):
    priority = review_priority(report, report_checks(report))
    # A weather draft can predate the farmer submission by days.
    submitted = min((entry.timestamp for entry in report.case_history
                     if entry.new_status == "submitted"
                     and entry.old_status == "pending_farmer_confirmation"),
                    default=report.created_at)
    return ({"critical": 0, "high": 1, "medium": 2}[priority], submitted, report.id)


def compute_rgb_vari(image_bytes: bytes) -> float:
    """
    Computes the mean VARI (Visible Atmospherically Resistant Index) over
    an ordinary RGB image — the RGB-only proxy vegetation index chosen for
    Phase E per the NDVI approach decision (see module docstring).

    VARI = (G - R) / (G + R - B), averaged over all pixels. Shares NDVI's
    direction but does not measure damage or determine priority.

    This is intentionally dependency-light (PIL + a plain Python loop over
    a downsampled pixel grid, no numpy/cv2 requirement beyond what PIL
    already needs) since it only needs to run once per drone image.

    Raises ValueError if the image can't be decoded — callers should catch
    this the same way they already handle invalid uploads elsewhere.
    """
    from PIL import Image

    image = Image.open(io.BytesIO(image_bytes))
    if image.mode != "RGB" or getattr(image, "n_frames", 1) != 1:
        raise ValueError("VARI requires a single RGB image.")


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
        raise ValueError("No valid RGB vegetation readings.")

    mean_vari = total / count
    return max(-1.0, min(1.0, mean_vari))
