
def normalize_skill(skill):

    skill = skill.strip().lower()

    skill_aliases = {
        "ml": "machine learning",
        "py": "python",
        "ms excel": "excel",
        "communication skills": "communication"
    }

    return skill_aliases.get(skill, skill)


def match_candidate_to_job(candidate, job):

    candidate_skills = [
        normalize_skill(skill)
        for skill in candidate["skills"]
    ]

    required_skills = [
        normalize_skill(skill)
        for skill in job["required_skills"]
    ]

    matched_skills = []
    missing_skills = []

    for skill in required_skills:

        if skill in candidate_skills:
            matched_skills.append(skill)
        else:
            missing_skills.append(skill)

    if required_skills:
        match_percentage = (
            len(matched_skills) / len(required_skills)
        ) * 100
    else:
        match_percentage = 0

    if match_percentage >= 80:
        recommendation = "Strong Match"
    elif match_percentage >= 50:
        recommendation = "Moderate Match"
    else:
        recommendation = "Low Match"

    total_candidate_skills = len(candidate_skills)
    total_required_skills = len(required_skills)
    total_matched_skills = len(matched_skills)
    total_missing_skills = len(missing_skills)    

    return {
        "job_title": job["job_title"],
        "matched_skills": matched_skills,
        "missing_skills": missing_skills,
        "match_percentage": round(match_percentage, 2),
        "recommendation": recommendation,
        "total_candidate_skills": total_candidate_skills,
        "total_required_skills": total_required_skills,
        "total_matched_skills": total_matched_skills,
        "total_missing_skills": total_missing_skills,
    }
