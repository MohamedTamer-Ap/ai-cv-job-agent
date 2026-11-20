
from agents.job_search_agent import find_exact_skill_match

candidate_skills = [
    "Python",
    "SQL",
    "Excel"
]

test_requirements = [
    "Python",
    "NoSQL",
    "Databases",
    "SQL",
    "API",
    "Object-oriented programming"
]

print("\n===== EXACT SKILL MATCHING TEST =====")

for skill in test_requirements:
    result = find_exact_skill_match(
        skill,
        candidate_skills
    )

    print(skill, "->", "Matched" if result else "Not matched")
