import uuid
from datetime import date, datetime

from pydantic import BaseModel, Field

from app.services.scoring_service import EvidenceChecks


class LocationOut(BaseModel):
    lat: float
    lng: float


class AnomalyFlagOut(BaseModel):
    flag_type: str
    severity: str
    reason: str
    score: float | None = None


class AIAssessmentOut(BaseModel):
    quality_score: float
    weather_correlation: float | None
    rgb_vari: float | None = None
    anomaly_flags: list[AnomalyFlagOut] = []


class LossReportOut(BaseModel):
    anomaly_flags: list[AnomalyFlagOut] = Field(default_factory=list)
    review_remarks: str | None = None
    id: uuid.UUID
    farmer_name: str
    farmer_phone: str
    village: str
    district: str
    state: str
    crop_type: str
    incident_type: str
    incident_time: datetime
    status: str
    priority: str
    confidence_score: float | None
    historical: bool = False
    evidence_checks: EvidenceChecks | None = None
    manual_check_needed: bool = False
    location: LocationOut
    evidence_image_url: str | None = None
    ai_assessment: AIAssessmentOut | None = None

    model_config = {"from_attributes": True}


class ReportSubmitResponse(BaseModel):
    id: uuid.UUID
    confidence_score: float | None
    historical: bool = False
    evidence_checks: EvidenceChecks | None = None
    manual_check_needed: bool = False
    status: str
    priority: str
    converted_from_draft: bool = False


class StatusUpdateRequest(BaseModel):
    status: str
    remarks: str | None = None

class BatchExportDateRange(BaseModel):
    start: date
    end: date


class BatchExportRequest(BaseModel):
    state: str = Field(..., min_length=1, max_length=100)
    district: str = Field(..., min_length=1, max_length=100)
    date_range: BatchExportDateRange


class BatchExportPradhanContact(BaseModel):
    name: str | None = None
    phone: str | None = None


class BatchExportClaim(BaseModel):
    claim_id: uuid.UUID
    farmer_name: str
    farmer_phone: str
    village: str
    district: str
    state: str
    crop_type: str
    incident_type: str
    incident_time: datetime
    status: str
    confidence_score: float | None
    historical: bool = False
    evidence_checks: EvidenceChecks | None = None
    manual_check_needed: bool = False
    damage_percentage: float | None = None
    weather_correlation: float | None = None
    rgb_vari: float | None = None
    evidence_reference: str | None = None
    pradhan_contact: BatchExportPradhanContact | None = None


class BatchExportResponse(BaseModel):
    batch_id: uuid.UUID
    state: str
    district: str
    date_range: BatchExportDateRange
    claim_count: int
    dataset_url: str | None = None
    claims: list[BatchExportClaim]
