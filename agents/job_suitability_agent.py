
MIN_REQUIREMENTS_FOR_CONFIDENT_MATCH = 3


def assess_job_suitability(evaluation):

    match_percentage = evaluation["job_match_percentage"]
    experience = evaluation["meets_experience_requirement"]
    education = evaluation["meets_education_requirement"]
    requirement_count = evaluation.get("classified_requirement_count", 0)

    recommendations = []
    review_reasons = []

    has_failed_requirement = experience is False or education is False
    has_unknown_requirement = experience is None or education is None

    if has_failed_requirement:
        recommendations.append(
            "Review the job requirements and address relevant gaps."
        )
    elif has_unknown_requirement:
        review_reasons.append("experience or education requirements are unknown")
    if requirement_count < MIN_REQUIREMENTS_FOR_CONFIDENT_MATCH:
        review_reasons.append(
            "only "
            + str(requirement_count)
            + " classifiable skill requirement(s) were found"
        )

    if has_failed_requirement:
        suitability = "Low Match"
    elif review_reasons:
        suitability = "Needs Review"
        recommendations.append(
            "Review this match before deciding whether to apply because "
            + " and ".join(review_reasons)
            + "."
        )
    elif match_percentage >= 80:
        suitability = "Strong Match"
        recommendations.append("Consider applying for this position.")

    elif match_percentage >= 50:
        suitability = "Moderate Match"
        recommendations.append(
            "Consider applying after reviewing the missing skills."
        )

    elif not has_failed_requirement:
        suitability = "Low Match"
        recommendations.append(
            "Review the job requirements and address relevant gaps."
        )

    if has_unknown_requirement:
        unknown_requirements = []
        if experience is None:
            unknown_requirements.append("experience")
        if education is None:
            unknown_requirements.append("education")
        recommendations.append(
            "Verify the job's "
            + " and ".join(unknown_requirements)
            + " requirements; they were not available for evaluation."
        )

    if evaluation["missing_skills"]:
        recommendations.append(
            "Review these missing skills: "
            + ", ".join(
                skill.get("skill", "") if isinstance(skill, dict) else skill
                for skill in evaluation["missing_skills"]
            )
        )

    return {
        "suitability": suitability,
        "review_reasons": review_reasons,
        "recommendations": recommendations
    }
