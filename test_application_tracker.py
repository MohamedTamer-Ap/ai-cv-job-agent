import json

from app.application_tracker import (
    approve_application_by_job,
    create_application_record,
    save_application_record,
    update_application_status
)

# Load candidate profile
with open("outputs/candidate_profile.json", "r") as file:
    candidate = json.load(file)

# Load job description
with open("data/job_description.json", "r") as file:
    job = json.load(file)

# Create application record
application = create_application_record(candidate, job)

# Display application record
print("\n===== APPLICATION TRACKER =====")

print("Candidate:", application["candidate_name"])
print("Job:", application["job_title"])
print("Company:", application["company"])
print("Application Date:", application["application_date"])
print("Status:", application["status"])
print("Notes:", application["notes"])
# Save application record
save_application_record(application)

manual_submission_confirmed = (
    input("Have you manually submitted this application? Type 'yes': ")
    .strip()
    .casefold()
    == "yes"
)

if manual_submission_confirmed:
    application = approve_application_by_job(
        candidate_name=application["candidate_name"],
        job_title=application["job_title"],
        company=application["company"],
    )
    if application:
        application = update_application_status(
            application,
            "Applied",
            manual_submission_confirmed=True,
        )
        save_application_record(application)
        print("\nUpdated Status:", application["status"])
else:
    print("\nApplication remains Prepared; no approval or submission recorded.")