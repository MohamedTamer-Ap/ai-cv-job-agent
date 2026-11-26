import argparse
import json

from agents.job_search_agent import (
    save_jobs_to_file,
    search_multiple_job_titles,
    search_provider_job_titles,
)
from app.job_providers import import_manual_listings, JobProviderError
from agents.application_preparation_agent import prepare_application
from agents.orchestrator import run_candidate_job_search


def main():
    parser = argparse.ArgumentParser(
        description="Search jobs, rank matches, and evaluate suitability."
    )
    parser.add_argument(
        "--search",
        action="store_true",
        help="Fetch fresh listings from the configured live job provider.",
    )
    parser.add_argument(
        "--provider",
        choices=[
            "bundesagentur",
            "arbeitnow",
            "adzuna",
            "jooble",
            "approved_partner",
            "public_apis",
            "manual",
        ],
        default="bundesagentur",
        help="Live listing provider (default: bundesagentur).",
    )
    parser.add_argument(
        "--import-file",
        help="JSON file containing live listings when using --provider manual.",
    )
    parser.add_argument(
        "--location",
        default="Deutschland",
        help="Search location (default: Deutschland).",
    )
    parser.add_argument(
        "--size",
        type=int,
        default=10,
        help="Maximum results per search term (default: 10).",
    )
    parser.add_argument(
        "--greenhouse-board",
        action="append",
        default=[],
        help="Public Greenhouse board URL (repeat for multiple companies).",
    )
    parser.add_argument(
        "--lever-board",
        action="append",
        default=[],
        help="Public Lever board URL (repeat for multiple companies).",
    )
    parser.add_argument(
        "--junior-only",
        action="store_true",
        help="Only evaluate listings classified as potentially junior.",
    )
    parser.add_argument(
        "--prepare-job",
        help=(
            "Explicitly prepare the selected evaluated job by ID, including "
            "a cover letter, tailoring plan, and application tracker record."
        ),
    )
    parser.add_argument(
        "--cv-source",
        default="data/sample_cv.pdf",
        help=(
            "Original PDF CV used for the selected application package "
            "(default: data/sample_cv.pdf)."
        ),
    )
    args = parser.parse_args()

    with open("outputs/candidate_profile.json", "r", encoding="utf-8") as file:
        candidate = json.load(file)

    if args.search:
        if args.provider in (
            "arbeitnow",
            "adzuna",
            "jooble",
            "approved_partner",
            "public_apis",
        ):
            try:
                jobs = search_provider_job_titles(
                    provider=args.provider,
                    location=args.location,
                    size=args.size,
                    greenhouse_boards=args.greenhouse_board,
                    lever_boards=args.lever_board,
                )
            except JobProviderError as error:
                parser.error(str(error))
        elif args.provider == "manual":
            if not args.import_file:
                parser.error("--import-file is required with --provider manual.")
            try:
                with open(args.import_file, "r", encoding="utf-8") as file:
                    jobs = import_manual_listings(json.load(file))
            except (OSError, json.JSONDecodeError, JobProviderError) as error:
                parser.error(str(error))
        else:
            jobs = search_multiple_job_titles(
                location=args.location,
                size=args.size,
            )
        if not jobs:
            parser.error("Job search returned no listings; nothing was evaluated.")
        save_jobs_to_file(jobs)
    else:
        with open("outputs/found_jobs.json", "r", encoding="utf-8") as file:
            jobs = json.load(file)

    if not jobs:
        parser.error("No job listings found in outputs/found_jobs.json.")

    report = run_candidate_job_search(
        candidate,
        jobs,
        junior_only=args.junior_only,
    )

    print(f"Evaluated {len(report['ranked_jobs'])} jobs.")
    print(f"Skipped {len(report['skipped_jobs'])} jobs.")
    print(f"Filtered {len(report['filtered_jobs'])} jobs.")
    print("Saved report to outputs/phase5_evaluation_report.json")

    if args.prepare_job:
        selected = next(
            (
                result for result in report["ranked_jobs"]
                if str(result["job"].get("job_id")) == args.prepare_job
            ),
            None,
        )
        if selected is None:
            parser.error(
                f"Job ID {args.prepare_job!r} was not in the evaluated results."
            )

        evaluation = selected["candidate_evaluation"]
        suitability = selected["job_suitability"]
        job = dict(selected["job"])
        job["required_skills"] = list(dict.fromkeys(
            evaluation["matched_skills"] + evaluation["missing_skills"]
        ))
        preparation = prepare_application(
            candidate,
            job,
            {
                "candidate_evaluation": evaluation,
                "job_suitability": suitability,
            },
            cv_source_path=args.cv_source,
        )
        if preparation is None:
            print("Application preparation was not completed.")
        else:
            print("Application preparation completed for the selected job.")
            print("Cover letter:", preparation["cover_letter_path"])
            print("Tailored CV:", preparation["tailored_cv_path"])
            print("CV tailoring plan:", preparation["cv_tailoring_plan_path"])
            print("Application info:", preparation["application_info_path"])
            print(
                "Review all materials in the dashboard and approve the "
                "application before submitting it manually."
            )

    for number, result in enumerate(report["ranked_jobs"], start=1):
        evaluation = result["candidate_evaluation"]
        suitability = result["job_suitability"]
        print(
            f"{number}. {evaluation['job_title']} - "
            f"{evaluation['job_match_percentage']}% - "
            f"{suitability['suitability']}"
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
