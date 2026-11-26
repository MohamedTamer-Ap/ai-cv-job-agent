import re


SKILL_TERMS = (
    "audio signal processing", "anomaly detection", "embedded systems",
    "deep learning", "machine learning", "data structures",
    "object-oriented programming", "unit testing", "integration testing",
    "test automation", "natural language processing", "large language models",
    "artificial intelligence", "spring boot", "postgresql", "javascript",
    "typescript", "node.js", "nodejs", "react", "angular", "mongodb",
    "express", "ant design", "mysql", "sqlite", "cassandra", "neo4j",
    "graph databases", "graph database", "api", "apis", "sql", "nosql",
    "python", "java", "golang", "rust", "ruby", "php",
    "embedded c", "c++", "c#", ".net", "django", "flask", "fastapi",
    "docker", "kubernetes", "aws", "azure", "git", "github", "linux",
    "html", "css", "spring", "powershell", "odoo", "erp", "unity",
    "opengl", "junit", "agile", "scrum", "gmm", "ensemble methods",
    "avr", "excel", "communication",
)

SECTION_HEADINGS = {
    "professional summary": "summary",
    "summary": "summary",
    "profile": "summary",
    "technical skills": "skills",
    "skills": "skills",
    "work experience": "experience",
    "professional experience": "experience",
    "experience": "experience",
    "employment history": "experience",
    "projects": "projects",
    "selected projects": "projects",
    "education": "education",
    "courses & languages": "languages",
    "courses and languages": "languages",
    "languages": "languages",
    "certifications": "certifications",
}


def parse_cv_text(text):
    lines = [
        line.replace("●", "").replace("\u200b", "").strip()
        for line in text.splitlines()
    ]
    lines = [line for line in lines if line]
    candidate = {
        "name": "",
        "email": "",
        "skills": [],
        "experience": "",
        "education": "",
    }

    section_lines = {section: [] for section in set(SECTION_HEADINGS.values())}
    current_section = None

    for line in lines:
        heading = line.rstrip(":").strip().casefold()
        if heading in SECTION_HEADINGS:
            current_section = SECTION_HEADINGS[heading]
            continue
        if current_section:
            section_lines[current_section].append(line)

    for line in lines:
        email = re.search(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", line)
        if email:
            candidate["email"] = email.group(0)
            break
    for line in lines:
        phone = re.search(
            r"(?<!\w)(?:\+\d{1,3}[\s.-]?)?(?:\(?\d{2,4}\)?[\s.-]?)"
            r"\d(?:[\s.-]?\d){5,}\d(?!\w)",
            line,
        )
        if phone:
            candidate["phone"] = phone.group(0).strip()
            break
    for line in lines:
        linkedin = re.search(
            r"(?:https?://)?(?:www\.)?linkedin\.com/[^\s|]+",
            line,
            re.IGNORECASE,
        )
        if linkedin:
            candidate["linkedin"] = linkedin.group(0).strip()
            break
    for line in lines:
        if "|" not in line:
            continue
        parts = [part.strip() for part in line.split("|")]
        if not candidate.get("location"):
            for part in parts:
                if re.search(r"\b(city|state|country|germany|berlin|munich|hamburg)\b", part, re.I):
                    candidate["location"] = part
                    break
    location_value = candidate.get("location", "")
    if location_value:
        candidate["city"] = location_value.split(",", 1)[0].strip()

    explicit_skills = []
    for line in lines:
        label, separator, value = line.partition(":")
        if not separator:
            continue
        normalized_label = label.strip().casefold()
        value = value.strip()
        if normalized_label == "name" and value:
            candidate["name"] = value
        elif normalized_label == "email" and value:
            candidate["email"] = value
        elif normalized_label == "skills":
            explicit_skills.extend(
                skill.strip() for skill in value.split(",") if skill.strip()
            )
        elif normalized_label == "experience" and value:
            candidate["experience"] = value
        elif normalized_label == "education" and value:
            candidate["education"] = value
        elif normalized_label == "phone" and value:
            candidate["phone"] = value
        elif normalized_label in ("location", "address") and value:
            candidate["location"] = value
        elif normalized_label in ("linkedin", "linkedin url") and value:
            candidate["linkedin"] = value
        elif normalized_label in ("salary expectation", "salary expectations") and value:
            candidate["salary_expectation"] = value
        elif normalized_label in ("availability", "notice period", "start date") and value:
            candidate["availability"] = value
        elif normalized_label in ("work authorization", "work authorization status") and value:
            candidate["work_authorization"] = value

    for line in lines:
        name = line.strip()
        if (
            not candidate["name"]
            and name
            and not re.search(r"@", name)
            and not re.search(r"\b(cv|curriculum vitae|resume)\b", name, re.I)
            and not re.search(r"\b(page|seite)\s+\d+\b", name, re.I)
            and len(name) < 80
            and not any(separator in name for separator in ("|", "·"))
        ):
            candidate["name"] = name
            break

    for line in lines:
        if " | " in line and any(
            marker in line.casefold()
            for marker in ("engineer", "developer", "scientist", "analyst", "manager")
        ):
            candidate["title"] = line.split("|", 1)[0].strip()
            break

    combined_text = "\n".join(lines)
    found_skills = []
    for skill in sorted(SKILL_TERMS, key=len, reverse=True):
        pattern = (
            r"(?<![A-Za-z0-9])"
            + re.escape(skill)
            + r"(?![A-Za-z0-9])"
        )
        if re.search(pattern, combined_text, re.IGNORECASE):
            canonical = skill
            if canonical not in found_skills:
                found_skills.append(canonical)
    if explicit_skills:
        extracted_skills = found_skills
        found_skills = list(explicit_skills)
        explicit_normalized = {skill.casefold() for skill in explicit_skills}
        found_skills.extend(
            skill
            for skill in extracted_skills
            if skill.casefold() not in explicit_normalized
        )
    candidate["skills"] = found_skills

    if not candidate["experience"]:
        candidate["experience"] = "\n".join(
            section_lines["experience"]
        ).strip()
    if not candidate["education"]:
        candidate["education"] = "\n".join(
            section_lines["education"]
        ).strip()
    optional_sections = {
        "summary": "summary",
        "projects": "projects",
        "languages": "languages",
        "certifications": "certifications",
    }
    for field, section in optional_sections.items():
        value = "\n".join(section_lines[section]).strip()
        if value:
            candidate[field] = value

    if not candidate["experience"] and candidate.get("projects"):
        candidate["experience"] = (
            "Professional employment history was not listed; "
            "project experience is available in the projects section."
        )

    return candidate
