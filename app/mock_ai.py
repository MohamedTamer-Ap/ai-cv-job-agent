
def generate_mock_response(prompt):
    """
    Simulate an AI response without making an API call.
    """

    prompt = prompt.lower()

    if "python function" in prompt:
        return (
            "A Python function is a reusable block of code "
            "that performs a specific task."
        )

    elif "cv" in prompt or "resume" in prompt:
        return (
            "A good CV should clearly present your skills, "
            "work experience, education, and achievements."
        )

    elif "cover letter" in prompt:
        return (
            "A cover letter should explain your interest "
            "in a role and connect your relevant experience "
            "to the job requirements."
        )

    else:
        return (
            "This is a simulated AI response. "
            "We will connect a real AI model later."
        )
