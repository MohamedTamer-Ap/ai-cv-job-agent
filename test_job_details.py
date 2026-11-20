
import json

from agents.job_search_agent import get_job_details

with open("outputs/found_jobs.json", "r", encoding="utf-8") as file:
    jobs = json.load(file)

first_job = jobs[0]

print("Searching for details of:")
print("Title:", first_job["job_title"])
print("Company:", first_job["company"])

details = get_job_details(first_job["job_id"])

if details:
    print("\n===== JOB DETAIL RESPONSE =====")
    print("Response keys:", details.keys())

    print("\nJob title:")
    print(details.get("stellenangebotsTitel"))

    print("\nFull job description:")
    print(details.get("stellenangebotsBeschreibung", "No description available"))
else:
    print("\nCould not retrieve job details.")
