import html
import json
import sys
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

import pymupdf
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) in sys.path:
    sys.path.remove(str(ROOT))
sys.path.insert(0, str(ROOT))

from agents.application_preparation_agent import prepare_application
from agents.job_search_agent import (
    JOB_SEARCH_TERMS,
    save_jobs_to_file,
    search_multiple_job_titles,
)
from agents.orchestrator import run_candidate_job_search
from app.job_providers import JobProviderError, import_manual_listings
from app.job_import import import_job, parse_job_alert_email_jobs
from app.cv_profile import extract_candidate_profile, save_uploaded_cv
from app.application_tracker import (
    add_application_record,
    approve_application_by_job,
    get_all_applications,
    get_application_statistics,
    record_execution_result_by_job,
    update_application_by_job,
)
from app.agents.execution_agent import (
    ExecutionConfig,
    get_execution_history,
    get_execution_run_manager,
    set_execution_kill_switch,
)
from app.application_verifier import verify_application_materials


REPORT_PATH = ROOT / "outputs" / "phase5_evaluation_report.json"
PROFILE_PATH = ROOT / "outputs" / "candidate_profile.json"
DEFAULT_CV_PATH = ROOT / "data" / "sample_cv.pdf"
ACTIVE_CV_PATH = ROOT / "outputs" / "active_cv.pdf"
APPLICATION_STATUSES = [
    "Prepared",
    "Applied",
    "Unconfirmed",
    "Interview",
    "Rejected",
    "Accepted",
]


def _read_json(path):
    with path.open(encoding="utf-8") as file:
        return json.load(file)


def _selected_cv_path():
    if ACTIVE_CV_PATH.is_file():
        return ACTIVE_CV_PATH
    return DEFAULT_CV_PATH


def _render_cv_workspace():
    st.header("Your CV")
    st.caption(
        "CV files stay on this computer in the project's ignored outputs "
        "folder. They are not sent to job providers."
    )
    uploaded_cv = st.file_uploader(
        "Upload a CV PDF",
        type=["pdf"],
        key="candidate_cv_upload",
    )

    profile = None
    profile_error = None
    if uploaded_cv is not None:
        pdf_bytes = uploaded_cv.getvalue()
        try:
            save_uploaded_cv(pdf_bytes, ACTIVE_CV_PATH)
        except (OSError, ValueError) as error:
            st.error(f"Could not use this CV: {error}")
            return
        try:
            profile = extract_candidate_profile(pdf_bytes)
        except ValueError as error:
            profile_error = str(error)
        st.success(f"Uploaded CV: {uploaded_cv.name}")
    else:
        selected_path = _selected_cv_path()
        if not selected_path.is_file():
            st.info("Upload a PDF CV to preview it and build your profile.")
            return
        st.caption(f"Currently selected: {selected_path.name}")

    selected_path = _selected_cv_path()
    with pymupdf.open(selected_path) as document:
        page_number = 1
        if len(document) > 1:
            page_number = st.slider(
                "Preview page",
                min_value=1,
                max_value=len(document),
                value=1,
                key="cv_preview_page",
            )
        page = document.load_page(page_number - 1)
        preview = page.get_pixmap(
            matrix=pymupdf.Matrix(1.4, 1.4),
            alpha=False,
        ).tobytes("png")
        st.image(preview, caption=f"Page {page_number} of {len(document)}")
    st.download_button(
        "Download current CV",
        selected_path.read_bytes(),
        file_name=selected_path.name,
        mime="application/pdf",
        key="download_current_cv",
    )

    if profile_error:
        st.warning(
            "The PDF was saved and can be viewed, but its profile could not "
            f"be extracted: {profile_error}"
        )

    if profile is not None:
        with st.expander("Extracted profile preview", expanded=True):
            st.write("**Name:**", profile.get("name") or "Not detected")
            st.write("**Email:**", profile.get("email") or "Not detected")
            st.write("**Skills:**", ", ".join(profile["skills"]))
            st.write(
                "**Education:**",
                profile.get("education") or "Not detected",
            )
            st.write(
                "**Experience:**",
                profile.get("experience") or "Not detected",
            )
            if profile.get("languages"):
                st.write("**Languages:**", profile["languages"])
            if profile.get("projects"):
                st.write("**Projects:**", profile["projects"])

        if st.button("Use this CV profile for matching"):
            profile["source_cv"] = uploaded_cv.name
            PROFILE_PATH.parent.mkdir(parents=True, exist_ok=True)
            PROFILE_PATH.write_text(
                json.dumps(profile, indent=4, ensure_ascii=False),
                encoding="utf-8",
            )
            st.success(
                "Candidate profile updated. Future job searches will use "
                "the extracted CV profile."
            )
            st.rerun()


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


def _evaluate_and_save_jobs(jobs):
    if not PROFILE_PATH.is_file():
        raise FileNotFoundError(
            "Upload a CV and save its extracted profile before importing jobs."
        )
    candidate = _read_json(PROFILE_PATH)
    if not isinstance(candidate, dict):
        raise ValueError("The saved candidate profile has an invalid format.")
    save_jobs_to_file(
        jobs,
        file_path=str(ROOT / "outputs" / "found_jobs.json"),
    )
    return run_candidate_job_search(
        candidate,
        jobs,
        output_path=str(REPORT_PATH),
    )


def _render_application_documents(application, job):
    st.header("Application workspace")
    st.caption(
        "Review each generated document below. Materials are saved locally "
        "and are not submitted automatically."
    )

    documents = application.get("documents", {})

    with st.expander("Tailored CV", expanded=True):
        cv_path = Path(documents.get("tailored_cv", ""))
        if cv_path.is_file():
            try:
                with pymupdf.open(cv_path) as document:
                    st.caption(f"{cv_path.name} · {len(document)} page(s)")
                    page_number = 1
                    if len(document) > 1:
                        page_number = st.slider(
                            "Preview CV page",
                            min_value=1,
                            max_value=len(document),
                            value=1,
                            key=f"prepared_cv_page_{job.get('job_id', job.get('job_title'))}",
                        )
                    page = document.load_page(page_number - 1)
                    image = page.get_pixmap(
                        matrix=pymupdf.Matrix(1.3, 1.3),
                        alpha=False,
                    ).tobytes("png")
                    st.image(
                        image,
                        caption=f"Page {page_number} of {len(document)}",
                        width="stretch",
                    )
            except (OSError, pymupdf.FileDataError) as error:
                st.error(f"Could not preview the tailored CV: {error}")
            st.download_button(
                f"Download {cv_path.name}",
                cv_path.read_bytes(),
                file_name=cv_path.name,
                mime="application/pdf",
                key=f"download_cv_{job.get('job_id', job.get('job_title'))}",
                type="primary",
            )
        else:
            st.info("The tailored CV is not available yet.")

    with st.expander("Cover letter"):
        letter_path = Path(documents.get("cover_letter", ""))
        if letter_path.is_file():
            try:
                with pymupdf.open(letter_path) as letter_document:
                    letter = "\n".join(
                        page.get_text() for page in letter_document
                    )
            except (OSError, pymupdf.FileDataError) as error:
                st.error(f"Could not read the cover letter: {error}")
            else:
                st.markdown("#### Cover letter preview")
                st.caption(letter_path.name)
                st.text_area(
                    "Generated cover letter",
                    letter,
                    height=320,
                    disabled=True,
                    label_visibility="collapsed",
                    key=f"letter_preview_{job.get('job_id', job.get('job_title'))}",
                )
                st.download_button(
                    f"Download {letter_path.name}",
                    letter_path.read_bytes(),
                    file_name=letter_path.name,
                    mime="application/pdf",
                    key=f"download_letter_{job.get('job_id', job.get('job_title'))}",
                    type="primary",
                )
        else:
            st.info("The cover letter is not available yet.")

    with st.expander("Application details"):
        details_path = Path(documents.get("application_info", ""))
        if details_path.is_file():
            try:
                details = json.loads(details_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as error:
                st.error(f"Could not read application details: {error}")
            else:
                st.markdown("#### Application details")
                st.json(details, expanded=True)
                st.download_button(
                    "Download application details",
                    json.dumps(details, indent=2, ensure_ascii=False),
                    file_name=details_path.name,
                    mime="application/json",
                    key=f"download_details_{job.get('job_id', job.get('job_title'))}",
                )
        else:
            st.info("Application details are not available yet.")

    with st.expander("CV tailoring plan"):
        plan_path = Path(documents.get("cv_tailoring_plan", ""))
        if plan_path.is_file():
            try:
                plan = json.loads(plan_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as error:
                st.error(f"Could not read the CV tailoring plan: {error}")
            else:
                st.markdown("#### CV tailoring plan")
                st.json(plan, expanded=True)
                st.download_button(
                    "Download tailoring plan",
                    json.dumps(plan, indent=2, ensure_ascii=False),
                    file_name=plan_path.name,
                    mime="application/json",
                    key=f"download_plan_{job.get('job_id', job.get('job_title'))}",
                )
        else:
            st.info("The CV tailoring plan is not available yet.")


def _display_job_detail(result, applications):
    job = result["job"]
    evaluation = result["candidate_evaluation"]
    suitability = result["job_suitability"]
    title = job.get("job_title") or "Untitled job"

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
    application_status = (
        existing.get("status", "Prepared") if existing else "Not prepared"
    )
    st.markdown(
        """
        <style>
        .application-status-pill {
            display: inline-block;
            border-radius: 999px;
            padding: 0.3rem 0.7rem;
            background: rgba(49, 51, 63, 0.08);
            color: #31333f;
            font-size: 0.82rem;
            font-weight: 600;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )
    with st.container(border=True):
        header, match_column = st.columns([4, 1.2])
        with header:
            st.caption("JOB APPLICATION WORKSPACE")
            st.markdown(
                f"## {html.escape(title)}",
                unsafe_allow_html=True,
            )
            company_line = " · ".join(
                value
                for value in (
                    job.get("company"),
                    job.get("location"),
                    job.get("job_level"),
                )
                if value
            )
            st.markdown(company_line or "Company and location not provided")
        with match_column:
            st.metric(
                "Match score",
                f"{evaluation.get('job_match_percentage', 0)}%",
            )
            st.markdown(
                '<span class="application-status-pill">'
                f"{html.escape(str(application_status))}"
                "</span>",
                unsafe_allow_html=True,
            )
        st.caption(
            "Suitability · "
            + str(suitability.get("suitability", "Not assessed"))
        )
    description = job.get("full_description", "")
    if description:
        with st.expander("Full job description"):
            st.markdown(description)
        if not job.get("description_complete", True):
            st.caption(
                "The provider returned only a description snippet. "
                "Verify requirements against the original listing."
            )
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

    if existing:
        st.success(
            f"Application package saved · Status: "
            f"{existing.get('status', 'Prepared')}"
        )
        _render_application_documents(existing, job)
        return

    st.markdown("### Prepare application")
    st.caption(
        "Prepare and save a tailored CV, cover letter, application details, "
        "and a tailoring plan for this role. Review the saved documents "
        "before approving anything for manual submission."
    )
    with st.container(border=True):
        cv_source = st.text_input(
            "Source CV PDF",
            value=str(_selected_cv_path().relative_to(ROOT)),
            help="The selected PDF is used to prepare the application documents.",
            key=f"cv_source_{job.get('job_id', title)}",
        )
        prepare_column, note_column = st.columns([1.2, 3])
        with prepare_column:
            prepare_clicked = st.button(
                "Prepare application package",
                key=f"prepare_{job.get('job_id', title)}",
                type="primary",
                use_container_width=True,
            )
        with note_column:
            st.caption(
                "Your documents are saved locally and the tracker records "
                "this application as Prepared. Nothing is submitted."
            )
        if prepare_clicked:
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
                    JobProviderError,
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
    with st.expander("Import a job or alert", expanded=False):
        st.caption(
            "Only public Greenhouse and Lever pages are fetched. For LinkedIn, "
            "Indeed, login-protected, or other unsupported pages, paste the "
            "posting text instead. Alert emails are imported from an uploaded "
            ".eml file; no mailbox connection is configured."
        )
        with st.form("import_job_form"):
            imported_url = st.text_input(
                "Public job URL (optional)",
                key="import_job_url",
            )
            imported_text = st.text_area(
                "Job posting text",
                key="import_job_text",
                height=180,
            )
            import_submitted = st.form_submit_button("Import job")
        if import_submitted:
            try:
                imported_job = import_job(imported_url, imported_text)
                _evaluate_and_save_jobs([imported_job])
            except (
                OSError,
                json.JSONDecodeError,
                ValueError,
                KeyError,
                JobProviderError,
            ) as error:
                st.error(f"Could not import this job: {error}")
            else:
                st.success(
                    "Job imported and evaluated. Review its match report below."
                )
                st.rerun()

        alert_upload = st.file_uploader(
            "Import a saved job-alert email (.eml)",
            type=["eml"],
            key="job_alert_email",
        )
        if alert_upload is not None and st.button(
            "Import alert email",
            key="import_alert_email",
        ):
            try:
                imported_jobs = parse_job_alert_email_jobs(alert_upload.getvalue())
                _evaluate_and_save_jobs(imported_jobs)
            except (
                OSError,
                json.JSONDecodeError,
                ValueError,
                KeyError,
                JobProviderError,
            ) as error:
                st.error(f"Could not import this job alert: {error}")
            else:
                st.success(
                    "Job alert imported and evaluated. Review its match report below."
                )
                st.rerun()

    with st.form("job_search_form"):
        provider = st.selectbox(
            "Listing provider",
            [
                "Federal Employment Agency",
                "Arbeitnow",
                "Public APIs + ATS boards",
                "Adzuna",
                "Jooble",
                "Approved API partner",
                "Manual JSON import",
            ],
        )
        keywords = st.multiselect(
            "Job search terms",
            JOB_SEARCH_TERMS,
            default=JOB_SEARCH_TERMS[:3],
        )
        location = st.text_input("Location", value="Deutschland")
        size = st.slider("Listings per search term", 1, 25, 10)
        greenhouse_boards_text = st.text_input(
            "Greenhouse board URLs (optional, comma-separated)",
            help="Use public boards.greenhouse.io URLs for known companies.",
        )
        lever_boards_text = st.text_input(
            "Lever board URLs (optional, comma-separated)",
            help="Use public jobs.lever.co URLs for known companies.",
        )
        manual_upload = st.file_uploader(
            "Manual listings JSON",
            type=["json"],
            key="manual_job_listings",
        )
        search_submitted = st.form_submit_button("Search and evaluate")

    if search_submitted:
        if not keywords:
            st.error("Select at least one job search term.")
        elif not location.strip():
            st.error("Enter a search location.")
        else:
            try:
                with st.spinner("Searching listings and evaluating matches..."):
                    if provider == "Manual JSON import":
                        if manual_upload is None:
                            st.error("Upload a JSON file containing listings.")
                            return
                        jobs = import_manual_listings(
                            json.loads(manual_upload.getvalue().decode("utf-8"))
                        )
                    elif provider in (
                        "Arbeitnow",
                        "Adzuna",
                        "Jooble",
                        "Approved API partner",
                        "Public APIs + ATS boards",
                    ):
                        from agents.job_search_agent import (
                            search_provider_job_titles,
                        )
                        provider_id = {
                            "Arbeitnow": "arbeitnow",
                            "Adzuna": "adzuna",
                            "Jooble": "jooble",
                            "Approved API partner": "approved_partner",
                            "Public APIs + ATS boards": "public_apis",
                        }[provider]
                        jobs = search_provider_job_titles(
                            provider=provider_id,
                            keywords=keywords,
                            location=location.strip(),
                            size=size,
                            greenhouse_boards=[
                                item.strip()
                                for item in greenhouse_boards_text.split(",")
                                if item.strip()
                            ],
                            lever_boards=[
                                item.strip()
                                for item in lever_boards_text.split(",")
                                if item.strip()
                            ],
                        )
                    else:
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
                        _evaluate_and_save_jobs(jobs)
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
                JobProviderError,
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
    metrics = st.columns(7)
    for column, status in zip(
        metrics,
        (
            "total",
            "Prepared",
            "Applied",
            "Unconfirmed",
            "Interview",
            "Rejected",
            "Accepted",
        ),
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
                    "Receipt": application.get("submission_receipt_id", ""),
                    "Submission warning": application.get(
                        "submission_warning", ""
                    ),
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

    _render_execution_history()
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
    if selected.get("status") == "Unconfirmed":
        st.warning(
            selected.get(
                "submission_warning",
                "Submission is unconfirmed; verify the employer portal before "
                "retrying.",
            )
        )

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
            if selected.get("submission_approved"):
                st.link_button(
                    "Open employer application page",
                    application_url,
                    help=(
                        "Opens the employer's site. Submission occurs only "
                        "after the execution mode's required confirmations."
                    ),
                )
            else:
                st.info(
                    "Review the prepared materials and approve this application "
                    "before opening the employer's application page."
                )
        else:
            st.warning("The saved employer application link is not a valid web URL.")
    elif selected.get("job_id"):
        st.info(
            "No direct application link was supplied. Find this role on the "
            "employer's official site before applying."
        )

    application_info = {}
    if document_paths:
        details_path = Path(document_paths.get("application_info", ""))
        if details_path.is_file():
            try:
                application_info = json.loads(
                    details_path.read_text(encoding="utf-8")
                )
            except (OSError, json.JSONDecodeError) as error:
                st.error(f"Could not read saved application answers: {error}")
            else:
                saved_answers = application_info.get("saved_answers") or {}
                with st.expander("Saved answers from your profile"):
                    if saved_answers:
                        st.json(saved_answers, expanded=True)
                    else:
                        st.info(
                            "No salary, availability, work-authorization, or "
                            "German-level answers were found in the profile. "
                            "Add only verified details to your profile."
                        )

        with st.expander("Review prepared documents", expanded=True):
            cover_path = Path(document_paths.get("cover_letter", ""))
            if cover_path.is_file():
                try:
                    with pymupdf.open(cover_path) as letter_document:
                        content = "\n".join(
                            page.get_text() for page in letter_document
                        )
                except (OSError, pymupdf.FileDataError) as error:
                    st.error(f"Could not read the cover letter: {error}")
                    content = None
                if content is not None:
                    st.caption(cover_path.name)
                    st.text_area("Cover letter", content, height=220, disabled=True)
                    st.download_button(
                        f"Download {cover_path.name}",
                        cover_path.read_bytes(),
                        file_name=cover_path.name,
                        mime="application/pdf",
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
                            f"Download {path.name}",
                            path.read_bytes(),
                            file_name=path.name,
                            mime=mime,
                        )
                    else:
                        st.error(f"Prepared document not found: {path}")

    if selected.get("status") == "Prepared":
        reviewed = st.checkbox(
            "I reviewed the application documents and approve this "
            "application for the assisted-application workflow.",
            key="approval_confirm",
        )
        if st.button(
            "Approve application",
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
                        "Approval recorded. Choose manual or assisted "
                        "application next."
                    )
                    st.rerun()

    if selected.get("submission_approved"):
        st.info(
            "Application approval is recorded. Any execution mode still "
            "requires its configured safety checks."
        )
        _render_execution_workspace(
            selected,
            application_info,
        )
        if selected.get("status") == "Prepared":
            manual_mark_confirmed = st.checkbox(
                "I submitted this application manually on the employer's site.",
                key="mark_as_applied_confirm",
            )
            if st.button(
                "Mark as applied",
                disabled=not manual_mark_confirmed,
                type="primary",
            ):
                try:
                    updated = update_application_by_job(
                        selected["candidate_name"],
                        selected["job_title"],
                        selected["company"],
                        "Applied",
                        manual_submission_confirmed=True,
                    )
                except ValueError as error:
                    st.error(str(error))
                else:
                    if updated:
                        st.success("Application marked as applied.")
                        st.rerun()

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


def _render_execution_workspace(selected, application_info):
    if selected.get("status") != "Prepared" or not selected.get(
        "application_url"
    ):
        return

    st.subheader("Execution Agent")
    st.caption(
        "The agent can fill an application form. It never automates LinkedIn "
        "or Indeed, and it stops if it encounters a CAPTCHA or an unanswered "
        "question."
    )
    try:
        base_config = ExecutionConfig.from_env()
    except ValueError as error:
        st.error(f"Execution configuration is invalid: {error}")
        return
    kill_switch_enabled = st.checkbox(
        "Disable application execution globally",
        value=base_config.kill_switch,
        key="execution_global_kill_switch",
    )
    set_execution_kill_switch(kill_switch_enabled)
    if kill_switch_enabled:
        st.warning("Execution is disabled by the global kill switch.")

    modes = ["DRY_RUN", "FILL_AND_PAUSE", "AUTO_SUBMIT"]
    mode = st.selectbox(
        "Execution mode",
        modes,
        index=modes.index(base_config.mode),
        key="execution_mode",
        help=(
            "AUTO_SUBMIT requires an exact allow-listed domain and an "
            "approved application."
        ),
    )
    answers = dict(application_info.get("saved_answers") or {})
    answer_state_key = _execution_state_key("answers", selected)
    answers.update(st.session_state.get(answer_state_key, {}))
    explicitly_confirmed = False
    if st.session_state.get(answer_state_key):
        explicitly_confirmed = st.checkbox(
            "I verified these additional answers and confirm they are accurate.",
            key=f"{answer_state_key}:confirmed",
        )

    manager = get_execution_run_manager()
    run_state_key = _execution_state_key("run", selected)
    run_id = st.session_state.get(run_state_key)
    run = manager.get(run_id) if run_id else None
    if run:
        st.caption(f"Execution status: **{run.status.replace('_', ' ')}**")
        if run.error:
            st.error(run.error)
        if run.status in {"needs_user_input", "failed"}:
            for screenshot_path in run.result.get("screenshot_paths", []):
                if Path(screenshot_path).is_file():
                    st.image(screenshot_path, caption="Execution stopped")
        if run.unknown_fields:
            st.warning(
                "The agent stopped and needs your answer; it did not submit "
                "the application."
            )
            extra_answers = {}
            for index, field in enumerate(run.unknown_fields):
                extra_answers[field["label"]] = st.text_input(
                    field["label"],
                    key=f"{run_state_key}:answer:{index}",
                )
            if st.button("Save answers and retry execution"):
                saved_user_answers = dict(
                    st.session_state.get(answer_state_key, {})
                )
                saved_user_answers.update(
                    {
                        key: value
                        for key, value in extra_answers.items()
                        if value.strip()
                    }
                )
                st.session_state[answer_state_key] = saved_user_answers
                st.session_state.pop(run_state_key, None)
                st.rerun()
        if run.status == "awaiting_confirmation":
            st.warning(
                "The form is filled and paused. Review the screenshot before "
                "confirming submission."
            )
            for screenshot_path in run.result.get("screenshot_paths", []):
                if Path(screenshot_path).is_file():
                    st.image(screenshot_path, caption="Filled application form")
            confirm_col, cancel_col = st.columns(2)
            if confirm_col.button(
                "Confirm and submit",
                type="primary",
                key=f"{run_state_key}:confirm",
            ):
                manager.confirm(run_id)
                st.rerun()
            if cancel_col.button(
                "Cancel without submitting",
                key=f"{run_state_key}:cancel",
            ):
                manager.cancel(run_id)
                st.rerun()
        elif run.status in {
            "submitted",
            "unconfirmed",
            "dry_run_complete",
        }:
            st.success(
                "Execution finished: "
                + (
                    "application receipt verified."
                    if run.status == "submitted"
                    else "submission could not be confirmed."
                    if run.status == "unconfirmed"
                    else "dry run completed; nothing was submitted."
                )
            )
            if run.result.get("verification_warnings"):
                st.warning(
                    "Profile fact-check warnings: "
                    + "; ".join(run.result["verification_warnings"])
                )
            if run.result.get("screenshot_paths"):
                st.caption(
                    "Screenshots: "
                    + ", ".join(run.result["screenshot_paths"])
                )
            if run.status == "unconfirmed":
                st.warning(
                    "No valid receipt reference was found. The tracker will "
                    "show this submission as Unconfirmed."
                )
            if run.status in {"submitted", "unconfirmed"} and selected.get(
                "status"
            ) == "Prepared":
                try:
                    updated = record_execution_result_by_job(
                        selected["candidate_name"],
                        selected["job_title"],
                        selected["company"],
                        run.result,
                    )
                except ValueError as error:
                    st.error(str(error))
                else:
                    if updated:
                        if updated.get("status") == "Applied":
                            st.success(
                                "Application marked as applied after receipt "
                                f"{updated['submission_receipt_id']} was verified."
                            )
                        else:
                            st.warning(updated["submission_warning"])
                        st.rerun()
        elif run.status == "confirmation_timed_out":
            st.info(
                "Confirmation timed out; the application was not submitted."
            )
        elif run.status == "cancelled":
            st.info("Execution cancelled; the application was not submitted.")
        elif run.status in {"running", "confirmation_received"}:
            st.info(
                "Execution is in progress. Refresh the dashboard to update."
            )
            st.button(
                "Refresh execution status",
                key=f"{run_state_key}:refresh",
            )
        elif run.status == "failed":
            st.info("Execution stopped. The application was not submitted.")
    elif st.button(
        f"Start {mode.replace('_', ' ').title()}",
        disabled=kill_switch_enabled,
        type="primary",
    ):
        try:
            profile = _read_json(PROFILE_PATH)
            verification = verify_application_materials(
                selected,
                profile,
                answers,
                explicit_answers_confirmed=explicitly_confirmed,
            )
            if not verification["passed"]:
                raise ValueError(
                    "Verifier failed: " + "; ".join(verification["errors"])
                )
            run_id = manager.start(
                selected,
                profile,
                answers,
                verification,
                explicit_answers_confirmed=explicitly_confirmed,
                mode=mode,
            )
            st.session_state[run_state_key] = run_id
            st.rerun()
        except (OSError, ValueError, KeyError) as error:
            st.error(str(error))


def _execution_state_key(prefix, application):
    identity = "|".join(
        str(application.get(key) or "")
        for key in ("candidate_name", "job_title", "company")
    )
    return f"execution_{prefix}:{identity}"


def _render_execution_history():
    try:
        history = get_execution_history()
    except (OSError, ValueError) as error:
        st.error(f"Could not read execution history: {error}")
        return
    with st.expander(f"Execution history ({len(history)})"):
        if not history:
            st.info("No execution attempts have been recorded.")
            return
        st.dataframe(
            [
                {
                    "Receipt ID": (entry.get("receipt") or {}).get(
                        "reference_id", ""
                    ),
                    "Job": " — ".join(
                        value
                        for value in (
                            (entry.get("job") or {}).get("title", ""),
                            (entry.get("job") or {}).get("company", ""),
                        )
                        if value
                    ),
                    "Mode": entry.get("mode", ""),
                    "Timestamp": entry.get("timestamp", ""),
                    "Status": entry.get("status", ""),
                    "Warnings": "; ".join(
                        entry.get("verification_warnings") or []
                    ),
                }
                for entry in history
            ],
            hide_index=True,
            width="stretch",
        )


st.set_page_config(
    page_title="AI Job Search & Application Dashboard",
    page_icon="📋",
    layout="wide",
)
st.title("AI Job Search & Application Dashboard")
st.caption(
    "Search and compare jobs, review recommendations, and track applications. "
    "Execution is off by default, LinkedIn and Indeed are excluded, and "
    "AUTO_SUBMIT requires explicit approval plus a configured domain allow-list."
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

jobs_tab, applications_tab, cv_tab = st.tabs([
    "Jobs & match reports",
    "Applications",
    "My CV",
])
with jobs_tab:
    _render_job_search_and_matches(phase5_report, applications)
with applications_tab:
    _render_applications()
with cv_tab:
    _render_cv_workspace()
