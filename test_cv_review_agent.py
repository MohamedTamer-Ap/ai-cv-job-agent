
from agents.cv_review_agent import review_candidate_cv

candidate = {
    "name": "Alex Johnson",
    "skills": ["Python", "SQL", "Excel"],
    "experience": "3 years of Python development experience",
    "education": "Bachelor's in Computer Science"
}

report = review_candidate_cv(candidate)

print("\n===== CV REVIEW AGENT =====")
print("Candidate:", report["candidate_name"])

print("\nStrengths:")
for item in report["strengths"]:
    print("-", item)

print("\nWeaknesses:")
for item in report["weaknesses"]:
    print("-", item)

print("\nRecommendations:")
for item in report["recommendations"]:
    print("-", item)

print("CV Review Score:", report["score"], "/ 100")
