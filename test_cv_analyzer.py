
import json

from app.cv_analyzer import analyze_cv

with open("outputs/candidate_profile.json", "r") as file:
    candidate = json.load(file)

result = analyze_cv(candidate)

print("\n===== CV ANALYSIS RESULTS =====")

print("\nStrengths:")
for item in result["strengths"]:
    print("-", item)

print("\nWeaknesses:")
for item in result["weaknesses"]:
    print("-", item)

print("\n===== CV QUALITY SCORE =====")
print("CV Score:", result["score"], "/ 100")