
import json

from app.matching_engine import generate_matching_report

with open("outputs/candidate_profile.json", "r") as file:
    candidate = json.load(file)

with open("data/job_description.json", "r") as file:
    job = json.load(file)

report = generate_matching_report(candidate, job)

print("\n===== COMPLETE MATCHING REPORT =====")

print("Candidate:", report["candidate_name"])
print("Job:", report["job_title"])

print("\nCandidate Match:",
      report["candidate_match_percentage"], "%")

print("\nMatched Skills:")
for skill in report["matched_skills"]:
    print("-", skill)

print("\nMissing Skills:")
for skill in report["missing_skills"]:
    print("-", skill)

print("\nSkills Mentioned in Job Description:")
for skill in report["job_skills_mentioned"]:
    print("-", skill)

print("\nSkills Not Mentioned in Job Description:")
for skill in report["job_skills_not_mentioned"]:
    print("-", skill)

with open("outputs/matching_report.json", "w") as file:
    json.dump(report, file, indent=4)

print("\nMatching report saved successfully!")