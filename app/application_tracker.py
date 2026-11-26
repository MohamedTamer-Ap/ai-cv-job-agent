from datetime import date
import json
import os
from datetime import datetime
from pathlib import Path


def create_application_record(candidate, job):

    application = {
        "candidate_name": candidate["name"],
        "job_title": job["job_title"],
        "company": job["company"],
        "application_date": date.today().isoformat(),
        "status": "Prepared",
        "submission_approved": False,
        "notes": "Application documents are ready."
    }
    for key in ("job_id", "location", "application_url"):
        if job.get(key):
            application[key] = job[key]

    return application


def prepare_application_from_evaluation(candidate, job, evaluation):
    suitability = evaluation["job_suitability"]["suitability"]

    if suitability == "Low Match":
        print("This job has a Low Match rating.")
        print("Review the evaluation before preparing an application.")
        return None

    # Check whether this application already exists
    applications = get_all_applications()

    for existing in applications:
        if (
            normalize_text(existing["candidate_name"])
            == normalize_text(candidate["name"])
            and normalize_text(existing["job_title"])
            == normalize_text(job["job_title"])
            and normalize_text(existing["company"])
            == normalize_text(job["company"])
        ):
            print("This application already exists!")
            print("Current status:", existing["status"])
            print("Returning the existing application record.")
            return existing

    # Create a new record if no duplicate exists
    application = create_application_record(candidate, job)
    saved = add_application_record(application)

    if saved:
        print("Application prepared and saved successfully!")
        return application

    print("Could not save the application.")
    return None


def save_application_record(application):
    applications = get_all_applications()

    matching_indexes = []

    for index, existing in enumerate(applications):
        if (
            normalize_text(existing["candidate_name"])
            == normalize_text(application["candidate_name"])
            and normalize_text(existing["job_title"])
            == normalize_text(application["job_title"])
            and normalize_text(existing["company"])
            == normalize_text(application["company"])
        ):
            matching_indexes.append(index)

    if matching_indexes:
        first_index = matching_indexes[0]
        applications[first_index] = application

        # Remove any other duplicate records
        applications = [
            app for index, app in enumerate(applications)
            if index == first_index
            or index not in matching_indexes
        ]
    else:
        applications.append(application)

    with open("outputs/applications.json", "w") as file:
        json.dump(applications, file, indent=4)

    print("Application record saved successfully!")


def update_application_status(
    application,
    new_status,
    manual_submission_confirmed=False,
    execution_submission_confirmed=False,
):

    valid_statuses = [
        "Prepared",
        "Applied",
        "Unconfirmed",
        "Interview",
        "Rejected",
        "Accepted"
    ]

    if new_status not in valid_statuses:
        raise ValueError(f"Invalid application status: {new_status}")

    if (
        new_status == "Applied"
        and not application.get("submission_approved", False)
    ):
        raise ValueError(
            "Approve this application before recording it as submitted."
        )

    if (
        new_status == "Applied"
        and not manual_submission_confirmed
        and not execution_submission_confirmed
    ):
        raise ValueError(
            "Confirm that you manually submitted the application or confirm "
            "that the execution agent submitted it before recording the "
            "application as submitted."
        )
    if new_status == "Applied" and execution_submission_confirmed:
        receipt_id = str(application.get("submission_receipt_id") or "").strip()
        receipt_timestamp = str(
            application.get("submission_receipt_timestamp") or ""
        ).strip()
        screenshot_path = Path(
            str(application.get("submission_confirmation_screenshot") or "")
        )
        if not receipt_id or not screenshot_path.is_file():
            raise ValueError(
                "A receipt reference and saved confirmation screenshot are "
                "required before recording an execution-agent submission."
            )
        try:
            datetime.fromisoformat(receipt_timestamp)
        except ValueError as error:
            raise ValueError(
                "A valid submission receipt timestamp is required."
            ) from error

    application["status"] = new_status
    if new_status == "Applied":
        application["applied_at"] = date.today().isoformat()

    return application

def get_all_applications():
    file_path = "outputs/applications.json"

    if not os.path.exists(file_path):
        return []

    with open(file_path, "r") as file:
        contents = file.read()

    if not contents.strip():
        return []

    applications = json.loads(contents)

    return applications

def get_applications_by_status(status):
    applications = get_all_applications()

    filtered_applications = []

    for application in applications:
        if application["status"] == status:
            filtered_applications.append(application)

    return filtered_applications

def update_application_by_job(
    candidate_name,
    job_title,
    company,
    new_status,
    manual_submission_confirmed=False,
    execution_submission_confirmed=False,
    notes=None,
    interview_date=None,
):
    applications = get_all_applications()

    for application in applications:
        if (
            application["candidate_name"] == candidate_name
            and application["job_title"] == job_title
            and application["company"] == company
        ):
            updated_application = update_application_status(
                application,
                new_status,
                manual_submission_confirmed=manual_submission_confirmed,
                execution_submission_confirmed=execution_submission_confirmed,
            )
            if notes is not None:
                updated_application["notes"] = notes
            if interview_date is not None:
                updated_application["interview_date"] = interview_date

            save_application_record(updated_application)

            print("Application status updated successfully!")
            return updated_application

    print("Application not found!")
    return None


def record_execution_result_by_job(
    candidate_name,
    job_title,
    company,
    result,
):
    applications = get_all_applications()
    for application in applications:
        if (
            normalize_text(application["candidate_name"])
            == normalize_text(candidate_name)
            and normalize_text(application["job_title"])
            == normalize_text(job_title)
            and normalize_text(application["company"])
            == normalize_text(company)
        ):
            if not application.get("submission_approved"):
                raise ValueError(
                    "Approve this application before recording execution."
                )
            status = result.get("status")
            receipt = result.get("receipt") or {}
            screenshot_paths = result.get("screenshot_paths") or []
            confirmation_screenshot = result.get(
                "confirmation_screenshot"
            ) or next(
                (
                    path
                    for path in screenshot_paths
                    if "confirmation" in Path(path).name
                ),
                "",
            )
            timestamp = receipt.get("timestamp")
            receipt_id = receipt.get("reference_id")
            expected_job_id = str(application.get("job_id") or "")
            receipt_matches = (
                bool(receipt_id)
                and bool(timestamp)
                and _valid_timestamp(timestamp)
                and Path(confirmation_screenshot).is_file()
                and normalize_text(receipt.get("job_title", ""))
                == normalize_text(job_title)
                and normalize_text(receipt.get("company", ""))
                == normalize_text(company)
                and (
                    not expected_job_id
                    or str(receipt.get("job_id") or "") == expected_job_id
                )
            )

            if status == "submitted" and receipt_matches:
                application["submission_receipt_id"] = receipt_id
                application["submission_receipt_timestamp"] = timestamp
                application["submission_confirmation_screenshot"] = str(
                    confirmation_screenshot
                )
                application["execution_mode"] = result.get("mode")
                application["execution_timestamp"] = result.get(
                    "execution_timestamp"
                )
                application["submission_warning"] = ""
                updated = update_application_status(
                    application,
                    "Applied",
                    execution_submission_confirmed=True,
                )
            elif status in {"submitted", "unconfirmed"}:
                application["status"] = "Unconfirmed"
                application["execution_mode"] = result.get("mode")
                application["execution_timestamp"] = result.get(
                    "execution_timestamp"
                )
                application["submission_warning"] = (
                    "The portal submission could not be confirmed by a valid "
                    "receipt. Check the employer portal before retrying."
                )
                if receipt_id:
                    application["submission_receipt_id"] = receipt_id
                if timestamp:
                    application["submission_receipt_timestamp"] = timestamp
                if confirmation_screenshot:
                    application["submission_confirmation_screenshot"] = str(
                        confirmation_screenshot
                    )
                updated = application
            else:
                raise ValueError(
                    f"Execution result status cannot be recorded: {status!r}"
                )

            save_application_record(updated)
            return updated
    return None


def _valid_timestamp(value):
    try:
        datetime.fromisoformat(str(value))
    except ValueError:
        return False
    return True


def approve_application_by_job(candidate_name, job_title, company):
    applications = get_all_applications()

    for application in applications:
        if (
            normalize_text(application["candidate_name"])
            == normalize_text(candidate_name)
            and normalize_text(application["job_title"])
            == normalize_text(job_title)
            and normalize_text(application["company"])
            == normalize_text(company)
        ):
            if application["status"] != "Prepared":
                raise ValueError(
                    "Only prepared applications can be approved for submission."
                )

            application["submission_approved"] = True
            application["approved_at"] = date.today().isoformat()
            save_application_record(application)
            return application

    return None

def get_application_statistics():
    applications = get_all_applications()

    statistics = {
        "total": len(applications),
        "Prepared": 0,
        "Applied": 0,
        "Unconfirmed": 0,
        "Interview": 0,
        "Rejected": 0,
        "Accepted": 0
    }

    for application in applications:
        status = application["status"]

        if status in statistics:
            statistics[status] += 1

    return statistics

def normalize_text(value):
    return " ".join(value.split()).casefold()

def add_application_record(application):
    applications = get_all_applications()

    for existing in applications:
        if (
            normalize_text(existing["candidate_name"])
            == normalize_text(application["candidate_name"])
            and normalize_text(existing["job_title"])
            == normalize_text(application["job_title"])
            and normalize_text(existing["company"])
            == normalize_text(application["company"])
        ):
            return False

    applications.append(application)

    with open("outputs/applications.json", "w") as file:
        json.dump(applications, file, indent=4)

    return True

def normalize_text(value):
    return " ".join(value.split()).casefold()


def add_application_record(application):
    applications = get_all_applications()

    for existing in applications:
        if (
            normalize_text(existing["candidate_name"])
            == normalize_text(application["candidate_name"])
            and normalize_text(existing["job_title"])
            == normalize_text(application["job_title"])
            and normalize_text(existing["company"])
            == normalize_text(application["company"])
        ):
            print("This application already exists!")
            return False

    applications.append(application)

    with open("outputs/applications.json", "w") as file:
        json.dump(applications, file, indent=4)

    print("Application record saved successfully!")
    return True