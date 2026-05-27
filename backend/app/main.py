from __future__ import annotations

import shutil
from pathlib import Path

from fastapi import Depends, FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

from .database import Base, DATA_DIR, engine, ensure_sqlite_schema, get_db
from .models import DietPlan, Document, LabResult
from .schemas import DietPlanCreate, DietPlanRead, DocumentListItem, DocumentMetadataUpdate, DocumentRead, SearchResult, StructuredDocument
from .services.demo_data import write_demo_report
from .services.diet_planner import generate_diet_plan
from .services.lab_parser import parse_lab_results, parse_metadata
from .services.lab_parser import ParsedLabResult
from .services.ocr import OCRProcessingError, extract_text_from_file
from .services.search import build_search_text, create_search_index, search_documents
from .services.summarizer import DISCLAIMER, summarize_lab_report


UPLOAD_DIR = DATA_DIR / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

Base.metadata.create_all(bind=engine)
ensure_sqlite_schema()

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


@app.post("/documents/upload", response_model=DocumentRead)
async def upload_document(file: UploadFile = File(...), db: Session = Depends(get_db)) -> Document:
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
def list_documents(db: Session = Depends(get_db)) -> list[Document]:
    return db.query(Document).order_by(Document.created_at.desc()).all()


@app.get("/documents/{document_id}", response_model=DocumentRead)
def get_document(document_id: int, db: Session = Depends(get_db)) -> Document:
    document = db.get(Document, document_id)
    if not document:
        raise HTTPException(status_code=404, detail="Document not found.")
    return document


@app.patch("/documents/{document_id}", response_model=DocumentRead)
def update_document_metadata(document_id: int, request: DocumentMetadataUpdate, db: Session = Depends(get_db)) -> Document:
    document = get_document(document_id, db)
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
def delete_document(document_id: int, db: Session = Depends(get_db)) -> dict[str, str]:
    document = get_document(document_id, db)
    db.delete(document)
    db.commit()
    return {"status": "deleted"}


@app.get("/documents/{document_id}/json", response_model=StructuredDocument)
def get_document_json(document_id: int, db: Session = Depends(get_db)) -> StructuredDocument:
    document = get_document(document_id, db)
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
def list_diet_plans(document_id: int, db: Session = Depends(get_db)) -> list[DietPlan]:
    document = get_document(document_id, db)
    return document.diet_plans


@app.post("/documents/{document_id}/diet-plans", response_model=DietPlanRead)
def create_diet_plan(document_id: int, request: DietPlanCreate, db: Session = Depends(get_db)) -> DietPlan:
    document = get_document(document_id, db)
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


@app.get("/search", response_model=list[SearchResult])
def search(q: str = Query(..., min_length=1), db: Session = Depends(get_db)) -> list[SearchResult]:
    return [
        SearchResult(document=document, score=score, highlights=highlights)
        for document, score, highlights in search_documents(db, q)
    ]


@app.post("/demo/generate")
def generate_demo_report() -> dict[str, str]:
    path = write_demo_report(DATA_DIR / "demo_reports" / "sample_lab_report.txt")
    return {"path": str(path), "message": "Generated a public-safe synthetic lab report."}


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
