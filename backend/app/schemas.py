from datetime import datetime

from pydantic import BaseModel, ConfigDict


class LabResultRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    test_name: str
    value: float | None
    unit: str | None
    reference_low: float | None
    reference_high: float | None
    reference_range: str | None
    status: str
    confidence: float


class DocumentListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    hospital_id: int
    filename: str
    content_type: str
    status: str
    patient_name: str | None
    patient_id: str | None
    report_date: str | None
    summary: str
    created_at: datetime


class DocumentRead(DocumentListItem):
    ocr_text: str
    lab_results: list[LabResultRead]


class SearchResult(BaseModel):
    document: DocumentListItem
    score: float
    highlights: list[str]


class StructuredDocument(BaseModel):
    document_id: int
    filename: str
    patient: dict[str, str | None]
    report: dict[str, str | None]
    lab_results: list[LabResultRead]
    summary: str
    disclaimer: str


class DietPlanCreate(BaseModel):
    restrictions: str = ""
    goals: str = ""
    model: str | None = None


class DietPlanRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    document_id: int
    restrictions: str
    goals: str
    plan_text: str
    plan_json: str | None
    model_name: str
    created_at: datetime


class DocumentMetadataUpdate(BaseModel):
    patient_name: str | None = None
    patient_id: str | None = None
    report_date: str | None = None
    filename: str | None = None


class LoginRequest(BaseModel):
    user_id: str
    password: str
    role: str
    hospital_slug: str = "demo-hospital"


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str
    user_id: str
    display_name: str
    hospital_id: int
    hospital_name: str
    hospital_slug: str
    patient_id: str | None = None


class HospitalOnboardRequest(BaseModel):
    name: str
    slug: str
    admin_user_id: str
    admin_password: str
    admin_display_name: str = "Hospital Administrator"


class HospitalRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    slug: str
    created_at: datetime


class PatientSummary(BaseModel):
    patient_id: str
    patient_name: str | None
    report_count: int
    abnormal_count: int
    latest_report_date: str | None
    latest_document_id: int
    latest_summary: str
