# AI CV & Job Agent

The current Phase 4 workflow searches German job listings, removes duplicates,
retrieves full descriptions, extracts skills from English or German job-profile
sections, and ranks jobs against `outputs/candidate_profile.json`.

## Rank saved listings

```bash
python rank_saved_jobs.py
```

The command reads `outputs/found_jobs.json` and writes ranked matches,
unscorable listings, and optionally filtered listings to
`outputs/ranked_jobs.json`.

## Search and rank live listings

```bash
python rank_saved_jobs.py --search
```

Use `--location "Berlin"` to change the location, `--size 20` to request up to
20 results per search term, and `--junior-only` to exclude titles that are not
classified as potentially junior. Without `--junior-only`, unclear and senior
titles remain eligible and the title relevance score is used as a tie-breaker
after the candidate match percentage.

The requirement extractor is rule-based and uses a finite technical-skill
vocabulary; it is not an AI interpretation. Listings without extractable
classified skills are reported as skipped rather than assigned a misleading
0% score. Each ranked report includes the number and source of extracted
requirements; review those alongside the percentage because sparse descriptions
can produce less representative scores. Matching scores award partial credit
within related skill groups. The evaluator also extracts explicit experience
and education statements when found; unrecognized or absent statements remain
unknown and cause a `Needs Review` result rather than being assumed satisfied.

## Run offline workflow tests

```bash
python -m unittest discover -s tests -v
```

## Run the Phase 5 multi-agent workflow

```bash
python run_phase5.py
```

This evaluates the saved job listings with the candidate profile, then writes
ranked match reports and suitability recommendations to
`outputs/phase5_evaluation_report.json`. Add `--search` to fetch fresh listings
before evaluation. Matches are marked `Needs Review` when experience/education
requirements are unknown or fewer than three skills were extracted. The three
skill threshold is a conservative heuristic, not a guarantee of extraction
quality.

To explicitly prepare one evaluated job, use its ID from the report:

```bash
python run_phase5.py --prepare-job JOB_ID
```

For preparation, `--cv-source` selects the original PDF to use (default:
`data/sample_cv.pdf`):

```bash
python run_phase5.py --prepare-job JOB_ID --cv-source path/to/your-cv.pdf
```

This generates a tailored PDF CV, cover letter, application information, and
CV tailoring plan under `outputs/prepared_applications/`, and adds a `Prepared`
record to the application tracker. The generated CV uses only fields present
in the selected source CV; check it against the original before sending. Jobs
rated `Low Match` are not prepared. This workflow never submits applications
or contacts employers.

## Phase 6: application preparation and manual submission workflow

Preparing a selected job also writes `application_info.json` beside the cover
letter and CV tailoring plan. Check those files before using them; the tailoring
plan is guidance and is not itself a rewritten CV. The dashboard lets you
review and download the prepared materials. It requires your explicit approval
before the tracker can progress to submission. Marking an application
`Applied` also requires confirmation that you submitted it manually; neither
action sends an application.

Cover letters use the job listing language when German qualification text is
available, and only highlight skills present in both the CV and extracted job
requirements. Review translated wording and all generated facts before use.

The dashboard opens a valid employer application link when the listing has
one. If the listing has no link, find the role on the employer's official site.
The generated PDF is a profile-style document built from parsed CV fields; it
does not preserve the source PDF's original layout or include content the
parser cannot extract. Inspect it and the cover letter before use.

The Phase 6 preparation and approval workflow is implemented and offline-tested.
Actual submission remains a deliberate manual step: approve the reviewed
documents in the dashboard, submit through the employer's site yourself, then
confirm that manual submission when changing the tracker status to `Applied`.
No credentials are collected and no employer site is submitted to automatically.

## Phase 7: job and application dashboard

Run the Streamlit dashboard from the project root:

```bash
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/streamlit run app/dashboard.py
```

Use the project virtual environment for the dashboard and scripts so required
packages such as PyMuPDF are available. On Windows, use
`.venv\Scripts\streamlit.exe run app/dashboard.py`.

The **Jobs & match reports** tab can search current Federal Employment Agency
listings, evaluate and rank them, filter saved evaluations by title, company,
location, suitability, and match percentage, and inspect skill-group evidence,
qualification comparisons, and recommendations. Select a job to prepare its
application package.

The **Applications** tab summarizes application statuses, lets you review and
download prepared documents, record an interview date and progress notes, and
advance a status. It enforces the Phase 6 approval and manual-submission
confirmation steps. Job listings and evaluations are snapshots; run a new
search to refresh them. Listings without application links must be found on
the employer's official site.