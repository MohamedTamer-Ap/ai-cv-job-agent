import textwrap
from pathlib import Path

import pymupdf


def identify_relevant_skills(candidate, job):

    candidate_skills = candidate.get("skills", [])
    required_skills = job.get("required_skills", [])

    relevant_skills = []

    for skill in candidate_skills:

        if skill.lower() in [
            required.lower() for required in required_skills
        ]:
            relevant_skills.append(skill)

    return relevant_skills


def generate_cv_tailoring_plan(candidate, job):

    relevant_skills = identify_relevant_skills(candidate, job)
    candidate_skills = candidate.get("skills", [])
    required_skills = job.get("required_skills", [])

    tailoring_plan = {
        "candidate_name": candidate.get("name", ""),
        "job_title": job.get("job_title", ""),
        "skills_to_highlight": relevant_skills,
        "missing_skills": [
            skill for skill in required_skills
            if skill.lower() not in [
                candidate_skill.lower()
                for candidate_skill in candidate_skills
            ]
        ]
    }

    return tailoring_plan


def generate_tailored_cv_pdf(candidate, job, output_path):
    candidate_name = str(candidate.get("name") or "").strip()
    if not candidate_name:
        raise ValueError("A candidate name is required to generate a CV.")

    candidate_skills = candidate.get("skills", [])
    relevant_skills = identify_relevant_skills(candidate, job)
    other_skills = [
        skill for skill in candidate_skills
        if skill not in relevant_skills
    ]
    experience = candidate.get("experience", "").strip()
    education = candidate.get("education", "").strip()
    if not (candidate_skills or experience or education):
        raise ValueError(
            "The candidate profile has no experience, education, "
            "or skills to include in the CV."
        )

    page_width = 595
    page_height = 842
    left_margin = 50
    body_width = 88
    y = 55
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with pymupdf.open() as document:
        page = document.new_page(width=page_width, height=page_height)

        def ensure_space(required_height):
            nonlocal page, y
            if y + required_height > page_height - 45:
                page = document.new_page(width=page_width, height=page_height)
                y = 55

        def add_text(value, *, size=10, bold=False, spacing=4):
            nonlocal y
            font = "hebo" if bold else "helv"
            for line in textwrap.wrap(
                str(value),
                width=body_width,
                break_long_words=True,
                break_on_hyphens=True,
            ) or [""]:
                ensure_space(size + spacing)
                page.insert_text(
                    (left_margin, y + size),
                    line,
                    fontname=font,
                    fontsize=size,
                )
                y += size + spacing

        add_text(candidate_name, size=20, bold=True, spacing=2)
        add_text(
            f"Target role: {job.get('job_title', 'Not specified')}"
            + (
                f" at {job['company']}"
                if job.get("company")
                else ""
            ),
            size=11,
            spacing=8,
        )

        contact_details = [
            candidate[key].strip()
            for key in ("email", "phone")
            if candidate.get(key)
        ]
        if contact_details:
            add_text(" | ".join(contact_details), spacing=10)

        def add_section(title, values):
            nonlocal y
            if not values:
                return
            ensure_space(28)
            y += 6
            add_text(title.upper(), size=12, bold=True, spacing=5)
            for value in values:
                add_text(value, spacing=5)

        add_section("Relevant skills", relevant_skills)
        add_section("Other skills", other_skills)
        add_section(
            "Experience",
            [experience] if experience else [],
        )
        add_section(
            "Education",
            [education] if education else [],
        )

        document.save(output_path)