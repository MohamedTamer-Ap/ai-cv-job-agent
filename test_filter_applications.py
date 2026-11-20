from app.application_tracker import get_applications_by_status

status = "Interview"

applications = get_applications_by_status(status)

print(f"\n===== APPLICATIONS WITH STATUS: {status} =====")

if not applications:
    print("No applications found with this status.")

else:
    for application in applications:
        print("------------------------------")
        print("Candidate:", application["candidate_name"])
        print("Job:", application["job_title"])
        print("Company:", application["company"])
        print("Status:", application["status"])