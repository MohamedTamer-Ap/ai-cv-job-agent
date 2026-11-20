
import json

from agents.candidate_evaluation_agent import evaluate_candidate_for_job

with open("outputs/candidate_profile.json", "r") as file:
    candidate = json.load(file)

with open("data/job_description.json", "r") as file:
    job = json.load(file)

evaluation = evaluate_candidate_for_job(candidate, job)

print("\n===== CANDIDATE EVALUATION =====")
print("Candidate:", evaluation["candidate_name"])
print("Job:", evaluation["job_title"])

print("\nCV Review Score:", evaluation["cv_review_score"])
print("Job Match:", evaluation["job_match_percentage"], "%")
print("\nCandidate Experience:", evaluation["candidate_experience_years"], "years")
print("Required Experience:", evaluation["required_experience"])
print("Meets Experience Requirement:", evaluation["meets_experience_requirement"])
print("\nCandidate Education:", evaluation["candidate_education"])
print("Required Education:", evaluation["required_education"])
print("Meets Education Requirement:", evaluation["meets_education_requirement"])

print("\nMatched Skills:")
for skill in evaluation["matched_skills"]:
    print("-", skill)

print("\nMissing Skills:")
for skill in evaluation["missing_skills"]:
    print("-", skill)

with open("outputs/candidate_evaluation.json", "w") as file: json.dump(evaluation, file, indent=4)

print("\nEvaluation report saved successfully!")
print("Saved to: outputs/candidate_evaluation.json")
