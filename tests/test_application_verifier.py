import tempfile
import unittest
from pathlib import Path

import pymupdf

from app.application_verifier import verify_application_materials


class ApplicationVerifierTests(unittest.TestCase):
    def test_verifies_existing_documents_and_profile_answers(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            cv_path = self._write_pdf(root / "cv.pdf", "Alex Example\nPython")
            letter_path = self._write_pdf(
                root / "letter.pdf",
                "Alex Example\nI am interested in the role. Python experience.",
            )
            profile = {
                "name": "Alex Example",
                "skills": ["Python"],
                "salary_expectation": "€50,000",
            }
            application = {
                "documents": {
                    "tailored_cv": cv_path,
                    "cover_letter": letter_path,
                }
            }

            report = verify_application_materials(
                application,
                profile,
                {"Salary expectation": "€50,000"},
            )

        self.assertTrue(report["passed"], report["errors"])
        self.assertTrue(report["checks"]["form_answers_verified"])

    def test_rejects_answer_not_from_profile_without_explicit_confirmation(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            cv_path = self._write_pdf(root / "cv.pdf", "Alex Example\nPython")
            letter_path = self._write_pdf(
                root / "letter.pdf",
                "Alex Example\nI am interested in the role. Python experience.",
            )
            report = verify_application_materials(
                {
                    "documents": {
                        "tailored_cv": cv_path,
                        "cover_letter": letter_path,
                    }
                },
                {"name": "Alex Example", "skills": ["Python"]},
                {"Salary expectation": "an unsupported value"},
            )

        self.assertFalse(report["passed"])
        self.assertIn(
            "form_answers_verified",
            [
                key for key, passed in report["checks"].items()
                if not passed
            ],
        )

    @staticmethod
    def _write_pdf(path, text):
        with pymupdf.open() as document:
            page = document.new_page()
            page.insert_text((50, 60), text)
            document.save(path)
        return str(path)


if __name__ == "__main__":
    unittest.main()
