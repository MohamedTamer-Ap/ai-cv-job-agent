
from app.cv_analyzer import analyze_cv
from app.job_matcher import match_candidate_to_job


def review_candidate_for_job(candidate, job):

    # Analyze the CV
    cv_analysis = analyze_cv(candidate)

    # Match candidate against job
    job_match = match_candidate_to_job(candidate, job)
    improvement_recommendations = []

    for skill in job_match["missing_skills"]:
        improvement_recommendations.append(
            f"Consider demonstrating your experience with {skill} "
            "if you genuinely have this skill."
        )

    # Combine both results
    review = {
        "candidate_name": candidate["name"],
        "job_title": job["job_title"],
        "cv_quality_score": cv_analysis["score"],
        "job_match_percentage": job_match["match_percentage"],
        "recommendation": job_match["recommendation"],
        "matched_skills": job_match["matched_skills"],
        "missing_skills": job_match["missing_skills"],
        "cv_strengths": cv_analysis["strengths"],
        "cv_weaknesses": cv_analysis["weaknesses"],
        "improvement_recommendations": improvement_recommendations,
    }

    return review
