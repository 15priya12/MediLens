from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_health_endpoint():
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_upload_text_report_and_search():
    report = b"""
    MediLens Synthetic Clinical Laboratory Report
    Patient Name: Demo Patient
    Patient ID: ML-00042
    Report Date: 2026-05-27
    Hemoglobin 10.2 g/dL 13.0-17.0
    Glucose 168 mg/dL 70-110
    Sodium 138 mmol/L 135-145
    """

    upload = client.post(
        "/documents/upload",
        files={"file": ("sample_lab_report.txt", report, "text/plain")},
    )

    assert upload.status_code == 200
    payload = upload.json()
    assert payload["patient_name"] == "Demo Patient"
    assert len(payload["lab_results"]) == 3
    assert {result["status"] for result in payload["lab_results"]} >= {"low", "high", "normal"}

    structured = client.get(f"/documents/{payload['id']}/json")
    assert structured.status_code == 200
    assert structured.json()["disclaimer"].startswith("Research/demo only")

    search = client.get("/search", params={"q": "hemoglobin low"})
    assert search.status_code == 200
    assert len(search.json()) >= 1


def test_create_and_list_diet_plan_for_report():
    report = b"""
    Patient Name: Diet Demo
    Patient ID: ML-DIET
    Report Date: 2026-05-27
    Hemoglobin 10.2 g/dL 13.0-17.0
    Glucose 168 mg/dL 70-110
    """

    upload = client.post(
        "/documents/upload",
        files={"file": ("diet_lab_report.txt", report, "text/plain")},
    )
    document_id = upload.json()["id"]

    create = client.post(
        f"/documents/{document_id}/diet-plans",
        json={
            "restrictions": "Vegetarian, low sugar",
            "goals": "Support glucose control and low hemoglobin",
            "model": "missing-local-model",
        },
    )

    assert create.status_code == 200
    plan = create.json()
    assert plan["document_id"] == document_id
    assert "7-day meal chart" in plan["plan_text"]
    assert plan["plan_json"] is not None
    assert plan["model_name"] in {"rule-based-fallback", "ollama:missing-local-model"}

    listed = client.get(f"/documents/{document_id}/diet-plans")
    assert listed.status_code == 200
    assert len(listed.json()) >= 1


def test_update_metadata_and_delete_report():
    upload = client.post(
        "/documents/upload",
        files={"file": ("metadata_report.txt", b"Hemoglobin 12.4 g/dL 12-15", "text/plain")},
    )
    document_id = upload.json()["id"]

    update = client.patch(
        f"/documents/{document_id}",
        json={"patient_name": "Alex Demo", "patient_id": "P-42", "report_date": "2026-05-27", "filename": "Annual blood report"},
    )

    assert update.status_code == 200
    assert update.json()["patient_name"] == "Alex Demo"
    assert update.json()["filename"] == "Annual blood report"

    delete = client.delete(f"/documents/{document_id}")
    assert delete.status_code == 200

    missing = client.get(f"/documents/{document_id}")
    assert missing.status_code == 404
