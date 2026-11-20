
import json
from app.matching_engine import compare_education

with open("outputs/candidate_profile.json", "r") as file:
    candidate = json.load(file)

with open("data/job_description.json", "r") as file:
    job = json.load(file)

result = compare_education(candidate, job)

print("\n===== EDUCATION MATCHING =====")
print("Candidate Education:", result["candidate_education"])
print("Required Education:", result["required_education"])
print("Meets Education Requirement:", result["meets_requirement"])
