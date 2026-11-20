import json
import re
from pathlib import Path

from app.application_tracker import (
    prepare_application_from_evaluation,
    save_application_record,
)
from app.cover_letter_generator import generate_cover_letter
from app.cv_parser import parse_cv_text
from app.cv_tailoring import (
    generate_cv_tailoring_plan,
    generate_tailored_cv_pdf,
)
from app.pdf_reader import extract_text_from_pdf


def prepare_application(
    candidate,
    job,
    evaluation,
    output_directory="outputs/prepared_applications",
    cv_source_path=None,
):
    """
    Prepare and track an application after an explicit caller request.

    This agent does not submit applications or contact employers.
    """
    if evaluation["job_suitability"]["suitability"] == "Low Match":
        return prepare_application_from_evaluation(
            candidate,
            job,
            evaluation,
        )

    if cv_source_path:
        candidate = parse_cv_text(extract_text_from_pdf(cv_source_path))

    cover_letter = generate_cover_letter(candidate, job)
    tailoring_plan = generate_cv_tailoring_plan(candidate, job)

    safe_job_id = re.sub(
        r"[^A-Za-z0-9._-]+",
        "_",
        str(job.get("job_id") or job.get("job_title") or "job"),
    ).strip("._")
    job_directory = Path(output_directory) / (safe_job_id or "job")
    job_directory.mkdir(parents=True, exist_ok=True)

    cover_letter_path = job_directory / "cover_letter.txt"
    tailoring_plan_path = job_directory / "cv_tailoring_plan.json"
    tailored_cv_path = job_directory / "tailored_cv.pdf"
    application_info_path = job_directory / "application_info.json"

    cover_letter_path.write_text(cover_letter, encoding="utf-8")
    generate_tailored_cv_pdf(candidate, job, tailored_cv_path)
    tailoring_plan_path.write_text(
        json.dumps(tailoring_plan, indent=4, ensure_ascii=False),
        encoding="utf-8",
    )
    application_info = {
        "candidate": {
            key: candidate[key]
            for key in ("name", "email", "phone")
            if candidate.get(key)
        },
        "job": {
            key: job[key]
            for key in (
                "job_id",
                "job_title",
                "company",
                "location",
                "application_url",
            )
            if job.get(key)
        },
    }
    application_info_path.write_text(
        json.dumps(application_info, indent=4, ensure_ascii=False),
        encoding="utf-8",
    )

    application = prepare_application_from_evaluation(
        candidate,
        job,
        evaluation,
    )
    if application is None:
        return None

    for key in ("job_id", "location", "application_url"):
        if job.get(key):
            application[key] = job[key]
    application["match_review"] = {
        "suitability": evaluation["job_suitability"]["suitability"],
        "match_percentage": evaluation.get(
            "candidate_evaluation", {}
        ).get("job_match_percentage"),
        "review_reasons": list(
            evaluation["job_suitability"].get("review_reasons", [])
        ),
    }
    application["documents"] = {
        "tailored_cv": str(tailored_cv_path),
        "cover_letter": str(cover_letter_path),
        "application_info": str(application_info_path),
        "cv_tailoring_plan": str(tailoring_plan_path),
    }
    save_application_record(application)

    return {
        "application": application,
        "cover_letter_path": str(cover_letter_path),
        "tailored_cv_path": str(tailored_cv_path),
        "cv_tailoring_plan_path": str(tailoring_plan_path),
        "application_info_path": str(application_info_path),
    }
