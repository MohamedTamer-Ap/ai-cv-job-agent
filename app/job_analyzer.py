
def analyze_job_description(job):

    job_analysis = {
        "job_title": job["job_title"],
        "company": job["company"],
        "description": job["description"],
        "required_skills": job["required_skills"],
        "responsibilities": job["responsibilities"],
        "experience_required": job["experience_required"],
        "education_required": job["education_required"]
    }

    return job_analysis


def extract_skills_from_description(job):

    known_skills = [
        "python",
        "sql",
        "excel",
        "communication",
        "machine learning",
        "java",
        "javascript",
        "react",
        "django",
        "fastapi"
    ]

    # Combine description and responsibilities
    job_text = job["description"] + " " + " ".join(
        job["responsibilities"]
    )

    job_text = job_text.lower()

    extracted_skills = []

    for skill in known_skills:
        if skill in job_text:
            extracted_skills.append(skill)

    return extracted_skills


def compare_job_skills(job):

    extracted_skills = extract_skills_from_description(job)

    required_skills = [
        skill.lower()
        for skill in job["required_skills"]
    ]

    skills_mentioned = []
    skills_not_mentioned = []

    for skill in required_skills:
        if skill in extracted_skills:
            skills_mentioned.append(skill)
        else:
            skills_not_mentioned.append(skill)

    return {
        "skills_mentioned": skills_mentioned,
        "skills_not_mentioned": skills_not_mentioned
    }

def calculate_job_description_coverage(job):

    comparison = compare_job_skills(job)

    total_required = len(job["required_skills"])
    total_mentioned = len(comparison["skills_mentioned"])

    if total_required > 0:
        coverage = (total_mentioned / total_required) * 100
    else:
        coverage = 0

    return round(coverage, 2)

