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

### Global listing providers

The project supports provider-neutral live listings through:

- the public Federal Employment Agency API (`bundesagentur`);
- Arbeitnow's paginated public feed (`arbeitnow`);
- public Greenhouse and Lever board APIs when the company's board URL is
  supplied;
- Adzuna's Germany jobs API (`adzuna`);
- Jooble's API (`jooble`);
- an approved API/partner endpoint configured with
  `JOB_PARTNER_API_URL` and optional `JOB_PARTNER_API_KEY`;
- manual JSON imports containing normalized or common field names.

Direct automated scraping or fetching of LinkedIn and Indeed is intentionally
not included. Use **Public APIs + ATS boards** in the dashboard to search
Bundesagentur and Arbeitnow and optionally query known Greenhouse/Lever boards.
Enter public board URLs in the dashboard, or configure them through the API
functions. Provider failures are logged and other public sources are still
queried; successful results are cached for five minutes and deduplicated across
providers.

Provider configuration and search:

```bash
export ADZUNA_APP_ID="your-app-id"
export ADZUNA_APP_KEY="your-app-key"
export JOOBLE_API_KEY="your-jooble-api-key"
python rank_saved_jobs.py --search --provider arbeitnow --location "Berlin"
python rank_saved_jobs.py --search --provider adzuna --location "Berlin"
python rank_saved_jobs.py --search --provider jooble --location "Berlin"
python run_phase5.py --search --provider public_apis --location "Berlin"
python run_phase5.py --search --provider public_apis \
  --greenhouse-board https://boards.greenhouse.io/acme \
  --lever-board https://jobs.lever.co/contoso
```

### Import a job or alert

The dashboard's **Import a job or alert** section accepts pasted posting text,
or a public Greenhouse/Lever job URL. Unsupported or login-protected URLs,
including LinkedIn and Indeed, are never fetched; paste the posting text
instead. Imported jobs go through the same matching and application
preparation flow as searched listings.

Mailbox OAuth/IMAP is not configured. To import an email alert without giving
the app mailbox credentials, export the alert as an `.eml` file and upload it
in the dashboard. The email is parsed locally; links are not fetched unless
they are explicitly entered as supported public ATS job URLs.

For a manual import, create a JSON array or an object containing a `jobs` array:

```json
{
  "jobs": [
    {
      "id": "external-job-1",
      "title": "Python Developer",
      "company_name": "Example Ltd",
      "location": "Berlin",
      "url": "https://example.com/jobs/external-job-1",
      "description": "## Expertise\n- Required Python\n- Good knowledge of SQL",
      "source": "authorized_feed"
    }
  ]
}
```

```bash
python rank_saved_jobs.py --search --provider manual --import-file listings.json
python run_phase5.py --search --provider manual --import-file listings.json
```

Adzuna and Jooble may return description snippets rather than full descriptions.
Those listings are marked as partial in the report/dashboard; verify the
requirements against the original listing before relying on the match score.
Phase 5 marks such results `Needs Review`, even when the snippet produces a
high skill match.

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
before assisted execution can begin.

Cover letters use the job listing language when German qualification text is
available, and only highlight skills present in both the CV and extracted job
requirements. Review translated wording and all generated facts before use.

The dashboard opens a valid employer application link when the listing has
one and the application has been approved. If the listing has no link, find the
role on the employer's official site.
The generated PDF is a profile-style document built from parsed CV fields; it
does not preserve the source PDF's original layout or include content the
parser cannot extract. Inspect it and the cover letter before use.

The Phase 6 preparation and approval workflow is implemented and offline-tested.
Manual submission remains available; the optional Execution Agent is described
below.

## Phase 7: job and application dashboard

Run the Streamlit dashboard from the project root:

```bash
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/streamlit run app/dashboard.py
```

Use the project virtual environment for the dashboard and scripts so required
packages such as PyMuPDF and Playwright are available. On Windows, use
`.venv\Scripts\streamlit.exe run app/dashboard.py`.

The **Jobs & match reports** tab can search current listings, evaluate and rank
them, filter saved evaluations by title, company, location, suitability, and
match percentage, and inspect skill-group evidence, qualification comparisons,
and recommendations. Select a job to prepare its application package.

The **Applications** tab summarizes application statuses, lets you review and
download prepared documents, record an interview date and progress notes, and
advance a status. It enforces the Phase 6 approval and submission-confirmation
steps. Job listings and evaluations are snapshots; run a new search to refresh
them. Listings without application links must be found on the employer's
official site.

The **My CV** tab previews the selected PDF, lets you upload a CV, and extracts
a candidate profile locally. Uploads are stored under the ignored `outputs/`
directory and are not sent to job-listing providers. Review the extracted
profile and select **Use this CV profile for matching** to replace the saved
candidate profile used by future searches. The uploaded PDF becomes the
default source CV for application preparation; the sample PDF remains
unchanged. Scanned PDFs without selectable text need OCR before extraction.
## Execution Agent and local demo

The optional Playwright Execution Agent is off until you start a run from an
approved application in the dashboard. Its default mode is `FILL_AND_PAUSE`:
it fills known fields, uploads the verified CV and cover letter, captures a
screenshot, and waits for **Confirm and submit**. `DRY_RUN` fills and captures
evidence but never submits. `AUTO_SUBMIT` can submit only after application
approval and only when the exact hostname is listed in
`JOB_EXECUTION_ALLOWED_DOMAINS`. LinkedIn and Indeed are always rejected.

Set operational safeguards through environment variables:

```bash
export JOB_EXECUTION_MODE=FILL_AND_PAUSE
export JOB_EXECUTION_ALLOWED_DOMAINS=jobs.example.com
export JOB_EXECUTION_KILL_SWITCH=false
export JOB_EXECUTION_RATE_LIMIT_PER_HOUR=5
```

Set `JOB_EXECUTION_KILL_SWITCH=true` to stop all runs. Optional HTTP Basic Auth
credentials are read only from `JOB_EXECUTION_USERNAME` and
`JOB_EXECUTION_PASSWORD`; credentials and form answers are not written to the
audit log. Screenshots and the audit log are stored under the ignored
`outputs/` directory. CAPTCHA detection stops the run, and unknown questions
are surfaced in the dashboard for the user rather than guessed.

For a local demo, run the mock portal in a second terminal:

```bash
.venv/bin/python -m mock_portal.server
```

The portal is available at `http://127.0.0.1:8765/apply`. To use it from the
dashboard, enable `JOB_EXECUTION_ALLOW_LOCALHOST=true`; this permits HTTP only
to loopback addresses. It is only a local test fixture; HTTP is rejected
everywhere else. Run the browser-backed tests
after installing Chromium once with
`.venv/bin/python -m playwright install chromium`.