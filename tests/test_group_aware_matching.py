import unittest

from agents.job_search_agent import compare_candidate_with_job


class GroupAwareMatchingTests(unittest.TestCase):
    def test_related_requirements_receive_partial_group_credit(self):
        candidate = {"name": "Alex", "skills": ["SQL"]}
        requirements = {
            "job_title": "Data Developer",
            "company": "Example",
            "classified_skills": [
                {"skill": "sql", "requirement_level": "Required"},
                {"skill": "databases", "requirement_level": "Required"},
            ],
        }

        report = compare_candidate_with_job(candidate, requirements)

        self.assertEqual(report["match_percentage"], 50)
        self.assertEqual(len(report["matched_groups"]), 1)
        self.assertEqual(report["matched_weight"], 2)
        self.assertEqual(report["total_weight"], 4)
        self.assertEqual(
            report["matched_groups"][0]["unmatched_skills"],
            ["databases"],
        )
        self.assertEqual(
            [item["skill"] for item in report["matched_skills"]],
            ["sql"],
        )
        self.assertEqual(
            [item["skill"] for item in report["missing_skills"]],
            ["databases"],
        )

    def test_no_requirements_produces_zero_score(self):
        report = compare_candidate_with_job(
            {"skills": ["Python"]},
            {
                "job_title": "Developer",
                "company": "Example",
                "classified_skills": [],
            },
        )

        self.assertEqual(report["match_percentage"], 0)
        self.assertEqual(report["total_weight"], 0)

    def test_partial_group_credit_preserves_requirement_priority(self):
        report = compare_candidate_with_job(
            {"skills": ["SQL"]},
            {
                "job_title": "Data Developer",
                "company": "Example",
                "classified_skills": [
                    {"skill": "sql", "requirement_level": "Required"},
                    {"skill": "databases", "requirement_level": "Desirable"},
                ],
            },
        )

        self.assertEqual(report["matched_weight"], 3.2)
        self.assertEqual(report["match_percentage"], 80)


if __name__ == "__main__":
    unittest.main()
