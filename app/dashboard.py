import json
import sys
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agents.application_preparation_agent import prepare_application
from agents.job_search_agent import (
    JOB_SEARCH_TERMS,
    save_jobs_to_file,
    search_multiple_job_titles,
)
from agents.orchestrator import run_candidate_job_search
from app.application_tracker import (
    add_application_record,
    approve_application_by_job,
    get_all_applications,
    get_application_statistics,
    update_application_by_job,
)


REPORT_PATH = ROOT / "outputs" / "phase5_evaluation_report.json"
PROFILE_PATH = ROOT / "outputs" / "candidate_profile.json"
DEFAULT_CV_PATH = ROOT / "data" / "sample_cv.pdf"
APPLICATION_STATUSES = [
    "Prepared",
    "Applied",
    "Interview",
    "Rejected",
    "Accepted",
]


def _read_json(path):
    with path.open(encoding="utf-8") as file:
        return json.load(file)


def _load_phase5_report():
    if not REPORT_PATH.exists():
        return None
    try:
        report = _read_json(REPORT_PATH)
    except (OSError, json.JSONDecodeError) as error:
        st.error(f"Could not read the Phase 5 evaluation report: {error}")
        return None

    if not isinstance(report, dict) or not isinstance(
        report.get("ranked_jobs"), list
    ):
        st.error("The Phase 5 evaluation report has an invalid format.")
        return None
    return report


def _skill_names(skills):
    return [
        item.get("skill", "") if isinstance(item, dict) else str(item)
        for item in skills or []
    ]


def _display_job_detail(result, applications):
    job = result["job"]
    evaluation = result["candidate_evaluation"]
    suitability = result["job_suitability"]
    title = job.get("job_title") or "Untitled job"

    st.subheader(title)
    st.write(
        " · ".join(
            value
            for value in (
                job.get("company"),
                job.get("location"),
                job.get("job_level"),
            )
            if value
        )
    )
    description = job.get("full_description", "")
    if description:
        with st.expander("Full job description"):
            st.markdown(description)
    else:
        st.info("Full job description is not available for this listing.")

    match, assessment = st.columns(2)
    match.metric("Candidate match", f"{evaluation.get('job_match_percentage', 0)}%")
    assessment.metric(
        "Suitability",
        suitability.get("suitability", "Not assessed"),
    )

    if suitability.get("review_reasons"):
        st.warning(
            "Review needed: " + "; ".join(suitability["review_reasons"])
        )
    recommendations = suitability.get("recommendations", [])
    if recommendations:
        st.markdown("**Recommendations**")
        for recommendation in recommendations:
            st.markdown(f"- {recommendation}")

    matched, missing = st.columns(2)
    matched.markdown("**Matched skills**")
    matched.write(_skill_names(evaluation.get("matched_skills")))
    missing.markdown("**Skills to verify or develop**")
    missing.write(_skill_names(evaluation.get("missing_skills")))

    with st.expander("Qualification evidence"):
        st.write(
            "Experience requirement:",
            job.get("experience_required") or "Not extracted",
        )
        st.write(
            "Candidate meets experience requirement:",
            evaluation.get("meets_experience_requirement", "Unknown"),
        )
        st.write(
            "Education requirement:",
            job.get("education_required") or "Not extracted",
        )
        st.write(
            "Candidate meets education requirement:",
            evaluation.get("meets_education_requirement", "Unknown"),
        )
        st.write(
            "Classified requirements:",
            job.get("classified_requirement_count", 0),
        )
        st.write(
            "Requirement extraction source:",
            job.get("requirements_source") or "Not available",
        )

    groups = job.get("matched_groups") or []
    unmatched_groups = job.get("unmatched_groups") or []
    if groups or unmatched_groups:
        with st.expander("Grouped skill evidence"):
            for group in groups:
                st.write(
                    f"**{group.get('group', 'Skill group')}** — matched: "
                    f"{', '.join(group.get('exact_matches', [])) or 'none'}; "
                    f"related evidence: "
                    f"{', '.join(group.get('related_evidence', [])) or 'none'}"
                )
            for group in unmatched_groups:
                st.write(
                    f"**{group.get('group', 'Skill group')}** — not confirmed: "
                    f"{', '.join(group.get('unmatched_skills', [])) or 'none'}"
                )

    published = job.get("published_date")
    st.caption(
        f"Job ID: {job.get('job_id', 'not supplied')}"
        + (f" · Published: {published}" if published else "")
    )
    application_url = job.get("application_url")
    if isinstance(application_url, str) and application_url:
        parsed_url = urlparse(application_url)
        if parsed_url.scheme in ("http", "https") and parsed_url.netloc:
            st.link_button(
                "Open job listing",
                application_url,
                help="Opens the listing only; no application is submitted.",
            )
        else:
            st.warning("The listing contains an invalid application URL.")
    else:
        st.info("This listing does not include a direct application URL.")

    existing = next(
        (
            application for application in applications
            if (
                str(application.get("job_id")) == str(job.get("job_id"))
                and job.get("job_id")
            )
            or (
                application.get("job_title") == title
                and application.get("company") == job.get("company")
            )
        ),
        None,
    )
    if existing:
        st.info(f"Tracker status: {existing.get('status', 'Unknown')}")
        return

    with st.expander("Prepare an application package"):
        cv_source = st.text_input(
            "Original CV PDF path",
            value=str(DEFAULT_CV_PATH.relative_to(ROOT)),
            key=f"cv_source_{job.get('job_id', title)}",
        )
        if st.button(
            "Prepare this job",
            key=f"prepare_{job.get('job_id', title)}",
        ):
            cv_path = (ROOT / cv_source).resolve()
            if not cv_path.is_file():
                st.error(f"CV file not found: {cv_path}")
            else:
                try:
                    candidate = _read_json(PROFILE_PATH)
                    job_for_preparation = dict(job)
                    job_for_preparation["required_skills"] = list(
                        dict.fromkeys(
                            _skill_names(evaluation.get("matched_skills"))
                            + _skill_names(evaluation.get("missing_skills"))
                        )
                    )
                    preparation = prepare_application(
                        candidate,
                        job_for_preparation,
                        {
                            "candidate_evaluation": evaluation,
                            "job_suitability": suitability,
                        },
                        cv_source_path=str(cv_path),
                    )
                except (
                    OSError,
                    json.JSONDecodeError,
                    ValueError,
                    KeyError,
                ) as error:
                    st.error(f"Could not prepare this application: {error}")
                else:
                    if preparation is None:
                        st.error("Application preparation was not completed.")
                    else:
                        st.success(
                            "Application package prepared. Review it in the "
                            "Applications tab before approving."
                        )
                        st.rerun()


def _render_job_search_and_matches(report, applications):
    st.header("Search real jobs")
    with st.form("job_search_form"):
        keywords = st.multiselect(
            "Job search terms",
            JOB_SEARCH_TERMS,
            default=JOB_SEARCH_TERMS[:3],
        )
        location = st.text_input("Location", value="Deutschland")
        size = st.slider("Listings per search term", 1, 25, 10)
        search_submitted = st.form_submit_button("Search and evaluate")

    if search_submitted:
        if not keywords:
            st.error("Select at least one job search term.")
        elif not location.strip():
            st.error("Enter a search location.")
        else:
            try:
                with st.spinner("Searching listings and evaluating matches..."):
                    jobs = search_multiple_job_titles(
                        keywords=keywords,
                        location=location.strip(),
                        size=size,
                    )
                    if not jobs:
                        st.error(
                            "The job search returned no listings. Check the "
                            "network or try other search terms."
                        )
                    else:
                        save_jobs_to_file(
                            jobs,
                            file_path=str(ROOT / "outputs" / "found_jobs.json"),
                        )
                        candidate = _read_json(PROFILE_PATH)
                        run_candidate_job_search(
                            candidate,
                            jobs,
                            output_path=str(REPORT_PATH),
                        )
                        st.success(
                            "Search and evaluation complete. The new report "
                            "is displayed below."
                        )
                        st.rerun()
            except (
                OSError,
                json.JSONDecodeError,
                ValueError,
                KeyError,
            ) as error:
                st.error(f"Could not complete the job search: {error}")

    if report is None:
        st.info(
            "No Phase 5 report is available yet. Search for jobs above or run "
            "`python run_phase5.py` to evaluate saved listings."
        )
        return

    results = report["ranked_jobs"]
    if not results:
        st.info("The current report contains no evaluated job listings.")
        return

    st.header("Browse evaluated jobs")
    query = st.text_input(
        "Filter by job title, company, or location",
        key="job_filter",
    ).strip().casefold()
    statuses = sorted({
        item.get("job_suitability", {}).get("suitability", "Not assessed")
        for item in results
    })
    selected_suitabilities = st.multiselect(
        "Filter by suitability",
        statuses,
        default=statuses,
    )
    minimum_match = st.slider(
        "Minimum match",
        min_value=0,
        max_value=100,
        value=0,
        step=5,
        format="%d%%",
    )

    filtered_results = []
    for result in results:
        job = result.get("job", {})
        evaluation = result.get("candidate_evaluation", {})
        suitability = result.get("job_suitability", {}).get(
            "suitability",
            "Not assessed",
        )
        searchable = " ".join(
            str(job.get(key) or "")
            for key in ("job_title", "company", "location")
        ).casefold()
        try:
            match_percentage = float(
                evaluation.get("job_match_percentage", 0)
            )
        except (TypeError, ValueError):
            match_percentage = 0
        if (
            query in searchable
            and suitability in selected_suitabilities
            and match_percentage >= minimum_match
        ):
            filtered_results.append(result)

    if not filtered_results:
        st.info("No jobs match the selected filters.")
    else:
        table = [
            {
                "Job title": result["job"].get("job_title", "Untitled"),
                "Company": result["job"].get("company", "Not specified"),
                "Location": result["job"].get("location", "Not specified"),
                "Match": result["candidate_evaluation"].get(
                    "job_match_percentage", 0
                ),
                "Suitability": result["job_suitability"].get(
                    "suitability", "Not assessed"
                ),
                "Matched skills": ", ".join(
                    _skill_names(
                        result["candidate_evaluation"].get("matched_skills")
                    )
                ),
            }
            for result in filtered_results
        ]
        st.dataframe(table, hide_index=True, width="stretch")
        labels = [
            (
                f"{item['job'].get('job_title', 'Untitled')} — "
                f"{item['job'].get('company', 'Not specified')} "
                f"({item['candidate_evaluation'].get('job_match_percentage', 0)}%, "
                f"{item['job_suitability'].get('suitability', 'Not assessed')})"
            )
            for item in filtered_results
        ]
        selected_label = st.selectbox("Inspect a job", labels)
        selected_result = filtered_results[labels.index(selected_label)]
        _display_job_detail(selected_result, applications)

    skipped_jobs = report.get("skipped_jobs", [])
    if skipped_jobs:
        with st.expander(f"Listings needing more data ({len(skipped_jobs)})"):
            st.dataframe(
                [
                    {
                        "Job title": job.get("job_title", "Untitled"),
                        "Company": job.get("company", "Not specified"),
                        "Reason": job.get("skip_reason", "Not specified"),
                    }
                    for job in skipped_jobs
                ],
                hide_index=True,
                width="stretch",
            )


def _render_applications():
    applications = get_all_applications()
    statistics = get_application_statistics()

    st.header("Application progress")
    metrics = st.columns(6)
    for column, status in zip(
        metrics,
        ("total", "Prepared", "Applied", "Interview", "Rejected", "Accepted"),
    ):
        column.metric(
            "Total" if status == "total" else status,
            statistics.get(status, 0),
        )

    selected_status = st.selectbox(
        "Filter application tracker",
        ["All", *APPLICATION_STATUSES],
    )
    filtered_applications = [
        application for application in applications
        if (
            selected_status == "All"
            or application.get("status") == selected_status
        )
    ]
    if filtered_applications:
        st.dataframe(
            [
                {
                    "Job": application.get("job_title"),
                    "Company": application.get("company"),
                    "Status": application.get("status"),
                    "Applied": application.get("applied_at", ""),
                    "Interview": application.get("interview_date", ""),
                    "Notes": application.get("notes", ""),
                }
                for application in filtered_applications
            ],
            hide_index=True,
            width="stretch",
        )
    else:
        st.info("No applications match this status.")

    if not applications:
        return

    labels = [
        f"{item.get('job_title', 'Untitled')} — "
        f"{item.get('company', 'Not specified')} "
        f"({item.get('status', 'Unknown')})"
        for item in applications
    ]
    selected_label = st.selectbox("Manage an application", labels)
    selected = applications[labels.index(selected_label)]

    document_paths = selected.get("documents", {})
    match_review = selected.get("match_review", {})
    if match_review.get("suitability") == "Needs Review":
        reasons = match_review.get("review_reasons", [])
        st.warning(
            "This job match needs review before applying."
            + (f" Reasons: {'; '.join(reasons)}" if reasons else "")
        )

    application_url = selected.get("application_url")
    if isinstance(application_url, str) and application_url:
        parsed_url = urlparse(application_url)
        if parsed_url.scheme in ("http", "https") and parsed_url.netloc:
            st.link_button(
                "Open employer application page",
                application_url,
                help="This opens the employer's site; the app will not submit anything.",
            )
        else:
            st.warning("The saved employer application link is not a valid web URL.")
    elif selected.get("job_id"):
        st.info(
            "No direct application link was supplied. Find this role on the "
            "employer's official site before applying."
        )

    if document_paths:
        with st.expander("Review prepared documents", expanded=True):
            cover_path = Path(document_paths.get("cover_letter", ""))
            if cover_path.is_file():
                content = cover_path.read_text(encoding="utf-8")
                st.text_area("Cover letter", content, height=220, disabled=True)
                st.download_button(
                    "Download cover letter",
                    content,
                    file_name=cover_path.name,
                    mime="text/plain",
                )
            for key, label, mime in (
                ("tailored_cv", "Tailored CV", "application/pdf"),
                ("application_info", "Application information", "application/json"),
                ("cv_tailoring_plan", "CV tailoring plan", "application/json"),
            ):
                if document_paths.get(key):
                    path = Path(document_paths[key])
                    if path.is_file():
                        st.download_button(
                            f"Download {label.lower()}",
                            path.read_bytes(),
                            file_name=path.name,
                            mime=mime,
                        )
                    else:
                        st.error(f"Prepared document not found: {path}")

    if selected.get("status") == "Prepared":
        reviewed = st.checkbox(
            "I reviewed the application documents and approve this "
            "application for manual submission.",
            key="approval_confirm",
        )
        if st.button(
            "Approve for manual submission",
            disabled=(
                not reviewed
                or selected.get("submission_approved", False)
            ),
        ):
            try:
                approved = approve_application_by_job(
                    selected["candidate_name"],
                    selected["job_title"],
                    selected["company"],
                )
            except ValueError as error:
                st.error(str(error))
            else:
                if approved:
                    st.success(
                        "Approval recorded. Submit the application manually."
                    )
                    st.rerun()

    if selected.get("submission_approved"):
        st.info(
            "Approved for manual submission; no application has been submitted "
            "by this app."
        )

    st.subheader("Update application progress")
    current_status = selected.get("status", "Prepared")
    status_index = (
        APPLICATION_STATUSES.index(current_status)
        if current_status in APPLICATION_STATUSES
        else 0
    )
    new_status = st.selectbox(
        "Application status",
        APPLICATION_STATUSES,
        index=status_index,
        key="progress_status",
    )
    interview_date = None
    if new_status == "Interview":
        interview_date = st.date_input(
            "Interview date",
            value=date.fromisoformat(selected["interview_date"])
            if selected.get("interview_date")
            else date.today(),
        ).isoformat()
    notes = st.text_area(
        "Progress notes",
        value=selected.get("notes", ""),
        key=f"notes_{selected.get('job_id') or selected_label}",
    )
    manual_submission_confirmed = False
    if new_status == "Applied":
        manual_submission_confirmed = st.checkbox(
            "I have submitted this application manually through the employer.",
            key="manual_submission_confirm",
        )

    if st.button("Save application progress"):
        try:
            updated = update_application_by_job(
                selected["candidate_name"],
                selected["job_title"],
                selected["company"],
                new_status,
                manual_submission_confirmed=manual_submission_confirmed,
                notes=notes,
                interview_date=interview_date,
            )
        except ValueError as error:
            st.error(str(error))
        else:
            if updated:
                st.success("Application progress saved.")
                st.rerun()


st.set_page_config(
    page_title="AI Job Search & Application Dashboard",
    page_icon="📋",
    layout="wide",
)
st.title("AI Job Search & Application Dashboard")
st.caption(
    "Search and compare jobs, review recommendations, and track applications. "
    "Applications are never submitted automatically."
)

phase5_report = _load_phase5_report()
applications = get_all_applications()
statistics = get_application_statistics()
metrics = st.columns(4)
metrics[0].metric(
    "Evaluated jobs",
    len(phase5_report["ranked_jobs"]) if phase5_report else 0,
)
metrics[1].metric("Applications", statistics["total"])
metrics[2].metric("In progress", statistics["Applied"] + statistics["Interview"])
metrics[3].metric("Interviews", statistics["Interview"])

jobs_tab, applications_tab = st.tabs(["Jobs & match reports", "Applications"])
with jobs_tab:
    _render_job_search_and_matches(phase5_report, applications)
with applications_tab:
    _render_applications()
