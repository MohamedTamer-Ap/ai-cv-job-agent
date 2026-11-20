
import json

from agents.job_search_agent import (
    get_job_details,
    extract_job_requirements,
    compare_candidate_with_job
)

# Load candidate profile
with open("outputs/candidate_profile.json", "r", encoding="utf-8") as file:
    candidate = json.load(file)

# Load job listings
with open("outputs/found_jobs.json", "r", encoding="utf-8") as file:
    jobs = json.load(file)

# Select the first job
job = jobs[0]

# Retrieve its full description
details = get_job_details(job["job_id"])

# Extract requirements
requirements = extract_job_requirements(details)

if requirements:
    # Compare candidate with the real job
    report = compare_candidate_with_job(
        candidate,
        requirements
    )

    print("\n===== REAL JOB MATCHING REPORT =====")
    print("Candidate:", report["candidate_name"])
    print("Job:", report["job_title"])
    print("Company:", report["company"])
    print("Match:", report["match_percentage"], "%")

    print("\nMatched skills:")
for item in report["matched_skills"]:
    print("-", item["skill"], "|", item["match_type"])

print("\nMissing or unconfirmed skills:")
for item in report["missing_skills"]:
    print(
        "-",
        item["skill"],
        "|",
        item["match_type"],
        "| Related evidence:",
        item["related_evidence"]
    )
