import html
import json
import os
import threading
import uuid
from datetime import datetime, timezone
from email import policy
from email.parser import BytesParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse


_SUBMISSION_LOCK = threading.Lock()
_DEFAULT_SUBMISSIONS_PATH = Path(
    os.getenv("MOCK_PORTAL_SUBMISSIONS_PATH", "outputs/mock_portal_submissions.json")
)

PORTAL_HTML = """<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Local Mock Application Portal</title>
    <style>
      body { font: 16px system-ui, sans-serif; margin: 2rem auto; max-width: 46rem; }
      label { display: block; margin: 1rem 0; }
      input, textarea { display: block; margin-top: .35rem; padding: .5rem; width: 100%; }
      section[hidden] { display: none; }
      .job { border-left: .25rem solid #2563eb; padding-left: 1rem; }
    </style>
  </head>
  <body>
    <main>
      <h1>Local Mock Application Portal</h1>
      <p class="job">Applying for <strong id="job-title"></strong> at
      <strong id="company"></strong></p>
      <form id="application-form" method="post" action="/submit"
            enctype="multipart/form-data">
        <input type="hidden" name="job_id" value="__JOB_ID__">
        <input type="hidden" name="job_title" value="__JOB_TITLE__">
        <input type="hidden" name="company" value="__COMPANY__">
        <section data-step="personal">
          <h2>Personal data</h2>
          <label for="full-name">Full name</label>
          <input id="full-name" name="full_name" autocomplete="name" required>
          <label for="email">Email</label>
          <input id="email" name="email" type="email" required>
          <label for="phone">Phone</label>
          <input id="phone" name="phone" type="tel" required>
          <button type="button" data-next>Next</button>
        </section>
        <section data-step="documents" hidden>
          <h2>Documents</h2>
          <label for="cv">Upload CV</label>
          <input id="cv" name="cv" type="file" accept=".pdf" required>
          <label for="cover-letter">Upload cover letter</label>
          <input id="cover-letter" name="cover_letter" type="file"
                 accept=".pdf" required>
          <button type="button" data-next>Continue</button>
        </section>
        <section data-step="questions" hidden>
          <h2>Application questions</h2>
          <label for="salary">Salary expectation</label>
          <textarea id="salary" name="salary_expectation" required></textarea>
          <label for="availability">Availability</label>
          <textarea id="availability" name="availability" required></textarea>
          <label for="authorization">Work authorization</label>
          <textarea id="authorization" name="work_authorization" required></textarea>
          <label for="german">German level</label>
          <textarea id="german" name="german_level" required></textarea>
          <label for="motivation">Why are you interested in this role?</label>
          <textarea id="motivation" name="motivation" required></textarea>
          <button type="submit">Submit application</button>
        </section>
      </form>
    </main>
    <script>
      const steps = [...document.querySelectorAll('[data-step]')];
      let activeStep = 0;
      document.querySelectorAll('[data-next]').forEach(button => {
        button.addEventListener('click', () => {
          steps[activeStep].hidden = true;
          activeStep += 1;
          steps[activeStep].hidden = false;
        });
      });
      const query = new URLSearchParams(location.search);
      document.querySelector('#job-title').textContent =
        query.get('job_title') || 'Unspecified role';
      document.querySelector('#company').textContent =
        query.get('company') || 'Unspecified company';
    </script>
  </body>
</html>
"""


class MockPortalHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        parsed_url = urlparse(self.path)
        if parsed_url.path == "/unknown":
            page = _render_portal(
                self.path,
                extra_field=(
                    '<label for="portfolio">Portfolio URL</label>'
                    '<input id="portfolio" name="portfolio">'
                ),
            )
        elif parsed_url.path == "/captcha":
            page = "<html><body>Verify you are human: CAPTCHA challenge</body></html>"
        elif parsed_url.path == "/no-receipt":
            page = _render_portal(self.path)
            self.server.receipts_enabled = False
        elif parsed_url.path in {"/", "/apply"}:
            page = _render_portal(self.path)
        elif parsed_url.path == "/submissions":
            self._send_html(_render_submissions_page(self.server.submissions_path))
            return
        elif parsed_url.path == "/receipt":
            query = parse_qs(parsed_url.query)
            reference_id = _first(query, "reference_id")
            submissions = _read_submissions(self.server.submissions_path)
            submission = next(
                (
                    item
                    for item in submissions
                    if item["reference_id"] == reference_id
                ),
                None,
            )
            if not submission:
                self.send_error(404)
                return
            self._send_html(_render_receipt(submission))
            return
        else:
            self.send_error(404)
            return
        self._send_html(page)

    def do_POST(self):
        if urlparse(self.path).path != "/submit":
            self.send_error(404)
            return
        try:
            fields, uploads = _parse_multipart(self)
            job = {
                "job_id": fields.get("job_id", ""),
                "job_title": fields.get("job_title", ""),
                "company": fields.get("company", ""),
            }
            if not all(job.values()):
                self.send_error(400, "Job ID, title, and company are required")
                return
            if not all(
                uploads.get(key)
                for key in ("cv", "cover_letter")
            ):
                self.send_error(400, "CV and cover letter uploads are required")
                return

            submission = {
                "reference_id": f"MOCK-{uuid.uuid4().hex[:12].upper()}",
                **job,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "uploads": uploads,
            }
            _append_submission(self.server.submissions_path, submission)
            self.server.submission_count += 1
            if self.server.receipts_enabled:
                self._send_html(_render_receipt(submission))
            else:
                self._send_html(
                    "<!doctype html><html><body>"
                    "<h1>Submission received</h1>"
                    "<p>No receipt reference is available.</p>"
                    "</body></html>"
                )
                self.server.receipts_enabled = True
        except (OSError, ValueError, json.JSONDecodeError) as error:
            self.send_error(400, str(error))

    def _send_html(self, page):
        body = page.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format_string, *args):
        return


def create_server(host="127.0.0.1", port=0, submissions_path=None):
    server = ThreadingHTTPServer((host, port), MockPortalHandler)
    server.submission_count = 0
    server.receipts_enabled = True
    server.submissions_path = Path(
        submissions_path or _DEFAULT_SUBMISSIONS_PATH
    )
    return server


def _render_portal(request_path, extra_field=""):
    query = parse_qs(urlparse(request_path).query)
    identity = {
        "job_id": _first(query, "job_id"),
        "job_title": _first(query, "job_title"),
        "company": _first(query, "company"),
    }
    page = PORTAL_HTML.replace(
        '<h1>Local Mock Application Portal</h1>',
        '<h1>Local Mock Application Portal</h1>' + extra_field,
    )
    for key, value in identity.items():
        page = page.replace(f"__{key.upper()}__", html.escape(value, quote=True))
    return page


def _parse_multipart(handler):
    content_length = int(handler.headers.get("Content-Length", "0"))
    if content_length <= 0 or content_length > 25 * 1024 * 1024:
        raise ValueError("Submission body is empty or exceeds 25 MiB.")
    content_type = handler.headers.get("Content-Type", "")
    if not content_type.lower().startswith("multipart/form-data;"):
        raise ValueError("Expected a multipart form submission.")
    message = BytesParser(policy=policy.default).parsebytes(
        b"Content-Type: "
        + content_type.encode("ascii")
        + b"\r\nMIME-Version: 1.0\r\n\r\n"
        + handler.rfile.read(content_length)
    )
    fields = {}
    uploads = {}
    for part in message.iter_parts():
        name = part.get_param("name", header="content-disposition")
        if not name:
            continue
        filename = part.get_filename()
        payload = part.get_payload(decode=True) or b""
        if filename is not None:
            uploads[name] = {
                "filename": Path(filename).name,
                "size_bytes": len(payload),
            }
        else:
            fields[name] = payload.decode(
                part.get_content_charset() or "utf-8",
                errors="replace",
            )
    return fields, uploads


def _read_submissions(path):
    with _SUBMISSION_LOCK:
        value = _read_submissions_unlocked(path)
    if not isinstance(value, list):
        raise ValueError("Submissions store must contain a JSON list.")
    return value


def _write_submissions(path, submissions):
    with _SUBMISSION_LOCK:
        _write_submissions_unlocked(path, submissions)


def _append_submission(path, submission):
    with _SUBMISSION_LOCK:
        submissions = _read_submissions_unlocked(path)
        if not isinstance(submissions, list):
            raise ValueError("Submissions store must contain a JSON list.")
        submissions.append(submission)
        _write_submissions_unlocked(path, submissions)


def _read_submissions_unlocked(path):
    if not path.exists():
        return []
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(
            f"Submissions store contains invalid JSON: {error}"
        ) from error


def _write_submissions_unlocked(path, submissions):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = path.with_suffix(path.suffix + ".tmp")
    temporary_path.write_text(
        json.dumps(submissions, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    temporary_path.replace(path)


def _render_receipt(submission):
    uploads = submission["uploads"]
    uploaded_files = "".join(
        "<li>"
        f"{html.escape(label)}: {html.escape(item['filename'])} "
        f"({item['size_bytes']} bytes)"
        "</li>"
        for label, item in (
            ("CV", uploads["cv"]),
            ("Cover letter", uploads["cover_letter"]),
        )
    )
    return (
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
        "<title>Application receipt</title></head><body>"
        "<main><h1>Application submitted</h1>"
        f"<p>Reference ID: <strong>{html.escape(submission['reference_id'])}</strong></p>"
        f"<p>Job title: {html.escape(submission['job_title'])}</p>"
        f"<p>Company: {html.escape(submission['company'])}</p>"
        f"<p>Job ID: {html.escape(submission['job_id'])}</p>"
        f"<p>Timestamp: {html.escape(submission['timestamp'])}</p>"
        f"<h2>Uploaded documents</h2><ul>{uploaded_files}</ul>"
        "</main></body></html>"
    )


def _render_submissions_page(path):
    submissions = _read_submissions(path)
    entries = []
    for submission in submissions:
        uploads = submission["uploads"]
        entries.append(
            "<li>"
            f"<strong>{html.escape(submission['reference_id'])}</strong> — "
            f"{html.escape(submission['job_title'])} at "
            f"{html.escape(submission['company'])}; "
            f"{html.escape(submission['timestamp'])}; "
            f"CV: {html.escape(uploads['cv']['filename'])} "
            f"({uploads['cv']['size_bytes']} bytes); "
            "cover letter: "
            f"{html.escape(uploads['cover_letter']['filename'])} "
            f"({uploads['cover_letter']['size_bytes']} bytes)"
            "</li>"
        )
    listing = "".join(entries) or "<li>No submissions yet.</li>"
    return (
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
        "<title>Mock portal submissions</title></head><body>"
        f"<h1>Submissions ({len(submissions)})</h1><ul>{listing}</ul>"
        "</body></html>"
    )


def _first(query, key):
    return query.get(key, [""])[0].strip()


def main():
    server = create_server(port=8765)
    print("Local mock portal: http://127.0.0.1:8765/apply")
    print("Submission history: http://127.0.0.1:8765/submissions")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.shutdown()
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
