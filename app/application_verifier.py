from datetime import datetime, timezone
from pathlib import Path

import pymupdf

from app.application_assistant import (
    build_saved_application_answers,
    validate_application_answers,
)
from app.cv_tailoring import fact_check_generated_content


def verify_application_materials(
    application,
    profile,
    answers,
    *,
    explicit_answers_confirmed=False,
):
    documents = application.get("documents") or {}
    checks = {
        "tailored_cv_present": False,
        "cover_letter_present": False,
        "cv_facts_verified": False,
        "cover_letter_facts_verified": False,
        "form_answers_verified": False,
    }
    errors = []
    extracted = {}

    for key, check_name in (
        ("tailored_cv", "tailored_cv_present"),
        ("cover_letter", "cover_letter_present"),
    ):
        path = Path(str(documents.get(key) or ""))
        if not path.is_file():
            errors.append(f"{key} document is missing.")
            continue
        try:
            with pymupdf.open(path) as document:
                extracted[key] = "\n".join(
                    page.get_text() for page in document
                )
        except (OSError, pymupdf.FileDataError) as error:
            errors.append(f"{key} document could not be read: {error}")
            continue
        checks[check_name] = bool(extracted[key].strip())
        if not checks[check_name]:
            errors.append(f"{key} document contains no readable text.")

    if "tailored_cv" in extracted:
        rejected_skills, unsupported_claims = fact_check_generated_content(
            profile,
            {},
            extracted["tailored_cv"],
        )
        checks["cv_facts_verified"] = not rejected_skills and not unsupported_claims
        if rejected_skills:
            errors.append(
                "CV contains skills not found in the profile: "
                + ", ".join(sorted(set(rejected_skills)))
            )
        if unsupported_claims:
            errors.append("CV contains unsupported claims.")

    if "cover_letter" in extracted:
        rejected_skills, unsupported_claims = fact_check_generated_content(
            profile,
            {},
            extracted["cover_letter"],
        )
        checks["cover_letter_facts_verified"] = (
            not rejected_skills and not unsupported_claims
        )
        if rejected_skills:
            errors.append(
                "Cover letter contains skills not found in the profile: "
                + ", ".join(sorted(set(rejected_skills)))
            )
        if unsupported_claims:
            errors.append("Cover letter contains unsupported claims.")

    answer_validation = validate_application_answers(answers, profile)
    if answer_validation["errors"]:
        errors.extend(answer_validation["errors"])
    noncritical_answers_unconfirmed = (
        bool(answer_validation["warnings"])
        and not explicit_answers_confirmed
    )
    checks["form_answers_verified"] = (
        not answer_validation["errors"] and not noncritical_answers_unconfirmed
    )
    if noncritical_answers_unconfirmed:
        errors.append(
            "Review and explicitly confirm user-provided answers that are "
            "not sourced from the profile."
        )

    return {
        "passed": all(checks.values()),
        "checks": checks,
        "errors": errors,
        "warnings": answer_validation["warnings"],
        "verified_at": datetime.now(timezone.utc).isoformat(),
    }
