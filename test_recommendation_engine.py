import json

from app.recommendation_engine import generate_recommendations

# Load the matching report
with open("outputs/matching_report.json", "r") as file:
    matching_report = json.load(file)

# Generate recommendations
recommendations = generate_recommendations(matching_report)

# Display recommendations
print("\n===== JOB APPLICATION RECOMMENDATIONS =====")

for recommendation in recommendations:
    print("-", recommendation)