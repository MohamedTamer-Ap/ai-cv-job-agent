import json
import os
import tempfile
import unittest

from app.application_tracker import get_all_applications


class GetAllApplicationsTests(unittest.TestCase):
    def setUp(self):
        self.original_directory = os.getcwd()
        self.temporary_directory = tempfile.TemporaryDirectory()
        os.chdir(self.temporary_directory.name)

    def tearDown(self):
        os.chdir(self.original_directory)
        self.temporary_directory.cleanup()

    def test_missing_file_returns_empty_list(self):
        self.assertEqual(get_all_applications(), [])

    def test_empty_file_returns_empty_list(self):
        os.makedirs("outputs")
        with open("outputs/applications.json", "w", encoding="utf-8"):
            pass

        self.assertEqual(get_all_applications(), [])

    def test_existing_records_are_loaded(self):
        applications = [{"candidate_name": "Alex", "status": "Prepared"}]
        os.makedirs("outputs")
        with open("outputs/applications.json", "w", encoding="utf-8") as file:
            json.dump(applications, file)

        self.assertEqual(get_all_applications(), applications)

    def test_nonempty_malformed_file_still_raises(self):
        os.makedirs("outputs")
        with open("outputs/applications.json", "w", encoding="utf-8") as file:
            file.write("{invalid json")

        with self.assertRaises(json.JSONDecodeError):
            get_all_applications()


if __name__ == "__main__":
    unittest.main()
