from email import policy
from email.parser import BytesParser, Parser
import ipaddress
import json
import re
import socket
from urllib.parse import urljoin, urlparse

import requests

from app.job_providers import (
    GREENHOUSE_API_URL,
    LEVER_API_URL,
    JobProviderError,
    _get_json,
    _html_to_text,
    normalize_listing,
)


_URL_PATTERN = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)
_BLOCKED_JOB_HOSTS = {
    "linkedin.com",
    "indeed.com",
    "www.linkedin.com",
    "www.indeed.com",
}


class _CareerPageParser:
    def __init__(self):
        from html.parser import HTMLParser

        class Parser(HTMLParser):
            def __init__(self):
                super().__init__()
                self.title = ""
                self.headings = []
                self.current_tag = None
                self.current_text = []
                self.json_ld = []
                self.in_json_ld = False

            def handle_starttag(self, tag, attrs):
                attrs = dict(attrs)
                if tag in {"title", "h1"}:
                    self.current_tag = tag
                    self.current_text = []
                if (
                    tag == "script"
                    and attrs.get("type") == "application/ld+json"
                ):
                    self.in_json_ld = True
                    self.current_text = []

            def handle_endtag(self, tag):
                if tag == "script" and self.in_json_ld:
                    self.json_ld.append("".join(self.current_text))
                    self.in_json_ld = False
                if tag == self.current_tag:
                    text = " ".join("".join(self.current_text).split())
                    if tag == "title":
                        self.title = text
                    elif tag == "h1" and text:
                        self.headings.append(text)
                    self.current_tag = None
                    self.current_text = []

            def handle_data(self, data):
                if self.current_tag or self.in_json_ld:
                    self.current_text.append(data)

        self.parser = Parser()


def parse_pasted_job_text(text):
    body = str(text or "").strip()
    if not body:
        raise JobProviderError("Paste the job posting text to import it.")

    fields = {}
    for line in body.splitlines():
        label, separator, value = line.partition(":")
        if not separator:
            continue
        key = label.strip().casefold()
        if key in {"title", "job title", "role"}:
            fields["job_title"] = value.strip()
        elif key in {"company", "employer"}:
            fields["company"] = value.strip()
        elif key in {"location", "where"}:
            fields["location"] = value.strip()
    if not fields.get("job_title"):
        first_line = next((line.strip() for line in body.splitlines() if line.strip()), "")
        title_match = re.match(
            r"^(?:job title|role)\s*[:\-]\s*(.+)$",
            first_line,
            re.IGNORECASE,
        )
        if title_match:
            fields["job_title"] = title_match.group(1).strip()
        else:
            at_match = re.match(r"^(.+?)\s+at\s+([^|]+)(?:\s*\|\s*(.*))?$", first_line, re.I)
            fields["job_title"] = (
                at_match.group(1).strip() if at_match else first_line[:120]
            )
            if at_match and not fields.get("company"):
                fields["company"] = at_match.group(2).strip()
            if at_match and at_match.group(3) and not fields.get("location"):
                fields["location"] = at_match.group(3).strip()

    links = _URL_PATTERN.findall(body)
    if links and not fields.get("application_url"):
        fields["application_url"] = links[0].rstrip(".,);]")
    listing = normalize_listing({
        **fields,
        "id": fields.get("application_url"),
        "description": body,
        "description_complete": True,
    }, "manual_import")
    if not listing or not listing.get("job_title"):
        raise JobProviderError("The pasted text does not contain a job title.")
    return listing


def _validated_public_ats_url(url):
    parsed = urlparse(str(url or "").strip())
    if parsed.scheme != "https" or not parsed.hostname:
        raise JobProviderError("Only public HTTPS job pages can be imported by URL.")
    host = parsed.hostname.casefold()
    parts = [part for part in parsed.path.split("/") if part]
    if host in {"boards.greenhouse.io", "job-boards.greenhouse.io"}:
        if len(parts) < 3 or parts[1] != "jobs" or not parts[2].isdigit():
            raise JobProviderError(
                "Enter a public Greenhouse job URL, or paste the posting text."
            )
        return "greenhouse", parts[0], parts[2]
    if host == "jobs.lever.co":
        if len(parts) < 2:
            raise JobProviderError(
                "Enter a public Lever job URL, or paste the posting text."
            )
        return "lever", parts[0], parts[1]
    if host in _BLOCKED_JOB_HOSTS or any(
        host.endswith("." + blocked) for blocked in ("linkedin.com", "indeed.com")
    ):
        raise JobProviderError(
            "LinkedIn and Indeed pages are never fetched. Paste the posting text."
        )
    if not any(
        segment in {"job", "jobs", "career", "careers", "opening", "openings", "position", "positions"}
        for segment in parts
    ):
        raise JobProviderError(
            "Enter a public company careers/job page or a supported ATS page; "
            "otherwise paste the posting text."
        )
    _require_public_host(host)
    return "company_page", str(url), None


def _require_public_host(host):
    if (
        not host
        or host in {"localhost", "localhost.localdomain"}
        or host.endswith((".localhost", ".local", ".internal"))
        or "." not in host
    ):
        raise JobProviderError("The company job page must use a public hostname.")
    try:
        addresses = {
            ipaddress.ip_address(result[4][0])
            for result in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
        }
    except (OSError, ValueError):
        raise JobProviderError("Could not verify the public company hostname.") from None
    if not addresses or any(not address.is_global for address in addresses):
        raise JobProviderError("The company job page must resolve to a public address.")


def _job_posting_records(value):
    if isinstance(value, list):
        for item in value:
            yield from _job_posting_records(item)
    elif isinstance(value, dict):
        if value.get("@type") == "JobPosting":
            yield value
        graph = value.get("@graph")
        if graph:
            yield from _job_posting_records(graph)


def _fetch_company_careers_page(url):
    current_url = url
    response = None
    for _ in range(4):
        parsed = urlparse(current_url)
        if parsed.scheme != "https" or not parsed.hostname:
            raise JobProviderError("Company career page redirects must use HTTPS.")
        if parsed.hostname.casefold() in _BLOCKED_JOB_HOSTS or any(
            parsed.hostname.casefold().endswith("." + blocked)
            for blocked in ("linkedin.com", "indeed.com")
        ):
            raise JobProviderError(
                "LinkedIn and Indeed pages are never fetched. Paste the posting text."
            )
        _require_public_host(parsed.hostname)
        try:
            response = requests.get(
                current_url,
                headers={"Accept": "text/html"},
                timeout=15,
                allow_redirects=False,
            )
        except requests.exceptions.RequestException:
            raise JobProviderError("Could not fetch the public company job page.") from None

        if response.is_redirect:
            destination = response.headers.get("Location")
            if not destination:
                raise JobProviderError("The company job page returned an invalid redirect.")
            current_url = urljoin(current_url, destination)
            continue
        if response.status_code < 200 or response.status_code >= 300:
            raise JobProviderError(
                f"The public company job page returned HTTP {response.status_code}."
            )
        if "html" not in response.headers.get("Content-Type", "").casefold():
            raise JobProviderError("The public company job page is not HTML.")
        content = response.content
        if len(content) > 2_000_000:
            raise JobProviderError("The public company job page is too large to import.")
        break
    else:
        raise JobProviderError("The company job page redirected too many times.")

    html_content = content.decode(response.encoding or "utf-8", errors="replace")
    parser = _CareerPageParser()
    parser.parser.feed(html_content)
    for raw_json in parser.parser.json_ld:
        try:
            structured_data = json.loads(raw_json)
        except json.JSONDecodeError:
            continue
        for record in _job_posting_records(structured_data):
            organization = record.get("hiringOrganization") or {}
            locations = record.get("jobLocation") or []
            if isinstance(locations, dict):
                locations = [locations]
            location_names = []
            for item in locations:
                address = item.get("address") or {}
                if isinstance(address, str):
                    location_names.append(address)
                else:
                    location_names.append(
                        ", ".join(
                            str(address[key])
                            for key in ("addressLocality", "addressRegion", "addressCountry")
                            if address.get(key)
                        )
                    )
            description = _html_to_text(record.get("description", ""))
            company = (
                organization.get("name")
                if isinstance(organization, dict)
                else str(organization)
            )
            return normalize_listing({
                "id": record.get("identifier", {}).get("value")
                if isinstance(record.get("identifier"), dict)
                else None,
                "title": record.get("title"),
                "company": company,
                "location": "; ".join(name for name in location_names if name),
                "url": record.get("url") or current_url,
                "date": record.get("datePosted"),
                "description": description,
                "description_complete": bool(description),
            }, "company_careers_page")

    page_title = parser.parser.headings[0] if parser.parser.headings else parser.parser.title
    if not page_title:
        raise JobProviderError(
            "No job title or JobPosting data was found. Paste the posting text instead."
        )
    return parse_pasted_job_text(
        f"Job title: {page_title}\n"
        f"Company: {urlparse(current_url).hostname}\n"
        f"URL: {current_url}\n"
        f"{_html_to_text(html_content)}"
    )


def fetch_public_ats_job(url):
    provider, board, posting_id = _validated_public_ats_url(url)
    if provider == "company_page":
        return _fetch_company_careers_page(board)
    if provider == "greenhouse":
        data = _get_json(
            f"{GREENHOUSE_API_URL}/{board}/jobs",
            params={"content": "true"},
            provider="Greenhouse",
        )
        if not isinstance(data, dict) or not isinstance(data.get("jobs"), list):
            raise JobProviderError("Greenhouse returned an unexpected board format.")
        raw = next(
            (item for item in data["jobs"] if str(item.get("id")) == posting_id),
            None,
        )
        if raw is None:
            raise JobProviderError("The Greenhouse job was not found on its public board.")
        description = _html_to_text(raw.get("content", ""))
        location = raw.get("location") or {}
        return normalize_listing({
            "id": f"greenhouse-{board}-{posting_id}",
            "title": raw.get("title"),
            "company": raw.get("company_name") or board.replace("-", " ").title(),
            "location": location.get("name") if isinstance(location, dict) else location,
            "url": raw.get("absolute_url") or url,
            "date": raw.get("updated_at"),
            "description": description,
        }, "greenhouse_import")

    data = _get_json(
        f"{LEVER_API_URL}/{board}",
        params={"mode": "json"},
        provider="Lever",
    )
    if not isinstance(data, list):
        raise JobProviderError("Lever returned an unexpected board format.")
    raw = next(
        (item for item in data if str(item.get("id")) == posting_id),
        None,
    )
    if raw is None:
        raise JobProviderError("The Lever job was not found on its public board.")
    categories = raw.get("categories") or {}
    description = raw.get("descriptionPlain") or _html_to_text(
        raw.get("description", "")
    )
    return normalize_listing({
        "id": f"lever-{board}-{posting_id}",
        "title": raw.get("text"),
        "company": raw.get("company") or board.replace("-", " ").title(),
        "location": categories.get("location"),
        "url": raw.get("hostedUrl") or raw.get("applyUrl") or url,
        "date": raw.get("createdAt"),
        "description": description,
    }, "lever_import")


def import_job(url="", text=""):
    candidate = str(url or "").strip()
    if not urlparse(candidate).scheme and re.match(
        r"^(?:www\.)?[A-Za-z0-9.-]+\.[A-Za-z]{2,}/",
        candidate,
    ):
        candidate = f"https://{candidate}"
    if candidate:
        parsed = urlparse(candidate)
        if parsed.scheme or parsed.netloc:
            try:
                _validated_public_ats_url(candidate)
            except JobProviderError:
                if not str(text or "").strip():
                    raise
                listing = parse_pasted_job_text(text)
                if not listing.get("application_url"):
                    listing["application_url"] = candidate
                return listing
            return fetch_public_ats_job(candidate)
    return parse_pasted_job_text(text or candidate)


def _read_email_parts(raw_email):
    if isinstance(raw_email, bytes):
        message = BytesParser(policy=policy.default).parsebytes(raw_email)
    else:
        message = Parser(policy=policy.default).parsestr(str(raw_email or ""))

    body_parts = []
    html_parts = []
    if message.is_multipart():
        for part in message.walk():
            if part.get_filename():
                continue
            if part.get_content_type() == "text/plain":
                try:
                    body_parts.append(part.get_content())
                except (LookupError, UnicodeDecodeError):
                    continue
            elif part.get_content_type() == "text/html":
                try:
                    html_parts.append(_html_to_text(part.get_content()))
                except (LookupError, UnicodeDecodeError):
                    continue
    elif message.get_content_type() == "text/plain":
        try:
            body_parts.append(message.get_content())
        except (LookupError, UnicodeDecodeError):
            pass
    elif message.get_content_type() == "text/html":
        try:
            html_parts.append(_html_to_text(message.get_content()))
        except (LookupError, UnicodeDecodeError):
            pass
    body = "\n".join(part for part in body_parts if part) or "\n".join(
        part for part in html_parts if part
    )
    if not body:
        raise JobProviderError(
            "The alert email has no readable plain-text job content."
        )
    return message, body


def parse_job_alert_email_jobs(raw_email):
    message, body = _read_email_parts(raw_email)
    jobs = []
    for link in dict.fromkeys(
        item.rstrip(".,);]") for item in _URL_PATTERN.findall(body)
    ):
        try:
            _validated_public_ats_url(link)
        except JobProviderError:
            continue
        jobs.append(fetch_public_ats_job(link))
    if jobs:
        return jobs

    title = str(message.get("Subject") or "").strip()
    title = re.sub(
        r"^(?:job alert|jobs? matching|new jobs?:?)\s*[:\-]?\s*",
        "",
        title,
        flags=re.IGNORECASE,
    ).strip()
    if title and not re.search(r"^(?:title|job title|role)\s*:", body, re.I | re.M):
        body = f"Job title: {title}\n{body}"
    return [parse_pasted_job_text(body)]


def parse_job_alert_email(raw_email):
    jobs = parse_job_alert_email_jobs(raw_email)
    return jobs[0]
