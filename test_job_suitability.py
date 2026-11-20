
import json
from agents.job_suitability_agent import assess_job_suitability

with open("outputs/candidate_evaluation.json", "r") as file:
    evaluation = json.load(file)

result = assess_job_suitability(evaluation)

print("\n===== JOB SUITABILITY ASSESSMENT =====")
print("Suitability:", result["suitability"])

print("\nRecommendations:")
for recommendation in result["recommendations"]:
    print("-", recommendation)
