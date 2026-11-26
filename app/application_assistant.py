import re


_PROFILE_ANSWER_FIELDS = {
    "salary_expectation": "Salary expectation",
    "availability": "Availability",
    "work_authorization": "Work authorization",
}


def build_saved_application_answers(candidate):
    answers = {
        label: str(candidate[key]).strip()
        for key, label in _PROFILE_ANSWER_FIELDS.items()
        if str(candidate.get(key) or "").strip()
    }

    languages = str(candidate.get("languages") or "")
    german_level = re.search(
        r"\bGerman\s*[-–]\s*(A1|A2|B1|B2|C1|C2)"
        r"(?:\s*[-–]\s*(A1|A2|B1|B2|C1|C2))?\b",
        languages,
        re.IGNORECASE,
    )
    if german_level:
        answers["German level"] = "–".join(
            part.upper()
            for part in german_level.groups()
            if part
        )
    elif str(candidate.get("german_level") or "").strip():
        answers["German level"] = str(candidate["german_level"]).strip()
    return answers


def validate_application_answers(answers, candidate):
    profile_answers = {
        _normalize_answer_key(key): value
        for key, value in build_saved_application_answers(candidate).items()
    }
    errors = []
    warnings = []

    for label, raw_value in (answers or {}).items():
        value = str(raw_value or "").strip()
        if not value:
            errors.append(f"{label} is empty.")
            continue
        if _contains_template_placeholder(value):
            errors.append(f"{label} contains a template placeholder.")
            continue

        normalized_label = _normalize_answer_key(label)
        critical_key = _critical_answer_key(normalized_label)
        if critical_key:
            expected = profile_answers.get(critical_key)
            if not expected:
                errors.append(
                    f"{label} is missing from the saved profile; add it "
                    "there before running the agent."
                )
            elif _normalize_answer_value(value) != _normalize_answer_value(
                expected
            ):
                errors.append(
                    f"{label} conflicts with the saved profile value."
                )
            continue

        warnings.append(
            f"{label} is a user-provided answer and is not verified against "
            "a saved profile field."
        )

    return {"errors": errors, "warnings": warnings}


def _contains_template_placeholder(value):
    if "[" in value or "]" in value or re.search(r"\bTBD\b", value, re.I):
        return True
    if re.search(r"<[^>]+>|\{[^}]+\}", value):
        return True
    if re.search(r"\b(?:your answer|insert\s+\w+|to be determined)\b", value, re.I):
        return True
    return bool(
        re.search(
            r"\b(?=[A-Za-z0-9.+-]*[A-Za-z])[A-Za-z0-9.+-]+"
            r"\s*/\s*(?=[A-Za-z0-9.+-]*[A-Za-z])[A-Za-z0-9.+-]+\b",
            value,
        )
    )


def _normalize_answer_key(value):
    return re.sub(r"[^a-z0-9]+", " ", str(value or "").casefold()).strip()


def _normalize_answer_value(value):
    return " ".join(
        re.sub(r"[-–—/]", " ", str(value or "").casefold()).split()
    )


def _critical_answer_key(label):
    if "salary" in label or "compensation" in label or "remuneration" in label:
        return "salary expectation"
    if "availability" in label or "start date" in label or "notice period" in label:
        return "availability"
    if (
        "work authorization" in label
        or "work permit" in label
        or "eligible to work" in label
    ):
        return "work authorization"
    if "german" in label and ("level" in label or "proficiency" in label):
        return "german level"
    return None
