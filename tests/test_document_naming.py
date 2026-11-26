import tempfile
import unittest
from pathlib import Path

from app.document_naming import (
    build_cover_letter_filename,
    build_cv_filename,
    unique_cv_filename,
)


class DocumentNamingTests(unittest.TestCase):
    def test_builds_candidate_and_company_filename(self):
        self.assertEqual(
            build_cv_filename("Mohamed Abdelfattah", "Einhell"),
            "Mohamed_Abdelfattah_Einhell.pdf",
        )

    def test_transliterates_umlauts_and_strips_accents(self):
        self.assertEqual(
            build_cv_filename("Jörg Müller", "München"),
            "Joerg_Mueller_Muenchen.pdf",
        )
        self.assertEqual(
            build_cv_filename("François", "Société"),
            "Francois_Societe.pdf",
        )
        self.assertEqual(
            build_cv_filename("Groß", "Straße"),
            "Gross_Strasse.pdf",
        )

    def test_removes_legal_suffixes_and_job_gender_marker(self):
        self.assertEqual(
            build_cv_filename("Alex Example", "Einhell GmbH (m/w/d)"),
            "Alex_Example_Einhell.pdf",
        )
        for suffix in ("AG", "SE", "KG", "Ltd", "Inc"):
            with self.subTest(suffix=suffix):
                self.assertEqual(
                    build_cv_filename("Alex Example", f"Example {suffix}"),
                    "Alex_Example_Example.pdf",
                )
        self.assertEqual(
            build_cv_filename("Alex Example", "Example GmbH & Co. KG"),
            "Alex_Example_Example.pdf",
        )

    def test_replaces_special_characters_and_keeps_co_text(self):
        self.assertEqual(
            build_cv_filename("Alex Example", "A/B & Co."),
            "Alex_Example_A_B_Co.pdf",
        )

    def test_missing_company_uses_cv_fallback(self):
        self.assertEqual(
            build_cv_filename("Alex Example", ""),
            "Alex_Example_CV.pdf",
        )
        self.assertEqual(
            build_cover_letter_filename("Alex_Example_CV.pdf"),
            "Alex_Example_CV_Cover_Letter.pdf",
        )

    def test_long_company_name_is_trimmed_to_around_80_characters(self):
        filename = build_cv_filename(
            "Alex Example",
            "Data Warehouse Solutions " * 12,
        )
        self.assertLessEqual(len(filename), 80)
        self.assertTrue(filename.endswith(".pdf"))
        company_part = Path(filename).stem.split("Alex_Example_", 1)[1]
        self.assertIn(company_part.split("_")[-1], {"Data", "Warehouse", "Solutions"})
        self.assertNotIn(company_part.split("_")[-1], {"Warehous", "Solution"})

    def test_logs_raw_company_and_final_filename(self):
        with self.assertLogs("app.document_naming", level="INFO") as logs:
            filename = build_cv_filename(
                "Alex Example",
                "Data Warehouse Solutions " * 12,
            )

        self.assertTrue(any("company=" in message for message in logs.output))
        self.assertTrue(any(filename in message for message in logs.output))

    def test_collision_uses_incrementing_suffix_for_another_job(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            first_job = root / "job-1"
            second_job = root / "job-2"
            first_job.mkdir()
            second_job.mkdir()
            (first_job / "Alex_Example_Company.pdf").touch()

            filename = unique_cv_filename(
                root,
                second_job,
                "Alex Example",
                "Company",
            )

        self.assertEqual(filename, "Alex_Example_Company_2.pdf")


if __name__ == "__main__":
    unittest.main()
