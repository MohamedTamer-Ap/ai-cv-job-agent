from pathlib import Path
import sys
from unittest.mock import patch
import unittest

from streamlit.testing.v1 import AppTest


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DASHBOARD_PATH = PROJECT_ROOT / "app" / "dashboard.py"


class Phase7DashboardTests(unittest.TestCase):
    def test_dashboard_renders_job_and_application_workspaces(self):
        with patch.object(
            sys,
            "path",
            [str(DASHBOARD_PATH.parent), *sys.path],
        ):
            app = AppTest.from_file(str(DASHBOARD_PATH)).run(timeout=30)

        self.assertFalse(app.exception)
        self.assertEqual(
            [tab.label for tab in app.tabs],
            ["Jobs & match reports", "Applications", "My CV"],
        )
        self.assertTrue(any(
            selectbox.label == "Inspect a job"
            for selectbox in app.selectbox
        ))
        self.assertTrue(any(
            uploader.label == "Upload a CV PDF"
            for uploader in app.file_uploader
        ))

    def test_selected_saved_job_shows_match_and_recommendation_evidence(self):
        app = AppTest.from_file(str(DASHBOARD_PATH)).run(timeout=30)

        self.assertFalse(app.exception)
        self.assertTrue(any(
            metric.label == "Match score"
            for metric in app.metric
        ))
        self.assertTrue(any(
            item.label == "Prepare application package"
            for item in app.button
        ) or any(
            item.value == "Application workspace"
            for item in app.header
        ))
        self.assertTrue(any(
            markdown.value == "**Recommendations**"
            for markdown in app.markdown
        ))

    def test_applications_tab_renders_tracker_and_progress_fields(self):
        saved_application = {
            "candidate_name": "Test Candidate",
            "job_title": "Software Engineer",
            "company": "Example GmbH",
            "status": "Prepared",
            "submission_approved": False,
            "application_date": "2026-01-01",
            "notes": "Dashboard fixture",
        }
        with patch(
            "app.application_tracker.get_all_applications",
            return_value=[saved_application],
        ):
            app = AppTest.from_file(str(DASHBOARD_PATH)).run(timeout=30)

        self.assertFalse(app.exception)
        self.assertTrue(any(
            selectbox.label == "Manage an application"
            for selectbox in app.selectbox
        ))
        self.assertTrue(any(
            item.label == "Save application progress"
            for item in app.button
        ))

    def test_approved_application_has_manual_open_and_mark_as_applied_actions(self):
        saved_application = {
            "candidate_name": "Test Candidate",
            "job_title": "Software Engineer",
            "company": "Example GmbH",
            "status": "Prepared",
            "submission_approved": True,
            "application_date": "2026-01-01",
            "application_url": "https://example.com/apply",
            "notes": "",
        }
        with patch(
            "app.application_tracker.get_all_applications",
            return_value=[saved_application],
        ):
            app = AppTest.from_file(str(DASHBOARD_PATH)).run(timeout=30)

        self.assertFalse(app.exception)
        self.assertTrue(any(
            item.label == "Mark as applied"
            for item in app.button
        ))
        self.assertTrue(any(
            selectbox.label == "Execution mode"
            for selectbox in app.selectbox
        ))
        self.assertTrue(any(
            "Disable application execution globally" in checkbox.label
            for checkbox in app.checkbox
        ))

    def test_provider_configuration_error_is_shown_in_dashboard(self):
        with patch.dict(
            "os.environ",
            {"ADZUNA_APP_ID": "", "ADZUNA_APP_KEY": ""},
        ):
            app = AppTest.from_file(str(DASHBOARD_PATH)).run(timeout=30)
            provider = next(
                item for item in app.selectbox
                if item.label == "Listing provider"
            )
            provider.select("Adzuna")
            search_button = next(
                item for item in app.button
                if item.label == "Search and evaluate"
            )
            search_button.click().run(timeout=30)

        self.assertFalse(app.exception)
        self.assertTrue(any(
            "Set ADZUNA_APP_ID and ADZUNA_APP_KEY" in error.value
            for error in app.error
        ))


if __name__ == "__main__":
    unittest.main()
