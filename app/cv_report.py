
def generate_cv_report(candidate, analysis):

    report = {
        "candidate_name": candidate["name"],
        "cv_score": analysis["score"],
        "total_strengths": len(analysis["strengths"]),
        "total_weaknesses": len(analysis["weaknesses"]),
        "strengths": analysis["strengths"],
        "weaknesses": analysis["weaknesses"]
    }

    return report
