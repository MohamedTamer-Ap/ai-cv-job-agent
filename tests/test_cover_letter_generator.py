import unittest

from app.cover_letter_generator import generate_cover_letter


class CoverLetterGeneratorTests(unittest.TestCase):
    def test_german_letter_uses_job_and_cv_evidence_without_inventing_skills(self):
        letter = generate_cover_letter(
            {
                "name": "Alex Johnson",
                "skills": ["Python", "SQL"],
                "experience": "3 years",
                "education": "Bachelor's in Computer Science",
            },
            {
                "job_title": "(Junior) Software Developer Python (m/w/d)",
                "company": "FERCHAU GmbH",
                "location": "Karlsruhe",
                "required_skills": ["python", "linux"],
                "experience_required": (
                    "Du besitzt praktische Erfahrung in der "
                    "Softwareentwicklung mit Python und bist sowohl beim "
                    "Programmieren als auch beim Debuggen sicher"
                ),
                "education_required": (
                    "Du hast ein abgeschlossenes Studium oder eine "
                    "Ausbildung im IT-Bereich"
                ),
            },
        )

        self.assertIn("Betreff: Bewerbung als (Junior) Software", letter)
        self.assertIn("FERCHAU GmbH", letter)
        self.assertIn("Karlsruhe", letter)
        self.assertIn(
            "Python-Entwicklung, Programmierung und Debugging",
            letter,
        )
        self.assertIn(
            "Bachelorabschluss in Computer Science ist für das in Ihrer "
            "Ausschreibung genannte IT-Studium relevant",
            letter,
        )
        self.assertIn("3 Jahre Erfahrung", letter)
        self.assertNotIn("Linux", letter)
        self.assertNotIn("Erfahrung im Debugging", letter)

    def test_english_letter_uses_only_exact_skill_matches(self):
        letter = generate_cover_letter(
            {
                "name": "Alex Johnson",
                "skills": ["Python", "SQL"],
                "education": "Computer Science",
            },
            {
                "job_title": "Python Developer",
                "company": "Example",
                "required_skills": ["Python", "Kubernetes"],
            },
        )

        self.assertIn("Dear Hiring Team at Example", letter)
        self.assertIn("Python Developer", letter)
        self.assertIn("Python", letter)
        self.assertNotIn("Kubernetes", letter)


if __name__ == "__main__":
    unittest.main()
