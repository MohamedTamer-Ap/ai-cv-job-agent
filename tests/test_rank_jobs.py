import unittest

from agents.job_search_agent import rank_jobs_for_candidate


class RankJobsTests(unittest.TestCase):
    def test_ranks_all_jobs_by_group_aware_match_and_reports_failures(self):
        candidate = {"name": "Alex", "skills": ["Python", "SQL"]}
        jobs = [
            {"job_id": "partial", "job_title": "Partial match"},
            {"job_id": "full", "job_title": "Full match"},
            {"job_id": "no_skills", "job_title": "No extracted skills"},
            {"job_id": "unavailable", "job_title": "Unavailable"},
            {"job_id": "full", "job_title": "Duplicate listing"},
        ]
        details_by_id = {
            "partial": {
                "stellenangebotsTitel": "Partial match",
                "firma": "Example",
                "stellenangebotsBeschreibung": (
                    "## Expertise\n- Required Python\n- Required Java"
                ),
            },
            "full": {
                "stellenangebotsTitel": "Full match",
                "firma": "Example",
                "stellenangebotsBeschreibung": (
                    "## Expertise\n- Required Python\n- Required SQL"
                ),
            },
            "no_skills": {
                "stellenangebotsTitel": "No extracted skills",
                "firma": "Example",
                "stellenangebotsBeschreibung": "General job description.",
            },
            "unavailable": None,
        }
        fetched_job_ids = []

        def fetch_details(job_id):
            fetched_job_ids.append(job_id)
            return details_by_id[job_id]

        results = rank_jobs_for_candidate(
            candidate,
            jobs,
            details_fetcher=fetch_details,
        )

        self.assertEqual(
            fetched_job_ids,
            ["partial", "full", "no_skills", "unavailable"],
        )
        self.assertEqual(
            [job["job_id"] for job in results["ranked_jobs"]],
            ["full", "partial"],
        )
        self.assertEqual(
            [job["match_percentage"] for job in results["ranked_jobs"]],
            [100, 50],
        )
        self.assertEqual(
            [job["job_id"] for job in results["skipped_jobs"]],
            ["no_skills", "unavailable"],
        )
        self.assertIn(
            "No classifiable",
            results["skipped_jobs"][0]["skip_reason"],
        )
        self.assertIn(
            "could not be retrieved",
            results["skipped_jobs"][1]["skip_reason"],
        )
        self.assertEqual(results["duplicate_count"], 1)

    def test_junior_only_filter_does_not_fetch_other_titles(self):
        fetched_job_ids = []

        def fetch_details(job_id):
            fetched_job_ids.append(job_id)
            return {
                "stellenangebotsTitel": "Junior Python Developer",
                "firma": "Example",
                "stellenangebotsBeschreibung": (
                    "## Expertise\n- Required Python"
                ),
            }

        results = rank_jobs_for_candidate(
            {"skills": ["Python"]},
            [
                {"job_id": "junior", "job_title": "Junior Python Developer"},
                {"job_id": "senior", "job_title": "Senior Python Developer"},
            ],
            details_fetcher=fetch_details,
            junior_only=True,
        )

        self.assertEqual(fetched_job_ids, ["junior"])
        self.assertEqual(len(results["ranked_jobs"]), 1)
        self.assertEqual(len(results["filtered_jobs"]), 1)


if __name__ == "__main__":
    unittest.main()
