from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class DemoLab:
    name: str
    value: float
    unit: str
    reference: str


DEMO_LABS = [
    DemoLab("Hemoglobin", 10.2, "g/dL", "13.0-17.0"),
    DemoLab("WBC", 12.4, "10^3/uL", "4.0-11.0"),
    DemoLab("Platelets", 245, "10^3/uL", "150-450"),
    DemoLab("Glucose", 168, "mg/dL", "70-110"),
    DemoLab("Creatinine", 1.1, "mg/dL", "0.6-1.3"),
    DemoLab("Sodium", 138, "mmol/L", "135-145"),
    DemoLab("Potassium", 3.4, "mmol/L", "3.5-5.1"),
]


def render_demo_report_text() -> str:
    lines = [
        "MediLens Synthetic Clinical Laboratory Report",
        "Patient Name: Demo Patient",
        "Patient ID: ML-00042",
        "Report Date: 2026-05-27",
        "",
        "Test Result Unit Reference Range",
    ]
    for lab in DEMO_LABS:
        value = f"{lab.value:g}"
        lines.append(f"{lab.name} {value} {lab.unit} {lab.reference}")
    lines.extend(
        [
            "",
            "Note: This generated sample contains no real patient information.",
            "Research/demo only. Not medical advice.",
        ]
    )
    return "\n".join(lines)


def write_demo_report(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_demo_report_text(), encoding="utf-8")
    return path

