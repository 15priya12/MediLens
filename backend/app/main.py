from __future__ import annotations

import shutil
from io import BytesIO
from pathlib import Path

from fastapi import Depends, FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from .auth import create_access_token, get_current_user, hash_password, require_admin, seed_default_tenant, verify_password
from .database import Base, DATA_DIR, SessionLocal, engine, ensure_sqlite_schema, get_db
from .models import DietPlan, Document, Hospital, LabResult, User
from .schemas import DietPlanCreate, DietPlanRead, DocumentListItem, DocumentMetadataUpdate, DocumentRead, HospitalOnboardRequest, HospitalRead, LoginRequest, LoginResponse, PatientSummary, SearchResult, StructuredDocument
from .services.demo_data import write_demo_report
from .services.diet_planner import generate_diet_plan
from .services.lab_parser import parse_lab_results, parse_metadata
from .services.lab_parser import ParsedLabResult
from .services.ocr import OCRProcessingError, extract_text_from_file
from .services.pdf_export import diet_plan_pdf_bytes
from .services.search import build_search_text, create_search_index, search_documents
from .services.summarizer import DISCLAIMER, summarize_lab_report
from .services.trends import build_patient_trends, compare_latest_report


UPLOAD_DIR = DATA_DIR / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

Base.metadata.create_all(bind=engine)
ensure_sqlite_schema()
with SessionLocal() as seed_db:
    seed_default_tenant(seed_db)

app = FastAPI(
    title="MediLens API",
    description="Healthcare document intelligence prototype for clinical lab reports.",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/hospitals/onboard", response_model=HospitalRead)
def onboard_hospital(request: HospitalOnboardRequest, db: Session = Depends(get_db)) -> Hospital:
    slug = request.slug.strip().lower()
    if not slug or db.query(Hospital).filter(Hospital.slug == slug).first():
        raise HTTPException(status_code=409, detail="Hospital slug is unavailable.")
    hospital = Hospital(name=request.name.strip(), slug=slug)
    db.add(hospital)
    db.commit()
    db.refresh(hospital)
    db.add(
        User(
            hospital_id=hospital.id,
            user_id=request.admin_user_id.strip(),
            display_name=request.admin_display_name.strip(),
            role="administrator",
            password_hash=hash_password(request.admin_password),
        )
    )
    db.commit()
    return hospital


@app.post("/auth/login", response_model=LoginResponse)
def login(request: LoginRequest, db: Session = Depends(get_db)) -> LoginResponse:
    role = request.role.lower()
    hospital = db.query(Hospital).filter(Hospital.slug == request.hospital_slug.strip().lower()).first()
    if not hospital:
        raise HTTPException(status_code=401, detail="Invalid hospital or credentials.")
    user = (
        db.query(User)
        .filter(User.hospital_id == hospital.id, User.user_id == request.user_id.strip(), User.role == role, User.is_active.is_(True))
        .first()
    )
    if not user or not verify_password(request.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid hospital or credentials.")
    return LoginResponse(
        access_token=create_access_token(user),
        role=user.role,
        user_id=user.user_id,
        display_name=user.display_name,
        hospital_id=hospital.id,
        hospital_name=hospital.name,
        hospital_slug=hospital.slug,
        patient_id=user.patient_id,
    )


@app.post("/documents/upload", response_model=DocumentRead)
async def upload_document(file: UploadFile = File(...), db: Session = Depends(get_db), user: User = Depends(require_admin)) -> Document:
    if not file.filename:
        raise HTTPException(status_code=400, detail="A filename is required.")

    safe_name = Path(file.filename).name
    stored_path = UPLOAD_DIR / safe_name
    counter = 1
    while stored_path.exists():
        stored_path = UPLOAD_DIR / f"{stored_path.stem}-{counter}{stored_path.suffix}"
        counter += 1

    with stored_path.open("wb") as handle:
        shutil.copyfileobj(file.file, handle)

    try:
        ocr_text = extract_text_from_file(stored_path, file.content_type or "")
    except OCRProcessingError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    metadata = parse_metadata(ocr_text)
    parsed_results = parse_lab_results(ocr_text)
    summary = summarize_lab_report(parsed_results)
    search_text = build_search_text(
        safe_name,
        ocr_text,
        summary,
        [result.test_name for result in parsed_results],
    )

    document = Document(
        hospital_id=user.hospital_id,
        filename=safe_name,
        content_type=file.content_type or "application/octet-stream",
        status="processed",
        patient_name=metadata["patient_name"],
        patient_id=metadata["patient_id"],
        report_date=metadata["report_date"],
        summary=summary,
        ocr_text=ocr_text,
        search_text=search_text,
    )
    document.lab_results = [
        LabResult(
            test_name=result.test_name,
            value=result.value,
            unit=result.unit,
            reference_low=result.reference_low,
            reference_high=result.reference_high,
            reference_range=result.reference_range,
            status=result.status,
            confidence=result.confidence,
        )
        for result in parsed_results
    ]
    document.search_indexes = [create_search_index(document)]
    db.add(document)
    db.commit()
    db.refresh(document)
    return document


@app.get("/documents", response_model=list[DocumentListItem])
def list_documents(db: Session = Depends(get_db), user: User = Depends(require_admin)) -> list[Document]:
    return db.query(Document).filter(Document.hospital_id == user.hospital_id).order_by(Document.created_at.desc()).all()


@app.get("/patients", response_model=list[PatientSummary])
def list_patients(q: str = "", db: Session = Depends(get_db), user: User = Depends(require_admin)) -> list[PatientSummary]:
    documents = db.query(Document).filter(Document.hospital_id == user.hospital_id, Document.patient_id.is_not(None)).order_by(Document.created_at.desc()).all()
    groups: dict[str, list[Document]] = {}
    for document in documents:
        if not document.patient_id:
            continue
        haystack = f"{document.patient_id} {document.patient_name or ''}".lower()
        if q and q.lower() not in haystack:
            continue
        groups.setdefault(document.patient_id, []).append(document)
    summaries = []
    for patient_id, patient_documents in groups.items():
        latest = patient_documents[0]
        abnormal_count = sum(
            1
            for document in patient_documents
            for result in document.lab_results
            if result.status in {"low", "high", "critical"}
        )
        summaries.append(
            PatientSummary(
                patient_id=patient_id,
                patient_name=latest.patient_name,
                report_count=len(patient_documents),
                abnormal_count=abnormal_count,
                latest_report_date=latest.report_date,
                latest_document_id=latest.id,
                latest_summary=latest.summary,
            )
        )
    return summaries


@app.get("/patients/{patient_id}/documents", response_model=list[DocumentListItem])
def list_patient_documents(patient_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> list[Document]:
    return _patient_document_query(db, user, patient_id).order_by(Document.created_at.desc()).all()


def _get_document(document_id: int, db: Session, user: User) -> Document:
    document = db.get(Document, document_id)
    if not document:
        raise HTTPException(status_code=404, detail="Document not found.")
    if not _can_access_document(user, document):
        raise HTTPException(status_code=404, detail="Document not found.")
    return document


@app.get("/documents/{document_id}", response_model=DocumentRead)
def get_document_route(document_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> Document:
    return _get_document(document_id, db, user)


@app.patch("/documents/{document_id}", response_model=DocumentRead)
def update_document_metadata(document_id: int, request: DocumentMetadataUpdate, db: Session = Depends(get_db), user: User = Depends(require_admin)) -> Document:
    document = _get_document(document_id, db, user)
    for field in ("patient_name", "patient_id", "report_date", "filename"):
        value = getattr(request, field)
        if value is not None:
            setattr(document, field, value.strip() or None)
    document.search_text = build_search_text(
        document.filename,
        document.ocr_text,
        document.summary,
        [result.test_name for result in document.lab_results],
    )
    document.search_indexes = [create_search_index(document)]
    db.add(document)
    db.commit()
    db.refresh(document)
    return document


@app.delete("/documents/{document_id}")
def delete_document(document_id: int, db: Session = Depends(get_db), user: User = Depends(require_admin)) -> dict[str, str]:
    document = _get_document(document_id, db, user)
    db.delete(document)
    db.commit()
    return {"status": "deleted"}


@app.get("/documents/{document_id}/json", response_model=StructuredDocument)
def get_document_json(document_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> StructuredDocument:
    document = _get_document(document_id, db, user)
    return StructuredDocument(
        document_id=document.id,
        filename=document.filename,
        patient={
            "name": document.patient_name,
            "id": document.patient_id,
        },
        report={
            "date": document.report_date,
            "content_type": document.content_type,
            "status": document.status,
        },
        lab_results=document.lab_results,
        summary=document.summary,
        disclaimer=DISCLAIMER,
    )


@app.get("/documents/{document_id}/diet-plans", response_model=list[DietPlanRead])
def list_diet_plans(document_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> list[DietPlan]:
    document = _get_document(document_id, db, user)
    return document.diet_plans


@app.post("/documents/{document_id}/diet-plans", response_model=DietPlanRead)
def create_diet_plan(document_id: int, request: DietPlanCreate, db: Session = Depends(get_db), user: User = Depends(require_admin)) -> DietPlan:
    document = _get_document(document_id, db, user)
    plan_text, model_name, plan_json = generate_diet_plan(
        patient_name=document.patient_name,
        lab_results=[_to_parsed_lab(result) for result in document.lab_results],
        restrictions=request.restrictions,
        goals=request.goals,
        model=request.model,
    )
    diet_plan = DietPlan(
        document_id=document.id,
        restrictions=request.restrictions,
        goals=request.goals,
        plan_text=plan_text,
        plan_json=plan_json,
        model_name=model_name,
    )
    db.add(diet_plan)
    db.commit()
    db.refresh(diet_plan)
    return diet_plan


@app.get("/diet-plans/{diet_plan_id}/pdf")
def download_diet_plan_pdf(diet_plan_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> StreamingResponse:
    diet_plan = db.get(DietPlan, diet_plan_id)
    if not diet_plan or not _can_access_document(user, diet_plan.document):
        raise HTTPException(status_code=404, detail="Diet plan not found.")
    pdf = diet_plan_pdf_bytes(diet_plan)
    return StreamingResponse(
        BytesIO(pdf),
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename=meal-plan-{diet_plan.document_id}-{diet_plan.id}.pdf"},
    )


@app.get("/patients/{patient_id}/trends")
def patient_trends(patient_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict:
    documents = _patient_document_query(db, user, patient_id).order_by(Document.created_at.asc()).all()
    return build_patient_trends(documents)


@app.get("/patients/{patient_id}/compare")
def patient_compare(patient_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict:
    documents = _patient_document_query(db, user, patient_id).order_by(Document.created_at.asc()).all()
    return compare_latest_report(documents)


@app.get("/search", response_model=list[SearchResult])
def search(q: str = Query(..., min_length=1), db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> list[SearchResult]:
    patient_id = user.patient_id if user.role == "patient" else None
    return [
        SearchResult(document=document, score=score, highlights=highlights)
        for document, score, highlights in search_documents(db, q, hospital_id=user.hospital_id, patient_id=patient_id)
    ]


@app.post("/demo/generate")
def generate_demo_report(user: User = Depends(require_admin)) -> dict[str, str]:
    path = write_demo_report(DATA_DIR / "demo_reports" / "sample_lab_report.txt")
    return {"path": str(path), "message": "Generated a public-safe synthetic lab report."}


def _patient_document_query(db: Session, user: User, patient_id: str):
    if user.role == "patient" and user.patient_id != patient_id:
        raise HTTPException(status_code=403, detail="Patient access denied.")
    return db.query(Document).filter(Document.hospital_id == user.hospital_id, Document.patient_id == patient_id)


def _can_access_document(user: User, document: Document) -> bool:
    if document.hospital_id != user.hospital_id:
        return False
    if user.role == "administrator":
        return True
    return user.role == "patient" and user.patient_id == document.patient_id


def _to_parsed_lab(result: LabResult) -> ParsedLabResult:
    return ParsedLabResult(
        test_name=result.test_name,
        value=result.value,
        unit=result.unit,
        reference_low=result.reference_low,
        reference_high=result.reference_high,
        reference_range=result.reference_range,
        status=result.status,
        confidence=result.confidence,
    )
