
from agents.job_search_agent import get_skill_group

test_skills = [
    "SQL",
    "NoSQL",
    "Databases",
    "Object-oriented programming",
    "Functional programming",
    "Python",
    "API"
]

print("\n===== SKILL GROUP TEST =====")

for skill in test_skills:
    print(skill, "->", get_skill_group(skill))
