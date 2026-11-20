
import json
from app.matching_engine import compare_experience

with open("outputs/candidate_profile.json", "r") as file:
    candidate = json.load(file)

with open("data/job_description.json", "r") as file:
    job = json.load(file)

result = compare_experience(candidate, job)

print("\n===== EXPERIENCE MATCHING =====")
print("Candidate years:", result["candidate_years"])
print("Required experience:", result["required_experience"])
print("Meets requirement:", result["meets_requirement"])
