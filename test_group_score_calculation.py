
def calculate_partial_group_score(
    group_weight,
    total_skills,
    matched_skills
):
    if total_skills == 0:
        return 0

    return (
        group_weight
        * matched_skills
        / total_skills
    )


print("===== GROUP SCORE TEST =====")

score = calculate_partial_group_score(
    group_weight=1,
    total_skills=2,
    matched_skills=1
)

print("Database group score:", score)

score = calculate_partial_group_score(
    group_weight=3,
    total_skills=1,
    matched_skills=1
)

print("Python group score:", score)
