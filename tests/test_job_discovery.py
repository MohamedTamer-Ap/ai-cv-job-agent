import unittest
from unittest.mock import patch

from agents.job_search_agent import (
    remove_duplicate_jobs,
    search_multiple_job_titles,
)


class JobDiscoveryTests(unittest.TestCase):
    @patch("agents.job_search_agent.search_jobs")
    def test_searches_each_term_and_deduplicates_listings(self, search_jobs):
        response = {
            "ergebnisliste": [
                {
                    "referenznummer": "job-1",
                    "stellenangebotsTitel": "Python Developer",
                    "firma": "Example GmbH",
                    "stellenlokationen": [
                        {"adresse": {"ort": "Berlin"}}
                    ],
                    "homeofficemoeglich": True,
                }
            ]
        }
        search_jobs.return_value = response

        jobs = search_multiple_job_titles(
            keywords=["Python", "Backend"],
            location="Berlin",
            size=5,
        )

        self.assertEqual(search_jobs.call_count, 2)
        search_jobs.assert_any_call(
            keyword="Python",
            location="Berlin",
            size=5,
        )
        self.assertEqual(len(jobs), 2)
        self.assertEqual(
            remove_duplicate_jobs(jobs),
            [{
                "job_id": "job-1",
                "job_title": "Python Developer",
                "company": "Example GmbH",
                "location": "Berlin",
                "remote_possible": True,
                "application_url": None,
                "published_date": None,
                "source": "bundesagentur",
            }],
        )


if __name__ == "__main__":
    unittest.main()
