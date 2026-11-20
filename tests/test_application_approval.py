import unittest
import tempfile
from unittest.mock import patch

from agents.application_preparation_agent import prepare_application
from app.application_tracker import (
    approve_application_by_job,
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
