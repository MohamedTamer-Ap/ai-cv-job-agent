from agents.job_search_agent import (
    search_multiple_job_titles,
     save_jobs_to_file,
    remove_duplicate_jobs
)

jobs = search_multiple_job_titles()

original_count = len(jobs)

jobs = remove_duplicate_jobs(jobs)

save_jobs_to_file(jobs)

print("\nOriginal listings:", original_count)
print("After removing duplicates:", len(jobs))
print("Duplicates removed:", original_count - len(jobs))

print("\n===== ALL FOUND JOBS =====")

for number, job in enumerate(jobs, start=1):
    print(f"\nJob {number}")
    print("Title:", job["job_title"])
    print("Company:", job["company"])
    print("Location:", job["location"])
    print("Remote possible:", job["remote_possible"])

print("\nTotal listings collected:", len(jobs))
