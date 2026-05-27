from __future__ import annotations

import csv
from pathlib import Path


def preview_mimic_labevents_csv(path: Path, limit: int = 25) -> list[dict[str, str]]:
    """Preview credentialed MIMIC-IV lab-event exports without storing restricted data.

    This adapter intentionally does not ship data and should only be used locally
    by someone who has completed PhysioNet credentialing and signed the relevant
    data use agreement.
    """
    rows: list[dict[str, str]] = []
    with path.open(newline="", encoding="utf-8", errors="ignore") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            rows.append(
                {
                    "subject_id": row.get("subject_id", ""),
                    "hadm_id": row.get("hadm_id", ""),
                    "itemid": row.get("itemid", ""),
                    "valuenum": row.get("valuenum", ""),
                    "valueuom": row.get("valueuom", ""),
                    "flag": row.get("flag", ""),
                }
            )
            if len(rows) >= limit:
                break
    return rows

