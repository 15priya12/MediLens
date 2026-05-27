from app.services.lab_parser import parse_lab_results, parse_metadata


def test_parse_common_lab_rows_and_abnormal_statuses():
    text = """
    Patient Name: Demo Patient
    Patient ID: ML-123
    Report Date: 2026-05-27
    Hemoglobin 10.2 g/dL 13.0-17.0
    WBC 12.4 10^3/uL 4.0-11.0
    Sodium 138 mmol/L 135-145
    """

    metadata = parse_metadata(text)
    results = parse_lab_results(text)

    assert metadata["patient_name"] == "Demo Patient"
    assert metadata["patient_id"] == "ML-123"
    assert len(results) == 3
    assert results[0].test_name == "Hemoglobin"
    assert results[0].status == "low"
    assert results[1].status == "high"
    assert results[2].status == "normal"


def test_missing_range_is_ignored_for_lab_extraction():
    results = parse_lab_results("Hemoglobin 10.2 g/dL")

    assert results == []


def test_parse_vendor_multiline_lab_report_rows():
    text = """
    Test Results Units Biological Reference
    Glucose, Fasting
    Fluoride Plasma,Glucose Oxidase-Peroxidase
    (GOD-POD)
    83 mg/dL 70 - 99
    Triglycerides
    Cholesterol Oxidase 74 mg/dL < 150
    Vitamin D, 25-Hydroxy
    Serum,Chemiluminescent Microparticle
    Immunoassay (CMIA)
    8.9 ng/mL
    Deficient: < 20
    Insufficient: 20-30
    Sufficient: 30-100
    Mean Platelet Volume (MPV)
    Calculated 13.3 fL 7 - 13
    """

    results = parse_lab_results(text)
    by_name = {result.test_name: result for result in results}

    assert by_name["Glucose, Fasting"].value == 83
    assert by_name["Triglycerides"].reference_range == "<150"
    assert by_name["Vitamin D, 25-Hydroxy"].status == "low"
    mpv = next(result for result in results if result.test_name.startswith("Mean Platelet Volume"))
    assert mpv.status == "high"
