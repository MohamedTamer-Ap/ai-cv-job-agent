import unittest
from unittest.mock import patch

from app.job_providers import (
    JobProviderError,
    import_manual_listings,
    search_adzuna,
    search_arbeitnow,
    search_bundesagentur,
    search_greenhouse_boards,
    search_lever_boards,
    search_jooble,
    search_partner_api,
    clear_public_search_cache,
    search_public_job_sources,
)
from agents.job_search_agent import rank_jobs_for_candidate, remove_duplicate_jobs


class LiveJobProviderTests(unittest.TestCase):
    def setUp(self):
        clear_public_search_cache()

    @patch.dict("os.environ", {}, clear=True)
    def test_partner_api_reports_missing_configuration(self):
        with self.assertRaisesRegex(
            JobProviderError,
            "JOB_PARTNER_API_URL",
        ):
            search_partner_api("Python", "Berlin", 10)

    def test_imports_manual_json_and_normalizes_global_listing_fields(self):
        jobs = import_manual_listings({
            "jobs": [
                {
                    "id": "linked-style-1",
                    "title": "Python Developer",
                    "company_name": "Global Example",
                    "location": "London",
                    "url": "https://example.com/jobs/python",
                    "description": "## Expertise\n- Required Python\n- Required SQL",
                },
            ],
        })

        self.assertEqual(jobs[0]["job_id"], "linked-style-1")
        self.assertEqual(jobs[0]["source"], "manual")
        self.assertIn("Required Python", jobs[0]["full_description"])

    def test_manual_import_rejects_invalid_payload(self):
        with self.assertRaises(JobProviderError):
            import_manual_listings({"unexpected": []})

    @patch("app.job_providers._get_json")
    def test_arbeitnow_search_filters_feed_and_converts_html(self, get_json):
        get_json.return_value = {
            "data": [
                {
                    "slug": "python-berlin",
                    "title": "Python Developer",
                    "company_name": "Example GmbH",
                    "location": "Berlin",
                    "remote": False,
                    "url": "https://example.com/python",
                    "created_at": "2026-11-01",
                    "description": (
                        "&lt;h2&gt;Your profile&lt;/h2&gt;"
                        "&lt;ul&gt;&lt;li&gt;Python&lt;/li&gt;&lt;/ul&gt;"
                    ),
                },
                {
                    "slug": "java-hamburg",
                    "title": "Java Developer",
                    "company_name": "Other GmbH",
                    "location": "Hamburg",
                    "description": "Java role",
                },
            ],
            "links": {"next": None},
        }

        jobs = search_arbeitnow("Python", "Berlin", 10)

        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0]["source"], "arbeitnow")
        self.assertIn("Python", jobs[0]["full_description"])
        self.assertNotIn("<li>", jobs[0]["full_description"])
        get_json.assert_called_once()

    @patch.dict(
        "os.environ",
        {"ADZUNA_APP_ID": "test-id", "ADZUNA_APP_KEY": "test-key"},
        clear=False,
    )
    @patch("app.job_providers._get_json")
    def test_adzuna_maps_search_response_and_marks_snippet_partial(self, get_json):
        get_json.return_value = {
            "results": [{
                "id": "adzuna-1",
                "title": "Python Engineer",
                "company": {"display_name": "Example AG"},
                "location": {"display_name": "Berlin"},
                "redirect_url": "https://example.com/job/1",
                "created": "2026-11-01",
                "description": "Snippet only",
            }],
        }

        jobs = search_adzuna("Python", "Berlin", 5)

        self.assertEqual(jobs[0]["job_id"], "adzuna-1")
        self.assertEqual(jobs[0]["source"], "adzuna")
        self.assertFalse(jobs[0]["description_complete"])
        args, kwargs = get_json.call_args
        self.assertIn("/de/search/1", args[0])
        self.assertEqual(kwargs["params"]["results_per_page"], 5)

    @patch("app.job_providers._get_json")
    def test_bundesagentur_search_maps_official_response(self, get_json):
        get_json.return_value = {
            "ergebnisliste": [{
                "referenznummer": "ba-1",
                "stellenangebotsTitel": "Python Developer",
                "firma": "Example GmbH",
                "stellenlokationen": [{
                    "adresse": {"ort": "Berlin"},
                }],
                "externeURL": "https://example.com/ba-1",
                "stellenbeschreibung": "Python backend role",
            }],
        }

        jobs = search_bundesagentur("Python", "Berlin", 3)

        self.assertEqual(jobs[0]["job_id"], "ba-1")
        self.assertEqual(jobs[0]["source"], "bundesagentur")
        self.assertTrue(jobs[0]["description_complete"])
        self.assertIn("Python", jobs[0]["full_description"])

    @patch("app.job_providers._get_json")
    def test_public_greenhouse_and_lever_board_apis(self, get_json):
        get_json.side_effect = [
            {
                "jobs": [{
                    "id": 123,
                    "title": "Python Engineer",
                    "location": {"name": "Berlin"},
                    "absolute_url": "https://boards.greenhouse.io/acme/jobs/123",
                    "content": "<p>Python service engineering</p>",
                }],
            },
            [{
                "id": "lever-1",
                "text": "Python Developer",
                "categories": {"location": "Berlin"},
                "hostedUrl": "https://jobs.lever.co/acme/lever-1",
                "descriptionPlain": "Develop Python services",
            }],
        ]

        greenhouse = search_greenhouse_boards(
            ["https://boards.greenhouse.io/acme"],
            ["Python"],
            5,
        )
        lever = search_lever_boards(
            ["https://jobs.lever.co/acme"],
            ["Python"],
            5,
        )

        self.assertEqual(greenhouse[0]["source"], "greenhouse")
        self.assertEqual(lever[0]["source"], "lever")
        self.assertEqual(get_json.call_count, 2)

    @patch.dict("os.environ", {"JOOBLE_API_KEY": "test-key"}, clear=False)
    @patch("app.job_providers.requests.post")
    def test_jooble_posts_search_and_maps_results(self, post):
        post.return_value.raise_for_status.return_value = None
        post.return_value.json.return_value = {
            "jobs": [{
                "id": "jooble-1",
                "title": "Backend Developer",
                "company": "Example GmbH",
                "location": "Munich",
                "link": "https://example.com/job/2",
                "updated": "2026-11-01",
                "snippet": "Role description snippet",
            }],
        }

        jobs = search_jooble("Backend", "Munich", 7)

        self.assertEqual(jobs[0]["source"], "jooble")
        self.assertFalse(jobs[0]["description_complete"])
        self.assertEqual(jobs[0]["application_url"], "https://example.com/job/2")
        self.assertEqual(post.call_args.kwargs["json"]["ResultOnPage"], 7)

    def test_full_description_in_partner_listing_is_used_without_extra_fetch(self):
        fetch_called = []

        results = rank_jobs_for_candidate(
            {"name": "Alex", "skills": ["Python", "SQL"]},
            [{
                "job_id": "partner-1",
                "job_title": "Python Developer",
                "company": "Global Example",
                "source": "approved_partner",
                "full_description": (
                    "## Expertise\n- Required Python\n- Required SQL"
                ),
            }],
            details_fetcher=lambda job_id: fetch_called.append(job_id),
        )

        self.assertEqual(fetch_called, [])
        self.assertEqual(results["ranked_jobs"][0]["match_percentage"], 100)

    @patch.dict(
        "os.environ",
        {"JOB_PARTNER_API_URL": "https://partner.example/jobs"},
        clear=False,
    )
    @patch("app.job_providers.requests.get")
    def test_partner_api_normalizes_returned_jobs(self, get):
        get.return_value.raise_for_status.return_value = None
        get.return_value.json.return_value = {
            "jobs": [
                {
                    "jobKey": "indeed-style-1",
                    "title": "Backend Engineer",
                    "company": "Example Inc.",
                    "location": "Berlin",
                    "description": "## Expertise\n- Required Python",
                },
            ],
        }

        jobs = search_partner_api("Python", "Berlin", 10)

        self.assertEqual(jobs[0]["job_id"], "indeed-style-1")
        self.assertEqual(jobs[0]["source"], "approved_partner")
        get.assert_called_once()

    @patch("app.job_providers.search_arbeitnow_jobs")
    @patch("app.job_providers.search_bundesagentur")
    def test_public_provider_falls_back_when_bundesagentur_fails(
        self,
        bundesagentur,
        arbeitnow,
    ):
        bundesagentur.side_effect = JobProviderError("service unavailable")
        arbeitnow.return_value = [{
            "job_id": "job-1",
            "job_title": "Python Engineer",
            "company": "Example GmbH",
            "location": "Berlin",
            "application_url": "https://example.com/job/1",
            "source": "arbeitnow",
        }]

        jobs = search_public_job_sources(
            ["Python"],
            location="Berlin",
            size=5,
        )

        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0]["source"], "arbeitnow")
        bundesagentur.assert_called_once_with("Python", "Berlin", 5)
        arbeitnow.assert_called_once()

    def test_deduplicates_same_listing_across_providers(self):
        jobs = remove_duplicate_jobs([
            {
                "job_id": "ba-1",
                "job_title": "Python Developer",
                "company": "Example GmbH",
                "location": "Berlin",
                "application_url": "https://example.com/jobs/1?source=ba",
                "source": "bundesagentur",
            },
            {
                "job_id": "arbeitnow-2",
                "job_title": "python developer",
                "company": " example gmbh ",
                "location": "Berlin",
                "application_url": "https://example.com/jobs/1?source=arbeitnow",
                "source": "arbeitnow",
            },
        ])

        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0]["source"], "bundesagentur")

    @patch("app.job_providers.search_arbeitnow_jobs")
    @patch("app.job_providers.search_bundesagentur")
    def test_public_provider_caches_successful_search_results(
        self,
        bundesagentur,
        arbeitnow,
    ):
        bundesagentur.return_value = []
        arbeitnow.return_value = [{
            "job_id": "job-1",
            "job_title": "Python Engineer",
            "company": "Example GmbH",
            "location": "Berlin",
            "source": "arbeitnow",
        }]

        first = search_public_job_sources(["Python"], "Berlin", 5)
        second = search_public_job_sources(["Python"], "Berlin", 5)
        second[0]["company"] = "mutated copy"

        self.assertEqual(bundesagentur.call_count, 1)
        self.assertEqual(arbeitnow.call_count, 1)
        self.assertEqual(first[0]["company"], "Example GmbH")


if __name__ == "__main__":
    unittest.main()
