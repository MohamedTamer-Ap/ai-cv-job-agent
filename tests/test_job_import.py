import unittest
from unittest.mock import patch
from unittest.mock import Mock

from app.job_import import (
    fetch_public_ats_job,
    import_job,
    parse_job_alert_email,
    parse_job_alert_email_jobs,
    parse_pasted_job_text,
)
from app.job_providers import JobProviderError


class JobImportTests(unittest.TestCase):
    def test_pasted_posting_text_is_normalized(self):
        job = parse_pasted_job_text(
            "Senior Python Developer at Example GmbH | Berlin\n"
            "Build backend services with Python and PostgreSQL.\n"
            "https://www.linkedin.com/jobs/view/123"
        )

        self.assertEqual(job["job_title"], "Senior Python Developer")
        self.assertEqual(job["company"], "Example GmbH")
        self.assertEqual(job["location"], "Berlin")
        self.assertIn("PostgreSQL", job["full_description"])
        self.assertEqual(
            job["application_url"],
            "https://www.linkedin.com/jobs/view/123",
        )
        self.assertEqual(job["source"], "manual_import")

    @patch("app.job_import._get_json")
    def test_non_ats_urls_are_never_fetched(self, get_json):
        with self.assertRaisesRegex(JobProviderError, "Paste the posting text"):
            import_job("https://www.indeed.com/viewjob?jk=123")
        with self.assertRaisesRegex(JobProviderError, "LinkedIn and Indeed"):
            import_job("https://www.linkedin.com/jobs/view/123")
        with self.assertRaisesRegex(JobProviderError, "LinkedIn and Indeed"):
            import_job("www.linkedin.com/jobs/view/123")
        get_json.assert_not_called()

    def test_unsupported_url_uses_pasted_text_without_fetching_page(self):
        job = import_job(
            "https://www.linkedin.com/jobs/view/123",
            "Python Developer at Example GmbH\nPython backend services",
        )

        self.assertEqual(job["job_title"], "Python Developer")
        self.assertEqual(job["company"], "Example GmbH")
        self.assertEqual(
            job["application_url"],
            "https://www.linkedin.com/jobs/view/123",
        )

    @patch("app.job_import._get_json")
    def test_public_greenhouse_job_is_loaded_from_board_api(self, get_json):
        get_json.return_value = {
            "jobs": [{
                "id": 123,
                "title": "Python Engineer",
                "company_name": "Example",
                "location": {"name": "Berlin"},
                "absolute_url": "https://boards.greenhouse.io/example/jobs/123",
                "content": "<p>Python and SQL role</p>",
            }],
        }

        job = fetch_public_ats_job(
            "https://boards.greenhouse.io/example/jobs/123"
        )

        self.assertEqual(job["job_title"], "Python Engineer")
        self.assertEqual(job["company"], "Example")
        self.assertIn("Python and SQL", job["full_description"])
        self.assertEqual(job["source"], "greenhouse_import")

    @patch("app.job_import.socket.getaddrinfo")
    @patch("app.job_import.requests.get")
    def test_public_company_career_page_uses_jobposting_metadata(
        self,
        get,
        resolve,
    ):
        resolve.return_value = [
            (None, None, None, None, ("93.184.216.34", 443)),
        ]
        response = Mock()
        response.is_redirect = False
        response.status_code = 200
        response.headers = {"Content-Type": "text/html"}
        response.encoding = "utf-8"
        response.content = (
            b'<script type="application/ld+json">'
            b'{"@type":"JobPosting","title":"Python Engineer",'
            b'"hiringOrganization":{"name":"Example GmbH"},'
            b'"jobLocation":{"address":{"addressLocality":"Berlin"}},'
            b'"description":"<p>Python and SQL role</p>"}'
            b'</script>'
        )
        get.return_value = response

        job = import_job(
            url="https://careers.example.com/jobs/python-engineer"
        )

        self.assertEqual(job["job_title"], "Python Engineer")
        self.assertEqual(job["company"], "Example GmbH")
        self.assertEqual(job["location"], "Berlin")
        self.assertEqual(job["source"], "company_careers_page")
        get.assert_called_once()

    def test_alert_email_text_is_parsed_without_connecting_to_a_mailbox(self):
        raw_email = (
            "From: jobs@example.com\n"
            "To: candidate@example.com\n"
            "Subject: Job Alert: Junior Python Developer\n"
            "MIME-Version: 1.0\n"
            "Content-Type: text/plain; charset=utf-8\n"
            "\n"
            "Company: Example GmbH\n"
            "Location: Berlin\n"
            "Python and SQL experience preferred.\n"
            "https://www.linkedin.com/jobs/view/123\n"
        )

        job = parse_job_alert_email(raw_email)

        self.assertEqual(job["job_title"], "Junior Python Developer")
        self.assertEqual(job["company"], "Example GmbH")
        self.assertEqual(job["location"], "Berlin")
        self.assertIn("Python and SQL", job["full_description"])

    @patch("app.job_import._get_json")
    def test_alert_email_queues_multiple_public_ats_jobs(self, get_json):
        get_json.side_effect = [
            {
                "jobs": [{
                    "id": 123,
                    "title": "Python Engineer",
                    "company_name": "Acme",
                    "content": "<p>Python role</p>",
                }],
            },
            [{
                "id": "456",
                "text": "SQL Developer",
                "categories": {"location": "Berlin"},
                "descriptionPlain": "SQL role",
            }],
        ]
        raw_email = (
            "From: alerts@example.com\n"
            "Subject: New job matches\n"
            "Content-Type: text/plain; charset=utf-8\n"
            "\n"
            "https://boards.greenhouse.io/acme/jobs/123\n"
            "https://jobs.lever.co/contoso/456\n"
        )

        jobs = parse_job_alert_email_jobs(raw_email)

        self.assertEqual(
            [job["job_title"] for job in jobs],
            ["Python Engineer", "SQL Developer"],
        )
        self.assertEqual(get_json.call_count, 2)


if __name__ == "__main__":
    unittest.main()
