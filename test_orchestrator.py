
import json
from agents.orchestrator import run_job_evaluation

with open("outputs/candidate_profile.json", "r") as file:
    candidate = json.load(file)

with open("data/job_description.json", "r") as file:
    job = json.load(file)

final_report = run_job_evaluation(candidate, job)

print("\n===== FINAL JOB EVALUATION =====")
print("Candidate:", final_report["candidate_evaluation"]["candidate_name"])
print("Job:", final_report["candidate_evaluation"]["job_title"])
print("CV Score:", final_report["candidate_evaluation"]["cv_review_score"])
print("Job Match:", final_report["candidate_evaluation"]["job_match_percentage"])
print("Suitability:", final_report["job_suitability"]["suitability"])

print("\nRecommendations:")
for item in final_report["job_suitability"]["recommendations"]:
    print("-", item)
