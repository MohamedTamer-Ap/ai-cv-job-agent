import tempfile
import unittest
import re
from pathlib import Path

import pymupdf

from app.cv_tailoring import (
    build_tailored_summary,
    categorize_skills,
    fact_check_generated_content,
    generate_tailored_cv_pdf,
    project_relevance_scores,
    rank_candidate_skills,
)
from app.document_naming import build_cv_filename


class CVTailoringLayoutTests(unittest.TestCase):
    def test_end_to_end_pdf_content_for_sample_profile_and_job(self):
        candidate = {
            "name": "Sample Candidate",
            "title": "Software Engineer",
            "city": "Berlin",
            "location": "Berlin, Germany",
            "phone": "+49 123 456789",
            "email": "sample@example.com",
            "linkedin": "linkedin.com/in/sample",
            "skills": [
                "Python", "React", "Node.js", "PostgreSQL", "SQL", "MySQL", "JUnit",
                "Machine Learning", "Deep Learning", "Anomaly Detection",
                "AVR", "Embedded C",
                "Data Structures", "Ant Design", "Git", "GitHub", "Docker",
            ],
            "summary": (
                "Software Engineer with B.Sc. in Computer Science. "
                "Built full-stack applications using React and Node.js. "
                "Applied PostgreSQL and JUnit in software projects."
            ),
            "education": "B.Sc. Computer Science | 09/2025 - Present",
            "projects": (
                "Empire Game (Database Development): Implemented PostgreSQL queries.\n"
                "Learning Platform (Full-Stack): Built React and Node.js features.\n"
                "SQL Reporting: Built MySQL reporting views."
            ),
            "languages": "English - C1; German - A2-B1",
        }
        job = {
            "job_title": "Database Engineer",
            "description": "SQL database development",
            "required_skills": ["SQL"],
        }

        with tempfile.TemporaryDirectory() as directory:
            filename = build_cv_filename(
                candidate["name"],
                "Data Warehouse Solutions " * 8,
            )
            output_path = Path(directory) / filename
            generate_tailored_cv_pdf(candidate, job, output_path)
            with pymupdf.open(output_path) as document:
                text = "\n".join(page.get_text() for page in document)

        company_part = Path(filename).stem.split("Sample_Candidate_", 1)[1]
        self.assertLessEqual(len(filename), 80)
        self.assertIn(company_part.split("_")[-1], {"Data", "Warehouse", "Solutions"})
        self.assertTrue(
            set(company_part.split("_")) <= {"Data", "Warehouse", "Solutions"}
        )
        summary = " ".join(
            text.split("Professional Summary", 1)[1]
            .split("Technical Skills", 1)[0]
            .split()
        )
        sentences = re.split(r"(?<=[.!?])\s+", summary)
        self.assertGreaterEqual(len([sentence for sentence in sentences if sentence.strip()]), 2)
        self.assertTrue(summary.strip().startswith("Sample Candidate is a Software Engineer."))
        self.assertIn("project describes implementing PostgreSQL queries", summary)
        self.assertNotIn("Relevant technical strengths", summary)
        self.assertNotIn("– Project:", text)
        self.assertNotIn("Data Structures:", text[text.find("Languages:"):text.find("Projects")])
        categories = [
            line for line in text.splitlines()
            if ": " in line and line.split(":", 1)[0] in {
                "Languages", "Web & Databases", "Testing & Methodology",
                "AI / Machine Learning", "Embedded Systems", "Tools",
            }
        ]
        self.assertTrue(all(len(line.split(":", 1)[1].split(", ")) >= 2 for line in categories))
        tools = next(line for line in categories if line.startswith("Tools:"))
        self.assertLess(tools.index("Git"), tools.index("GitHub"))

        headline = text.splitlines()[1]
        headline_skills = headline.split(" · ")
        self.assertGreaterEqual(len(headline_skills), 4)
        self.assertIn("Berlin", text.splitlines()[2])
        web_databases = next(
            line for line in categories if line.startswith("Web & Databases:")
        )
        self.assertTrue(web_databases.startswith("Web & Databases: SQL, React"))
        self.assertEqual(categories[0].split(":", 1)[0], "Web & Databases")
        self.assertLess(
            web_databases.index("SQL"),
            web_databases.index("PostgreSQL"),
        )
        self.assertIn("English – C1", text)
        self.assertIn("German – A2–B1", text)
        self.assertNotIn("English - C1", text)
        self.assertNotIn("A2-B1", text)
        self.assertNotIn("09/2025 - Present", text)
        project_scores = project_relevance_scores(candidate["projects"], job)
        ordered_project_names = [
            line.split(":", 1)[0]
            for line in text.split("Projects\n", 1)[1].split("Education\n", 1)[0].splitlines()
            if ":" in line
        ]
        expected_project_names = [
            re.sub(
                r"\s*\(([^()]*)\)",
                r" – \1",
                paragraph.split(":", 1)[0],
            )
            for paragraph, _ in project_scores
        ]
        self.assertEqual(ordered_project_names, expected_project_names)
        self.assertIn("Learning Platform – Full-Stack:", text)
        self.assertIn("SQL Reporting:", text)
        self.assertIn("09/2025 – Present", text.replace("\u00a0", " "))
        self.assertTrue(
            all(
                " – " in name
                for name in ordered_project_names
                if name != "SQL Reporting"
            )
        )
        self.assertIn("Sample Candidate – CV", text)
        self.assertNotIn("Sample Candidate - CV", text)
        self.assertNotIn(" - ", text.split("Education\n", 1)[1].splitlines()[0])

    def test_skill_ties_keep_profile_order_instead_of_alphabetical_order(self):
        ranked = rank_candidate_skills(
            ["PostgreSQL", "MySQL", "SQLite"],
            {"job_title": "Database Engineer"},
        )
        self.assertEqual(
            [skill for skill, _, _ in ranked],
            ["PostgreSQL", "MySQL", "SQLite"],
        )

        categories = categorize_skills(
            ["MySQL", "PostgreSQL", "MongoDB", "Python"],
            {"job_title": "Database Engineer"},
        )
        web_database_skills = dict(categories)["Web & Databases"]
        self.assertEqual(web_database_skills, ["MySQL", "PostgreSQL", "MongoDB"])

    def test_skill_categories_are_clean_and_relevance_sorted(self):
        job = {
            "job_title": "Embedded Python Developer",
            "required_skills": ["Embedded C", "Python", "AVR"],
        }
        categories = categorize_skills(
            [
                "AVR", "Embedded Systems", "Data Structures", "Machine Learning",
                "Deep Learning", "Anomaly Detection", "Python", "JavaScript",
                "JUnit", "Git", "GitHub", "Docker",
            ],
            job,
        )
        category_map = {
            category: skills
            for category, skills in categories
        }

        self.assertNotIn("Embedded Systems", category_map)
        if "Tools" in category_map:
            self.assertNotIn("AVR", category_map["Tools"])
        self.assertIn("AI / Machine Learning", category_map)
        self.assertNotIn("AI", category_map)
        self.assertNotIn("Machine Learning", category_map)
        self.assertNotIn("Data Structures", category_map.get("Languages", []))
        self.assertNotIn("Data Structures", [
            skill for skills in category_map.values() for skill in skills
        ])
        self.assertLess(
            category_map["Tools"].index("Git"),
            category_map["Tools"].index("GitHub"),
        )
        flattened = [
            skill.casefold()
            for skills in category_map.values()
            for skill in skills
        ]
        self.assertEqual(len(flattened), len(set(flattened)))

        category_names = [name for name, _ in categories]
        first_category = categories[0][0]
        self.assertIn(first_category, ("Languages", "Embedded Systems"))

    def test_date_ranges_remain_on_one_line(self):
        candidate = {
            "name": "Alex Example",
            "title": "Software Engineer",
            "email": "alex@example.com",
            "skills": ["Python"],
            "summary": (
                "Python developer building software. "
                "Developed Python services."
            ),
            "education": (
                "M.Sc. Computer Science - University - Cologne, Germany "
                "| 09/2025 - Present"
            ),
        }
        job = {"job_title": "Python Developer", "required_skills": ["Python"]}
        with tempfile.TemporaryDirectory() as directory:
            output_path = Path(directory) / "tailored_cv.pdf"
            generate_tailored_cv_pdf(candidate, job, output_path)
            with pymupdf.open(output_path) as document:
                text = "\n".join(page.get_text() for page in document)
                date_spans = [
                    span
                    for page in document
                    for block in page.get_text("dict")["blocks"]
                    for line in block.get("lines", [])
                    for span in line["spans"]
                    if "09/2025" in span["text"]
                    or "Present" in span["text"]
                ]
        self.assertIn("09/2025 – Present", text.replace("\u00a0", " "))
        self.assertFalse(
            any(
                "09/2025" in span["text"] and "Present" not in span["text"]
                for span in date_spans
            )
        )

    def test_headline_uses_real_title_and_not_posting_title(self):
        candidate = {
            "name": "Alex Example",
            "title": "Backend Software Engineer",
            "email": "alex@example.com",
            "skills": ["Java", "SQL", "Python", "PostgreSQL"],
            "summary": (
                "Backend engineer building Python services. "
                "Developed PostgreSQL applications."
            ),
        }
        job = {
            "job_title": "Cloud Platform Engineer (m/w/d)",
            "description": "SQL database services",
            "required_skills": ["SQL"],
        }
        with tempfile.TemporaryDirectory() as directory:
            output_path = Path(directory) / "tailored_cv.pdf"
            generate_tailored_cv_pdf(candidate, job, output_path)
            with pymupdf.open(output_path) as document:
                text = "\n".join(page.get_text() for page in document)
        self.assertIn("Backend Software Engineer", text)
        headline = text.splitlines()[1]
        self.assertLess(headline.index("SQL"), headline.index("Java"))
        self.assertNotIn("Cloud Platform Engineer", text)
        self.assertNotIn("(m/w/d)", text)

    def test_summary_has_two_or_three_profile_based_sentences(self):
        candidate = {
            "name": "Alex Example",
            "email": "alex@example.com",
            "title": "Software Engineer",
            "skills": ["Python", "React"],
            "summary": (
                "Software engineer building web applications. "
                "Experienced with React and Python projects."
            ),
            "education": "B.Sc. Computer Science",
        }
        job = {"job_title": "Python Developer", "required_skills": ["Python", "React"]}
        summary = build_tailored_summary(candidate, job)
        sentence_count = len(
            re.findall(r"[.!?](?:\s|$)", summary)
        )
        self.assertGreaterEqual(sentence_count, 2)
        self.assertLessEqual(sentence_count, 3)
        self.assertTrue(summary.startswith("Alex Example is a Software Engineer."))
        self.assertNotIn("Software engineer building web applications.", summary)

    def test_rejects_skills_and_claims_not_in_parsed_profile(self):
        candidate = {
            "name": "Alex Example",
            "email": "alex@example.com",
            "skills": ["Python"],
            "summary": "Python developer building backend services.",
            "education": "B.Sc. Computer Science",
        }
        rejected_skills, unsupported_claims = fact_check_generated_content(
            candidate,
            {"job_title": "Developer"},
            "Built React applications and led a team of engineers.",
        )

        self.assertIn("React", rejected_skills)
        self.assertTrue(unsupported_claims)

    def test_date_ranges_extract_without_glyph_replacement(self):
        candidate = {
            "name": "Alex Example",
            "email": "alex@example.com",
            "skills": ["Python"],
            "summary": (
                "Python developer building software. "
                "Developed Python services."
            ),
            "experience": "09/2025 - Present: Python developer",
            "education": "B.Sc. Computer Science",
            "languages": "German - A2-B1",
        }
        job = {"job_title": "Python Developer", "required_skills": ["Python"]}

        with tempfile.TemporaryDirectory() as directory:
            output_path = Path(directory) / "tailored_cv.pdf"
            generate_tailored_cv_pdf(candidate, job, output_path)
            with pymupdf.open(output_path) as document:
                page_text = "\n".join(page.get_text() for page in document)

        self.assertIn("09/2025 – Present", page_text.replace("\u00a0", " "))
        self.assertIn("A2–B1", page_text)
        self.assertNotIn("09/2025 \u00b7 Present", page_text)
        self.assertNotIn("09/2025 - Present", page_text)
        self.assertNotIn("A2-B1", page_text)

    def test_generated_cv_has_clear_hierarchy_and_preserves_profile_sections(self):
        candidate = {
            "name": "Alex Example",
            "email": "alex@example.com",
            "phone": "+49 123 456789",
            "location": "Berlin, Germany",
            "linkedin": "linkedin.com/in/alex-example",
            "skills": ["Python", "SQL", "React"],
            "experience": (
                "Professional employment history was not listed; "
                "project experience is available in the projects section."
            ),
            "education": "B.Sc. Computer Science",
            "summary": "Software engineer building web applications.",
            "projects": (
                "Learning Platform: Built a web application with React and Python."
            ),
            "languages": "Languages: English – C1",
        }
        job = {
            "job_title": "Software Engineer",
            "company": "Example GmbH",
            "required_skills": ["Python", "React"],
        }

        with tempfile.TemporaryDirectory() as directory:
            output_path = Path(directory) / "tailored_cv.pdf"
            generate_tailored_cv_pdf(candidate, job, output_path)

            with pymupdf.open(output_path) as document:
                page_text = "\n".join(page.get_text() for page in document)
                page_layouts = [
                    block
                    for page in document
                    for block in page.get_text("dict")["blocks"]
                ]
                spans = [
                    span
                    for block in page_layouts
                    for line in block.get("lines", [])
                    for span in line["spans"]
                ]
                project_title_spans = [
                    span
                    for block in page_layouts
                    for line in block.get("lines", [])
                    for span in line["spans"]
                    if "Learning Platform" in span["text"]
                ]
                project_body_spans = [
                    span
                    for block in page_layouts
                    for line in block.get("lines", [])
                    for span in line["spans"]
                    if "Built a web application" in span["text"]
                ]

        self.assertIn("Alex Example", page_text)
        self.assertNotIn("Target role:", page_text)
        self.assertIn("Software Engineer", page_text)
        self.assertIn("Python", page_text)
        self.assertIn("React", page_text)
        self.assertIn("Berlin, Germany", page_text)
        self.assertIn("+49 123 456789", page_text)
        self.assertIn("alex@example.com", page_text)
        self.assertIn("linkedin.com/in/alex-example", page_text)
        self.assertIn("Professional Summary", page_text)
        self.assertIn("Technical Skills", page_text)
        self.assertNotIn("Relevant:", page_text)
        self.assertNotIn("Additional:", page_text)
        self.assertIn("Languages:", page_text)
        self.assertIn("Alex Example – CV", page_text)
        self.assertIn("Page 1 of 1", page_text)
        self.assertIn("Learning Platform:", page_text)
        self.assertNotIn("Learning Platform – Project:", page_text)
        self.assertIn("B.Sc. Computer Science", page_text)
        self.assertIn("English", page_text)
        self.assertNotIn("Professional employment history was not listed", page_text)
        self.assertGreater(max(span["size"] for span in spans), 20)
        self.assertTrue(any("times-bold" in span["font"].casefold() for span in spans))
        self.assertEqual(len(project_title_spans), 1)
        self.assertEqual(len(project_body_spans), 1)
        self.assertGreaterEqual(
            project_body_spans[0]["bbox"][0]
            - project_title_spans[0]["bbox"][2],
            4,
        )


if __name__ == "__main__":
    unittest.main()
