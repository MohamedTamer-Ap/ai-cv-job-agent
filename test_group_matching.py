
import json

from agents.job_search_agent import (
    get_job_details,
    extract_job_requirements,
    group_job_requirements,
    calculate_group_match
)

with open("outputs/candidate_profile.json", "r", encoding="utf-8") as file:
    candidate = json.load(file)

with open("outputs/found_jobs.json", "r", encoding="utf-8") as file:
    jobs = json.load(file)

job = jobs[0]
details = get_job_details(job["job_id"])
requirements = extract_job_requirements(details)

if requirements:
    grouped = group_job_requirements(
        requirements["classified_skills"]
    )

    report = calculate_group_match(
        candidate,
        grouped
    )

    print("\n===== GROUP-AWARE MATCHING REPORT =====")

    print("Match:", report["match_percentage"], "%")

    print("\nMatched groups:")

    for item in report["matched_groups"]:
        print(item)

    print("\nUnmatched groups:")

    for item in report["unmatched_groups"]:
        print(item)
