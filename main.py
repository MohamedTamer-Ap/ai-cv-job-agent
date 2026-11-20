import pymupdf
import json

# Step 1: Create candidate information

candidate = {
    "name": "John Smith",
    "email": "john@example.com",
    "skills": ["Python", "SQL", "Machine Learning", "Excel"],
    "experience_years": 3
}

job_requirements = [
    "Python",
    "SQL",
    "Excel",
    "Communication"
]


# Step 2: Display candidate information

print("Candidate Name:", candidate["name"])
print("Candidate Skills:", candidate["skills"])
print("Experience:", candidate["experience_years"], "years")


# Step 3: Analyze the candidate

def analyze_candidate(candidate):

    print("\n===== Candidate Analysis =====")

    print("Name:", candidate["name"])
    print("Email:", candidate["email"])
    print("Experience:", candidate["experience_years"], "years")

    print("\nSkills:")

    for skill in candidate["skills"]:
        print("-", skill)


# Step 4: Find missing skills

def find_missing_skills(candidate, job_requirements):

    missing_skills = []

    for skill in job_requirements:

        if skill not in candidate["skills"]:
            missing_skills.append(skill)

    return missing_skills


# Step 5: Save candidate as JSON

def save_candidate(candidate):

    with open("candidate.json", "w") as file:

        json.dump(candidate, file, indent=4)

    print("Candidate profile saved successfully!")

def load_candidate():

    with open("candidate.json", "r") as file:

        candidate_data = json.load(file)

    return candidate_data


def save_candidate(candidate):

    with open("candidate.json", "w") as file:

        json.dump(candidate, file, indent=4)

    print("Candidate profile saved successfully!")


# Step 6: Run everything

analyze_candidate(candidate)

missing = find_missing_skills(candidate, job_requirements)

print("\n===== Skill Gap Analysis =====")
print("Missing Skills:")

for skill in missing:
    print("-", skill)

save_candidate(candidate)

saved_candidate = load_candidate()

print(saved_candidate["name"])

saved_candidate = load_candidate()

print("\n===== Loaded Candidate =====")
print("Name:", saved_candidate["name"])
print("Skills:", saved_candidate["skills"])
save_candidate(candidate)

