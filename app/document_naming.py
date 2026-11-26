import logging
import re
import unicodedata
from pathlib import Path


LOGGER = logging.getLogger(__name__)


_COMPANY_SUFFIXES = re.compile(
    r"(?:\s*(?:GmbH\s*&\s*Co\.?\s*KG|GmbH\s*&\s*Co\.?|"
    r"GmbH|AG|SE|KG|Ltd\.?|Inc\.?))+$",
    re.IGNORECASE,
)


def _truncate_at_word_boundary(value, max_length):
    if max_length <= 0:
        return ""
    words = value.split("_")
    retained = []
    for word in words:
        candidate = "_".join((*retained, word))
        if len(candidate) > max_length:
            break
        retained.append(word)
    return "_".join(retained)


def _ascii_component(value):
    value = str(value or "")
    value = (
        value.replace("ä", "ae")
        .replace("Ä", "Ae")
        .replace("ö", "oe")
        .replace("Ö", "Oe")
        .replace("ü", "ue")
        .replace("Ü", "Ue")
        .replace("ß", "ss")
        .replace("ẞ", "Ss")
    )
    value = unicodedata.normalize("NFKD", value)
    value = value.encode("ascii", "ignore").decode("ascii")
    value = re.sub(r"\s*\(m/w/d\)\s*", " ", value, flags=re.IGNORECASE)
    value = re.sub(r"[^A-Za-z0-9_\-\s]", " ", value)
    value = re.sub(r"\s+", "_", value.strip())
    value = re.sub(r"_+", "_", value)
    return value.strip("_-")


def build_cv_filename(name, company):
    candidate = _ascii_component(name) or "Candidate"
    normalized_company = str(company or "").strip()
    normalized_company = re.sub(
        r"\s*\(m/w/d\)\s*", " ", normalized_company, flags=re.IGNORECASE
    ).strip()
    normalized_company = _COMPANY_SUFFIXES.sub("", normalized_company).strip()
    employer = _ascii_component(normalized_company)
    if employer:
        available_company_length = 76 - len(candidate) - 1
        if available_company_length < 1:
            candidate = _truncate_at_word_boundary(candidate, 73) or "Candidate"
            employer = ""
        else:
            employer = _truncate_at_word_boundary(
                employer,
                available_company_length,
            )
        stem = f"{candidate}_{employer}" if employer else f"{candidate}_CV"
    else:
        candidate = _truncate_at_word_boundary(candidate, 73) or "Candidate"
        stem = f"{candidate}_CV"
    filename = f"{stem}.pdf"
    LOGGER.info(
        "CV filename company=%r final_filename=%s",
        company,
        filename,
    )
    return filename


def build_cover_letter_filename(cv_filename):
    stem = Path(cv_filename).stem
    suffix = "_Cover_Letter"
    available = max(1, 76 - len(suffix))
    return f"{_truncate_at_word_boundary(stem, available)}{suffix}.pdf"


def unique_cv_filename(output_directory, job_directory, name, company):
    """Return a filename that does not collide with another job's document."""
    base_filename = build_cv_filename(name, company)
    base_stem = Path(base_filename).stem
    output_directory = Path(output_directory)
    job_directory = Path(job_directory)
    existing = list(output_directory.rglob(base_filename))
    if not any(path.parent == job_directory for path in existing):
        if existing:
            suffix_number = 2
            while True:
                suffix = f"_{suffix_number}"
                stem = (
                    f"{_truncate_at_word_boundary(base_stem, 76 - len(suffix))}"
                    f"{suffix}"
                )
                filename = f"{stem}.pdf"
                if not any(output_directory.rglob(filename)):
                    LOGGER.info(
                        "CV filename company=%r final_filename=%s",
                        company,
                        filename,
                    )
                    return filename
                suffix_number += 1
    return base_filename
