import re

from app.cv_tailoring import identify_relevant_skills


def _german_education_phrase(education):
    bachelor = re.fullmatch(
        r"\s*bachelor(?:'s)?\s+(?:degree\s+)?in\s+(.+?)\s*",
        education,
        flags=re.IGNORECASE,
    )
    if bachelor:
        return f"einen Bachelorabschluss in {bachelor.group(1)}"
    return f"den Abschluss „{education}“"


def _german_experience_phrase(experience):
    years = re.fullmatch(
        r"\s*(\d+)\s*(?:years?|jahre?)\s*",
        experience,
        flags=re.IGNORECASE,
    )
    if years:
        return f"{years.group(1)} Jahre Erfahrung"
    return f"die Angabe „{experience}“ zu meiner Erfahrung"


def _german_role_fit_paragraph(candidate, job, relevant_skills):
    requirement = str(job.get("experience_required") or "").casefold()
    has_python = any(skill.casefold() == "python" for skill in relevant_skills)
    if (
        has_python
        and "debug" in requirement
        and ("programm" in requirement or "code" in requirement)
    ):
        role_interest = (
            "Die Verbindung von Python-Entwicklung, Programmierung und "
            "Debugging in Ihrer Ausschreibung spricht mich besonders an."
        )
    else:
        role_interest = (
            f"Der Schwerpunkt Ihrer Position auf {', '.join(relevant_skills)} "
            "spricht mich besonders an."
            if relevant_skills
            else "Die Aufgaben Ihrer ausgeschriebenen Position haben mein "
            "Interesse geweckt."
        )

    if len(relevant_skills) == 1:
        skill_evidence = (
            f"{relevant_skills[0]} ist als Kenntnis in meinem Lebenslauf "
            "aufgeführt."
        )
    elif relevant_skills:
        skill_evidence = (
            "Zu meinen im Lebenslauf aufgeführten Kenntnissen gehören "
            f"{', '.join(relevant_skills)}."
        )
    else:
        skill_evidence = ""

    education = str(candidate.get("education") or "").strip()
    education_requirement = str(job.get("education_required") or "").casefold()
    bachelor = re.fullmatch(
        r"\s*bachelor(?:'s)?\s+(?:degree\s+)?in\s+(.+?)\s*",
        education,
        flags=re.IGNORECASE,
    )
    if bachelor and "studium" in education_requirement:
        education_evidence = (
            f"Mein Bachelorabschluss in {bachelor.group(1)} ist für das in "
            "Ihrer Ausschreibung genannte IT-Studium relevant."
        )
    elif education:
        education_evidence = (
            f"Mein Lebenslauf führt {_german_education_phrase(education)} auf."
        )
    else:
        education_evidence = ""

    experience = str(candidate.get("experience") or "").strip()
    experience_evidence = (
        f"Mein Lebenslauf nennt außerdem "
        f"{_german_experience_phrase(experience)}."
        if experience
        else ""
    )
    return " ".join(
        part
        for part in (
            role_interest,
            skill_evidence,
            education_evidence,
            experience_evidence,
        )
        if part
    )


def _is_german_job(job):
    evidence = " ".join(
        str(job.get(key) or "")
        for key in (
            "job_title",
            "experience_required",
            "education_required",
        )
    ).casefold()
    german_indicators = (
        "du ",
        "dein",
        "erfahrung",
        "studium",
        "ausbildung",
        "abgeschlossenes",
        "kenntnisse",
    )
    return any(indicator in evidence for indicator in german_indicators)


def generate_cover_letter(candidate, job):
    candidate_name = str(candidate.get("name") or "Applicant").strip()
    job_title = str(job.get("job_title") or "the advertised position").strip()
    company = str(job.get("company") or "your company").strip()
    location = str(job.get("location") or "").strip()
    is_german = _is_german_job(job)
    relevant_skills = identify_relevant_skills(candidate, job)
    skills_text = ", ".join(relevant_skills)
    education = str(candidate.get("education") or "").strip()
    experience = str(candidate.get("experience") or "").strip()

    if is_german:
        greeting = f"Sehr geehrtes Recruiting-Team von {company},"
        subject = f"Betreff: Bewerbung als {job_title}"
        opening = (
            f"hiermit bewerbe ich mich um die Position "
            f"{job_title}"
            + (f" in {location}" if location else "")
            + f" bei {company}."
        )
        paragraphs = [
            _german_role_fit_paragraph(candidate, job, relevant_skills),
            "Gern erläutere ich im persönlichen Gespräch, wie mein bisheriger "
            "Hintergrund zu den Anforderungen Ihrer Position passt.",
        ]
        closing = (
            "Über die Gelegenheit zu einem persönlichen Gespräch freue ich "
            "mich."
        )
        signoff = "Mit freundlichen Grüßen"
    else:
        greeting = f"Dear Hiring Team at {company},"
        opening = (
            f"I am applying for the {job_title} position"
            + (f" in {location}" if location else "")
            + f" at {company}."
        )
        paragraphs = []
        if skills_text:
            paragraphs.append(
                f"My CV lists {skills_text} among my skills. I am interested "
                f"in applying this background to the {job_title} role."
            )
        else:
            paragraphs.append(
                f"The responsibilities of the {job_title} role are of "
                "particular interest to me."
            )
        background = []
        if education:
            background.append(education)
        if experience:
            background.append(f"{experience} of experience")
        if background:
            paragraphs.append(
                "My CV also includes "
                + " and ".join(background)
                + ". I would welcome the opportunity to discuss how my "
                "background relates to the role's requirements."
            )
        else:
            paragraphs.append(
                "I would welcome the opportunity to discuss how my "
                "background relates to the role's requirements."
            )
        closing = "Thank you for considering my application."
        signoff = "Kind regards,"

    return "\n\n".join(
        [
            greeting,
            *([subject] if is_german else []),
            opening,
            *paragraphs,
            closing,
            signoff,
            candidate_name,
        ]
    )
