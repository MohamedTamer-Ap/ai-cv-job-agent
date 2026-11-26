import unittest

from app.application_assistant import (
    build_saved_application_answers,
    validate_application_answers,
)


class ApplicationAssistantTests(unittest.TestCase):
    def test_answers_only_use_verified_profile_values(self):
        answers = build_saved_application_answers({
            "salary_expectation": "55,000 EUR",
            "availability": "01/2027",
            "work_authorization": "Germany",
            "languages": "English – C1; German – A2-B1",
        })

        self.assertEqual(
            answers,
            {
                "Salary expectation": "55,000 EUR",
                "Availability": "01/2027",
                "Work authorization": "Germany",
                "German level": "A2–B1",
            },
        )

    def test_missing_profile_answers_are_not_invented(self):
        self.assertEqual(build_saved_application_answers({
            "languages": "English – C1",
        }), {})

    def test_profile_date_with_slash_is_not_mistaken_for_alternatives(self):
        validation = validate_application_answers(
            {"Availability": "01/2027"},
            {"availability": "01/2027"},
        )

        self.assertEqual(validation["errors"], [])

    def test_template_placeholders_are_rejected(self):
        for value in (
            "[enter salary]",
            "TBD",
            "C1/C2",
            "yes / no",
            "<your answer>",
        ):
            with self.subTest(value=value):
                validation = validate_application_answers(
                    {"Salary expectation": value},
                    {"salary_expectation": "55,000 EUR"},
                )
                self.assertTrue(validation["errors"])

    def test_critical_answers_must_match_saved_profile_even_if_confirmed(self):
        validation = validate_application_answers(
            {
                "Salary expectation": "55,000 EUR",
                "Work authorization": "EU citizen",
                "Availability": "Immediately",
                "German level": "C2",
            },
            {
                "salary_expectation": "60,000 EUR",
                "work_authorization": "Germany work permit",
                "availability": "01/2027",
                "languages": "German – C1",
            },
        )

        self.assertEqual(len(validation["errors"]), 4)
        self.assertTrue(
            all("conflicts with the saved profile" in error
                for error in validation["errors"])
        )

    def test_language_level_alternatives_cannot_expand_profile_claim(self):
        validation = validate_application_answers(
            {"German level": "C1/C2"},
            {"languages": "German – C1"},
        )

        self.assertIn(
            "German level contains a template placeholder.",
            validation["errors"],
        )

    def test_unsourced_free_text_is_flagged_for_review(self):
        validation = validate_application_answers(
            {"Motivation": "I led a team of 12 engineers."},
            {"name": "Alex Example", "skills": ["Python"]},
        )

        self.assertEqual(validation["errors"], [])
        self.assertTrue(validation["warnings"])


if __name__ == "__main__":
    unittest.main()
