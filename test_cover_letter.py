import json

from app.cover_letter_generator import generate_cover_letter

# Load candidate profile
with open("outputs/candidate_profile.json", "r") as file:
    candidate = json.load(file)

# Load job description
with open("data/job_description.json", "r") as file:
    job = json.load(file)

# Generate cover letter
cover_letter = generate_cover_letter(candidate, job)

# Display cover letter
print("\n===== GENERATED COVER LETTER =====")
print(cover_letter)

with open("outputs/cover_letter.txt", "w") as file:
    file.write(cover_letter)

print("\nCover letter saved successfully!")