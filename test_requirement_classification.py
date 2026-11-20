
import json

from agents.job_search_agent import (
    get_job_details,
    extract_job_requirements,
    classify_expertise_statements
)

with open("outputs/found_jobs.json", "r", encoding="utf-8") as file:
    jobs = json.load(file)

job = jobs[0]
details = get_job_details(job["job_id"])
requirements = extract_job_requirements(details)

if requirements:
    statements = classify_expertise_statements(
        requirements["expertise"]
    )

    print("\n===== EXPERTISE REQUIREMENT CLASSIFICATION =====")

    for item in statements:
        print("\nRequirement:", item["statement"])
        print("Level:", item["requirement_level"])
