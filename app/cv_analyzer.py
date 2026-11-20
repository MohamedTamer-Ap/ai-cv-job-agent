
import re


def analyze_cv(candidate):

    strengths = []
    weaknesses = []
    score = 0

    # Check candidate name
    if candidate["name"].strip():
        strengths.append("Candidate name is available.")
        score += 20
    else:
        weaknesses.append("Candidate name is missing.")

    # Check email
    email = candidate["email"].strip()

    if email and re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
        strengths.append("Email address has a valid format.")
        score += 20
    else:
        weaknesses.append("Email address is missing or invalid.")

    # Check skills
    if len(candidate["skills"]) >= 3:
        strengths.append("CV contains at least 3 listed skills.")
        score += 20
    else:
        weaknesses.append("CV contains fewer than 3 listed skills.")

    # Check experience quality
    experience = candidate["experience"].strip()

    if len(experience) >= 20:
        strengths.append("Experience section contains a detailed description.")
        score += 20
    elif experience:
        weaknesses.append("Experience section needs more detail.")
    else:
        weaknesses.append("Work experience information is missing.")

    # Check education
    if candidate["education"].strip():
        strengths.append("Education information is available.")
        score += 20
    else:
        weaknesses.append("Education information is missing.")

    return {
        "strengths": strengths,
        "weaknesses": weaknesses,
        "score": score
    }
