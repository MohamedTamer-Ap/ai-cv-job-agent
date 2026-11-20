def generate_recommendations(matching_report):

    match_percentage = matching_report["candidate_match_percentage"]

    matched_skills = matching_report["matched_skills"]
    missing_skills = matching_report["missing_skills"]

    recommendations = []

    # Application recommendation
    if match_percentage >= 80:
        recommendations.append(
            "Strong match! Consider applying for this job."
        )

    elif match_percentage >= 50:
        recommendations.append(
            "Moderate match. Improve your application before applying."
        )

    else:
        recommendations.append(
            "Low match. Consider addressing major skill gaps first."
        )

    # Skills to emphasize
    if matched_skills:
        recommendations.append(
            "Highlight these skills in your CV: "
            + ", ".join(matched_skills)
        )

    # Skills to develop
    if missing_skills:
        recommendations.append(
            "Consider developing or demonstrating these skills "
            "if you have relevant experience: "
            + ", ".join(missing_skills)
        )

    return recommendations