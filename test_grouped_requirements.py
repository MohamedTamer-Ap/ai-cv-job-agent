
import json

from agents.job_search_agent import (
    get_job_details,
    extract_job_requirements,
    group_job_requirements
)

with open("outputs/found_jobs.json", "r", encoding="utf-8") as file:
    jobs = json.load(file)

job = jobs[0]
details = get_job_details(job["job_id"])
requirements = extract_job_requirements(details)

if requirements:
    grouped = group_job_requirements(
        requirements["classified_skills"]
    )

    print("\n===== GROUPED JOB REQUIREMENTS =====")

    for group, skills in grouped.items():
        print("\nGroup:", group)

        for item in skills:
            print(
                "-",
                item["skill"],
                "|",
                item["requirement_level"]
            )
