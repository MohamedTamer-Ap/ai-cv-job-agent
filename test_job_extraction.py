
from agents.job_search_agent import (
    search_jobs,
    extract_job_details
)


print("Searching for Python Developer jobs...")

api_response = search_jobs(
    keyword="Python Developer",
    location="Deutschland",
    size=10
)

jobs = extract_job_details(api_response)

print("\n===== EXTRACTED JOB LISTINGS =====")

for job in jobs:
    print("------------------------------")
    print("Title:", job["job_title"])
    print("Company:", job["company"])
    print("Location:", job["location"])
    print("Remote possible:", job["remote_possible"])
    print("Application URL:", job["application_url"])
    print("Published:", job["published_date"])

print("\nTotal jobs extracted:", len(jobs))
