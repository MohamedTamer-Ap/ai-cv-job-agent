import re
import logging
import os
from pathlib import Path

import pymupdf


LOGGER = logging.getLogger(__name__)


CANONICAL_SKILLS = {
    "python": "Python",
    "java": "Java",
    "sql": "SQL",
    "react": "React",
    "express": "Express",
    "ant design": "Ant Design",
    "spring": "Spring",
    "spring boot": "Spring Boot",
    "django": "Django",
    "flask": "Flask",
    "fastapi": "FastAPI",
    "html": "HTML",
    "css": "CSS",
    "javascript": "JavaScript",
    "node.js": "Node.js",
    "nodejs": "Node.js",
    "github": "GitHub",
    "git": "Git",
    "postgresql": "PostgreSQL",
    "mysql": "MySQL",
    "mongodb": "MongoDB",
    "opengl": "OpenGL",
    "junit": "JUnit",
    "embedded c": "Embedded C",
    "unit testing": "Unit Testing",
    "integration testing": "Integration Testing",
    "test automation": "Test Automation",
    "agile": "Agile",
    "scrum": "Scrum",
    "deep learning": "Deep Learning",
    "machine learning": "Machine Learning",
    "artificial intelligence": "Artificial Intelligence",
    "natural language processing": "Natural Language Processing",
    "large language models": "Large Language Models",
    "anomaly detection": "Anomaly Detection",
    "audio signal processing": "Audio Signal Processing",
    "gmm": "GMM",
    "ensemble methods": "Ensemble Methods",
    "data structures": "Data Structures",
    "avr": "AVR",
    "embedded systems": "Embedded Systems",
    "unity": "Unity",
    "docker": "Docker",
    "kubernetes": "Kubernetes",
    "aws": "AWS",
    "azure": "Azure",
    "linux": "Linux",
}

SKILL_CATEGORIES = (
    ("Languages", {
        "java", "python", "javascript", "typescript",
        "c++", "c#", ".net", "golang", "rust", "ruby", "php",
    }),
    ("Web & Databases", {
        "react", "angular", "node.js", "nodejs", "express", "spring",
        "spring boot", "django", "flask", "fastapi", "html", "css",
        "mongodb", "postgresql", "mysql", "sqlite", "cassandra", "neo4j",
        "graph databases", "graph database", "nosql", "ant design", "api", "apis",
        "sql",
    }),
    ("Testing & Methodology", {
        "unit testing", "integration testing", "test automation", "junit",
        "agile", "scrum",
    }),
    ("AI / Machine Learning", {
        "artificial intelligence", "natural language processing",
        "large language models", "deep learning", "machine learning",
        "anomaly detection", "audio signal processing", "gmm",
        "ensemble methods",
    }),
    ("Embedded Systems", {
        "avr", "embedded systems", "atmega32", "microcontroller",
        "embedded c",
    }),
    ("Tools", {
        "git", "github", "docker", "kubernetes", "aws", "azure", "linux",
        "unity", "opengl", "odoo", "erp", "powershell", "excel",
        "vs code", "intellij idea", "eclipse", "visual studio",
    }),
)


def canonical_skill(skill):
    stripped = str(skill).strip()
    return CANONICAL_SKILLS.get(stripped.casefold(), stripped)


def normalize_glyphs(value):
    return (
        str(value)
        .replace("\u2014", "\u2013")
        .replace("\u2018", "'")
        .replace("\u2019", "'")
        .replace("\u201c", '"')
        .replace("\u201d", '"')
        .replace("\u2026", "...")
    )


def preserve_date_ranges(value):
    return re.sub(
        r"(\b\d{2}/\d{4})\s*[-–]\s*(Present|\d{2}/\d{4}\b)",
        lambda match: f"{match.group(1)}\u00a0–\u00a0{match.group(2)}",
        str(value),
    )


def normalize_language_levels(value):
    text = normalize_glyphs(value)
    levels = r"(?:A1|A2|B1|B2|C1|C2)"
    text = re.sub(
        rf"\b({levels})\s*[-–]\s*({levels})\b",
        r"\1–\2",
        text,
        flags=re.IGNORECASE,
    )
    return re.sub(
        rf"\b(English|German|French|Spanish|Italian|Dutch|Arabic)\s*[-–]\s*"
        rf"({levels})\b",
        r"\1 – \2",
        text,
        flags=re.IGNORECASE,
    )


def _job_keyword_text(job):
    return " ".join(
        str(value or "")
        for value in (
            job.get("job_title"),
            job.get("description"),
            *job.get("required_skills", []),
        )
    ).casefold()


def _skill_match_score(skill, job):
    normalized = str(skill).strip().casefold()
    required = [
        str(item).strip().casefold()
        for item in job.get("required_skills", [])
    ]
    job_text = _job_keyword_text(job)
    pattern = r"(?<![A-Za-z0-9])" + re.escape(normalized) + r"(?![A-Za-z0-9])"
    occurrences = len(re.findall(pattern, job_text))
    matched_keywords = [normalized] if occurrences else []
    score = occurrences + (5 if normalized in required else 0)
    return score, matched_keywords


def rank_candidate_skills(candidate_skills, job, *, log_scores=False):
    scored = []
    for profile_order, skill in enumerate(
        dict.fromkeys(canonical_skill(item) for item in candidate_skills)
    ):
        score, matched_keywords = _skill_match_score(skill, job)
        if log_scores:
            LOGGER.info(
                "Headline skill %s: matched keywords=%s score=%d",
                skill,
                matched_keywords,
                score,
            )
        scored.append((skill, score, matched_keywords, profile_order))
    scored.sort(key=lambda item: (-item[1], item[3]))
    return [(skill, score, keywords) for skill, score, keywords, _ in scored]


def categorize_skills(candidate_skills, job):
    categorized = {}
    seen = set()
    profile_order = {}

    for index, skill in enumerate(candidate_skills):
        normalized = str(skill).strip().casefold()
        if normalized in seen:
            continue
        seen.add(normalized)
        canonical = canonical_skill(skill)
        category = "Tools"
        for category_name, terms in SKILL_CATEGORIES:
            if normalized in terms:
                category = category_name
                break
        category_name_parts = {
            part.strip().casefold()
            for part in category.replace("/", "|").split("|")
        }
        if normalized == category.casefold() or normalized in category_name_parts:
            continue
        if normalized == "data structures":
            continue
        profile_order[canonical.casefold()] = index
        categorized.setdefault(category, []).append(canonical)

    category_order = [name for name, _ in SKILL_CATEGORIES]
    for category_name in category_order:
        skills = categorized.get(category_name, [])
        skills.sort(
            key=lambda skill: (
                -_skill_match_score(skill, job)[0],
                profile_order[skill.casefold()],
            )
        )
        git_index = next(
            (index for index, skill in enumerate(skills) if skill.casefold() == "git"),
            None,
        )
        github_index = next(
            (index for index, skill in enumerate(skills) if skill.casefold() == "github"),
            None,
        )
        if git_index is not None and github_index is not None and github_index != git_index + 1:
            github = skills.pop(github_index)
            git_index = next(
                index for index, skill in enumerate(skills) if skill.casefold() == "git"
            )
            skills.insert(git_index + 1, github)

    categories = [
        (name, categorized[name])
        for name in category_order
        if len(categorized.get(name, [])) >= 2
    ]
    category_indices = {name: index for index, name in enumerate(category_order)}
    for name, skills in categories:
        LOGGER.info(
            "Skill category %s relevance scores: %s",
            name,
            [(skill, _skill_match_score(skill, job)[0]) for skill in skills],
        )
    categories.sort(
        key=lambda item: (
            -sum(_skill_match_score(skill, job)[0] for skill in item[1]),
            category_indices[item[0]],
        )
    )
    LOGGER.info(
        "Skill category relevance order: %s",
        [
            (
                name,
                sum(_skill_match_score(skill, job)[0] for skill in skills),
            )
            for name, skills in categories
        ],
    )
    return categories


def candidate_real_title(candidate):
    title = str(candidate.get("title") or "").strip()
    if title:
        return re.sub(r"\s*\(?m/w/d\)?\s*", "", title, flags=re.I).strip(" |")
    summary = str(candidate.get("summary") or "").strip()
    summary_lines = [line.strip() for line in summary.splitlines() if line.strip()]
    if not summary_lines:
        return "Software Engineer"
    first_line = summary_lines[0]
    match = re.match(
        r"^(?P<title>[A-Z][A-Za-z ./-]*(?:Engineer|Developer|Scientist|Analyst|Manager))",
        first_line,
    )
    return match.group("title").strip() if match else "Software Engineer"


def _project_paragraphs(project_text):
    text = normalize_glyphs(project_text)
    paragraphs = []
    current = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            if current:
                paragraphs.append(" ".join(current))
                current = []
            continue
        if current and re.match(r"^[^:]{4,90}:\s+\S", line):
            paragraphs.append(" ".join(current))
            current = []
        current.append(line)
    if current:
        paragraphs.append(" ".join(current))
    return paragraphs


def _project_score(paragraph, job):
    keywords = {
        str(skill).strip().casefold()
        for skill in job.get("required_skills", [])
    }
    title_text = str(job.get("job_title") or "").casefold()
    keywords.update(
        word.casefold()
        for word in re.findall(r"[A-Za-z][A-Za-z0-9.+#/-]*", title_text)
        if len(word) >= 3
    )
    description_text = str(job.get("description") or "").casefold()
    keywords.update(
        word.casefold()
        for word in re.findall(r"[A-Za-z][A-Za-z0-9.+#/-]*", description_text)
        if len(word) >= 3
    )

    normalized = paragraph.casefold()
    return sum(
        1 for keyword in keywords
        if len(keyword) >= 2 and re.search(
            r"(?<![A-Za-z0-9])" + re.escape(keyword) + r"(?![A-Za-z0-9])",
            normalized,
        )
    )


def rank_projects(project_text, job):
    ranked = sorted(
        (
            (paragraph, _project_score(paragraph, job))
            for paragraph in _project_paragraphs(project_text)
        ),
        key=lambda item: -item[1],
    )
    LOGGER.info(
        "Project relevance scores: %s",
        [(paragraph.split(":", 1)[0].strip(), score) for paragraph, score in ranked],
    )
    return [paragraph for paragraph, _ in ranked]


def project_relevance_scores(project_text, job):
    return sorted(
        (
            (paragraph, _project_score(paragraph, job))
            for paragraph in _project_paragraphs(project_text)
        ),
        key=lambda item: -item[1],
    )


def build_tailored_summary(candidate, job):
    profile_text = normalize_glyphs(str(candidate.get("summary") or "").strip())
    merged_profile = re.sub(r"\s*\n\s*", " ", profile_text)
    protected = re.sub(
        r"\b((?:B|M|Ph)\.Sc)\.",
        lambda match: match.group(1).replace(".", "\u0001") + "\u0001",
        merged_profile,
    )
    profile_sentences = [
        sentence.replace("\u0001", ".").strip()
        for sentence in re.split(r"(?<=[.!?])\s+(?=[A-Z])", protected)
        if sentence.strip()
    ]
    name = str(candidate.get("name") or "").strip()
    title = re.sub(
        r"\s*\(?m/w/d\)?\s*",
        "",
        str(candidate.get("title") or ""),
        flags=re.IGNORECASE,
    ).strip(" |")
    if not title:
        for sentence in profile_sentences:
            title_match = re.match(
                r"^([A-Za-z][A-Za-z &/-]*?"
                r"(?:engineer|developer|scientist|analyst|manager|specialist))"
                r"\b",
                sentence,
                re.IGNORECASE,
            )
            if title_match:
                title = title_match.group(1).strip()
                break

    if title:
        article = "an" if title[0].casefold() in "aeiou" else "a"
        identity = f"{name} is {article} {title}."
    else:
        identity = f"{name} is the candidate represented by this profile."

    excluded_patterns = (
        r"\bseeking\b", r"\blooking for\b", r"\bgoal\b",
        r"\baspir(e|ing)\b",
    )
    job_text = _job_keyword_text(job)
    job_keywords = {
        keyword
        for keyword in re.findall(r"[A-Za-z][A-Za-z0-9.+#/-]*", job_text)
        if len(keyword) > 2
    }

    def paraphrase_fact(sentence):
        cleaned = sentence.strip().rstrip(".!?")
        if not cleaned:
            return None
        if title and cleaned.casefold().startswith(title.casefold()):
            remainder = cleaned[len(title):].strip()
            if not remainder:
                return None
            action_match = re.match(
                r"^(?:with\s+)?(?:hands-on\s+)?(?:experience\s+)?"
                r"(building|developing|implementing|designing|creating|"
                r"using|applying|working|testing)\b(.+)$",
                remainder,
                re.IGNORECASE,
            )
            if action_match:
                action = action_match.group(1).casefold()
                object_text = action_match.group(2).strip()
                return f"The profile describes {action} {object_text}."
            return None

        fact_patterns = (
            (r"^hands-on experience in\s+(.+)$",
             "The profile documents hands-on experience in {}."),
            (r"^experience (?:in|with)\s+(.+)$",
             "The profile records experience with {}."),
            (r"^experienced (?:in|with)\s+(.+)$",
             "The profile records experience with {}."),
            (r"^experience includes\s+(.+)$",
             "The profile records experience with {}."),
            (r"^proficient in\s+(.+)$",
             "The profile lists proficiency in {}."),
            (r"^(?:focused|focusing) on\s+(.+)$",
             "The profile records work focused on {}."),
            (r"^(built|developed|implemented|designed|created|"
             r"applied|used|tested|worked on|worked with)\s+(.+)$", None),
        )
        for pattern, template in fact_patterns:
            match = re.match(pattern, cleaned, re.IGNORECASE)
            if not match:
                continue
            if template:
                return template.format(match.group(1).rstrip("."))
            verb = match.group(1).casefold()
            object_text = match.group(2).strip()
            gerunds = {
                "built": "building",
                "developed": "developing",
                "implemented": "implementing",
                "designed": "designing",
                "created": "creating",
                "applied": "applying",
                "used": "using",
                "tested": "testing",
                "worked on": "working on",
                "worked with": "working with",
            }
            return f"The profile documents {gerunds[verb]} {object_text}."

        skills_match = re.match(
            r"^(?:technical )?skills (?:include|:)\s*(.+)$",
            cleaned,
            re.IGNORECASE,
        )
        if skills_match:
            return f"The profile lists {skills_match.group(1).rstrip('.')}."

        return None

    facts = []
    for sentence in profile_sentences:
        cleaned = sentence.strip()
        if not cleaned:
            continue
        if any(re.search(pattern, cleaned, re.IGNORECASE) for pattern in excluded_patterns):
            continue
        matched = {
            keyword
            for keyword in job_keywords
            if re.search(
                r"(?<![A-Za-z0-9])" + re.escape(keyword) + r"(?![A-Za-z0-9])",
                cleaned.casefold(),
            )
        }
        rewritten = paraphrase_fact(cleaned)
        if rewritten:
            facts.append((len(matched), rewritten))

    facts.sort(key=lambda item: -item[0])
    rewritten_facts = list(facts)

    for paragraph in _project_paragraphs(candidate.get("projects") or ""):
        match = re.match(r"^([^:]{4,90}):\s*(.+)$", paragraph)
        if not match:
            continue
        project_name, description = match.groups()
        description = description.strip().rstrip(".!?")
        action_match = re.match(
            r"^(built|developed|implemented|designed|created|applied|used|"
            r"tested|worked on|worked with)\s+(.+)$",
            description,
            re.IGNORECASE,
        )
        if action_match:
            action_verbs = {
                "built": "building",
                "developed": "developing",
                "implemented": "implementing",
                "designed": "designing",
                "created": "creating",
                "applied": "applying",
                "used": "using",
                "tested": "testing",
                "worked on": "working on",
                "worked with": "working with",
            }
            verb = action_match.group(1).casefold()
            description = (
                f"{action_verbs[verb]} {action_match.group(2).strip()}"
            )
        project_fact = (
            f"The {project_name.strip()} project describes "
            f"{description[0].lower()}{description[1:]}."
        )
        relevance = sum(
            1 for keyword in job_keywords
            if re.search(
                r"(?<![A-Za-z0-9])" + re.escape(keyword) + r"(?![A-Za-z0-9])",
                paragraph.casefold(),
            )
        )
        rewritten_facts.append((relevance, project_fact))
    rewritten_facts.sort(key=lambda item: -item[0])

    if len(rewritten_facts) < 1:
        education_lines = [
            line.strip()
            for line in normalize_glyphs(
                str(candidate.get("education") or "")
            ).splitlines()
            if line.strip()
        ]
        if education_lines:
            education = education_lines[0].replace(" - ", " – ")
            rewritten_facts.append((0, f"The profile lists {education}."))

    if len(rewritten_facts) < 1:
        skills = [
            skill
            for skill, score, _ in rank_candidate_skills(
                candidate.get("skills", []),
                job,
            )
            if score > 0
        ]
        if not skills:
            skills = [canonical_skill(skill) for skill in candidate.get("skills", [])]
        if skills:
            listed_skills = ", ".join(skills[:4])
            rewritten_facts.append(
                (0, f"{name}'s profile lists {listed_skills} among their skills.")
            )

    if not rewritten_facts:
        raise ValueError(
            "The parsed profile does not contain enough factual material "
            "to create a professional summary."
        )

    return " ".join([identity, *(fact for _, fact in rewritten_facts[:2])])


def fact_check_generated_content(candidate, job, generated_text):
    profile_values = []
    for key in ("name", "email", "phone", "location", "linkedin",
                "summary", "experience", "education", "projects",
                "languages", "certifications"):
        value = str(candidate.get(key) or "").strip()
        if value:
            profile_values.append(normalize_glyphs(value).casefold())

    candidate_skills = {
        str(skill).strip().casefold()
        for skill in candidate.get("skills", [])
    }
    generated = normalize_glyphs(generated_text)
    rejected_skills = []
    for word in re.findall(r"\b[A-Za-z][A-Za-z0-9.+#/-]{1,30}\b", generated):
        normalized = word.casefold()
        if normalized in {
            "python", "java", "sql", "react", "node", "mongodb", "postgresql",
            "mysql", "javascript", "typescript", "github", "opengl", "junit",
        } and normalized not in candidate_skills:
            rejected_skills.append(word)

    unsupported_claims = []
    for sentence in re.findall(r"[^.!?]+[.!?]?", generated):
        normalized_sentence = normalize_glyphs(sentence).strip().casefold()
        if any(marker in normalized_sentence for marker in (
            "seeking a", "looking for", "led a team", "managed",
            "responsible for", "employed at",
        )):
            unsupported_claims.append(sentence.strip())

    return rejected_skills, unsupported_claims


def identify_relevant_skills(candidate, job):

    candidate_skills = candidate.get("skills", [])
    required_skills = job.get("required_skills", [])

    relevant_skills = []

    for skill in candidate_skills:

        if skill.lower() in [
            required.lower() for required in required_skills
        ]:
            relevant_skills.append(skill)

    return relevant_skills


def generate_cv_tailoring_plan(candidate, job):

    relevant_skills = identify_relevant_skills(candidate, job)
    candidate_skills = candidate.get("skills", [])
    required_skills = job.get("required_skills", [])

    tailoring_plan = {
        "candidate_name": candidate.get("name", ""),
        "job_title": job.get("job_title", ""),
        "skills_to_highlight": relevant_skills,
        "missing_skills": [
            skill for skill in required_skills
            if skill.lower() not in [
                candidate_skill.lower()
                for candidate_skill in candidate_skills
            ]
        ]
    }

    return tailoring_plan


def generate_tailored_cv_pdf(candidate, job, output_path):
    candidate_name = str(candidate.get("name") or "").strip()
    if not candidate_name:
        raise ValueError("A candidate name is required to generate a CV.")

    candidate_skills = [canonical_skill(skill) for skill in candidate.get("skills", [])]
    experience = preserve_date_ranges(
        normalize_glyphs(candidate.get("experience", "").strip())
    )
    education = preserve_date_ranges(
        normalize_glyphs(candidate.get("education", "").strip())
    ).replace(" - ", " – ")
    summary = build_tailored_summary(candidate, job)
    summary = normalize_glyphs(summary)
    projects = normalize_glyphs(str(candidate.get("projects") or "").strip())
    additional_information = normalize_language_levels(
        str(candidate.get("languages") or "").strip()
    )
    if not (
        candidate_skills
        or experience
        or education
        or summary
        or projects
        or additional_information
    ):
        raise ValueError(
            "The candidate profile has no experience, education, "
            "or skills to include in the CV."
        )

    page_width = 595
    page_height = 842
    left_margin = 48
    right_margin = 48
    content_width = page_width - left_margin - right_margin
    bottom_margin = 54
    y = 54
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with pymupdf.open() as document:
        page = document.new_page(width=page_width, height=page_height)
        unicode_font_file = "/System/Library/Fonts/Supplemental/Arial Unicode.ttf"
        project_font = "hebo"
        if os.path.isfile(unicode_font_file):
            try:
                page.insert_font(fontname="unicode", fontfile=unicode_font_file)
                project_font = "unicode"
            except (pymupdf.FileDataError, ValueError):
                project_font = "hebo"

        def new_page():
            nonlocal page, y
            page = document.new_page(width=page_width, height=page_height)
            if project_font == "unicode":
                page.insert_font(fontname="unicode", fontfile=unicode_font_file)
            y = 52
            page.insert_text(
                (left_margin, 30),
                candidate_name,
                fontname="tiro",
                fontsize=8,
                color=(0.38, 0.42, 0.48),
            )
            page.draw_line(
                (left_margin, 39),
                (page_width - right_margin, 39),
                color=(0.78, 0.81, 0.84),
                width=0.6,
            )

        def ensure_space(required_height):
            if y + required_height > page_height - bottom_margin:
                new_page()

        def wrap_to_width(value, *, font, size, width):
            lines = []
            line = ""
            measure_font = "helv" if font == "unicode" else font
            words = re.findall(
                r"[^\s\u00a0]+(?:\u00a0[^\s\u00a0]+)*",
                str(value),
            )
            for word in words:
                candidate_line = f"{line} {word}".strip()
                if (
                    line
                    and pymupdf.get_text_length(
                        candidate_line,
                        fontname=measure_font,
                        fontsize=size,
                    ) > width
                ):
                    lines.append(line)
                    line = word
                else:
                    line = candidate_line
            if line:
                lines.append(line)
            return lines or [""]

        def add_paragraph(
            value,
            *,
            font="helv",
            size=10.5,
            color=(0.16, 0.18, 0.21),
            spacing=4,
            indent=0,
        ):
            nonlocal y
            lines = wrap_to_width(
                value,
                font=font,
                size=size,
                width=content_width - indent,
            )
            for index, line in enumerate(lines):
                ensure_space(size + spacing + 2)
                x = left_margin + indent
                if index == 0 and indent:
                    page.draw_circle(
                        (left_margin + 3, y + size * 0.62),
                        1.5,
                        color=(0.22, 0.35, 0.48),
                        fill=(0.22, 0.35, 0.48),
                    )
                if indent:
                    x = left_margin + 14
                page.insert_text(
                    (x, y + size),
                    line,
                    fontname=font,
                    fontsize=size,
                    color=color,
                )
                y += size + spacing

        def add_project(title, description):
            nonlocal y
            size = 10.3
            indent = 14
            available_width = content_width - indent
            title_width = pymupdf.get_text_length(
                title.replace("–", "-") + " ",
                fontname="hebo",
                fontsize=size,
            )
            description_words = description.split()
            first_line_words = []
            first_line_width = max(0, available_width - title_width - 13)
            for word in description_words:
                candidate_line = " ".join(first_line_words + [word])
                if (
                    first_line_words
                    and pymupdf.get_text_length(
                        candidate_line,
                        fontname="helv",
                        fontsize=size,
                    ) > first_line_width
                ):
                    break
                if (
                    not first_line_words
                    and pymupdf.get_text_length(
                        word,
                        fontname="helv",
                        fontsize=size,
                    ) > first_line_width
                ):
                    break
                first_line_words.append(word)

            ensure_space(size + 6)
            page.draw_circle(
                (left_margin + 3, y + size * 0.62),
                1.5,
                color=(0.22, 0.35, 0.48),
                fill=(0.22, 0.35, 0.48),
            )
            baseline = y + size
            page.insert_text(
                (left_margin + indent, baseline),
                title,
                fontname=project_font,
                fontsize=size,
                color=(0.16, 0.18, 0.21),
            )
            y += size + 2
            if first_line_words:
                page.insert_text(
                    (left_margin + indent + title_width + 13, baseline),
                    " ".join(first_line_words),
                    fontname="helv",
                    fontsize=size,
                    color=(0.16, 0.18, 0.21),
                )
            remaining_description = description_words[len(first_line_words):]
            if remaining_description:
                add_paragraph(
                    " ".join(remaining_description),
                    size=size,
                    spacing=5,
                    indent=indent,
                )
            else:
                y += 3

        def add_section(title):
            nonlocal y
            ensure_space(36)
            y += 12
            page.insert_text(
                (left_margin, y + 15),
                title,
                fontname="tibo",
                fontsize=15,
                color=(0.16, 0.23, 0.31),
            )
            y += 22
            page.draw_line(
                (left_margin, y),
                (page_width - right_margin, y),
                color=(0.79, 0.82, 0.85),
                width=0.6,
            )
            y += 8

        def add_footer(current_page, page_number, total_pages):
            footer_y = page_height - 20
            current_page.insert_text(
                (left_margin, footer_y),
                f"{candidate_name} – CV",
                fontname=project_font,
                fontsize=7.5,
                color=(0.48, 0.51, 0.55),
            )
            current_page.insert_text(
                (page_width - right_margin - 48, footer_y),
                f"Page {page_number} of {total_pages}",
                fontname="helv",
                fontsize=7.5,
                color=(0.48, 0.51, 0.55),
            )

        page.insert_text(
            (left_margin, y + 28),
            candidate_name,
            fontname="tibo",
            fontsize=26,
            color=(0.12, 0.16, 0.20),
        )
        y += 40
        headline_pool = rank_candidate_skills(
            candidate_skills,
            job,
            log_scores=True,
        )
        headline_skills = [skill for skill, _, _ in headline_pool[:4]]
        if len(headline_skills) < min(3, len(candidate_skills)):
            headline_skills = [
                skill for skill, _, _ in headline_pool[:min(3, len(candidate_skills))]
            ]
        selected_names = set(headline_skills)
        for skill, score, matched_keywords in headline_pool:
            if skill in selected_names:
                LOGGER.info(
                    "Selected headline skill %s: matched keywords=%s score=%d",
                    skill,
                    matched_keywords,
                    score,
                )
        headline_parts = [candidate_real_title(candidate)]
        headline_parts.extend(headline_skills)
        headline = " · ".join(headline_parts)
        headline_size = 11.2
        while (
            pymupdf.get_text_length(
                headline,
                fontname="helv",
                fontsize=headline_size,
            ) > content_width
            and headline_size > 8.5
        ):
            headline_size -= 0.5
        if pymupdf.get_text_length(
            headline,
            fontname="helv",
            fontsize=headline_size,
        ) > content_width and len(headline_skills) > 3:
            headline_skills = headline_skills[:3]
            headline = " · ".join([candidate_real_title(candidate), *headline_skills])
        ensure_space(headline_size + 7)
        page.insert_text(
            (left_margin, y + headline_size),
            headline,
            fontname="helv",
            fontsize=headline_size,
            color=(0.27, 0.34, 0.41),
        )
        y += headline_size + 5

        city = str(candidate.get("city") or "").strip()
        location = city or str(candidate.get("location") or "").strip()
        if not city and candidate.get("location"):
            LOGGER.warning(
                "No city field found for %s; using region/location %s",
                candidate_name,
                candidate["location"],
            )
        contact_details = [
            str(value).strip()
            for value in (
                location,
                candidate.get("phone"),
                candidate.get("email"),
                candidate.get("linkedin"),
            )
            if value
        ]
        if contact_details:
            add_paragraph(
                "  |  ".join(contact_details),
                size=9.2,
                color=(0.38, 0.42, 0.48),
                spacing=7,
            )
        page.draw_line(
            (left_margin, y + 2),
            (page_width - right_margin, y + 2),
            color=(0.22, 0.35, 0.48),
            width=1.2,
        )
        y += 10

        if summary:
            add_section("Professional Summary")
            add_paragraph(summary, font=project_font, size=10.8, spacing=5)

        skill_categories = categorize_skills(candidate_skills, job)
        if skill_categories:
            add_section("Technical Skills")
            for category_name, skills in skill_categories:
                add_paragraph(
                    f"{category_name}: " + ", ".join(skills),
                    size=10.5,
                    spacing=5,
                    indent=12,
                )

        if projects:
            add_section("Projects")
            cleaned_projects = re.sub(
                rf"(?im)^\s*{re.escape(candidate_name)}\s*[–-]\s*CV"
                r"(?:\s+Page\s+\d+\s+of\s+\d+)?\s*$",
                "",
                projects,
            )
            cleaned_projects = re.sub(
                r"(?im)^\s*Page\s+\d+\s+of\s+\d+\s*$",
                "",
                cleaned_projects,
            )
            project_paragraphs = rank_projects(cleaned_projects, job)
            for paragraph in project_paragraphs:
                if re.match(r"^[^:]{4,90}:\s+", paragraph):
                    heading, body = paragraph.split(":", 1)
                    heading = re.sub(r"\s+[–-]\s+", " - ", heading.strip())
                    heading = re.sub(r"\s*-\s*Project$", "", heading, flags=re.I)
                    typed_heading = re.match(
                        r"^(.*?)\s*\(([^()]*)\)$",
                        heading,
                    )
                    if typed_heading:
                        heading = (
                            f"{typed_heading.group(1).strip()} – "
                            f"{typed_heading.group(2).strip()}"
                        )
                    heading = re.sub(r"\s+-\s+", " – ", heading)
                    add_project(
                        f"{heading}:",
                        body.strip(),
                    )
                else:
                    add_paragraph(
                        paragraph,
                        size=10.3,
                        spacing=5,
                        indent=12,
                    )

        if (
            experience
            and not experience.startswith(
                "Professional employment history was not listed;"
            )
        ):
            add_section("Experience")
            add_paragraph(experience, font=project_font, size=10.5, indent=12)

        if education:
            add_section("Education")
            education_entries = []
            current_education_lines = []
            degree_start = re.compile(
                r"^(?:m\.?\s*sc\.?|b\.?\s*sc\.?|ph\.?\s*d\.?|"
                r"bachelor(?:'s)?|master(?:'s)?|diploma)\b",
                re.IGNORECASE,
            )
            for line in education.splitlines():
                line = line.strip()
                if not line:
                    continue
                if current_education_lines and degree_start.match(line):
                    education_entries.append(" ".join(current_education_lines))
                    current_education_lines = []
                current_education_lines.append(line)
            if current_education_lines:
                education_entries.append(" ".join(current_education_lines))
            for entry in education_entries:
                date_match = re.search(
                    r"(?:\b\d{2}/\d{4}\s*[–-]\s*(?:Present|\d{2}/\d{4}\b))",
                    entry,
                )
                if date_match:
                    date_text = date_match.group(0).strip()
                    prefix = entry[:date_match.start()].rstrip(" |")
                    ensure_space(10.5 + 5)
                    page.draw_circle(
                        (left_margin + 3, y + 10.5 * 0.62),
                        1.5,
                        color=(0.22, 0.35, 0.48),
                        fill=(0.22, 0.35, 0.48),
                    )
                    page.insert_text(
                        (left_margin + 14, y + 10.5),
                        prefix,
                        fontname=project_font,
                        fontsize=10.5,
                        color=(0.16, 0.18, 0.21),
                    )
                    date_width = pymupdf.get_text_length(
                        date_text.replace("–", "-"),
                        fontname="helv",
                        fontsize=10.5,
                    )
                    page.insert_text(
                        (page_width - right_margin - date_width, y + 10.5),
                        date_text,
                        fontname=project_font,
                        fontsize=10.5,
                        color=(0.16, 0.18, 0.21),
                    )
                    y += 10.5 + 5
                else:
                    add_paragraph(entry, size=10.5, indent=12)

        additional_information = re.sub(
            rf"(?m)^\s*{re.escape(candidate_name)}\s*[–-]\s*CV\s*$",
            "",
            additional_information,
            flags=re.IGNORECASE,
        )
        additional_information = re.sub(
            r"(?m)^\s*Page\s+\d+\s+of\s+\d+\s*$",
            "",
            additional_information,
            flags=re.IGNORECASE,
        ).strip()
        if additional_information:
            add_section("Courses & Languages")
            add_paragraph(
                additional_information,
                font=project_font,
                size=10.3,
                spacing=5,
                indent=12,
            )

        total_pages = len(document)
        for page_number, current_page in enumerate(document, start=1):
            add_footer(current_page, page_number, total_pages)

        rejected_skills, unsupported_claims = fact_check_generated_content(
            candidate,
            job,
            summary,
        )
        if rejected_skills:
            raise ValueError(
                "Generated CV contains skills not found in the parsed profile: "
                + ", ".join(sorted(set(rejected_skills)))
            )
        if unsupported_claims:
            raise ValueError(
                "Generated CV contains unsupported profile claims: "
                + " | ".join(unsupported_claims[:5])
            )

        document.save(output_path)