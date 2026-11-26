import json
import requests
import base64
import re


BASE_URL = (
    "https://rest.arbeitsagentur.de/"
    "jobboerse/jobsuche-service/pc/v6/jobs"
)

API_HEADERS = {
    "X-API-Key": "jobboerse-jobsuche"
}


def search_jobs(keyword, location="Deutschland", page=1, size=10):
    """
    Search real job listings from the German Federal Employment Agency.

    This uses a publicly accessible but unofficially documented endpoint.
    """

    parameters = {
        "was": keyword,
        "wo": location,
        "page": page,
        "size": size
    }

    try:
        response = requests.get(
            BASE_URL,
            headers=API_HEADERS,
            params=parameters,
            timeout=30
        )

        response.raise_for_status()

        return response.json()

    except requests.exceptions.RequestException as error:
        print("Job search request failed:", error)
        return None


def extract_job_details(api_response):
    """
    Extract useful information from the job-search response.
    """

    if not api_response:
        return []

    job_listings = api_response.get("ergebnisliste", [])

    clean_jobs = []

    for job in job_listings:

        # Extract the location
        locations = job.get("stellenlokationen", [])
        location = "Not specified"

        if locations:
            address = locations[0].get("adresse", {})
            location = address.get("ort", "Not specified")

        # Extract useful job information
        clean_job = {
            "job_id": job.get("referenznummer"),
            "job_title": job.get("stellenangebotsTitel"),
            "company": job.get("firma", "Not specified"),
            "location": location,
            "remote_possible": job.get("homeofficemoeglich", False),
            "application_url": job.get("externeURL"),
            "published_date": job.get("datumErsteVeroeffentlichung"),
            "source": "bundesagentur"
        }

        clean_jobs.append(clean_job)

    return clean_jobs


JOB_SEARCH_TERMS = [
    "Python Developer",
    "Backend Developer",
    "Junior Software Engineer",
    "Frontend Developer",
    "Full Stack Developer",
    "Web Application Developer",
    "Mobile App Developer"
]


def search_multiple_job_titles(
    keywords=JOB_SEARCH_TERMS,
    location="Deutschland",
    size=10
):
    all_jobs = []

    for keyword in keywords:
        print(f"Searching for: {keyword}")

        api_response = search_jobs(
            keyword=keyword,
            location=location,
            size=size
        )

        jobs = extract_job_details(api_response)
        all_jobs.extend(jobs)

    return all_jobs


def search_partner_job_titles(
    keywords=JOB_SEARCH_TERMS,
    location="",
    size=10,
):
    from app.job_providers import search_partner_api

    all_jobs = []
    for keyword in keywords:
        print(f"Searching approved partner for: {keyword}")
        all_jobs.extend(
            search_partner_api(
                keyword=keyword,
                location=location,
                size=size,
            )
        )
    return all_jobs


def search_provider_job_titles(
    provider,
    keywords=JOB_SEARCH_TERMS,
    location="",
    size=10,
    greenhouse_boards=(),
    lever_boards=(),
):
    from app.job_providers import (
        search_adzuna,
        search_arbeitnow_jobs,
        search_jooble,
        search_partner_api,
        search_public_job_sources,
    )

    if provider == "public_apis":
        return search_public_job_sources(
            keywords=keywords,
            location=location,
            size=size,
            greenhouse_boards=greenhouse_boards,
            lever_boards=lever_boards,
        )

    if provider == "arbeitnow":
        print("Searching Arbeitnow for selected job terms")
        return search_arbeitnow_jobs(
            keywords=keywords,
            location=location,
            size=size,
        )

    providers = {
        "adzuna": search_adzuna,
        "jooble": search_jooble,
        "approved_partner": search_partner_api,
    }
    search = providers.get(provider)
    if search is None:
        raise ValueError(f"Unknown job provider: {provider}")

    all_jobs = []
    for keyword in keywords:
        print(f"Searching {provider} for: {keyword}")
        all_jobs.extend(
            search(keyword=keyword, location=location, size=size)
        )
    return all_jobs


def remove_duplicate_jobs(jobs):
    """
    Remove duplicate job listings.

    First use the job reference number.
    If it is missing, compare title, company and location.
    """

    unique_jobs = []
    seen_jobs = set()

    for job in jobs:
        job_id = job.get("job_id")
        source = str(job.get("source") or "unknown").strip().casefold()
        application_url = str(job.get("application_url") or "").strip()
        if application_url:
            application_url = application_url.split("?", 1)[0].rstrip("/").casefold()

        if application_url:
            unique_key = ("url", application_url)
        elif all(job.get(key) for key in ("job_title", "company")):
            unique_key = (
                "details",
                " ".join(str(job.get("job_title") or "").split()).casefold(),
                " ".join(str(job.get("company") or "").split()).casefold(),
                " ".join(str(job.get("location") or "").split()).casefold(),
            )
        elif job_id:
            unique_key = (
                "id",
                source,
                str(job_id).strip().casefold(),
            )
        else:
            unique_key = (
                "details",
                (job.get("job_title") or "").strip().casefold(),
                (job.get("company") or "").strip().casefold(),
                (job.get("location") or "").strip().casefold()
            )

        if unique_key not in seen_jobs:
            seen_jobs.add(unique_key)
            unique_jobs.append(job)

    return unique_jobs


def save_jobs_to_file(jobs, file_path="outputs/found_jobs.json"):
    """
    Save job listings to a JSON file.
    """

    with open(file_path, "w", encoding="utf-8") as file:
        json.dump(jobs, file, indent=4, ensure_ascii=False)

    print(f"\nSuccessfully saved {len(jobs)} jobs.")
    print("File location:", file_path)


def classify_job_level(job):
    title = (job.get("job_title") or "").casefold()

    junior_pattern = (
        r"\b(junior|entry[- ]level|graduate|trainee|associate|"
        r"werkstudent|berufseinsteiger|absolvent)\b"
    )
    senior_pattern = (
        r"\b(senior|lead|principal|staff|manager|teamleiter|"
        r"teamleitung|head of|director)\b"
    )

    if re.search(junior_pattern, title):
        return "Potentially junior"

    if re.search(senior_pattern, title):
        return "Potentially senior"

    return "Experience level unclear"


def filter_jobs_by_level(jobs):
    return [
        job for job in jobs
        if classify_job_level(job) == "Potentially junior"
    ]


def calculate_job_relevance(job):
    title = (job.get("job_title") or "").casefold()

    relevant_keywords = {
        "python": 5,
        "backend": 4,
        "full stack": 4,
        "full-stack": 4,
        "frontend": 3,
        "web developer": 3,
        "web application": 3,
        "mobile": 2,
        "app developer": 2,
        "software engineer": 2,
        "software developer": 2
    }

    score = 0

    for keyword, points in relevant_keywords.items():
        if keyword in title:
            score += points

    return score


def get_job_details(job_id):
    """
    Retrieve the full description of a job using its reference number.
    """

    if not job_id:
        print("This job has no reference number.")
        return None

    encoded_job_id = base64.b64encode(
        job_id.encode("utf-8")
    ).decode("utf-8")

    details_url = (
        "https://rest.arbeitsagentur.de/"
        "jobboerse/jobsuche-service/pc/v4/jobdetails/"
        + encoded_job_id
    )

    try:
        response = requests.get(
            details_url,
            headers=API_HEADERS,
            timeout=30
        )

        response.raise_for_status()

        return response.json()

    except requests.exceptions.RequestException as error:
        print("Could not retrieve job details:", error)
        return None


def extract_job_requirements(details):
    """
    Extract job sections and technical skills from English or German text.
    """

    if not details:
        return None

    description = details.get("stellenangebotsBeschreibung") or ""
    if not isinstance(description, str):
        return None

    sections = {
        "tasks": "",
        "expertise": "",
        "benefits": ""
    }

    current_section = None

    for line in description.splitlines():
        section = classify_description_heading(line)
        if section:
            current_section = section
            continue

        if line.lstrip().startswith("#"):
            current_section = None
            continue

        if current_section:
            sections[current_section] += line + "\n"

    expertise_text = sections["expertise"].strip()
    requirements_source = "expertise_section"
    if not expertise_text:
        expertise_text = description
        requirements_source = "full_description_fallback"

    statements = classify_expertise_statements(
        expertise_text
    )

    classified_skills = extract_classified_skills(
        statements
    )
    experience_required = extract_experience_requirement(description)
    education_required = extract_education_requirement(description)

    extracted_skills = list(dict.fromkeys(
        item["skill"] for item in classified_skills
    ))

    return {
        "job_title": details.get("stellenangebotsTitel"),
        "company": details.get("firma"),
        "tasks": sections["tasks"].strip(),
        "expertise": sections["expertise"].strip(),
        "requirements_source": requirements_source,
        "requirement_statements": statements,
        "experience_required": experience_required,
        "education_required": education_required,
        "benefits": sections["benefits"].strip(),
        "classified_skills": classified_skills,
        "extracted_skills": extracted_skills
    }


def classify_description_heading(line):
    heading = line.strip().lstrip("#").strip()
    heading = heading.replace("**", "").replace("__", "")
    heading = re.sub(r"[\s:：.!?–—-]+$", "", heading).casefold()

    section_headings = {
        "tasks": (
            "task", "tasks", "your tasks", "responsibilities", "duties",
            "aufgaben", "deine aufgaben", "ihre aufgaben",
            "zu deinen aufgaben", "tätigkeiten", "deine mission"
        ),
        "expertise": (
            "expertise", "qualifications", "qualification",
            "requirements", "required skills", "your profile",
            "profile", "expertise and skills", "aufgabenprofil",
            "anforderungen", "anforderungsprofil", "voraussetzungen",
            "qualifikationen", "ihre qualifikation",
            "ihre qualifikationen", "deine qualifikation",
            "deine qualifikationen", "deine stärken",
            "dein profil", "ihr profil",
            "dein fachliches profil", "ihr fachliches profil",
            "das bringst", "das bringen", "was du mitbringst",
            "was sie mitbringen", "was du mitbringst",
            "was wir erwarten"
        ),
        "benefits": (
            "benefits", "your benefits", "what we offer",
            "we offer", "our benefits",
            "wir bieten", "was wir bieten", "was wir dir bieten",
            "was wir ihnen bieten", "das bieten wir",
            "deine benefits"
        )
    }

    for section, prefixes in section_headings.items():
        if any(heading == prefix or heading.startswith(prefix + " ")
               for prefix in prefixes):
            return section

    return None



def extract_experience_requirement(text):
    experience_pattern = re.compile(
        r"\b("
        r"berufserfahrung|berufspraxis|projekterfahrung|"
        r"project\s+experience|"
        r"(?:professional|relevant|practical|proven|extensive|"
        r"several years of)?\s*experience|"
        r"years?(?:'|’)?\s+(?:of\s+)?(?:professional\s+|relevant\s+)?experience|"
        r"mehrjährig\w*\s+(?:relevant\w*\s+)?(?:berufs)?erfahrung|"
        r"langjährig\w*\s+(?:berufs)?erfahrung|"
        r"praktische\s+erfahrung"
        r")\b",
        re.IGNORECASE,
    )

    for statement in _qualification_candidate_lines(text):
        if experience_pattern.search(statement):
            return statement

    return ""



def extract_education_requirement(text):
    education_pattern = re.compile(
        r"\b("
        r"(?:abgeschlossen(?:e[snr]?)?\s+)?studium|"
        r"studiengang|hochschulabschluss|berufsabschluss|"
        r"(?:abgeschlossen(?:e[snr]?)?\s+)?ausbildung|"
        r"fachinformatiker|"
        r"(?:bachelor|master|ph\.?d\.?|doctorate|diplom)"
        r"(?:'s)?(?:[- ](?:degree|abschluss))?|"
        r"(?:degree|qualification|education)\s+(?:in|of)|"
        r"(?:completed|relevant)\s+(?:university\s+)?degree"
        r")\b",
        re.IGNORECASE,
    )

    for statement in _qualification_candidate_lines(text):
        if education_pattern.search(statement):
            return statement

    return ""


def _qualification_candidate_lines(text):
    current_section = None

    for line in text.splitlines():
        heading_text = line.strip().lstrip("#").strip().casefold()
        if heading_text in (
            "about us",
            "über uns",
            "ueber uns",
            "company",
            "who we are",
            "about the company",
            "das unternehmen",
        ):
            current_section = "intro"
            continue

        section = classify_description_heading(line)
        if section:
            current_section = section
            continue

        stripped_line = line.strip()
        if not stripped_line:
            continue

        is_heading = (
            stripped_line.startswith("#")
            or (
                not stripped_line.startswith(("-", "*", "•"))
                and len(stripped_line) < 120
                and stripped_line.endswith((":", "："))
            )
        )
        if is_heading:
            current_section = None
            continue

        if current_section in ("intro", "tasks", "benefits"):
            continue

        statement = stripped_line.lstrip("•-* ").strip()
        if statement:
            yield statement



def classify_expertise_statements(expertise_text):
    statements = []

    for line in expertise_text.splitlines():
        statement = line.strip()

        # Skip empty lines
        if not statement:
            continue

        # Remove common bullet symbols
        statement = statement.lstrip("•-* ").strip()

        if not statement:
            continue

        text = statement.casefold()

        if any(phrase in text for phrase in (
            "desirable", "ideally", "preferable", "nice to have",
            "wünschenswert", "idealerweise", "von vorteil",
            "grundkenntnisse",
            "erste erfahrungen"
        )):
            level = "Desirable"

        elif any(phrase in text for phrase in (
            "must", "required", "mandatory", "voraussetzung",
            "erforderlich", "notwendig", "zwingend",
            "setzen wir voraus", "unbedingt"
        )):
            level = "Required"

        elif any(phrase in text for phrase in (
            "profound knowledge", "very good knowledge",
            "good knowledge", "fundierte kenntnisse",
            "sehr gute kenntnisse", "gute kenntnisse",
            "erfahrung mit", "erfahrung in", "experience with",
            "experience in", "sicherer umgang",
            "kenntnisse in", "kenntnisse mit"
        )):
            level = "Strongly expected"

        else:
            level = "Unclear"

        statements.append({
            "statement": statement,
            "requirement_level": level
        })

    return statements


def extract_classified_skills(statements):
    known_skills = (
        "object-oriented programming", "functional programming",
        "machine learning", "data structures", "runtime analysis",
        "integration testing", "unit testing", "test automation",
        "cloud hosting", "cloud computing", "javascript", "typescript",
        "postgresql", "kubernetes", "mongodb", "spring boot",
        "object oriented programming", "c++", "c#", ".net", "node.js",
        "asp.net",
        "python", "java", "rust", "golang", "go", "sql", "nosql",
        "databases", "database", "apis", "api", "react", "angular",
        "vue", "django", "flask", "fastapi", "php", "mysql", "redis",
        "cassandra", "sqlite", "docker", "aws", "azure", "git", "linux",
        "html", "css", "spring", "powershell", "odoo", "erp",
        "ruby", "neo4j", "graph database", "graph databases",
        "natural language processing", "nlp",
        "large language models", "llm", "llms",
        "ai models", "artificial intelligence",
        "rest api", "restful api", "restful apis",
    )
    level_weights = {
        "Required": 4,
        "Strongly expected": 3,
        "Unclear": 2,
        "Desirable": 1
    }
    found_skills = {}

    for item in statements:
        statement = item["statement"].casefold()
        level = item["requirement_level"]

        for skill in known_skills:
            skill = skill.strip()
            pattern = r"(?<!\w)" + re.escape(skill) + r"(?!\w)"

            if re.search(pattern, statement):
                canonical_skill = normalize_candidate_skill(skill)
                current = found_skills.get(canonical_skill)
                if (
                    current is None
                    or level_weights[level] > level_weights[current]
                ):
                    found_skills[canonical_skill] = level

    return [
        {"skill": skill, "requirement_level": level}
        for skill, level in found_skills.items()
    ]


def normalize_candidate_skill(skill):
    aliases = {
        "oop": "object-oriented programming",
        "object oriented programming": "object-oriented programming",
        "apis": "api",
        "rest api": "api",
        "restful api": "api",
        "database": "databases",
        "golang": "go",
        "nodejs": "node.js",
        "nlp": "natural language processing",
        "natural language processing": "natural language processing",
    }

    normalized = skill.strip().casefold()
    return aliases.get(normalized, normalized)


def get_skill_group(skill):
    skill = normalize_candidate_skill(skill)

    skill_groups = {
        "database_knowledge": [
            "databases",
            "database",
            "sql",
            "nosql",
            "postgresql",
            "mysql",
            "mongodb"
        ],
        "programming_paradigms": [
            "object-oriented programming",
            "functional programming"
        ],
        "api_development": [
            "api",
            "api design",
            "api implementation"
        ]
    }

    for group, skills in skill_groups.items():
        if skill in skills:
            return group

    return skill


def group_job_requirements(classified_skills):
    grouped_requirements = {}

    for item in classified_skills:
        skill = item["skill"]
        level = item["requirement_level"]

        group = get_skill_group(skill)

        if group not in grouped_requirements:
            grouped_requirements[group] = []

        grouped_requirements[group].append({
            "skill": skill,
            "requirement_level": level
        })

    return grouped_requirements


def calculate_group_weights(grouped_requirements):
    weights = {
        "Required": 4,
        "Strongly expected": 3,
        "Unclear": 2,
        "Desirable": 1
    }

    group_weights = {}

    for group, skills in grouped_requirements.items():
        highest_weight = 0

        for item in skills:
            level = item["requirement_level"]
            weight = weights.get(level, 1)

            if weight > highest_weight:
                highest_weight = weight

        group_weights[group] = highest_weight

    return group_weights

def calculate_group_match(candidate, grouped_requirements):
    candidate_skills = candidate.get("skills", [])

    requirement_weights = {
        "Required": 4,
        "Strongly expected": 3,
        "Unclear": 2,
        "Desirable": 1
    }
    group_weights = calculate_group_weights(
        grouped_requirements
    )

    matched_groups = []
    unmatched_groups = []

    matched_weight = 0.0
    total_weight = sum(group_weights.values())

    for group, skills in grouped_requirements.items():
        group_weight = group_weights[group]
        unique_by_skill = {}
        for item in skills:
            skill = item["skill"]
            previous = unique_by_skill.get(skill)
            if (
                previous is None
                or requirement_weights.get(item["requirement_level"], 1)
                > requirement_weights.get(
                    previous["requirement_level"], 1
                )
            ):
                unique_by_skill[skill] = item
        unique_skills = list(unique_by_skill.values())
        exact_matches = []
        related_evidence = []
        unmatched_skills = []

        for item in unique_skills:
            skill = item["skill"]

            if find_exact_skill_match(
                skill, candidate_skills
            ):
                exact_matches.append(skill)

            else:
                unmatched_skills.append(skill)
                related = find_related_skill_evidence(
                    skill, candidate_skills
                )

                related_evidence.extend(related)

        total_skill_weight = sum(
            requirement_weights.get(item["requirement_level"], 1)
            for item in unique_skills
        )
        matched_skill_weight = sum(
            requirement_weights.get(item["requirement_level"], 1)
            for item in unique_skills
            if item["skill"] in exact_matches
        )
        earned_weight = (
            group_weight * matched_skill_weight / total_skill_weight
            if total_skill_weight
            else 0
        )

        if exact_matches:
            matched_groups.append({
                "group": group,
                "exact_matches": exact_matches,
                "unmatched_skills": unmatched_skills,
                "related_evidence": related_evidence,
                "weight": group_weight,
                "earned_weight": earned_weight
            })

            matched_weight += earned_weight

        else:
            unmatched_groups.append({
                "group": group,
                "exact_matches": [],
                "unmatched_skills": unmatched_skills,
                "related_evidence": sorted(set(related_evidence)),
                "weight": group_weight,
                "earned_weight": 0
            })

    if total_weight > 0:
        percentage = matched_weight / total_weight * 100
    else:
        percentage = 0

    return {
        "matched_groups": matched_groups,
        "unmatched_groups": unmatched_groups,
        "matched_weight": round(matched_weight, 2),
        "total_weight": total_weight,
        "match_percentage": round(percentage, 2)
    }


def find_exact_skill_match(required_skill, candidate_skills):
    normalized_required = normalize_candidate_skill(
        required_skill
    )

    normalized_candidate_skills = {
        normalize_candidate_skill(skill)
        for skill in candidate_skills
    }

    if normalized_required in normalized_candidate_skills:
        return True

    return False


def find_related_skill_evidence(required_skill, candidate_skills):
    required_group = get_skill_group(required_skill)

    related_skills = []

    for candidate_skill in candidate_skills:
        candidate_group = get_skill_group(candidate_skill)

        if (
            required_group == candidate_group
            and normalize_candidate_skill(required_skill)
            != normalize_candidate_skill(candidate_skill)
        ):
            related_skills.append(candidate_skill)

    return related_skills



def compare_candidate_with_job(candidate, requirements):
    candidate_skills = candidate.get("skills", [])

    weights = {
        "Required": 4,
        "Strongly expected": 3,
        "Unclear": 2,
        "Desirable": 1
    }

    matched_skills = []
    missing_skills = []

    for item in requirements["classified_skills"]:
        skill = item["skill"]
        level = item["requirement_level"]

        weight = weights.get(level, 1)

        exact_match = find_exact_skill_match(
            skill,
            candidate_skills
        )

        related_evidence = find_related_skill_evidence(
            skill,
            candidate_skills
        )

        if exact_match:
            matched_skills.append({
                "skill": skill,
                "requirement_level": level,
                "match_type": "Exact match",
                "related_evidence": [],
                "weight": weight
            })

        else:
            missing_skills.append({
                "skill": skill,
                "requirement_level": level,
                "match_type": "Not confirmed",
                "related_evidence": related_evidence,
                "weight": weight
            })

    grouped_requirements = group_job_requirements(
        requirements["classified_skills"]
    )
    group_report = calculate_group_match(
        candidate,
        grouped_requirements
    )

    return {
        "candidate_name": candidate.get("name"),
        "job_title": requirements["job_title"],
        "company": requirements["company"],
        "matched_skills": matched_skills,
        "missing_skills": missing_skills,
        "matched_groups": group_report["matched_groups"],
        "unmatched_groups": group_report["unmatched_groups"],
        "matched_weight": group_report["matched_weight"],
        "total_weight": group_report["total_weight"],
        "match_percentage": group_report["match_percentage"]
    }


def rank_jobs_for_candidate(
    candidate,
    jobs,
    details_fetcher=None,
    junior_only=False
):
    if details_fetcher is None:
        details_fetcher = get_job_details

    ranked_jobs = []
    skipped_jobs = []
    filtered_jobs = []
    unique_jobs = remove_duplicate_jobs(jobs)

    for job in unique_jobs:
        job_level = classify_job_level(job)
        if junior_only and job_level != "Potentially junior":
            filtered_jobs.append({
                **job,
                "filter_reason": "Title is not classified as potentially junior."
            })
            continue

        full_description = job.get("full_description")
        if isinstance(full_description, str) and full_description.strip():
            job_details = {
                "stellenangebotsTitel": job.get("job_title"),
                "firma": job.get("company"),
                "stellenangebotsBeschreibung": full_description,
            }
        else:
            job_details = details_fetcher(job.get("job_id"))

        if not job_details:
            skipped_jobs.append({
                **job,
                "skip_reason": "Full job details could not be retrieved."
            })
            continue

        requirements = extract_job_requirements(job_details)

        if requirements is None:
            skipped_jobs.append({
                **job,
                "skip_reason": "Job requirements could not be extracted."
            })
            continue

        if not requirements["classified_skills"]:
            skipped_jobs.append({
                **job,
                "skip_reason": "No classifiable skill requirements were found."
            })
            continue

        if not requirements.get("job_title"):
            requirements["job_title"] = job.get("job_title")
        if not requirements.get("company"):
            requirements["company"] = job.get("company")

        report = compare_candidate_with_job(candidate, requirements)
        ranked_jobs.append({
            **job,
            **report,
            "full_description": job_details.get("stellenangebotsBeschreibung", ""),
            "description_complete": job.get("description_complete", True),
            "experience_required": requirements["experience_required"],
            "education_required": requirements["education_required"],
            "job_level": job_level,
            "title_relevance_score": calculate_job_relevance(job),
            "requirements_source": requirements["requirements_source"],
            "classified_requirement_count": len(
                requirements["classified_skills"]
            )
        })

    ranked_jobs.sort(
        key=lambda job: (
            job["match_percentage"],
            job["title_relevance_score"]
        ),
        reverse=True,
    )

    return {
        "ranked_jobs": ranked_jobs,
        "skipped_jobs": skipped_jobs,
        "filtered_jobs": filtered_jobs,
        "duplicate_count": len(jobs) - len(unique_jobs)
    }



SKILL_ALIASES = {
    "object oriented programming": [
        "oop",
        "object-oriented programming",
        "object oriented programming"
    ],
    "database": [
        "databases",
        "database management",
        "db"
    ],
    "api": [
        "apis",
        "rest api",
        "restful api"
    ],
    "nosql": [
        "mongodb",
        "redis",
        "cassandra"
    ]
}


def normalize_skill(skill):
    normalized = skill.strip().casefold()

    normalized = normalized.replace("-", " ")
    normalized = " ".join(normalized.split())

    for canonical, aliases in SKILL_ALIASES.items():
        normalized_aliases = [
            alias.replace("-", " ").casefold()
            for alias in aliases
        ]

        if normalized == canonical.replace("-", " "):
            return canonical

        if normalized in normalized_aliases:
            return canonical

    return normalized
