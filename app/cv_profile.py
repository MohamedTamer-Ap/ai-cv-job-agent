from pathlib import Path

import pymupdf

from app.cv_parser import parse_cv_text


def extract_candidate_profile(pdf_bytes):
    text = _extract_pdf_text(pdf_bytes)
    if not text.strip():
        raise ValueError(
            "No selectable text was found in the PDF. Scanned CVs need OCR "
            "before the app can extract a profile."
        )

    profile = parse_cv_text(text)
    if not profile["skills"]:
        raise ValueError(
            "No recognized skills were found in this CV. Check the PDF text "
            "or update the skill vocabulary before using it for matching."
        )
    return profile


def _extract_pdf_text(pdf_bytes):
    try:
        with pymupdf.open(stream=pdf_bytes, filetype="pdf") as document:
            if not document.page_count:
                raise ValueError("The PDF contains no pages.")
            return "\n".join(page.get_text() for page in document)
    except (pymupdf.FileDataError, pymupdf.EmptyFileError) as error:
        raise ValueError("The uploaded file is not a readable PDF.") from error


def save_uploaded_cv(pdf_bytes, destination):
    _extract_pdf_text(pdf_bytes)
    path = Path(destination)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.is_file() or path.read_bytes() != pdf_bytes:
        path.write_bytes(pdf_bytes)
