import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch

from agents.application_preparation_agent import prepare_application
from app.application_tracker import (
    approve_application_by_job,
    record_execution_result_by_job,
    update_application_by_job,
    update_application_status,
)


class ApplicationApprovalTests(unittest.TestCase):
    def setUp(self):
        self.application = {
            "candidate_name": "Alex",
            "job_title": "Developer",
            "company": "Example",
            "status": "Prepared",
        }

    def test_application_cannot_be_marked_applied_without_approval(self):
        with self.assertRaisesRegex(ValueError, "Approve this application"):
            update_application_status(
                self.application,
                "Applied",
                manual_submission_confirmed=True,
            )

        self.assertEqual(self.application["status"], "Prepared")

    def test_application_cannot_be_marked_applied_without_manual_submission_confirmation(self):
        self.application["submission_approved"] = True

        with self.assertRaisesRegex(ValueError, "Confirm that you manually"):
            update_application_status(self.application, "Applied")

        self.assertEqual(self.application["status"], "Prepared")

    def test_approval_is_recorded_before_application_can_be_marked_applied(self):
        with patch(
            "app.application_tracker.get_all_applications",
            return_value=[self.application],
        ), patch("app.application_tracker.save_application_record") as save:
            approved = approve_application_by_job(
                " alex ", "Developer", "Example"
            )

        self.assertTrue(approved["submission_approved"])
        self.assertIn("approved_at", approved)
        save.assert_called_once_with(approved)
        self.assertEqual(
            update_application_status(
                approved,
                "Applied",
                manual_submission_confirmed=True,
            )["status"],
            "Applied",
        )

    def test_execution_agent_can_record_applied_only_after_approval(self):
        self.application["submission_approved"] = True

        with self.assertRaisesRegex(ValueError, "receipt reference"):
            update_application_status(
                self.application,
                "Applied",
                execution_submission_confirmed=True,
            )

        self.assertEqual(self.application["status"], "Prepared")

    def test_tracker_marks_applied_only_after_valid_receipt(self):
        self.application.update({
            "candidate_name": "Alex",
            "job_title": "Developer",
            "company": "Example",
            "job_id": "job-1",
            "submission_approved": True,
        })
        applications = [self.application]
        with tempfile.TemporaryDirectory() as temporary_directory:
            screenshot = Path(temporary_directory) / "confirmation.png"
            screenshot.write_bytes(b"confirmation")
            execution_result = {
                "status": "submitted",
                "mode": "FILL_AND_PAUSE",
                "execution_timestamp": "2026-11-24T12:00:00+00:00",
                "screenshot_paths": [str(screenshot)],
                "receipt": {
                    "reference_id": "MOCK-ABC123",
                    "timestamp": "2026-11-24T12:00:01+00:00",
                    "job_id": "job-1",
                    "job_title": "Developer",
                    "company": "Example",
                },
            }
            with (
                patch(
                    "app.application_tracker.get_all_applications",
                    return_value=applications,
                ),
                patch("app.application_tracker.save_application_record"),
            ):
                updated = record_execution_result_by_job(
                    "Alex", "Developer", "Example", execution_result
                )

        self.assertEqual(updated["status"], "Applied")
        self.assertEqual(updated["submission_receipt_id"], "MOCK-ABC123")
        self.assertEqual(
            updated["submission_receipt_timestamp"],
            "2026-11-24T12:00:01+00:00",
        )
        self.assertEqual(
            updated["submission_confirmation_screenshot"],
            str(screenshot),
        )

    def test_tracker_marks_submission_unconfirmed_without_receipt(self):
        self.application.update({
            "candidate_name": "Alex",
            "job_title": "Developer",
            "company": "Example",
            "submission_approved": True,
        })
        applications = [self.application]
        with (
            patch(
                "app.application_tracker.get_all_applications",
                return_value=applications,
            ),
            patch("app.application_tracker.save_application_record"),
        ):
            updated = record_execution_result_by_job(
                "Alex",
                "Developer",
                "Example",
                {
                    "status": "unconfirmed",
                    "mode": "AUTO_SUBMIT",
                    "execution_timestamp": "2026-11-24T12:00:00+00:00",
                    "receipt": None,
                    "screenshot_paths": ["/tmp/unconfirmed.png"],
                },
            )

        self.assertEqual(updated["status"], "Unconfirmed")
        self.assertNotIn("applied_at", updated)
        self.assertNotIn("submission_receipt_id", updated)
        self.assertIn("could not be confirmed", updated["submission_warning"])

    def test_tracker_rejects_receipt_for_different_job(self):
        self.application.update({
            "candidate_name": "Alex",
            "job_title": "Developer",
            "company": "Example",
            "job_id": "job-1",
            "submission_approved": True,
        })
        applications = [self.application]
        with tempfile.TemporaryDirectory() as temporary_directory:
            screenshot = Path(temporary_directory) / "confirmation.png"
            screenshot.write_bytes(b"confirmation")
            with (
                patch(
                    "app.application_tracker.get_all_applications",
                    return_value=applications,
                ),
                patch("app.application_tracker.save_application_record"),
            ):
                updated = record_execution_result_by_job(
                    "Alex",
                    "Developer",
                    "Example",
                    {
                        "status": "submitted",
                        "receipt": {
                            "reference_id": "MOCK-ABC123",
                            "timestamp": "2026-11-24T12:00:01+00:00",
                            "job_id": "another-job",
                            "job_title": "Different role",
                            "company": "Other",
                        },
                        "screenshot_paths": [str(screenshot)],
                    },
                )

        self.assertEqual(updated["status"], "Unconfirmed")

    def test_only_prepared_applications_can_be_approved(self):
        self.application["status"] = "Rejected"

        with patch(
            "app.application_tracker.get_all_applications",
            return_value=[self.application],
        ):
            with self.assertRaisesRegex(ValueError, "Only prepared"):
                approve_application_by_job("Alex", "Developer", "Example")

    def test_application_progress_saves_interview_date_and_notes(self):
        with patch(
            "app.application_tracker.get_all_applications",
            return_value=[self.application],
        ), patch("app.application_tracker.save_application_record") as save:
            updated = update_application_by_job(
                "Alex",
                "Developer",
                "Example",
                "Interview",
                notes="Technical interview scheduled",
                interview_date="2026-12-01",
            )

        self.assertEqual(updated["status"], "Interview")
        self.assertEqual(updated["interview_date"], "2026-12-01")
        self.assertEqual(updated["notes"], "Technical interview scheduled")
        save.assert_called_once_with(updated)

    @patch(
        "agents.application_preparation_agent.extract_text_from_pdf",
        return_value=(
            "Name: Alex\n"
            "Email: alex@example.com\n"
            "Skills: Python\n"
            "Experience: 3 years\n"
            "Education: Bachelor's in Computer Science\n"
        ),
    )
    def test_preparation_approval_and_manual_submission_lifecycle(
        self,
        extract_text,
    ):
        applications = []

        def add_application(application):
            applications.append(application.copy())
            return True

        def save_application(application):
            for index, existing in enumerate(applications):
                if (
                    existing["candidate_name"] == application["candidate_name"]
                    and existing["job_title"] == application["job_title"]
                    and existing["company"] == application["company"]
                ):
                    applications[index] = application.copy()
                    return
            applications.append(application.copy())

        with (
            patch(
                "app.application_tracker.get_all_applications",
                side_effect=lambda: applications,
            ),
            patch(
                "app.application_tracker.add_application_record",
                side_effect=add_application,
            ),
            patch(
                "app.application_tracker.save_application_record",
                side_effect=save_application,
            ),
            patch(
                "agents.application_preparation_agent.save_application_record",
                side_effect=save_application,
            ),
            tempfile.TemporaryDirectory() as output_directory,
        ):
            preparation = prepare_application(
                {"name": "Alex"},
                {
                    "job_id": "job-1",
                    "job_title": "Python Developer",
                    "company": "Example",
                    "location": "Berlin",
                    "application_url": "https://example.com/apply",
                    "required_skills": ["Python"],
                },
                {
                    "candidate_evaluation": {"job_match_percentage": 60.0},
                    "job_suitability": {
                        "suitability": "Needs Review",
                        "review_reasons": ["qualification evidence is incomplete"],
                    },
                },
                output_directory=output_directory,
                cv_source_path="source.pdf",
            )
            self.assertEqual(preparation["application"]["status"], "Prepared")
            self.assertFalse(
                preparation["application"]["submission_approved"]
            )
            self.assertTrue(preparation["application"]["verification"]["passed"])
            self.assertEqual(
                preparation["application"]["match_review"],
                {
                    "suitability": "Needs Review",
                    "match_percentage": 60.0,
                    "review_reasons": [
                        "qualification evidence is incomplete"
                    ],
                },
            )

            approved = approve_application_by_job(
                "Alex", "Python Developer", "Example"
            )
            self.assertTrue(approved["submission_approved"])

            with self.assertRaisesRegex(ValueError, "Confirm that you manually"):
                update_application_by_job(
                    "Alex",
                    "Python Developer",
                    "Example",
                    "Applied",
                )

            applied = update_application_by_job(
                "Alex",
                "Python Developer",
                "Example",
                "Applied",
                manual_submission_confirmed=True,
            )

        self.assertEqual(applied["status"], "Applied")
        self.assertIn("applied_at", applied)
        self.assertEqual(applications[0]["job_id"], "job-1")
        self.assertEqual(
            applications[0]["application_url"],
            "https://example.com/apply",
        )
        self.assertEqual(applications[0]["location"], "Berlin")
        self.assertEqual(len(applications), 1)
        extract_text.assert_called_once_with("source.pdf")


if __name__ == "__main__":
    unittest.main()
