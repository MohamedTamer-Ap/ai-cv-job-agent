from app.application_tracker import get_all_applications

applications = get_all_applications()

print("\n===== APPLICATION TRACKER =====")

if not applications:
    print("No applications found.")

else:
    for application in applications:
        print("------------------------------")
        print("Candidate:", application["candidate_name"])
        print("Job:", application["job_title"])
        print("Company:", application["company"])
        print("Date:", application["application_date"])
        print("Status:", application["status"])