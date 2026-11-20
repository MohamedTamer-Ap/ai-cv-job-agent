
import json

from agents.job_search_agent import (
    get_job_details,
    extract_job_requirements
)

# Load the real job listings
with open("outputs/found_jobs.json", "r", encoding="utf-8") as file:
    jobs = json.load(file)

# Select the first job
first_job = jobs[0]

# Get its actual reference number
job_id = first_job["job_id"]

print("Job title:", first_job["job_title"])
print("Job ID:", job_id)

# Retrieve full details
details = get_job_details(job_id)

# Extract requirements
requirements = extract_job_requirements(details)

if requirements:
    print("\n===== EXTRACTED JOB REQUIREMENTS =====")

    print("\nJob:", requirements["job_title"])
    print("Company:", requirements["company"])

    print("\nExtracted technical skills:")

    for skill in requirements["extracted_skills"]:
        print("-", skill)

else:
    print("\nCould not extract job requirements.")
