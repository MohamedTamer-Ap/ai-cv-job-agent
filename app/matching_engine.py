
from app.job_matcher import match_candidate_to_job
from app.job_analyzer import compare_job_skills


def compare_experience(candidate, job):
    candidate_experience = candidate.get("experience", "").casefold()
    required_experience = job.get("experience_required", "")

    import re

    year_pattern = r"(\d+)\s*(?:[-–—]\s*\d+\s*)?(?:\+|plus)?\s*(?:years?|jahre?)?"
    match = re.search(year_pattern, candidate_experience)

    if not match:
        return {
            "candidate_years": None,
            "required_experience": required_experience,
            "meets_requirement": None
        }

    candidate_years = int(match.group(1))

    required_match = re.search(
        year_pattern,
        required_experience.casefold()
    )

    if not required_match:
        return {
            "candidate_years": candidate_years,
            "required_experience": required_experience,
            "meets_requirement": None
        }

    minimum_years = int(required_match.group(1))

    return {
        "candidate_years": candidate_years,
        "required_experience": required_experience,
        "meets_requirement": candidate_years >= minimum_years
    }


def compare_education(candidate, job):
    candidate_education = candidate.get("education", "").casefold()
    required_education = job.get("education_required", "").casefold()

    if not candidate_education or not required_education:
        return {
            "candidate_education": candidate_education,
            "required_education": required_education,
            "meets_requirement": None
        }

    academic_terms = (
        "degree", "bachelor", "master", "phd", "doctorate",
        "studium", "studiengang", "hochschulabschluss", "university",
        "college", "diploma", "diplom"
    )
    vocational_terms = (
        "ausbildung", "apprenticeship", "vocational", "fachinformatiker"
    )
    candidate_is_academic = any(
        term in candidate_education for term in academic_terms
    )
    candidate_is_vocational = any(
        term in candidate_education for term in vocational_terms
    )
    required_is_academic = any(
        term in required_education for term in academic_terms
    )
    required_is_vocational = any(
        term in required_education for term in vocational_terms
    )
    allows_either_path = (
        required_is_academic
        and required_is_vocational
        and any(term in required_education for term in (" or ", " oder "))
    )

    field_aliases = {
        "computer science": ("computer science", "informatik"),
        "software engineering": ("software engineering", "softwareentwicklung"),
        "mathematics": ("mathematics", "mathematik"),
        "engineering": ("engineering", "ingenieurwesen"),
    }
    required_fields = [
        aliases for aliases in field_aliases.values()
        if any(alias in required_education for alias in aliases)
    ]
    candidate_has_required_field = (
        not required_fields
        or any(
            any(alias in candidate_education for alias in aliases)
            for aliases in required_fields
        )
    )

    if allows_either_path:
        meets_requirement = (
            candidate_is_academic or candidate_is_vocational
        ) and candidate_has_required_field
    elif required_is_vocational and not required_is_academic:
        meets_requirement = candidate_is_vocational
    elif required_is_academic:
        meets_requirement = (
            candidate_is_academic and candidate_has_required_field
        )
    else:
        meets_requirement = (
            candidate_is_academic or candidate_is_vocational
        )

    return {
        "candidate_education": candidate.get("education"),
        "required_education": job.get("education_required"),
        "meets_requirement": meets_requirement
    }



def generate_matching_report(candidate, job):

    # Compare candidate skills with job requirements
    candidate_match = match_candidate_to_job(candidate, job)

    # Analyze job description coverage
    job_comparison = compare_job_skills(job)

    report = {
        "candidate_name": candidate["name"],
        "job_title": job["job_title"],

        "candidate_match_percentage":
            candidate_match["match_percentage"],

        "matched_skills":
            candidate_match["matched_skills"],

        "missing_skills":
            candidate_match["missing_skills"],

        "job_skills_mentioned":
            job_comparison["skills_mentioned"],

        "job_skills_not_mentioned":
            job_comparison["skills_not_mentioned"]
    }

    return report
