import json
import re
import tempfile
from pathlib import Path

import pymupdf

from app.application_assistant import build_saved_application_answers
from app.application_verifier import verify_application_materials
from app.application_tracker import (
    prepare_application_from_evaluation,
    save_application_record,
)
from app.cover_letter_generator import generate_cover_letter
from app.document_naming import (
    build_cover_letter_filename,
    unique_cv_filename,
)
from app.cv_parser import parse_cv_text
from app.cv_tailoring import (
    fact_check_generated_content,
    generate_cv_tailoring_plan,
    generate_tailored_cv_pdf,
)
from app.pdf_reader import extract_text_from_pdf


def _write_cover_letter_pdf(text, output_path):
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    page_width = 595
    page_height = 842
    margin = 52
    font_size = 11
    line_height = 16
    usable_width = page_width - 2 * margin

    with pymupdf.open() as document:
        page = document.new_page(width=page_width, height=page_height)
        y = margin
        for paragraph in text.splitlines():
            words = paragraph.split()
            lines = []
            current_line = ""
            for word in words:
                candidate_line = f"{current_line} {word}".strip()
                if (
                    current_line
                    and pymupdf.get_text_length(
                        candidate_line,
                        fontname="helv",
                        fontsize=font_size,
                    ) > usable_width
                ):
                    lines.append(current_line)
                    current_line = word
                else:
                    current_line = candidate_line
            if current_line:
                lines.append(current_line)
            if not lines:
                lines.append("")

            for line in lines:
                if y + line_height > page_height - margin:
                    page = document.new_page(width=page_width, height=page_height)
                    y = margin
                if line:
                    page.insert_text(
                        (margin, y + font_size),
                        line,
                        fontname="helv",
                        fontsize=font_size,
                        color=(0.16, 0.18, 0.21),
                    )
                y += line_height
            y += 8
        document.save(output_path)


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

    cv_filename = unique_cv_filename(
        output_directory,
        job_directory,
        candidate.get("name"),
        job.get("company"),
    )
    cover_letter_filename = build_cover_letter_filename(cv_filename)
    cover_letter_path = job_directory / cover_letter_filename
    tailoring_plan_path = job_directory / "cv_tailoring_plan.json"
    tailored_cv_path = job_directory / cv_filename
    application_info_path = job_directory / "application_info.json"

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
        "saved_answers": build_saved_application_answers(candidate),
    }

    Path(output_directory).mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix=".application-review-",
        dir=output_directory,
    ) as staging_directory:
        staging_path = Path(staging_directory)
        staged_cv = staging_path / cv_filename
        staged_cover_letter = staging_path / cover_letter_filename
        staged_plan = staging_path / tailoring_plan_path.name
        staged_info = staging_path / application_info_path.name

        generate_tailored_cv_pdf(candidate, job, staged_cv)
        _write_cover_letter_pdf(cover_letter, staged_cover_letter)
        rejected_skills, unsupported_claims = fact_check_generated_content(
            candidate,
            job,
            cover_letter,
        )
        if rejected_skills:
            raise ValueError(
                "The cover letter contains skills not found in the parsed "
                "profile: " + ", ".join(sorted(set(rejected_skills)))
            )
        if unsupported_claims:
            raise ValueError(
                "The cover letter contains unsupported profile claims: "
                + " | ".join(unsupported_claims[:5])
            )
        verification = verify_application_materials(
            {
                "documents": {
                    "tailored_cv": str(staged_cv),
                    "cover_letter": str(staged_cover_letter),
                }
            },
            candidate,
            application_info["saved_answers"],
        )
        if not verification["passed"]:
            raise ValueError(
                "The Verifier rejected the application materials: "
                + "; ".join(verification["errors"])
            )
        application_info["verification"] = verification
        staged_plan.write_text(
            json.dumps(tailoring_plan, indent=4, ensure_ascii=False),
            encoding="utf-8",
        )
        staged_info.write_text(
            json.dumps(application_info, indent=4, ensure_ascii=False),
            encoding="utf-8",
        )

        staged_cv.replace(tailored_cv_path)
        staged_cover_letter.replace(cover_letter_path)
        staged_plan.replace(tailoring_plan_path)
        staged_info.replace(application_info_path)

    application = prepare_application_from_evaluation(candidate, job, evaluation)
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
    application["verification"] = verification
    save_application_record(application)

    return {
        "application": application,
        "cover_letter_path": str(cover_letter_path),
        "tailored_cv_path": str(tailored_cv_path),
        "cv_tailoring_plan_path": str(tailoring_plan_path),
        "application_info_path": str(application_info_path),
    }
