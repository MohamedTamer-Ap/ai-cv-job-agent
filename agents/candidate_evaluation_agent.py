from app.matching_engine import (
    compare_experience,
    compare_education,
    generate_matching_report,
)
from agents.cv_review_agent import review_candidate_cv


def evaluate_candidate_for_job(candidate, job, matching_report=None):

    cv_review = review_candidate_cv(candidate)

    if matching_report is None:
        matching_report = generate_matching_report(candidate, job)

    experience_report = compare_experience(candidate, job)
    education_report = compare_education(candidate, job)

    evaluation = {
        "candidate_name": candidate.get("name", "Unknown"),
        "job_title": job.get("job_title", "Unknown"),
        "cv_review_score": cv_review["score"],
        "job_match_percentage": matching_report.get(
            "match_percentage",
            matching_report.get("candidate_match_percentage", 0)
        ),
        "matched_skills": _skill_names(matching_report.get("matched_skills", [])),
        "missing_skills": _skill_names(matching_report.get("missing_skills", [])),
        "cv_strengths": cv_review["strengths"],
        "candidate_experience_years": experience_report["candidate_years"],
        "required_experience": experience_report["required_experience"],
        "meets_experience_requirement": experience_report["meets_requirement"],
        "candidate_education": education_report["candidate_education"],
        "required_education": education_report["required_education"],
        "meets_education_requirement": education_report["meets_requirement"],
        "cv_weaknesses": cv_review["weaknesses"],
        "classified_requirement_count": matching_report.get(
            "classified_requirement_count",
            len(matching_report.get("matched_skills", []))
            + len(matching_report.get("missing_skills", [])),
        ),
    }

    if "matched_groups" in matching_report:
        evaluation["matched_groups"] = matching_report["matched_groups"]
        evaluation["unmatched_groups"] = matching_report["unmatched_groups"]
        evaluation["requirements_source"] = matching_report.get(
            "requirements_source"
        )

    return evaluation


def _skill_names(skills):
    return [
        skill.get("skill", "") if isinstance(skill, dict) else skill
        for skill in skills
    ]
