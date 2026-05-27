from __future__ import annotations

import re
from dataclasses import dataclass


STATUS_LOW = "low"
STATUS_NORMAL = "normal"
STATUS_HIGH = "high"
STATUS_CRITICAL = "critical"
STATUS_UNKNOWN = "unknown"

CRITICAL_LIMITS = {
    "hemoglobin": (7.0, 20.0),
    "platelets": (50.0, 1000.0),
    "glucose": (50.0, 400.0),
    "sodium": (120.0, 160.0),
    "potassium": (2.8, 6.2),
    "creatinine": (None, 5.0),
}

KNOWN_TEST_ALIASES = {
    "hgb": "Hemoglobin",
    "hb": "Hemoglobin",
    "wbc": "WBC",
    "rbc": "RBC",
    "plt": "Platelets",
    "platelet count": "Platelets",
    "creat": "Creatinine",
}

LINE_PATTERN = re.compile(
    r"^(?P<name>[A-Za-z][A-Za-z0-9 /().%-]{1,45}?)\s+"
    r"(?P<value>[<>]?\s*-?\d+(?:\.\d+)?)\s*"
    r"(?P<unit>[A-Za-z/%0-9^.\-]+)?\s+"
    r"(?P<range>(?:\d+(?:\.\d+)?\s*[-–]\s*\d+(?:\.\d+)?)|(?:<\s*\d+(?:\.\d+)?)|(?:>\s*\d+(?:\.\d+)?))",
    re.IGNORECASE,
)

VALUE_RANGE_PATTERN = re.compile(
    r"^(?P<prefix>.*?)\s*"
    r"(?P<value>[<>]?\s*-?\d+(?:\.\d+)?)\s*"
    r"(?P<unit>[A-Za-z/%µμ0-9^.\-³]+|Ratio)?\s+"
    r"(?P<range>(?:<?\s*\d+(?:\.\d+)?\s*[-–]\s*\d+(?:\.\d+)?)|(?:<\s*\d+(?:\.\d+)?)|(?:>\s*\d+(?:\.\d+)?))\s*$",
    re.IGNORECASE,
)

VITAMIN_D_VALUE_PATTERN = re.compile(r"^(?P<value>\d+(?:\.\d+)?)\s*(?P<unit>ng/mL)\s*$", re.IGNORECASE)

META_PATTERNS = {
    "patient_name": re.compile(r"patient\s*(?:name)?\s*[:\-]\s*(.+)", re.IGNORECASE),
    "patient_id": re.compile(r"(?:patient|mrn)\s*(?:id|no\.?)\s*[:\-]\s*([A-Za-z0-9\-]+)", re.IGNORECASE),
    "report_date": re.compile(r"(?:report|collection|date)\s*(?:date)?\s*[:\-]\s*([A-Za-z0-9, /\-]+)", re.IGNORECASE),
}


@dataclass
class ParsedLabResult:
    test_name: str
    value: float | None
    unit: str | None
    reference_low: float | None
    reference_high: float | None
    reference_range: str | None
    status: str
    confidence: float


def normalize_test_name(name: str) -> str:
    clean = re.sub(r"\s+", " ", name.strip(" :-|"))
    alias = KNOWN_TEST_ALIASES.get(clean.lower())
    return alias or clean.title().replace("Wbc", "WBC").replace("Rbc", "RBC")


def parse_number(raw: str | None) -> float | None:
    if not raw:
        return None
    match = re.search(r"-?\d+(?:\.\d+)?", raw)
    return float(match.group()) if match else None


def parse_reference_range(raw: str | None) -> tuple[float | None, float | None, str | None]:
    if not raw:
        return None, None, None
    normalized = raw.replace("–", "-").replace("\x00", "-").replace(" ", "")
    if "-" in normalized:
        low, high = normalized.split("-", 1)
        return parse_number(low), parse_number(high), normalized
    if normalized.startswith("<"):
        return None, parse_number(normalized), normalized
    if normalized.startswith(">"):
        return parse_number(normalized), None, normalized
    return None, None, normalized


def normalize_unit(raw: str | None) -> str | None:
    if not raw:
        return None
    normalized = raw.strip()
    replacements = {
        "µ": "u",
        "μ": "u",
        "Âµ": "u",
        "Î¼": "u",
        "痢": "u",
        "焚": "u",
        "³": "3",
        "Â³": "3",
        "ł": "3",
    }
    for old, new in replacements.items():
        normalized = normalized.replace(old, new)
    normalized = "".join(char for char in normalized if ord(char) < 128)
    return normalized or None


def classify_status(test_name: str, value: float | None, low: float | None, high: float | None) -> str:
    if value is None:
        return STATUS_UNKNOWN

    critical_low, critical_high = _critical_bounds_for(test_name)
    if critical_low is not None and value < critical_low:
        return STATUS_CRITICAL
    if critical_high is not None and value > critical_high:
        return STATUS_CRITICAL

    if low is not None and value < low:
        return STATUS_LOW
    if high is not None and value > high:
        return STATUS_HIGH
    if low is not None or high is not None:
        return STATUS_NORMAL
    return STATUS_UNKNOWN


def parse_metadata(text: str) -> dict[str, str | None]:
    metadata: dict[str, str | None] = {
        "patient_name": None,
        "patient_id": None,
        "report_date": None,
    }
    for line in text.splitlines():
        stripped = line.strip()
        for key, pattern in META_PATTERNS.items():
            if metadata[key]:
                continue
            match = pattern.search(stripped)
            if match:
                metadata[key] = match.group(1).strip()
    return metadata


def parse_lab_results(text: str) -> list[ParsedLabResult]:
    results: list[ParsedLabResult] = []
    seen: set[tuple[str, float | None, str | None]] = set()
    name_buffer: list[str] = []
    lines = [_clean_ocr_line(raw_line) for raw_line in text.splitlines()]

    for index, line in enumerate(lines):
        if not line or _looks_like_header(line):
            continue
        if _looks_like_reference_table_row(line):
            name_buffer = []
            continue

        match = LINE_PATTERN.search(line)
        if not match:
            split_match = VALUE_RANGE_PATTERN.search(line)
            if split_match and name_buffer:
                name = normalize_test_name(" ".join(name_buffer))
                value = parse_number(split_match.group("value"))
                unit = normalize_unit(split_match.group("unit"))
                low, high, reference = parse_reference_range(split_match.group("range"))
                status = classify_status(name, value, low, high)
                _append_result(results, seen, name, value, unit, low, high, reference, status, 0.82)
                name_buffer = []
                continue

            vitamin_d_match = VITAMIN_D_VALUE_PATTERN.search(line)
            if vitamin_d_match and _buffer_mentions(name_buffer, "vitamin d"):
                name = normalize_test_name(" ".join(name_buffer))
                value = parse_number(vitamin_d_match.group("value"))
                unit = normalize_unit(vitamin_d_match.group("unit"))
                reference = _vitamin_d_reference(lines[index + 1 : index + 6])
                low, high, reference_range = parse_reference_range(reference)
                status = classify_status(name, value, low, high)
                _append_result(results, seen, name, value, unit, low, high, reference_range, status, 0.78)
                name_buffer = []
                continue

            if _is_probable_test_name(line):
                name_buffer.append(line)
                name_buffer = name_buffer[-3:]
            elif _is_method_line(line):
                continue
            else:
                name_buffer = []
            continue

        raw_name = match.group("name")
        name = normalize_test_name(raw_name)
        if name_buffer and _is_method_line(raw_name):
            name = normalize_test_name(" ".join(name_buffer))
        value = parse_number(match.group("value"))
        unit = normalize_unit(match.group("unit"))
        low, high, reference = parse_reference_range(match.group("range"))
        status = classify_status(name, value, low, high)
        _append_result(results, seen, name, value, unit, low, high, reference, status, 0.88)
        name_buffer = []

    return results


def _append_result(
    results: list[ParsedLabResult],
    seen: set[tuple[str, float | None, str | None]],
    name: str,
    value: float | None,
    unit: str | None,
    low: float | None,
    high: float | None,
    reference: str | None,
    status: str,
    confidence: float,
) -> None:
        key = (name.lower(), value, unit)
        if key in seen:
            return
        seen.add(key)

        results.append(
            ParsedLabResult(
                test_name=name,
                value=value,
                unit=unit,
                reference_low=low,
                reference_high=high,
                reference_range=reference,
                status=status,
                confidence=confidence,
            )
        )


def _clean_ocr_line(line: str) -> str:
    replacements = {
        "|": " ",
        "  ": " ",
        "l0": "10",
        "O.": "0.",
        "\x00": " - ",
        "μ": "µ",
    }
    clean = line.strip()
    for old, new in replacements.items():
        clean = clean.replace(old, new)
    return re.sub(r"\s+", " ", clean)


def _looks_like_header(line: str) -> bool:
    lower = line.lower()
    return (
        lower in {"test result unit reference range", "test results units biological reference", "test value unit reference range"}
        or lower.startswith("reference")
        or lower.startswith("page ")
        or lower in {"biochemistry", "immunology", "hematology", "clinical pathology"}
    )


def _critical_bounds_for(test_name: str) -> tuple[float | None, float | None]:
    normalized = test_name.lower()
    if normalized in CRITICAL_LIMITS:
        return CRITICAL_LIMITS[normalized]
    if normalized in {"hemoglobin - hb", "haemoglobin - hb"}:
        return CRITICAL_LIMITS["hemoglobin"]
    if normalized == "platelet count":
        return CRITICAL_LIMITS["platelets"]
    return None, None


def _is_method_line(line: str) -> bool:
    lower = line.lower()
    method_terms = [
        "calculated",
        "method",
        "assay",
        "oxidase",
        "peroxidase",
        "colorimetric",
        "chemiluminescent",
        "impedance",
        "photometry",
        "spectrophotometry",
        "serum,",
        "plasma,",
        "urine,",
        "aminotransferase",
        "dehydrogenase",
        "diazo",
        "urease",
        "biuret",
        "bromo",
        "cyanide-free",
        "flow cytometry",
        "cmia",
        "god",
        "pod",
        "aminohydrolase",
        "esterase",
        "pyridoxal",
        "phosphate",
        "szaz",
    ]
    return any(term in lower for term in method_terms)


def _is_probable_test_name(line: str) -> bool:
    lower = line.lower()
    if len(line) < 3 or len(line) > 80:
        return False
    if line.endswith(".") or line.endswith(":"):
        return False
    digit_allowed_terms = ("vitamin", "hba1c", "t3", "t4", "25", "ph")
    if re.search(r"\d", line) and not any(term in lower for term in digit_allowed_terms):
        return False
    if _is_method_line(line):
        return False
    skip_terms = [
        "orchard healthcare",
        "reported:",
        "partner:",
        "remarks",
        "clinical significance",
        "references:",
        "available in",
        "google",
        "doctor",
        "signature",
        "note:",
        "sample",
        "collected:",
    ]
    return not any(term in lower for term in skip_terms)


def _buffer_mentions(name_buffer: list[str], needle: str) -> bool:
    return needle in " ".join(name_buffer).lower()


def _vitamin_d_reference(next_lines: list[str]) -> str | None:
    for line in next_lines:
        clean = _clean_ocr_line(line)
        if clean.lower().startswith("sufficient:"):
            match = re.search(r"(\d+(?:\.\d+)?)\s*[-–]\s*(\d+(?:\.\d+)?)", clean)
            if match:
                return f"{match.group(1)}-{match.group(2)}"
    return "30-100"


def _looks_like_reference_table_row(line: str) -> bool:
    lower = line.lower()
    starts = (
        "optimal ",
        "above optimal",
        "borderline ",
        "high ",
        "very high ",
        "deficient:",
        "insufficient:",
        "sufficient:",
        "potential toxicity:",
        "1st trimester",
        "2nd trimester",
        "3rd trimester",
    )
    return lower.startswith(starts)
