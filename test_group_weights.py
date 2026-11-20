
import json

from agents.job_search_agent import (
    get_job_details,
    extract_job_requirements,
    group_job_requirements,
    calculate_group_weights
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

    group_weights = calculate_group_weights(grouped)

    print("\n===== GROUP WEIGHTS =====")

    for group, weight in group_weights.items():
        print(group, "->", weight)

    print("\nTotal group weight:", sum(group_weights.values()))
