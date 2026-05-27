from __future__ import annotations

from datetime import datetime
from statistics import mean

from ..models import Document


WATCH_TERMS = ["hemoglobin", "hba1c", "creatinine", "vitamin d", "glucose", "cholesterol", "tsh"]


def build_patient_trends(documents: list[Document]) -> dict:
    ordered = sorted(documents, key=_document_sort_key)
    series: dict[str, list[dict]] = {}
    for document in ordered:
        label = document.report_date or document.created_at.date().isoformat()
        for result in document.lab_results:
            key = _canonical_lab_name(result.test_name)
            if not _should_track(key):
                continue
            series.setdefault(key, []).append(
                {
                    "document_id": document.id,
                    "date": label,
                    "value": result.value,
                    "unit": result.unit,
                    "status": result.status,
                    "reference_range": result.reference_range,
                }
            )

    return {
        "patient": {
            "id": ordered[-1].patient_id if ordered else None,
            "name": ordered[-1].patient_name if ordered else None,
        },
        "report_count": len(ordered),
        "series": series,
        "insights": _trend_insights(series),
    }


def compare_latest_report(documents: list[Document]) -> dict:
    ordered = sorted(documents, key=_document_sort_key)
    if len(ordered) < 2:
        return {"available": False, "changes": [], "summary": "At least two reports are needed for comparison."}
    previous, latest = ordered[-2], ordered[-1]
    previous_results = {_canonical_lab_name(result.test_name): result for result in previous.lab_results if result.value is not None}
    changes = []
    for result in latest.lab_results:
        key = _canonical_lab_name(result.test_name)
        old = previous_results.get(key)
        if not old or result.value is None or old.value in (None, 0):
            continue
        delta = result.value - old.value
        percent = round((delta / old.value) * 100, 1)
        changes.append(
            {
                "test_name": key,
                "previous": old.value,
                "latest": result.value,
                "unit": result.unit or old.unit,
                "delta": round(delta, 2),
                "percent_change": percent,
                "latest_status": result.status,
            }
        )
    changes.sort(key=lambda item: abs(item["percent_change"]), reverse=True)
    return {
        "available": True,
        "previous_report_id": previous.id,
        "latest_report_id": latest.id,
        "changes": changes[:12],
        "summary": f"Compared {previous.report_date or previous.filename} with {latest.report_date or latest.filename}.",
    }


def _trend_insights(series: dict[str, list[dict]]) -> list[str]:
    insights: list[str] = []
    for name, points in series.items():
        numeric = [point for point in points if point["value"] is not None]
        if len(numeric) < 2:
            continue
        first, latest = numeric[0], numeric[-1]
        if first["value"] not in (None, 0):
            percent = round(((latest["value"] - first["value"]) / first["value"]) * 100, 1)
            direction = "improved" if latest["status"] == "normal" and first["status"] != "normal" else "changed"
            insights.append(f"{name} {direction} by {percent}% from {first['date']} to {latest['date']}.")
        if len(numeric) >= 3:
            deltas = [numeric[index + 1]["value"] - numeric[index]["value"] for index in range(len(numeric) - 1)]
            if all(delta > 0 for delta in deltas):
                insights.append(f"{name} has risen consistently across {len(numeric)} reports.")
            if all(delta < 0 for delta in deltas):
                insights.append(f"{name} has fallen consistently across {len(numeric)} reports.")
        if latest["status"] in {"high", "low", "critical"}:
            insights.append(f"{name} is currently {latest['status']} at {latest['value']} {latest.get('unit') or ''}.")
    return insights[:10] or ["Upload multiple dated reports for trend insights."]


def _canonical_lab_name(name: str) -> str:
    lower = name.lower()
    if "hemoglobin" in lower or "haemoglobin" in lower:
        return "Hemoglobin"
    if "hba1c" in lower or "glycated" in lower:
        return "HbA1c"
    if "creatinine" in lower:
        return "Creatinine"
    if "vitamin d" in lower:
        return "Vitamin D"
    if "glucose" in lower:
        return "Glucose"
    if "cholesterol" in lower and "ratio" not in lower:
        return name
    if "tsh" in lower or "thyroid stimulating" in lower:
        return "TSH"
    return name


def _should_track(name: str) -> bool:
    return any(term in name.lower() for term in WATCH_TERMS)


def _document_sort_key(document: Document) -> tuple[datetime, int]:
    if document.report_date:
        for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y", "%B %d, %Y"):
            try:
                return datetime.strptime(document.report_date.strip(), fmt), document.id
            except ValueError:
                pass
    return document.created_at.replace(tzinfo=None), document.id
