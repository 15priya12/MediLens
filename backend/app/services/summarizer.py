from .lab_parser import STATUS_CRITICAL, STATUS_HIGH, STATUS_LOW, ParsedLabResult


DISCLAIMER = "Research/demo only. This summary is not medical advice and must be reviewed by a qualified clinician."


def summarize_lab_report(results: list[ParsedLabResult]) -> str:
    if not results:
        return f"No structured lab values were confidently extracted. {DISCLAIMER}"

    abnormal = [result for result in results if result.status in {STATUS_LOW, STATUS_HIGH, STATUS_CRITICAL}]
    critical = [result for result in abnormal if result.status == STATUS_CRITICAL]

    if not abnormal:
        return f"Extracted {len(results)} lab values. No values were outside the provided reference ranges. {DISCLAIMER}"

    highlighted = ", ".join(_format_result(item) for item in abnormal[:5])
    severity = "Critical values were detected" if critical else "Abnormal values were detected"
    return f"{severity}: {highlighted}. Extracted {len(results)} total lab values. {DISCLAIMER}"


def _format_result(item: ParsedLabResult) -> str:
    value = f"{item.value:g}" if item.value is not None else "unknown"
    return f"{item.test_name} {value} {item.unit or ''}".strip()
