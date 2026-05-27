from __future__ import annotations

import tempfile
from pathlib import Path


SUPPORTED_TEXT_TYPES = {"text/plain", "text/csv", "application/json"}
SUPPORTED_IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff"}


class OCRProcessingError(RuntimeError):
    pass


def extract_text_from_file(path: Path, content_type: str) -> str:
    suffix = path.suffix.lower()
    if content_type in SUPPORTED_TEXT_TYPES or suffix in {".txt", ".csv", ".json"}:
        return path.read_text(encoding="utf-8", errors="ignore")

    if suffix == ".pdf" or content_type == "application/pdf":
        pdf_text, sparse_pages = _extract_pdf_text(path)
        if not sparse_pages:
            return pdf_text
        ocr_text = _extract_pdf_pages_with_easyocr(path, sparse_pages)
        merged = "\n\n".join(part for part in [pdf_text, ocr_text] if part.strip())
        if merged.strip():
            return merged
        raise OCRProcessingError("No readable text was found in the PDF after embedded text extraction and OCR.")

    if suffix in SUPPORTED_IMAGE_SUFFIXES or content_type.startswith("image/"):
        return _extract_image_text(path)

    raise OCRProcessingError(f"Unsupported file type: {content_type or suffix}")


def _extract_pdf_text(path: Path) -> tuple[str, list[int]]:
    try:
        from pypdf import PdfReader
    except Exception as exc:  # pragma: no cover - dependency guard
        raise OCRProcessingError("pypdf is required for PDF text extraction.") from exc

    reader = PdfReader(str(path))
    pages: list[str] = []
    sparse_pages: list[int] = []
    for index, page in enumerate(reader.pages):
        page_text = page.extract_text() or ""
        if len(page_text.strip()) < 40:
            sparse_pages.append(index)
        else:
            pages.append(f"--- Page {index + 1} ---\n{page_text}")
    return "\n\n".join(pages), sparse_pages


def _extract_image_text(path: Path) -> str:
    try:
        import easyocr
    except Exception as exc:  # pragma: no cover - dependency guard
        raise OCRProcessingError("EasyOCR is required for scanned image OCR. Install backend requirements first.") from exc

    reader = easyocr.Reader(["en"], gpu=False)
    lines = reader.readtext(str(path), detail=0, paragraph=True)
    return "\n".join(lines)


def _extract_pdf_pages_with_easyocr(path: Path, page_indexes: list[int]) -> str:
    try:
        import pypdfium2 as pdfium
    except Exception as exc:  # pragma: no cover - dependency guard
        raise OCRProcessingError("pypdfium2 is required to OCR scanned PDF pages. Install backend requirements first.") from exc

    try:
        import easyocr
    except Exception as exc:  # pragma: no cover - dependency guard
        raise OCRProcessingError("EasyOCR is required to OCR scanned PDF pages. Install backend requirements first.") from exc

    reader = easyocr.Reader(["en"], gpu=False)
    pdf = pdfium.PdfDocument(str(path))
    extracted: list[str] = []
    with tempfile.TemporaryDirectory() as tmp_dir:
        for page_index in page_indexes:
            page = pdf[page_index]
            bitmap = page.render(scale=2.0)
            image = bitmap.to_pil()
            image_path = Path(tmp_dir) / f"page-{page_index + 1}.png"
            image.save(image_path)
            lines = reader.readtext(str(image_path), detail=0, paragraph=True)
            extracted.append(f"--- Page {page_index + 1} OCR ---\n" + "\n".join(lines))
    return "\n\n".join(extracted)
