from app.application_tracker import update_application_by_job

updated_application = update_application_by_job(
    candidate_name="Alex Johnson",
    job_title="Junior Python Developer",
    company="Example Company",
    new_status="Rejected"
)

if updated_application:
    print("\n===== UPDATED APPLICATION =====")
    print("Candidate:", updated_application["candidate_name"])
    print("Job:", updated_application["job_title"])
    print("Company:", updated_application["company"])
    print("New Status:", updated_application["status"])