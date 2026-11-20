
import json

from app.job_review import review_candidate_for_job

# Load candidate profile
with open("outputs/candidate_profile.json", "r") as file:
    candidate = json.load(file)

# Load job description
with open("data/job_description.json", "r") as file:
    job = json.load(file)

# Generate job-specific review
review = review_candidate_for_job(candidate, job)

print("\n===== JOB-SPECIFIC CV REVIEW =====")

print("Candidate:", review["candidate_name"])
print("Job:", review["job_title"])

print("\nCV Quality Score:", review["cv_quality_score"], "/ 100")
print("Job Match:", review["job_match_percentage"], "%")
print("Recommendation:", review["recommendation"])

print("\nMatched Skills:")
for skill in review["matched_skills"]:
    print("-", skill)

print("\nMissing Skills:")
for skill in review["missing_skills"]:
    print("-", skill)

print("\nCV Weaknesses:")
for item in review["cv_weaknesses"]:
    print("-", item)

print("\nImprovement Recommendations:")
for item in review["improvement_recommendations"]:
    print("-", item)