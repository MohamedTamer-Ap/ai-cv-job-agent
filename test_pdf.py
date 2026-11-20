
import json

from app.pdf_reader import extract_text_from_pdf
from app.cv_parser import parse_cv_text


# Step 1: Locate the CV
pdf_path = "data/sample_cv.pdf"


# Step 2: Extract text
extracted_text = extract_text_from_pdf(pdf_path)


# Step 3: Parse the CV
candidate = parse_cv_text(extracted_text)


# Step 4: Display the candidate
print("\n===== STRUCTURED CANDIDATE PROFILE =====")
print(candidate)


# Step 5: Save the candidate as JSON
output_path = "outputs/candidate_profile.json"

with open(output_path, "w") as file:
    json.dump(candidate, file, indent=4)

print("\nCandidate profile saved successfully!")
print("Saved to:", output_path)
