import unittest

from agents.job_search_agent import extract_job_requirements


class JobRequirementExtractionTests(unittest.TestCase):
    def test_extracts_german_profile_and_ignores_tasks_and_benefits(self):
        details = {
            "stellenangebotsTitel": "Python Entwickler",
            "firma": "Beispiel GmbH",
            "stellenangebotsBeschreibung": (
                "Ihre Aufgaben\n"
                "• Entwicklung mit Java\n"
                "Ihr Profil\n"
                "• Gute Kenntnisse in Python\n"
                "• SQL-Kenntnisse wünschenswert\n"
                "Wir bieten\n"
                "• Arbeit mit Docker\n"
            ),
        }

        requirements = extract_job_requirements(details)

        self.assertEqual(requirements["requirements_source"], "expertise_section")
        self.assertEqual(
            requirements["extracted_skills"],
            ["python", "sql"],
        )
        self.assertEqual(
            [item["requirement_level"] for item in requirements["classified_skills"]],
            ["Strongly expected", "Desirable"],
        )
        self.assertIn("Java", requirements["tasks"])
        self.assertIn("Docker", requirements["benefits"])

    def test_extracts_markdown_headings_and_deduplicates_skills(self):
        details = {
            "stellenangebotsBeschreibung": (
                "## Tasks\n- Build Python services\n"
                "## Expertise\n"
                "- Profound knowledge of Python\n"
                "- Ideally, experience with Python and REST APIs\n"
            ),
        }

        requirements = extract_job_requirements(details)

        self.assertEqual(requirements["extracted_skills"], ["python", "api"])
        self.assertEqual(len(requirements["classified_skills"]), 2)
        self.assertEqual(
            next(
                item["requirement_level"]
                for item in requirements["classified_skills"]
                if item["skill"] == "python"
            ),
            "Strongly expected",
        )

    def test_falls_back_to_unsectioned_description(self):
        requirements = extract_job_requirements({
            "stellenangebotsBeschreibung": "Gute Kenntnisse in Python und Git.",
        })

        self.assertEqual(
            requirements["requirements_source"],
            "full_description_fallback",
        )
        self.assertEqual(requirements["extracted_skills"], ["python", "git"])

    def test_extracts_german_experience_and_education_requirements(self):
        requirements = extract_job_requirements({
            "stellenangebotsBeschreibung": (
                "Dein Profil:\n"
                "• Mindestens 3–5 Jahre relevante Berufserfahrung in Python\n"
                "• Abgeschlossenes Studium der Informatik oder vergleichbar\n"
            ),
        })

        self.assertIn("3–5 Jahre", requirements["experience_required"])
        self.assertIn("Studium der Informatik", requirements["education_required"])

    def test_does_not_treat_company_university_context_as_education_requirement(self):
        requirements = extract_job_requirements({
            "stellenangebotsBeschreibung": (
                "The consortium includes university institutes and "
                "research centres that collaborate on open data."
            ),
        })

        self.assertEqual(requirements["education_required"], "")

    def test_extracts_qualifications_outside_profile_heading_only(self):
        requirements = extract_job_requirements({
            "stellenangebotsBeschreibung": (
                "About us\n"
                "We work with university institutes and research centres.\n"
                "Your responsibilities\n"
                "- Build software and maintain services.\n"
                "Must-have qualifications:\n"
                "- At least 4 years of professional experience.\n"
                "- Bachelor's degree in Software Engineering.\n"
                "What we offer\n"
                "- Extensive experience with modern tools is a plus.\n"
            ),
        })

        self.assertEqual(
            requirements["experience_required"],
            "At least 4 years of professional experience.",
        )
        self.assertEqual(
            requirements["education_required"],
            "Bachelor's degree in Software Engineering.",
        )

    def test_unquantified_experience_is_captured_but_not_assumed_numeric(self):
        requirements = extract_job_requirements({
            "stellenangebotsBeschreibung": (
                "Ihr Profil:\n"
                "- Mehrjährige Berufserfahrung in der Softwareentwicklung\n"
            ),
        })

        self.assertIn("Mehrjährige Berufserfahrung", requirements["experience_required"])


if __name__ == "__main__":
    unittest.main()
