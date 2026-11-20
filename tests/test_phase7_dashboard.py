from pathlib import Path
import unittest

from streamlit.testing.v1 import AppTest


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DASHBOARD_PATH = PROJECT_ROOT / "app" / "dashboard.py"


class Phase7DashboardTests(unittest.TestCase):
    def test_dashboard_renders_job_and_application_workspaces(self):
        app = AppTest.from_file(str(DASHBOARD_PATH)).run(timeout=30)

        self.assertFalse(app.exception)
        self.assertEqual(
            [tab.label for tab in app.tabs],
            ["Jobs & match reports", "Applications"],
        )
        self.assertTrue(any(
            selectbox.label == "Inspect a job"
            for selectbox in app.selectbox
        ))

    def test_selected_saved_job_shows_match_and_recommendation_evidence(self):
        app = AppTest.from_file(str(DASHBOARD_PATH)).run(timeout=30)

        self.assertFalse(app.exception)
        self.assertTrue(any(
            metric.label == "Candidate match"
            for metric in app.metric
        ))
        self.assertTrue(any(
            markdown.value == "**Recommendations**"
            for markdown in app.markdown
        ))

    def test_applications_tab_renders_tracker_and_progress_fields(self):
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


if __name__ == "__main__":
    unittest.main()
