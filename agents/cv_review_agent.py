
def review_candidate_cv(candidate):
    """
    Review a candidate's CV using rule-based logic.
    This version does not call an AI API.
    """

    strengths = []
    weaknesses = []
    recommendations = []

    # Check candidate skills
    skills = candidate.get("skills", [])

    if len(skills) >= 3:
        strengths.append("The CV includes at least three skills.")
    elif len(skills) > 0:
        weaknesses.append("The CV includes fewer than three skills.")
        recommendations.append("Consider adding more relevant skills, if you have them.")
    else:
        weaknesses.append("The CV does not list any skills.")
        recommendations.append("Add a clear skills section.")

    # Check work experience
    experience = candidate.get("experience", "").strip()

    if len(experience) >= 30:
        strengths.append("The CV includes a detailed experience description.")
    elif experience:
        weaknesses.append("The experience description is quite short.")
        recommendations.append(
            "Expand your experience with responsibilities, projects, and achievements."
        )
    else:
        weaknesses.append("Work experience information is missing.")
        recommendations.append("Add relevant work experience or projects.")

    # Check for measurable achievements
    if any(char.isdigit() for char in experience):
        strengths.append("The experience description includes numbers or measurable details.")
    else:
        weaknesses.append("The experience description does not include measurable details.")
        recommendations.append(
            "Where accurate, include numbers or measurable achievements in your experience."
        )

    # Check education
    if candidate.get("education"):
        strengths.append("The CV includes education information.")
    else:
        weaknesses.append("Education information is missing.")
        recommendations.append("Add your educational background.")

    total_checks = len(strengths) + len(weaknesses)

    if total_checks > 0:
        score = (len(strengths) / total_checks) * 100
    else:
        score = 0

    return {
        "candidate_name": candidate.get("name", "Unknown"),
        "strengths": strengths,
        "weaknesses": weaknesses,
        "recommendations": recommendations,
        "score": score
    }
