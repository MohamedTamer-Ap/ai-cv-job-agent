import unittest
import tempfile
from pathlib import Path

import pymupdf

from app.cv_parser import parse_cv_text
from app.cv_profile import extract_candidate_profile, save_uploaded_cv


class CVProfileParsingTests(unittest.TestCase):
    def test_extracts_location_phone_and_linkedin_from_contact_line(self):
        profile = parse_cv_text(
            "Mohamed Example\n"
            "North Rhine-Westphalia, Germany | +49 172 5786479 | "
            "example@example.com | linkedin.com/in/mohamed-example\n"
            "Technical Skills\n"
            "Python, JavaScript\n"
        )

        self.assertEqual(
            profile["location"],
            "North Rhine-Westphalia, Germany",
        )
        self.assertEqual(profile["phone"], "+49 172 5786479")
        self.assertEqual(
            profile["linkedin"],
            "linkedin.com/in/mohamed-example",
        )

    def test_extracts_profile_from_conventional_cv_sections(self):
        profile = parse_cv_text(
            "Mohamed Example\n"
            "Software Engineer | Java · Python · React · SQL\n"
            "example@example.com\n"
            "Professional Summary\n"
            "Software engineer building web applications.\n"
            "Technical Skills\n"
            "Languages: Java, Python, SQL, Embedded C\n"
            "Web & Databases: React, Node.js, MongoDB, PostgreSQL\n"
            "Testing: JUnit, Agile, Scrum\n"
            "Projects\n"
            "Built a deep learning system for anomaly detection.\n"
            "Education\n"
            "M.Sc. Computer Science – in progress\n"
            "Courses & Languages\n"
            "English – C1; German – A2-B1\n"
            "Salary expectation: 55,000 EUR\n"
            "Availability: 01/2027\n"
            "Work authorization: Germany\n"
        )

        self.assertEqual(profile["name"], "Mohamed Example")
        self.assertEqual(profile["email"], "example@example.com")
        self.assertIn("python", profile["skills"])
        self.assertIn("node.js", profile["skills"])
        self.assertIn("deep learning", profile["skills"])
        self.assertIn("agile", profile["skills"])
        self.assertIn("M.Sc. Computer Science", profile["education"])
        self.assertIn("German", profile["languages"])
        self.assertIn("anomaly detection", profile["projects"])
        self.assertEqual(profile["salary_expectation"], "55,000 EUR")
        self.assertEqual(profile["availability"], "01/2027")
        self.assertEqual(profile["work_authorization"], "Germany")
        self.assertNotIn("years", profile["experience"])

    def test_preserves_legacy_labeled_profile_format(self):
        profile = parse_cv_text(
            "Name: Alex Example\n"
            "Email: alex@example.com\n"
            "Skills: Python, SQL, Excel\n"
            "Experience: 3 years of Python development\n"
            "Education: BSc in Computer Science\n"
        )

        self.assertEqual(profile["name"], "Alex Example")
        self.assertEqual(profile["skills"], ["Python", "SQL", "Excel"])
        self.assertEqual(profile["experience"], "3 years of Python development")
        self.assertEqual(profile["education"], "BSc in Computer Science")

    def test_extracts_profile_from_pdf_bytes(self):
        with pymupdf.open() as document:
            page = document.new_page()
            page.insert_text(
                (72, 72),
                "Alex Example\nalex@example.com\n"
                "Technical Skills\nPython, Java, SQL\n"
                "Education\nBSc Computer Science",
            )
            pdf_bytes = document.tobytes()

        profile = extract_candidate_profile(pdf_bytes)

        self.assertEqual(profile["name"], "Alex Example")
        self.assertIn("python", profile["skills"])
        self.assertIn("BSc Computer Science", profile["education"])

    def test_rejects_non_pdf_upload(self):
        with self.assertRaisesRegex(ValueError, "not a readable PDF"):
            extract_candidate_profile(b"not a PDF")

    def test_saves_valid_upload_without_overwriting_other_cv_files(self):
        with pymupdf.open() as document:
            page = document.new_page()
            page.insert_text(
                (72, 72),
                "Alex Example\nalex@example.com\n"
                "Technical Skills\nPython, Java, SQL",
            )
            pdf_bytes = document.tobytes()

        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory) / "private" / "active_cv.pdf"
            save_uploaded_cv(pdf_bytes, destination)

            self.assertTrue(destination.is_file())
            self.assertEqual(destination.read_bytes(), pdf_bytes)

    def test_scanned_pdf_can_be_saved_for_preview_even_without_text(self):
        with pymupdf.open() as document:
            document.new_page()
            pdf_bytes = document.tobytes()

        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory) / "active_cv.pdf"
            save_uploaded_cv(pdf_bytes, destination)

            self.assertEqual(destination.read_bytes(), pdf_bytes)
            with self.assertRaisesRegex(ValueError, "OCR"):
                extract_candidate_profile(pdf_bytes)


if __name__ == "__main__":
    unittest.main()
