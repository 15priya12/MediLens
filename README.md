# MediLens

MediLens is an AI-powered healthcare document intelligence prototype for lab-report-first clinical document workflows. It extracts OCR text, structures lab results, flags abnormal values, summarizes the report, stores processing history, and supports semantic-style search over past uploads.

> Research/demo only. MediLens is not a medical device and does not provide medical advice.

## What It Shows

- FastAPI document upload and structured JSON APIs
- EasyOCR-backed OCR pipeline with text/PDF fallbacks for lightweight demos
- Multi-page PDF handling with embedded-text extraction plus scanned-page OCR fallback
- Rule-assisted clinical lab extraction for CBC/CMP-style reports
- Abnormal lab-value detection against report reference ranges
- Ollama-backed diet chart generation with a local rule-based fallback
- Non-diagnostic patient-history style summary generation
- SQLite persistence for document history, extracted results, and local search-index vectors
- React + Vite interface for upload, review, diet planning, JSON inspection, and search
- Card-based diet workflow with restriction chips, deficiency-aware food suggestions, foods to limit, saved charts, and recipe search links
- Downloadable 7-day meal-plan chart with curated recipe links
- Patient-grouped report history, editable patient/report metadata, and report deletion
- Demo administrator/patient login portal with patient-scoped report access
- Trend analysis across reports: lab graphs, latest-vs-previous deltas, and longitudinal insights
- PDF meal-plan export from saved diet charts
- Synthetic public-safe lab report generator
- MIMIC-IV adapter stub for future credentialed CSV imports

## Project Structure

```text
backend/
  app/
    main.py                 FastAPI application and routes
    database.py             SQLite setup
    models.py               SQLAlchemy models
    schemas.py              Pydantic response schemas
    services/               OCR, parsing, summarization, search, demo data
  tests/                    Parser, abnormal detection, and API tests
frontend/
  src/                      React UI
demo_reports/               Public-safe sample lab report fixtures
docs/                       Architecture and API examples
```

## Quick Start

### Backend

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

The API will be available at `http://localhost:8000`.

### Frontend

```powershell
cd frontend
npm install
npm run dev
```

The UI will be available at `http://localhost:5173`.

## Lightweight Demo Without OCR Dependencies

Upload `demo_reports/sample_lab_report.txt` through the UI or API. Text uploads exercise the same extraction, abnormal-flagging, summary, persistence, JSON, and search pipeline without requiring EasyOCR.

For scanned images, install the backend requirements and ensure EasyOCR can download its model weights. If EasyOCR is unavailable, image uploads return a clear processing error instead of silently pretending OCR succeeded.

For scanned PDFs, MediLens renders sparse/no-text PDF pages with `pypdfium2` and runs EasyOCR on each page, so long blood-test reports are processed page by page. OCR can take time on long PDFs, especially the first run when EasyOCR downloads model weights.

## Optional Ollama Diet Plans

MediLens can generate diet charts from extracted lab findings using a local Ollama model.

```powershell
ollama serve
ollama pull llama3.1
```

By default the backend calls `http://localhost:11434/api/generate` with `llama3.1`. You can override this with:

```powershell
$env:OLLAMA_MODEL="mistral"
$env:OLLAMA_URL="http://localhost:11434/api/generate"
```

If Ollama is not running, MediLens still saves a lab-aware rule-based diet chart so the workflow remains usable.

## Core API

```http
POST /documents/upload
GET /documents
GET /documents/{id}
PATCH /documents/{id}
DELETE /documents/{id}
GET /documents/{id}/json
POST /documents/{id}/diet-plans
GET /documents/{id}/diet-plans
GET /diet-plans/{id}/pdf
POST /auth/login
GET /patients/{patient_id}/documents
GET /patients/{patient_id}/trends
GET /patients/{patient_id}/compare
GET /search?q=hemoglobin low
POST /demo/generate
```

Demo login:

- Administrator: choose `Administrator`, use any admin ID/password.
- Patient: choose `Patient`, enter the patient ID assigned on reports, such as `P-42`.

See `docs/api_examples.md` for example responses.

## Testing

```powershell
cd backend
pytest
```

The default tests avoid heavy OCR/model dependencies and focus on parser correctness, abnormal detection, JSON shape, and upload/search behavior with text fixtures.

## Dataset Notes

MediLens is designed to support public/deidentified clinical sources while avoiding committed patient data. MIMIC-IV includes hospital lab tables, and MIMIC-IV-Note includes deidentified clinical notes, but access requires PhysioNet credentialing and dataset-specific DUAs. The week-one demo therefore uses generated public-safe lab report documents and includes an adapter placeholder for future credentialed MIMIC-IV lab-event CSV imports.
