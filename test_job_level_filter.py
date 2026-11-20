
import json

from agents.job_search_agent import (
    classify_job_level,
    filter_jobs_by_level
)

with open("outputs/found_jobs.json", "r", encoding="utf-8") as file:
    jobs = json.load(file)

junior_jobs = filter_jobs_by_level(jobs)

print("===== POTENTIALLY JUNIOR-FRIENDLY JOBS =====")

for job in junior_jobs:
    print("------------------------------")
    print("Title:", job["job_title"])
    print("Company:", job["company"])
    print("Level:", classify_job_level(job))
    print("Location:", job["location"])

print("\nTotal potentially junior jobs:", len(junior_jobs))
