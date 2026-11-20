import json

from app.cv_tailoring import generate_cv_tailoring_plan

# Load candidate profile
with open("outputs/candidate_profile.json", "r") as file:
    candidate = json.load(file)

# Load job description
with open("data/job_description.json", "r") as file:
    job = json.load(file)

# Generate tailoring plan
plan = generate_cv_tailoring_plan(candidate, job)

# Display results
print("\n===== CV TAILORING PLAN =====")

print("Candidate:", plan["candidate_name"])
print("Target Job:", plan["job_title"])

print("\nSkills to Highlight:")
for skill in plan["skills_to_highlight"]:
    print("-", skill)

print("\nMissing Skills:")
for skill in plan["missing_skills"]:
    print("-", skill)

with open("outputs/cv_tailoring_plan.json", "w") as file:
    json.dump(plan, file, indent=4)

print("\nCV tailoring plan saved successfully!")