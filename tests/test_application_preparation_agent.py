import unittest
import json
import os
import tempfile
from unittest.mock import patch

import pymupdf

from agents.application_preparation_agent import prepare_application


class ApplicationPreparationAgentTests(unittest.TestCase):
    @patch(
        "agents.application_preparation_agent.fact_check_generated_content",
        return_value=([], ["unsupported claim"]),
    )
    @patch(
        "agents.application_preparation_agent."
        "prepare_application_from_evaluation"
    )
    def test_fact_check_rejection_keeps_documents_unavailable(
        self,
        prepare_from_evaluation,
        fact_check,
    ):
        candidate = {
            "name": "Alex",
            "skills": ["Python"],
            "summary": "Python developer. Built Python services.",
        }
        job = {
            "job_id": "job-1",
            "job_title": "Python Developer",
            "company": "Example",
            "required_skills": ["Python"],
        }
        evaluation = {"job_suitability": {"suitability": "Strong Match"}}

        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError, "unsupported profile claims"):
                prepare_application(
                    candidate,
                    job,
                    evaluation,
                    output_directory=directory,
                )
            final_directory = os.path.join(directory, "job-1")
            self.assertEqual(os.listdir(final_directory), [])

        prepare_from_evaluation.assert_not_called()
        fact_check.assert_called_once()

    @patch("agents.application_preparation_agent.save_application_record")
    @patch(
        "agents.application_preparation_agent."
        "prepare_application_from_evaluation"
    )
    def test_same_company_different_jobs_get_distinct_document_names(
        self,
        prepare_from_evaluation,
        save_application,
    ):
        prepare_from_evaluation.return_value = {
            "candidate_name": "Alex",
            "job_title": "Developer",
            "company": "Example",
            "status": "Prepared",
            "submission_approved": False,
        }
        candidate = {
            "name": "Alex Candidate",
            "skills": ["Python"],
            "summary": "Python developer. Built Python services.",
        }
        evaluation = {"job_suitability": {"suitability": "Strong Match"}}

        with tempfile.TemporaryDirectory() as directory:
            first = prepare_application(
                candidate,
                {
                    "job_id": "job-1",
                    "job_title": "Developer",
                    "company": "Example GmbH",
                    "required_skills": ["Python"],
                },
                evaluation,
                output_directory=directory,
            )
            second = prepare_application(
                candidate,
                {
                    "job_id": "job-2",
                    "job_title": "Senior Developer",
                    "company": "Example GmbH",
                    "required_skills": ["Python"],
                },
                evaluation,
                output_directory=directory,
            )

            self.assertTrue(os.path.isfile(first["tailored_cv_path"]))
            self.assertTrue(os.path.isfile(second["tailored_cv_path"]))
            self.assertTrue(os.path.isfile(first["cover_letter_path"]))
            self.assertTrue(os.path.isfile(second["cover_letter_path"]))
            self.assertEqual(
                os.path.basename(first["tailored_cv_path"]),
                "Alex_Candidate_Example.pdf",
            )
            self.assertEqual(
                os.path.basename(second["tailored_cv_path"]),
                "Alex_Candidate_Example_2.pdf",
            )
            self.assertEqual(
                os.path.basename(second["cover_letter_path"]),
                "Alex_Candidate_Example_2_Cover_Letter.pdf",
            )

    @patch("agents.application_preparation_agent.save_application_record")
    @patch(
        "agents.application_preparation_agent."
        "prepare_application_from_evaluation"
    )
    def test_explicit_preparation_request_delegates_to_tracker(
        self,
        prepare_from_evaluation,
        save_application,
    ):
        candidate = {
            "name": "Alex",
            "email": "alex@example.com",
            "skills": ["Python"],
            "experience": "3 years of software development",
            "education": "Bachelor's in Computer Science",
        }
        job = {
            "job_id": "job-1",
            "job_title": "Developer",
            "company": "Example",
            "required_skills": ["Python"],
        }
        evaluation = {"job_suitability": {"suitability": "Strong Match"}}
        prepare_from_evaluation.return_value = {
            "candidate_name": "Alex",
            "job_title": "Developer",
            "company": "Example",
            "status": "Prepared",
            "submission_approved": False,
        }

        with tempfile.TemporaryDirectory() as directory:
            with patch("requests.post") as post:
                result = prepare_application(
                    candidate,
                    job,
                    evaluation,
                    output_directory=directory,
                )
                post.assert_not_called()
            with open(result["cv_tailoring_plan_path"], encoding="utf-8") as file:
                tailoring_plan = json.load(file)
            with pymupdf.open(result["cover_letter_path"]) as letter_document:
                cover_letter = "\n".join(
                    page.get_text() for page in letter_document
                )
            with open(result["application_info_path"], encoding="utf-8") as file:
                application_info = json.load(file)
            with pymupdf.open(result["tailored_cv_path"]) as cv_document:
                tailored_cv_text = "\n".join(
                    page.get_text() for page in cv_document
                )
            self.assertTrue(os.path.isfile(result["tailored_cv_path"]))
            self.assertTrue(os.path.isfile(result["cover_letter_path"]))

        self.assertEqual(result["application"]["status"], "Prepared")
        self.assertFalse(result["application"]["submission_approved"])
        self.assertEqual(
            os.path.basename(result["tailored_cv_path"]),
            "Alex_Example.pdf",
        )
        self.assertEqual(
            os.path.basename(result["cover_letter_path"]),
            "Alex_Example_Cover_Letter.pdf",
        )
        self.assertIn("Python", cover_letter)
        self.assertEqual(tailoring_plan["skills_to_highlight"], ["Python"])
        self.assertEqual(application_info["candidate"]["name"], "Alex")
        self.assertEqual(application_info["candidate"]["email"], "alex@example.com")
        self.assertEqual(application_info["job"]["job_title"], "Developer")
        self.assertEqual(application_info["saved_answers"], {})
        self.assertIn("Alex", tailored_cv_text)
        self.assertNotIn("Target role:", tailored_cv_text)
        self.assertIn("Python", tailored_cv_text)
        self.assertIn("Bachelor's in Computer Science", tailored_cv_text)
        self.assertNotIn("SQL", tailored_cv_text)
        prepare_from_evaluation.assert_called_once_with(
            candidate,
            job,
            evaluation,
        )
        save_application.assert_called_once_with(result["application"])
        self.assertIn("tailored_cv", result["application"]["documents"])

    @patch("agents.application_preparation_agent.save_application_record")
    @patch("agents.application_preparation_agent.extract_text_from_pdf")
    @patch(
        "agents.application_preparation_agent."
        "prepare_application_from_evaluation"
    )
    def test_selected_pdf_is_the_source_for_generated_cv_facts(
        self,
        prepare_from_evaluation,
        extract_text,
        save_application,
    ):
        extract_text.return_value = (
            "Name: Alex Johnson\n"
            "Email: alex@example.com\n"
            "Skills: Python, SQL\n"
            "Experience: 3 years\n"
            "Education: Bachelor's in Computer Science\n"
        )
        prepare_from_evaluation.return_value = {
            "candidate_name": "Alex Johnson",
            "job_title": "Developer",
            "company": "Example",
            "status": "Prepared",
        }
        candidate_profile = {
            "name": "Alex Johnson",
            "skills": ["Python", "SQL"],
            "experience": "5 years of software development",
            "education": "Bachelor's in Computer Science",
        }
        job = {
            "job_title": "Developer",
            "company": "Example",
            "required_skills": ["Python"],
        }
        evaluation = {
            "job_suitability": {"suitability": "Strong Match"}
        }

        with tempfile.TemporaryDirectory() as directory:
            result = prepare_application(
                candidate_profile,
                job,
                evaluation,
                output_directory=directory,
                cv_source_path="source.pdf",
            )
            with pymupdf.open(result["tailored_cv_path"]) as cv_document:
                tailored_cv_text = "\n".join(
                    page.get_text() for page in cv_document
                )

        self.assertIn("3 years", tailored_cv_text)
        self.assertNotIn("5 years", tailored_cv_text)
        extract_text.assert_called_once_with("source.pdf")
        prepare_from_evaluation.assert_called_once_with(
            {
                "name": "Alex Johnson",
                "email": "alex@example.com",
                "skills": ["Python", "SQL"],
                "experience": "3 years",
                "education": "Bachelor's in Computer Science",
            },
            job,
            evaluation,
        )

    @patch(
        "agents.application_preparation_agent."
        "prepare_application_from_evaluation"
    )
    def test_does_not_generate_documents_when_tracker_rejects_application(
        self,
        prepare_from_evaluation,
    ):
        prepare_from_evaluation.return_value = None

        with tempfile.TemporaryDirectory() as directory:
            result = prepare_application(
                {"name": "Alex", "skills": []},
                {
                    "job_title": "Developer",
                    "company": "Example",
                    "required_skills": [],
                },
                {"job_suitability": {"suitability": "Low Match"}},
                output_directory=directory,
            )

            self.assertIsNone(result)
            self.assertEqual(os.listdir(directory), [])


if __name__ == "__main__":
    unittest.main()
