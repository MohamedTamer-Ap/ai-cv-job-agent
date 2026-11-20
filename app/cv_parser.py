
def parse_cv_text(text):

    candidate = {
        "name": "",
        "email": "",
        "skills": [],
        "experience": "",
        "education": ""
    }

    lines = text.split("\n")

    for line in lines:

        # Remove PDF bullet characters
        line = line.replace("●", "").replace("\u200b", "").strip()

        if line.startswith("Name:"):
            candidate["name"] = line.split(":", 1)[1].strip()

        elif line.startswith("Email:"):
            candidate["email"] = line.split(":", 1)[1].strip()

        elif line.startswith("Skills:"):
            skills_text = line.split(":", 1)[1]
            candidate["skills"] = [
                skill.strip() for skill in skills_text.split(",")
            ]

        elif line.startswith("Experience:"):
            candidate["experience"] = line.split(":", 1)[1].strip()

        elif line.startswith("Education:"):
            candidate["education"] = line.split(":", 1)[1].strip()

    return candidate
