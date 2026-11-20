
import json

from agents.job_search_agent import (
    calculate_job_relevance,
    filter_jobs_by_level
)

with open("outputs/found_jobs.json", "r", encoding="utf-8") as file:
    jobs = json.load(file)

junior_jobs = filter_jobs_by_level(jobs)

ranked_jobs = sorted(
    junior_jobs,
    key=calculate_job_relevance,
    reverse=True
)

print("===== RANKED JUNIOR JOBS =====")

for job in ranked_jobs:
    score = calculate_job_relevance(job)

    print("------------------------------")
    print("Title:", job["job_title"])
    print("Company:", job["company"])
    print("Relevance score:", score)
    print("Location:", job["location"])

