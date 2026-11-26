import json
import os
import tempfile
import unittest

from agents.orchestrator import run_candidate_job_search, run_job_evaluation


class Phase5OrchestratorTests(unittest.TestCase):
    def test_existing_single_job_orchestrator_still_saves_report(self):
        with tempfile.TemporaryDirectory() as directory:
            output_path = os.path.join(directory, "evaluation.json")
            candidate = {
                "name": "Alex",
                "skills": ["Python", "SQL", "Excel"],
                "experience": "3 years of Python experience",
                "education": "Bachelor's in Computer Science",
            }
            job = {
                "job_title": "Python Developer",
                "company": "Example",
                "description": "Build Python applications using SQL and Excel.",
                "required_skills": ["Python", "SQL", "Excel"],
                "responsibilities": ["Build Python applications"],
                "experience_required": "2 years",
                "education_required": "Bachelor's degree in Computer Science",
            }

            report = run_job_evaluation(
                candidate,
                job,
                output_path=output_path,
            )

            with open(output_path, encoding="utf-8") as file:
                saved_report = json.load(file)

        self.assertEqual(
            saved_report["candidate_evaluation"]["job_title"],
            "Python Developer",
        )
        self.assertEqual(report["job_suitability"]["suitability"], "Strong Match")

    def test_phase5_coordinates_ranked_jobs_and_preserves_unknown_requirements(self):
        candidate = {
            "name": "Alex",
            "skills": ["Python"],
            "experience": "3 years of Python development",
            "education": "Bachelor's in Computer Science",
        }
        jobs = [
            {"job_id": "python", "job_title": "Python Developer"},
            {"job_id": "java", "job_title": "Java Developer"},
        ]
        descriptions = {
            "python": {
                "stellenangebotsTitel": "Python Developer",
                "firma": "Example",
                "stellenangebotsBeschreibung": (
                    "## Expertise\n- Required Python"
                ),
            },
            "java": {
                "stellenangebotsTitel": "Java Developer",
                "firma": "Example",
                "stellenangebotsBeschreibung": (
                    "## Expertise\n- Required Java"
                ),
            },
        }

        with tempfile.TemporaryDirectory() as directory:
            output_path = os.path.join(directory, "phase5.json")
            report = run_candidate_job_search(
                candidate,
                jobs,
                details_fetcher=descriptions.get,
                output_path=output_path,
            )

            with open(output_path, encoding="utf-8") as file:
                saved_report = json.load(file)

        self.assertEqual(len(report["ranked_jobs"]), 2)
        first_job = report["ranked_jobs"][0]
        self.assertEqual(
            first_job["candidate_evaluation"]["job_match_percentage"],
            100,
        )
        self.assertEqual(
            first_job["job_suitability"]["suitability"],
            "Needs Review",
        )
        self.assertIn(
            "only 1 classifiable skill requirement(s) were found",
            first_job["job_suitability"]["review_reasons"],
        )
        self.assertTrue(any(
            "education requirements" in recommendation
            for recommendation in first_job["job_suitability"]["recommendations"]
        ))
        self.assertEqual(
            saved_report["ranked_jobs"][0]["job"]["job_title"],
            "Python Developer",
        )

    def test_extracted_experience_and_education_reach_suitability_agent(self):
        candidate = {
            "name": "Alex",
            "skills": ["Python", "SQL", "Java"],
            "experience": "3 years of software development experience",
            "education": "Bachelor's in Computer Science",
        }
        jobs = [{"job_id": "qualified", "job_title": "Python Developer"}]
        details = {
            "stellenangebotsTitel": "Python Developer",
            "firma": "Example",
            "stellenangebotsBeschreibung": (
                "## Expertise\n"
                "- Required Python\n"
                "- Required SQL\n"
                "- Required Java\n"
                "- At least 2 years of professional experience\n"
                "- Bachelor's degree in Computer Science required\n"
            ),
        }

        with tempfile.TemporaryDirectory() as directory:
            report = run_candidate_job_search(
                candidate,
                jobs,
                details_fetcher=lambda job_id: details,
                output_path=os.path.join(directory, "phase5.json"),
            )

        result = report["ranked_jobs"][0]
        evaluation = result["candidate_evaluation"]
        self.assertTrue(evaluation["meets_experience_requirement"])
        self.assertTrue(evaluation["meets_education_requirement"])
        self.assertEqual(evaluation["classified_requirement_count"], 3)
        self.assertEqual(
            result["job_suitability"]["suitability"],
            "Strong Match",
        )

    def test_partial_description_requires_review_even_with_strong_match(self):
        candidate = {
            "name": "Alex",
            "skills": ["Python", "SQL", "Docker"],
            "experience": "3 years of software development experience",
            "education": "Bachelor's in Computer Science",
        }
        details = {
            "stellenangebotsTitel": "Python Developer",
            "firma": "Example",
            "stellenangebotsBeschreibung": (
                "## Expertise\n"
                "- Required Python\n"
                "- Required SQL\n"
                "- Required Docker\n"
                "- At least 2 years of professional experience\n"
                "- Bachelor's degree in Computer Science required\n"
            ),
        }

        with tempfile.TemporaryDirectory() as directory:
            report = run_candidate_job_search(
                candidate,
                [{
                    "job_id": "snippet",
                    "job_title": "Python Developer",
                    "description_complete": False,
                }],
                details_fetcher=lambda job_id: details,
                output_path=os.path.join(directory, "phase5.json"),
            )

        result = report["ranked_jobs"][0]
        self.assertEqual(
            result["candidate_evaluation"]["job_match_percentage"],
            100,
        )
        self.assertEqual(
            result["job_suitability"]["suitability"],
            "Needs Review",
        )
        self.assertIn(
            "only a job description snippet was available",
            result["job_suitability"]["review_reasons"],
        )


if __name__ == "__main__":
    unittest.main()
