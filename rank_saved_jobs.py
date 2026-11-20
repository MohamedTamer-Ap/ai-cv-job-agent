import argparse
import json

from agents.job_search_agent import (
    rank_jobs_for_candidate,
    remove_duplicate_jobs,
    save_jobs_to_file,
    search_multiple_job_titles,
)


def main():
    parser = argparse.ArgumentParser(
        description="Extract requirements from job listings and rank them."
    )
    parser.add_argument(
        "--search",
        action="store_true",
        help="Search the live German Federal Employment Agency API first.",
    )
    parser.add_argument(
        "--location",
        default="Deutschland",
        help="Location used for live searches (default: Deutschland).",
    )
    parser.add_argument(
        "--size",
        type=int,
        default=10,
        help="Maximum results per search term (default: 10).",
    )
    parser.add_argument(
        "--junior-only",
        action="store_true",
        help="Only rank listings whose titles indicate junior-level work.",
    )
    args = parser.parse_args()

    with open("outputs/candidate_profile.json", "r", encoding="utf-8") as file:
        candidate = json.load(file)

    if args.search:
        jobs = search_multiple_job_titles(
            location=args.location,
            size=args.size,
        )
        if not jobs:
            print("No listings were returned; existing saved jobs were left unchanged.")
            return 1
        save_jobs_to_file(remove_duplicate_jobs(jobs))
    else:
        with open("outputs/found_jobs.json", "r", encoding="utf-8") as file:
            jobs = json.load(file)

    if not jobs:
        print("No jobs to rank. Run with --search or populate outputs/found_jobs.json.")
        return 1

    results = rank_jobs_for_candidate(
        candidate,
        jobs,
        junior_only=args.junior_only,
    )

    with open("outputs/ranked_jobs.json", "w", encoding="utf-8") as file:
        json.dump(results, file, indent=4, ensure_ascii=False)

    print(f"Ranked {len(results['ranked_jobs'])} jobs.")
    print(f"Skipped {len(results['skipped_jobs'])} jobs.")
    print(f"Filtered by title: {len(results['filtered_jobs'])} jobs.")
    print(f"Duplicate listings removed: {results['duplicate_count']}.")
    print("Saved results to outputs/ranked_jobs.json")

    for number, job in enumerate(results["ranked_jobs"], start=1):
        print(
            f"{number}. {job.get('job_title', 'Untitled job')} "
            f"at {job.get('company', 'Unknown company')} - "
            f"{job['match_percentage']}% "
            f"({job['classified_requirement_count']} extracted skills; "
            f"title relevance {job['title_relevance_score']})"
        )

    if results["skipped_jobs"]:
        print("\nSkipped listings:")
        for job in results["skipped_jobs"]:
            print(
                f"- {job.get('job_title', 'Untitled job')}: "
                f"{job['skip_reason']}"
            )

    if results["filtered_jobs"]:
        print("\nFiltered listings:")
        for job in results["filtered_jobs"]:
            print(
                f"- {job.get('job_title', 'Untitled job')}: "
                f"{job['filter_reason']}"
            )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
