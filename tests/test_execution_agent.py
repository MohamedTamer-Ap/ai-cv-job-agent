import tempfile
import threading
import time
import unittest
import json
from pathlib import Path
from unittest.mock import patch
from urllib.request import urlopen

import pymupdf

from app.agents.execution_agent import (
    ExecutionAgent,
    ExecutionConfig,
    ExecutionError,
    ExecutionRunManager,
    set_execution_kill_switch,
)
from app.application_assistant import build_saved_application_answers
from app.application_verifier import verify_application_materials
from mock_portal.server import create_server


class ExecutionAgentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.portal = create_server()
        cls.portal_thread = threading.Thread(
            target=cls.portal.serve_forever,
            daemon=True,
        )
        cls.portal_thread.start()
        cls.base_url = f"http://127.0.0.1:{cls.portal.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.portal.shutdown()
        cls.portal.server_close()
        cls.portal_thread.join(timeout=3)

    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        self.portal.submission_count = 0
        self.portal.receipts_enabled = True
        self.portal.submissions_path = self.root / "submissions.json"
        self.profile = {
            "name": "Alex Example",
            "email": "alex@example.test",
            "phone": "+49 123 456",
            "skills": ["Python"],
            "languages": "German – A2–B1",
            "salary_expectation": "€50,000",
            "availability": "Immediately",
            "work_authorization": "Authorized to work in Germany",
        }
        self.documents = {
            "tailored_cv": self._write_pdf(
                "Alex Example\nPython developer with Python experience.",
                "Alex_Example_Example.pdf",
            ),
            "cover_letter": self._write_pdf(
                "Alex Example\nI am interested in this role. "
                "My Python experience is relevant.",
                "Alex_Example_Example_Cover_Letter.pdf",
            ),
        }
        self.application = {
            "candidate_name": self.profile["name"],
            "job_title": "Python Developer",
            "company": "Example",
            "job_id": "job-123",
            "status": "Prepared",
            "submission_approved": True,
            "application_url": f"{self.base_url}/apply",
            "documents": self.documents,
        }
        self.answers = build_saved_application_answers(self.profile)
        self.answers["Why are you interested in this role?"] = (
            "My Python experience fits this role."
        )
        self.verification = verify_application_materials(
            self.application,
            self.profile,
            self.answers,
            explicit_answers_confirmed=True,
        )
        self.assertTrue(self.verification["passed"], self.verification["errors"])

    def tearDown(self):
        set_execution_kill_switch(False)
        self.temporary_directory.cleanup()

    def _write_pdf(self, text, filename):
        path = self.root / filename
        with pymupdf.open() as document:
            page = document.new_page()
            page.insert_text((50, 60), text)
            document.save(path)
        return str(path)

    def _agent(self, mode, *, allowed_domains=()):
        return ExecutionAgent(
            ExecutionConfig(
                mode=mode,
                allowed_domains=allowed_domains,
                audit_path=self.root / "audit.jsonl",
                screenshot_dir=self.root / "screenshots",
                allow_localhost=True,
                confirmation_timeout_seconds=8,
            )
        )

    def _wait_for_status(self, manager, run_id, expected, timeout=8):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            run = manager.get(run_id)
            if run and run.status == expected:
                return run
            if run and run.status in {"failed", "needs_user_input"}:
                return run
            time.sleep(0.05)
        self.fail(f"Run {run_id} did not reach status {expected!r}")

    def test_dry_run_fills_and_screenshots_without_submitting(self):
        result = self._agent("DRY_RUN").run(
            self.application,
            self.profile,
            self.answers,
            self.verification,
            explicit_answers_confirmed=True,
        )

        self.assertEqual(result["status"], "dry_run_complete")
        self.assertEqual(self.portal.submission_count, 0)
        self.assertTrue(result["screenshot_paths"])
        self.assertTrue(all(Path(path).is_file() for path in result["screenshot_paths"]))

    def test_fill_and_pause_waits_for_explicit_confirmation(self):
        manager = ExecutionRunManager(self._agent("FILL_AND_PAUSE"))
        run_id = manager.start(
            self.application,
            self.profile,
            self.answers,
            self.verification,
            explicit_answers_confirmed=True,
        )

        run = self._wait_for_status(manager, run_id, "awaiting_confirmation")
        self.assertEqual(self.portal.submission_count, 0)
        self.assertTrue(Path(run.result["screenshot_paths"][0]).is_file())

        manager.confirm(run_id)
        completed = self._wait_for_status(manager, run_id, "submitted")
        self.assertEqual(completed.status, "submitted")
        self.assertEqual(self.portal.submission_count, 1)
        self.assertIsNotNone(completed.result["receipt"])

    def test_missing_receipt_returns_unconfirmed_not_submitted(self):
        application = {
            **self.application,
            "application_url": f"{self.base_url}/no-receipt",
        }
        result = self._agent("AUTO_SUBMIT", allowed_domains=("127.0.0.1",)).run(
            application,
            self.profile,
            self.answers,
            self.verification,
            explicit_answers_confirmed=True,
        )

        self.assertEqual(result["status"], "unconfirmed")
        self.assertIsNone(result["receipt"])
        self.assertTrue(
            Path(result["screenshot_paths"][-1]).name.endswith(
                "_unconfirmed.png"
            )
        )
        self.assertEqual(self.portal.submission_count, 1)

    def test_auto_submit_runs_only_for_approved_allow_listed_job(self):
        agent = self._agent(
            "AUTO_SUBMIT",
            allowed_domains=("127.0.0.1",),
        )
        result = agent.run(
            self.application,
            self.profile,
            self.answers,
            self.verification,
            explicit_answers_confirmed=True,
        )

        self.assertEqual(result["status"], "submitted")
        self.assertEqual(self.portal.submission_count, 1)
        receipt = result["receipt"]
        self.assertRegex(receipt["reference_id"], r"^MOCK-[A-F0-9]{12}$")
        self.assertEqual(receipt["job_id"], "job-123")
        self.assertEqual(receipt["job_title"], "Python Developer")
        self.assertEqual(receipt["company"], "Example")
        self.assertEqual(
            receipt["uploads"]["cv"]["filename"],
            Path(self.documents["tailored_cv"]).name,
        )
        self.assertGreater(receipt["uploads"]["cv"]["size_bytes"], 0)
        self.assertTrue(
            Path(result["screenshot_paths"][-1]).name.endswith(
                "_confirmation.png"
            )
        )
        saved = json.loads(
            self.portal.submissions_path.read_text(encoding="utf-8")
        )
        self.assertEqual(saved[0]["reference_id"], receipt["reference_id"])
        self.assertEqual(saved[0]["job_id"], "job-123")
        self.assertEqual(saved[0]["uploads"], receipt["uploads"])
        with urlopen(f"{self.base_url}/submissions") as response:
            listing = response.read().decode("utf-8")
        self.assertIn(receipt["reference_id"], listing)
        self.assertIn("Python Developer", listing)

    def test_auto_submit_rejects_unapproved_application(self):
        application = {**self.application, "submission_approved": False}
        agent = self._agent(
            "AUTO_SUBMIT",
            allowed_domains=("127.0.0.1",),
        )

        with self.assertRaisesRegex(ExecutionError, "Approve this application"):
            agent.run(
                application,
                self.profile,
                self.answers,
                self.verification,
                explicit_answers_confirmed=True,
            )
        self.assertEqual(self.portal.submission_count, 0)

    def test_auto_submit_rejects_domain_missing_from_allow_list(self):
        agent = self._agent("AUTO_SUBMIT")
        with self.assertRaisesRegex(ExecutionError, "non-allow-listed"):
            agent.run(
                self.application,
                self.profile,
                self.answers,
                self.verification,
                explicit_answers_confirmed=True,
            )
        self.assertEqual(self.portal.submission_count, 0)
        audit = agent.config.audit_path.read_text(encoding="utf-8")
        self.assertIn("_blocked.png", audit)
        self.assertTrue(
            list(agent.config.screenshot_dir.glob("*_blocked.png"))
        )

    def test_linkedin_and_indeed_are_rejected(self):
        agent = self._agent(
            "AUTO_SUBMIT",
            allowed_domains=("linkedin.com", "www.indeed.com"),
        )
        for domain in ("linkedin.com", "www.indeed.com"):
            with self.subTest(domain=domain):
                application = {
                    **self.application,
                    "application_url": f"https://{domain}/apply",
                }
                with self.assertRaisesRegex(
                    ExecutionError, "LinkedIn and Indeed"
                ):
                    agent.run(
                        application,
                        self.profile,
                        self.answers,
                        self.verification,
                        explicit_answers_confirmed=True,
                    )

    def test_kill_switch_stops_before_portal_load(self):
        set_execution_kill_switch(True)
        with self.assertRaisesRegex(ExecutionError, "disabled"):
            self._agent("DRY_RUN").run(
                self.application,
                self.profile,
                self.answers,
                self.verification,
                explicit_answers_confirmed=True,
            )
        self.assertEqual(self.portal.submission_count, 0)

    def test_kill_switch_can_stop_a_paused_run_before_confirmation_submits(self):
        manager = ExecutionRunManager(self._agent("FILL_AND_PAUSE"))
        run_id = manager.start(
            self.application,
            self.profile,
            self.answers,
            self.verification,
            explicit_answers_confirmed=True,
        )
        self._wait_for_status(manager, run_id, "awaiting_confirmation")

        set_execution_kill_switch(True)
        manager.confirm(run_id)
        run = self._wait_for_status(manager, run_id, "failed")

        self.assertIn("kill switch", run.error)
        self.assertEqual(self.portal.submission_count, 0)

    def test_unknown_field_stops_and_returns_question_for_user(self):
        application = {
            **self.application,
            "application_url": f"{self.base_url}/unknown",
        }
        manager = ExecutionRunManager(self._agent("DRY_RUN"))
        run_id = manager.start(
            application,
            self.profile,
            self.answers,
            self.verification,
            explicit_answers_confirmed=True,
        )
        run = self._wait_for_status(manager, run_id, "needs_user_input")

        self.assertEqual(run.unknown_fields, [{"label": "Portfolio URL"}])
        self.assertEqual(self.portal.submission_count, 0)

    def test_captcha_stops_without_bypass(self):
        application = {
            **self.application,
            "application_url": f"{self.base_url}/captcha",
        }
        with self.assertRaisesRegex(ExecutionError, "CAPTCHA was detected"):
            self._agent("DRY_RUN").run(
                application,
                self.profile,
                self.answers,
                self.verification,
                explicit_answers_confirmed=True,
            )
        self.assertEqual(self.portal.submission_count, 0)

    def test_verifier_failure_prevents_execution(self):
        failed_verification = {**self.verification, "passed": False}
        with self.assertRaisesRegex(ExecutionError, "Verifier must pass"):
            self._agent("DRY_RUN").run(
                self.application,
                self.profile,
                self.answers,
                failed_verification,
                explicit_answers_confirmed=True,
            )
        self.assertEqual(self.portal.submission_count, 0)

    def test_placeholder_answer_blocks_submission(self):
        answers = dict(self.answers)
        answers["Salary expectation"] = "TBD"
        verification = verify_application_materials(
            self.application,
            self.profile,
            answers,
            explicit_answers_confirmed=True,
        )
        agent = self._agent(
            "AUTO_SUBMIT",
            allowed_domains=("127.0.0.1",),
        )

        with self.assertRaisesRegex(ExecutionError, "template placeholder"):
            agent.run(
                self.application,
                self.profile,
                answers,
                verification,
                explicit_answers_confirmed=True,
            )
        self.assertEqual(self.portal.submission_count, 0)

    def test_critical_answer_contradiction_blocks_submission(self):
        answers = dict(self.answers)
        answers["German level"] = "C1/C2"
        verification = verify_application_materials(
            self.application,
            self.profile,
            answers,
            explicit_answers_confirmed=True,
        )
        agent = self._agent(
            "AUTO_SUBMIT",
            allowed_domains=("127.0.0.1",),
        )

        with self.assertRaisesRegex(
            ExecutionError, "template placeholder"
        ):
            agent.run(
                self.application,
                self.profile,
                answers,
                verification,
                explicit_answers_confirmed=True,
            )
        self.assertEqual(self.portal.submission_count, 0)

    def test_rate_limit_is_reserved_atomically_and_audited(self):
        agent = self._agent("DRY_RUN")
        agent.config = ExecutionConfig(
            **{
                **agent.config.__dict__,
                "rate_limit_per_hour": 1,
            }
        )
        agent.run(
            self.application,
            self.profile,
            self.answers,
            self.verification,
            explicit_answers_confirmed=True,
        )

        with self.assertRaisesRegex(ExecutionError, "hourly"):
            agent.run(
                self.application,
                self.profile,
                self.answers,
                self.verification,
                explicit_answers_confirmed=True,
            )
        self.assertEqual(self.portal.submission_count, 0)

    def test_embedded_credentials_are_rejected_and_not_audited(self):
        application = {
            **self.application,
            "application_url": "https://alex:secret@example.com/apply",
        }
        agent = self._agent("DRY_RUN")
        with self.assertRaisesRegex(ExecutionError, "embedded credentials"):
            agent.run(
                application,
                self.profile,
                self.answers,
                self.verification,
                explicit_answers_confirmed=True,
            )

        audit = agent.config.audit_path.read_text(encoding="utf-8")
        self.assertNotIn("alex", audit)
        self.assertNotIn("secret", audit)

    def test_environment_credentials_are_never_used_for_unallowlisted_host(self):
        agent = self._agent("FILL_AND_PAUSE")
        with patch.dict(
            "os.environ",
            {
                "JOB_EXECUTION_USERNAME": "test-user",
                "JOB_EXECUTION_PASSWORD": "do-not-log-this",
            },
        ):
            with self.assertRaisesRegex(ExecutionError, "exact allow-listed"):
                agent.run(
                    self.application,
                    self.profile,
                    self.answers,
                    self.verification,
                    explicit_answers_confirmed=True,
                )

        audit = agent.config.audit_path.read_text(encoding="utf-8")
        self.assertNotIn("test-user", audit)
        self.assertNotIn("do-not-log-this", audit)

    def test_audit_records_mode_and_screenshot_for_successful_run(self):
        result = self._agent("DRY_RUN").run(
            self.application,
            self.profile,
            self.answers,
            self.verification,
            explicit_answers_confirmed=True,
        )
        audit_entry = self._agent("DRY_RUN").config.audit_path.read_text(
            encoding="utf-8"
        )

        self.assertIn('"mode": "DRY_RUN"', audit_entry)
        self.assertIn('"company": "Example"', audit_entry)
        self.assertIn(result["screenshot_paths"][0], audit_entry)


if __name__ == "__main__":
    unittest.main()
