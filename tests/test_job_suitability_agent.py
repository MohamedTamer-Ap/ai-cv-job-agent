import unittest

from agents.job_suitability_agent import assess_job_suitability


class JobSuitabilityAgentTests(unittest.TestCase):
    def test_unknown_experience_or_education_requires_review(self):
        result = assess_job_suitability({
            "job_match_percentage": 100,
            "meets_experience_requirement": None,
            "meets_education_requirement": None,
            "classified_requirement_count": 5,
            "missing_skills": [],
        })

        self.assertEqual(result["suitability"], "Needs Review")
        self.assertTrue(result["review_reasons"])
        self.assertFalse(any(
            "Consider applying" in item
            for item in result["recommendations"]
        ))

    def test_insufficient_extracted_requirements_requires_review(self):
        result = assess_job_suitability({
            "job_match_percentage": 100,
            "meets_experience_requirement": True,
            "meets_education_requirement": True,
            "classified_requirement_count": 1,
            "missing_skills": [],
        })

        self.assertEqual(result["suitability"], "Needs Review")
        self.assertEqual(
            result["review_reasons"],
            ["only 1 classifiable skill requirement(s) were found"],
        )

    def test_explicitly_failed_requirement_remains_low_match(self):
        result = assess_job_suitability({
            "job_match_percentage": 90,
            "meets_experience_requirement": False,
            "meets_education_requirement": True,
            "classified_requirement_count": 4,
            "missing_skills": [],
        })

        self.assertEqual(result["suitability"], "Low Match")

    def test_sufficient_evidence_can_produce_strong_match(self):
        result = assess_job_suitability({
            "job_match_percentage": 90,
            "meets_experience_requirement": True,
            "meets_education_requirement": True,
            "classified_requirement_count": 4,
            "missing_skills": [],
        })

        self.assertEqual(result["suitability"], "Strong Match")


if __name__ == "__main__":
    unittest.main()
