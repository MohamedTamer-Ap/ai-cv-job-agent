import unittest

from agents.job_search_agent import (
    compare_candidate_with_job,
    extract_job_requirements,
    rank_jobs_for_candidate,
)
from agents.job_suitability_agent import assess_job_suitability


class RealWorldMatchingTests(unittest.TestCase):
    def test_german_backend_profile_matches_weighted_requirements(self):
        details = {
            "stellenangebotsTitel": "Backend Entwickler (m/w/d)",
            "firma": "Beispiel GmbH",
            "stellenangebotsBeschreibung": (
                "Dein Profil:\n"
                "- Sehr gute Kenntnisse in Python\n"
                "- SQL-Kenntnisse erforderlich\n"
                "- Erfahrung mit Docker von Vorteil\n"
            ),
        }

        requirements = extract_job_requirements(details)
        report = compare_candidate_with_job(
            {"name": "Alex", "skills": ["Python", "SQL"]},
            requirements,
        )

        self.assertEqual(requirements["extracted_skills"], ["python", "sql", "docker"])
        self.assertEqual(report["match_percentage"], 87.5)
        self.assertEqual(
            [item["skill"] for item in report["matched_skills"]],
            ["python", "sql"],
        )
        self.assertEqual(
            [item["skill"] for item in report["missing_skills"]],
            ["docker"],
        )

    def test_aliases_are_resolved_before_exact_matching(self):
        requirements = {
            "job_title": "Data Engineer",
            "company": "Example",
            "classified_skills": [
                {"skill": "database", "requirement_level": "Required"},
                {"skill": "golang", "requirement_level": "Required"},
            ],
        }

        report = compare_candidate_with_job(
            {"name": "Alex", "skills": ["PostgreSQL", "Go"]},
            requirements,
        )

        self.assertEqual(
            [item["skill"] for item in report["matched_skills"]],
            ["golang"],
        )
        self.assertEqual(
            [item["skill"] for item in report["missing_skills"]],
            ["database"],
        )

    def test_duplicate_skill_mentions_keep_highest_requirement_level(self):
        requirements = extract_job_requirements({
            "stellenangebotsBeschreibung": (
                "Ihr Profil:\n"
                "- Python-Kenntnisse wünschenswert\n"
                "- Python ist zwingende Voraussetzung\n"
            ),
        })

        python_requirement = [
            item
            for item in requirements["classified_skills"]
            if item["skill"] == "python"
        ]

        self.assertEqual(len(python_requirement), 1)
        self.assertEqual(python_requirement[0]["requirement_level"], "Required")

    def test_benefit_section_skill_does_not_become_a_requirement(self):
        requirements = extract_job_requirements({
            "stellenangebotsTitel": "Python Engineer",
            "firma": "Example",
            "stellenangebotsBeschreibung": (
                "Your responsibilities:\n"
                "- Build Python services\n"
                "Your profile:\n"
                "- Good knowledge of Python\n"
                "We offer:\n"
                "- Docker-based development environment\n"
            ),
        })

        self.assertEqual(requirements["extracted_skills"], ["python"])
        self.assertNotIn("docker", requirements["extracted_skills"])

    def test_sparse_extraction_is_not_presented_as_a_confident_match(self):
        candidate = {"name": "Alex", "skills": ["Python"]}
        details_by_id = {
            "sparse": {
                "stellenangebotsTitel": "Python Consultant",
                "firma": "Example",
                "stellenangebotsBeschreibung": (
                    "Your profile:\n"
                    "- Ideally experience with Python\n"
                ),
            },
        }

        ranking = rank_jobs_for_candidate(
            candidate,
            [{"job_id": "sparse", "job_title": "Python Consultant"}],
            details_fetcher=lambda job_id: details_by_id[job_id],
        )

        ranked_job = ranking["ranked_jobs"][0]
        evaluation = {
            "job_match_percentage": ranked_job["match_percentage"],
            "matched_skills": ranked_job["matched_skills"],
            "missing_skills": ranked_job["missing_skills"],
            "meets_experience_requirement": None,
            "meets_education_requirement": None,
            "classified_requirement_count": ranked_job[
                "classified_requirement_count"
            ],
        }

        suitability = assess_job_suitability(evaluation)

        self.assertEqual(ranking["ranked_jobs"][0]["match_percentage"], 100)
        self.assertEqual(suitability["suitability"], "Needs Review")
        self.assertIn(
            "only 1 classifiable skill requirement(s)",
            " ".join(suitability["review_reasons"]),
        )


if __name__ == "__main__":
    unittest.main()
