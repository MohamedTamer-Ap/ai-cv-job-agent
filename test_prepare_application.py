import json

from agents.orchestrator import run_job_evaluation
from app.application_tracker import prepare_application_from_evaluation

with open("outputs/candidate_profile.json", "r") as file:
    candidate = json.load(file)

with open("data/job_description.json", "r") as file:
    job = json.load(file)

evaluation = run_job_evaluation(candidate, job)

application = prepare_application_from_evaluation(
    candidate,
    job,
    evaluation
)

if application:
    print("\nApplication added to tracker:")
    print(application)