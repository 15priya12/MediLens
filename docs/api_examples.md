# API Examples

## Upload

```bash
curl -F "file=@demo_reports/sample_lab_report.txt" http://localhost:8000/documents/upload
```

## Structured JSON

```json
{
  "document_id": 1,
  "filename": "sample_lab_report.txt",
  "patient": {
    "name": "Demo Patient",
    "id": "ML-00042"
  },
  "report": {
    "date": "2026-05-27",
    "content_type": "text/plain",
    "status": "processed"
  },
  "lab_results": [
    {
      "test_name": "Hemoglobin",
      "value": 10.2,
      "unit": "g/dL",
      "reference_low": 13.0,
      "reference_high": 17.0,
      "reference_range": "13.0-17.0",
      "status": "low",
      "confidence": 0.88
    }
  ],
  "summary": "Abnormal values were detected: Hemoglobin 10.2 g/dL...",
  "disclaimer": "Research/demo only. This summary is not medical advice and must be reviewed by a qualified clinician."
}
```

## Search

```bash
curl "http://localhost:8000/search?q=hemoglobin%20low"
```

## Create Diet Plan

```bash
curl -X POST "http://localhost:8000/documents/1/diet-plans" \
  -H "Content-Type: application/json" \
  -d "{\"restrictions\":\"vegetarian, low sugar\",\"goals\":\"support glucose control and low hemoglobin\",\"model\":\"llama3.1\"}"
```

The API uses Ollama when available and falls back to a local rule-based generator when it is not.

Diet plans include both `plan_text` and `plan_json`. The frontend renders `plan_json` as a downloadable 7-day meal chart.

## Update Report Metadata

```bash
curl -X PATCH "http://localhost:8000/documents/1" \
  -H "Content-Type: application/json" \
  -d "{\"patient_name\":\"Alex Demo\",\"patient_id\":\"P-42\",\"report_date\":\"2026-05-27\",\"filename\":\"Annual blood report\"}"
```

## Delete Report

```bash
curl -X DELETE "http://localhost:8000/documents/1"
```

## Login

```bash
curl -X POST "http://localhost:8000/auth/login" \
  -H "Content-Type: application/json" \
  -d "{\"role\":\"patient\",\"user_id\":\"P-42\",\"password\":\"demo\"}"
```

## Patient Trends

```bash
curl "http://localhost:8000/patients/P-42/trends"
curl "http://localhost:8000/patients/P-42/compare"
```

## Download Diet Plan PDF

```bash
curl -o meal-plan.pdf "http://localhost:8000/diet-plans/1/pdf"
```
