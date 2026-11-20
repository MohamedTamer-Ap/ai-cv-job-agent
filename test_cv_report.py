
import json

from app.cv_analyzer import analyze_cv
from app.cv_report import generate_cv_report

with open("outputs/candidate_profile.json", "r") as file:
    candidate = json.load(file)

analysis = analyze_cv(candidate)

report = generate_cv_report(candidate, analysis)

print("\n===== COMPLETE CV REVIEW REPORT =====")

print("Candidate:", report["candidate_name"])
print("CV Score:", report["cv_score"], "/ 100")
print("Total Strengths:", report["total_strengths"])
print("Total Weaknesses:", report["total_weaknesses"])

print("\nStrengths:")
for item in report["strengths"]:
    print("-", item)

print("\nWeaknesses:")
for item in report["weaknesses"]:
    print("-", item)

output_path = "outputs/cv_review_report.json"

with open(output_path, "w") as file:
    json.dump(report, file, indent=4)

print("\nReport saved successfully!")
print("Saved to:", output_path)