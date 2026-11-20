
import json

from app.job_matcher import match_candidate_to_job


# Load candidate profile
with open("outputs/candidate_profile.json", "r") as file:
    candidate = json.load(file)


# Load job description
with open("data/job_description.json", "r") as file:
    job = json.load(file)


# Compare candidate with job
result = match_candidate_to_job(candidate, job)


# Display results
print("\n===== JOB MATCHING RESULTS =====")

print("Job:", result["job_title"])

print("Match:", result["match_percentage"], "%")

print("Recommendation:", result["recommendation"])

print("\n===== SKILL STATISTICS =====")
print("Candidate skills:", result["total_candidate_skills"])
print("Required skills:", result["total_required_skills"])
print("Matched skills:", result["total_matched_skills"])
print("Missing skills:", result["total_missing_skills"])

print("\nMatched Skills:")
for skill in result["matched_skills"]:
    print("-", skill)

print("\nMissing Skills:")
for skill in result["missing_skills"]:
    print("-", skill)
