from app.job_analyzer import compare_job_skills
import json
from app.job_analyzer import extract_skills_from_description

from app.job_analyzer import analyze_job_description
from app.job_analyzer import calculate_job_description_coverage

with open("data/job_description.json", "r") as file:
    job = json.load(file)

analysis = analyze_job_description(job)

print("\n===== JOB DESCRIPTION ANALYSIS =====")

print("Job:", analysis["job_title"])
print("Company:", analysis["company"])

print("\nDescription:")
print(analysis["description"])

print("\nRequired Skills:")
for skill in analysis["required_skills"]:
    print("-", skill)

print("\nResponsibilities:")
for responsibility in analysis["responsibilities"]:
    print("-", responsibility)

print("\nExperience Required:")
print(analysis["experience_required"])

print("\nEducation Required:")
print(analysis["education_required"])

print("\n===== EXTRACTED SKILLS FROM DESCRIPTION =====")

extracted_skills = extract_skills_from_description(job)

for skill in extracted_skills:
    print("-", skill)

print("\n===== JOB SKILL COMPARISON =====")

comparison = compare_job_skills(job)

print("\nSkills Mentioned:")
for skill in comparison["skills_mentioned"]:
    print("-", skill)

print("\nSkills Not Mentioned:")
for skill in comparison["skills_not_mentioned"]:
    print("-", skill)

coverage = calculate_job_description_coverage(job)

print("\n===== JOB DESCRIPTION COVERAGE =====")
print("Coverage:", coverage, "%")