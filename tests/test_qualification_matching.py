import unittest

from app.matching_engine import compare_experience


class QualificationMatchingTests(unittest.TestCase):
    def test_experience_range_uses_minimum_required_years(self):
        result = compare_experience(
            {"experience": "3 years of software development"},
            {"experience_required": "At least 3–5 years of experience"},
        )

        self.assertEqual(result["candidate_years"], 3)
        self.assertTrue(result["meets_requirement"])

    def test_candidate_with_less_than_minimum_experience_does_not_match(self):
        result = compare_experience(
            {"experience": "2 years of software development"},
            {"experience_required": "At least 3-5 years of experience"},
        )

        self.assertFalse(result["meets_requirement"])

    def test_unquantified_experience_remains_unknown(self):
        result = compare_experience(
            {"experience": "3 years of software development"},
            {"experience_required": "Mehrjährige Berufserfahrung"},
        )

        self.assertIsNone(result["meets_requirement"])


if __name__ == "__main__":
    unittest.main()
