
import json

from agents.job_search_agent import (
    get_job_details,
    extract_job_requirements,
    classify_expertise_statements,
    extract_classified_skills
)

with open("outputs/found_jobs.json", "r", encoding="utf-8") as file:
    jobs = json.load(file)

job = jobs[0]
details = get_job_details(job["job_id"])
requirements = extract_job_requirements(details)
print("\n===== REQUIREMENTS DATA =====")
print("Classified skills field exists:",
      "classified_skills" in requirements)

print("Number of classified skills:",
      len(requirements["classified_skills"]))

if requirements:
    statements = classify_expertise_statements(
        requirements["expertise"]
    )

    skills = extract_classified_skills(statements)

    print("\n===== CLASSIFIED JOB SKILLS =====")

    for item in skills:
        print(
            item["skill"],
            "->",
            item["requirement_level"]
        )
