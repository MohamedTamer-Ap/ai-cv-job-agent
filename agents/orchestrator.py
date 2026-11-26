
import json

from agents.candidate_evaluation_agent import evaluate_candidate_for_job
from agents.job_search_agent import rank_jobs_for_candidate
from agents.job_suitability_agent import assess_job_suitability


def run_job_evaluation(
    candidate,
    job,
    matching_report=None,
    output_path="outputs/final_evaluation_report.json",
):
    evaluation = evaluate_candidate_for_job(
        candidate,
        job,
        matching_report=matching_report,
    )
    suitability = assess_job_suitability(evaluation)

    final_report = {
        "candidate_evaluation": evaluation,
        "job_suitability": suitability
    }

    if output_path:
        with open(output_path, "w", encoding="utf-8") as file:
            json.dump(final_report, file, indent=4, ensure_ascii=False)

    return final_report

def run_candidate_job_search(
    candidate,
    jobs,
    details_fetcher=None,
    junior_only=False,
    output_path="outputs/phase5_evaluation_report.json",
):
    ranking = rank_jobs_for_candidate(
        candidate,
        jobs,
        details_fetcher=details_fetcher,
        junior_only=junior_only,
    )

    evaluations = []
    for job in ranking["ranked_jobs"]:
        evaluation = run_job_evaluation(
            candidate,
            job,
            matching_report=job,
            output_path=None,
        )
        if job.get("description_complete") is False:
            suitability = evaluation["job_suitability"]
            suitability["suitability"] = "Needs Review"
            suitability["review_reasons"].append(
                "only a job description snippet was available"
            )
            suitability["recommendations"].append(
                "Review the full original listing before relying on this match."
            )
        evaluations.append({
            "job": job,
            **evaluation,
        })

    final_report = {
        "candidate_name": candidate.get("name", "Unknown"),
        "ranked_jobs": evaluations,
        "skipped_jobs": ranking["skipped_jobs"],
        "filtered_jobs": ranking["filtered_jobs"],
        "duplicate_count": ranking["duplicate_count"],
    }

    with open(output_path, "w", encoding="utf-8") as file:
        json.dump(final_report, file, indent=4, ensure_ascii=False)

    return final_report
