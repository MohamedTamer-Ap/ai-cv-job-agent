
from agents.job_search_agent import find_related_skill_evidence

candidate_skills = [
    "Python",
    "SQL",
    "Excel"
]

test_requirements = [
    "NoSQL",
    "Databases",
    "Functional programming",
    "API",
    "Python"
]

print("\n===== RELATED SKILL EVIDENCE TEST =====")

for skill in test_requirements:
    related = find_related_skill_evidence(
        skill,
        candidate_skills
    )

    print(skill, "->", related)
