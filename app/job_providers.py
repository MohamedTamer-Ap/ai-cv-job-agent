import html
from html.parser import HTMLParser
import copy
import logging
import os
import re
import time
from urllib.parse import urlparse

import requests


ARBEITNOW_API_URL = "https://www.arbeitnow.com/api/job-board-api"
ADZUNA_API_URL = "https://api.adzuna.com/v1/api/jobs"
JOOBLE_API_URL = "https://jooble.org/api"
BUNDESAGENTUR_API_URL = (
    "https://rest.arbeitsagentur.de/jobboerse/"
    "jobsuche-service/pc/v6/jobs"
)
GREENHOUSE_API_URL = "https://boards-api.greenhouse.io/v1/boards"
LEVER_API_URL = "https://api.lever.co/v0/postings"
PUBLIC_SEARCH_CACHE_SECONDS = 300
PUBLIC_SEARCH_CACHE_MAX_ENTRIES = 128

LOGGER = logging.getLogger(__name__)
_PUBLIC_SEARCH_CACHE = {}


class JobProviderError(Exception):
    pass


class _HTMLTextParser(HTMLParser):
    BLOCK_TAGS = {
        "br", "div", "li", "p", "section", "ul", "ol",
    }

    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in self.BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self.BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data):
        self.parts.append(data)


def _html_to_text(value):
    parser = _HTMLTextParser()
    parser.feed(html.unescape(value or ""))
    return "\n".join(
        line.strip()
        for line in "".join(parser.parts).splitlines()
        if line.strip()
    )


def _get_json(url, *, params=None, headers=None, provider):
    try:
        response = requests.get(
            url,
            params=params,
            headers=headers,
            timeout=30,
        )
        response.raise_for_status()
        return response.json()
    except requests.exceptions.RequestException as error:
        status = getattr(error.response, "status_code", None)
        status_message = f" (HTTP {status})" if status else ""
        raise JobProviderError(
            f"{provider} API request failed{status_message}."
        ) from None
    except ValueError:
        raise JobProviderError(
            f"{provider} API returned invalid JSON."
        ) from None


def search_arbeitnow(keyword, location="", size=10):
    return search_arbeitnow_jobs([keyword], location=location, size=size)


def search_arbeitnow_jobs(keywords, location="", size=10):
    normalized_location = (location or "").strip().casefold()
    country_wide = normalized_location in (
        "", "de", "germany", "deutschland", "remote",
    )
    jobs = []
    counts = {keyword: 0 for keyword in keywords}
    page = 1

    while any(count < size for count in counts.values()) and page <= 5:
        data = _get_json(
            ARBEITNOW_API_URL,
            params={"page": page},
            provider="Arbeitnow",
        )
        if not isinstance(data, dict) or not isinstance(data.get("data"), list):
            raise JobProviderError(
                "Arbeitnow API returned an unexpected response format."
            )

        for raw in data["data"]:
            title = raw.get("title") or ""
            description = _html_to_text(raw.get("description", ""))
            job_location = raw.get("location") or "Not specified"
            searchable = f"{title}\n{description}".casefold()
            if (
                not country_wide
                and normalized_location not in job_location.casefold()
            ):
                continue

            for keyword in keywords:
                if (
                    counts[keyword] < size
                    and keyword.casefold() in searchable
                ):
                    listing = normalize_listing({
                        "id": raw.get("slug"),
                        "title": title,
                        "company_name": raw.get("company_name"),
                        "location": job_location,
                        "remote_possible": raw.get("remote"),
                        "url": raw.get("url"),
                        "date": raw.get("created_at"),
                        "description": description,
                    }, "arbeitnow")
                    jobs.append(listing)
                    counts[keyword] += 1

        if not any(count < size for count in counts.values()):
            break
        if not (data.get("links") or {}).get("next"):
            break
        page += 1

    return jobs


def search_bundesagentur(keyword, location="Deutschland", size=10):
    data = _get_json(
        BUNDESAGENTUR_API_URL,
        params={
            "was": keyword,
            "wo": location,
            "page": 1,
            "size": size,
        },
        headers={"X-API-Key": "jobboerse-jobsuche"},
        provider="Bundesagentur für Arbeit",
    )
    if not isinstance(data, dict) or not isinstance(
        data.get("stellenangebote", data.get("ergebnisliste")), list
    ):
        raise JobProviderError(
            "Bundesagentur für Arbeit returned an unexpected response format."
        )

    raw_listings = data.get("stellenangebote", data.get("ergebnisliste", []))
    jobs = []
    for raw in raw_listings[:size]:
        locations = raw.get("stellenlokationen") or []
        address = (locations[0].get("adresse") or {}) if locations else {}
        listing = normalize_listing({
            "id": raw.get("referenznummer"),
            "title": raw.get("stellenangebotsTitel"),
            "company": raw.get("firma"),
            "location": address.get("ort"),
            "remote_possible": raw.get("homeofficemoeglich", False),
            "url": raw.get("externeURL") or raw.get("arbeitsort"),
            "date": raw.get("datumErsteVeroeffentlichung"),
            "description": raw.get("stellenbeschreibung") or "",
        }, "bundesagentur")
        if listing and listing["job_title"]:
            listing["description_complete"] = bool(
                listing["full_description"].strip()
            )
            jobs.append(listing)
    return jobs


def _board_reference(value, provider):
    raw = str(value or "").strip()
    if not raw:
        return None, None
    parsed = urlparse(raw if "://" in raw else f"https://{raw}")
    host = (parsed.hostname or "").casefold()
    path_parts = [part for part in parsed.path.split("/") if part]
    if provider == "greenhouse":
        if host not in {"boards.greenhouse.io", "job-boards.greenhouse.io"}:
            raise JobProviderError(
                "Greenhouse board URLs must use boards.greenhouse.io."
            )
        if not path_parts:
            raise JobProviderError("A Greenhouse board URL must include its board token.")
        return path_parts[0], None
    if host != "jobs.lever.co":
        raise JobProviderError("Lever board URLs must use jobs.lever.co.")
    if not path_parts:
        raise JobProviderError("A Lever board URL must include its site name.")
    return path_parts[0], None


def search_greenhouse_boards(board_urls, keywords=(), size=10):
    jobs = []
    for board_url in board_urls:
        board, _ = _board_reference(board_url, "greenhouse")
        if not board:
            continue
        data = _get_json(
            f"{GREENHOUSE_API_URL}/{board}/jobs",
            params={"content": "true"},
            provider=f"Greenhouse ({board})",
        )
        if not isinstance(data, dict) or not isinstance(data.get("jobs"), list):
            raise JobProviderError(
                f"Greenhouse board {board} returned an unexpected response format."
            )
        board_jobs = []
        for raw in data["jobs"]:
            description = _html_to_text(raw.get("content", ""))
            searchable = (
                f"{raw.get('title', '')} {description}"
            ).casefold()
            if keywords and not any(
                str(keyword).casefold() in searchable for keyword in keywords
            ):
                continue
            location_data = raw.get("location") or {}
            listing = normalize_listing({
                "id": f"greenhouse-{board}-{raw.get('id')}",
                "title": raw.get("title"),
                "company": raw.get("company_name") or board.replace("-", " ").title(),
                "location": location_data.get("name") if isinstance(location_data, dict) else location_data,
                "url": raw.get("absolute_url"),
                "date": raw.get("updated_at"),
                "description": description,
            }, "greenhouse")
            if listing:
                listing["description_complete"] = bool(description)
                board_jobs.append(listing)
                if len(board_jobs) >= size:
                    break
        jobs.extend(board_jobs)
    return jobs


def search_lever_boards(board_urls, keywords=(), size=10):
    jobs = []
    for board_url in board_urls:
        site, _ = _board_reference(board_url, "lever")
        if not site:
            continue
        data = _get_json(
            f"{LEVER_API_URL}/{site}",
            params={"mode": "json"},
            provider=f"Lever ({site})",
        )
        if not isinstance(data, list):
            raise JobProviderError(
                f"Lever site {site} returned an unexpected response format."
            )
        site_jobs = []
        for raw in data:
            description = raw.get("descriptionPlain") or _html_to_text(
                raw.get("description", "")
            )
            searchable = f"{raw.get('text', '')} {description}".casefold()
            if keywords and not any(
                str(keyword).casefold() in searchable for keyword in keywords
            ):
                continue
            categories = raw.get("categories") or {}
            listing = normalize_listing({
                "id": f"lever-{site}-{raw.get('id')}",
                "title": raw.get("text"),
                "company": raw.get("company") or site.replace("-", " ").title(),
                "location": categories.get("location"),
                "url": raw.get("hostedUrl") or raw.get("applyUrl"),
                "date": raw.get("createdAt"),
                "description": description,
            }, "lever")
            if listing:
                listing["description_complete"] = bool(description)
                site_jobs.append(listing)
                if len(site_jobs) >= size:
                    break
        jobs.extend(site_jobs)
    return jobs


def search_public_job_sources(
    keywords,
    location="Deutschland",
    size=10,
    greenhouse_boards=(),
    lever_boards=(),
):
    normalized_keywords = tuple(str(item).strip() for item in keywords if str(item).strip())
    greenhouse_boards = tuple(str(item).strip() for item in greenhouse_boards if str(item).strip())
    lever_boards = tuple(str(item).strip() for item in lever_boards if str(item).strip())
    cache_key = (
        normalized_keywords,
        str(location).strip(),
        int(size),
        greenhouse_boards,
        lever_boards,
    )
    now = time.monotonic()
    expired_keys = [
        key for key, entry in _PUBLIC_SEARCH_CACHE.items()
        if entry[0] <= now
    ]
    for key in expired_keys:
        del _PUBLIC_SEARCH_CACHE[key]
    cached = _PUBLIC_SEARCH_CACHE.get(cache_key)
    if cached and cached[0] > now:
        return copy.deepcopy(cached[1])

    providers = [
        (
            "Bundesagentur für Arbeit",
            lambda: [
                job
                for keyword in normalized_keywords
                for job in search_bundesagentur(keyword, location, size)
            ],
        ),
        (
            "Arbeitnow",
            lambda: search_arbeitnow_jobs(
                normalized_keywords,
                location=location,
                size=size,
            ),
        ),
    ]
    if greenhouse_boards:
        providers.append((
            "Greenhouse",
            lambda: search_greenhouse_boards(
                greenhouse_boards,
                normalized_keywords,
                size,
            ),
        ))
    if lever_boards:
        providers.append((
            "Lever",
            lambda: search_lever_boards(
                lever_boards,
                normalized_keywords,
                size,
            ),
        ))

    collected = []
    errors = []
    for provider_name, search in providers:
        try:
            collected.extend(search())
        except JobProviderError as error:
            errors.append(f"{provider_name}: {error}")
            LOGGER.warning("%s public search failed: %s", provider_name, error)

    if not collected and errors:
        raise JobProviderError(
            "All configured public job providers failed. " + " ".join(errors)
        )

    from agents.job_search_agent import remove_duplicate_jobs

    deduplicated = remove_duplicate_jobs(collected)
    if len(_PUBLIC_SEARCH_CACHE) >= PUBLIC_SEARCH_CACHE_MAX_ENTRIES:
        oldest_key = next(iter(_PUBLIC_SEARCH_CACHE))
        del _PUBLIC_SEARCH_CACHE[oldest_key]
    _PUBLIC_SEARCH_CACHE[cache_key] = (
        now + PUBLIC_SEARCH_CACHE_SECONDS,
        copy.deepcopy(deduplicated),
    )
    return deduplicated


def clear_public_search_cache():
    _PUBLIC_SEARCH_CACHE.clear()


def search_adzuna(keyword, location="", size=10):
    app_id = os.getenv("ADZUNA_APP_ID", "").strip()
    app_key = os.getenv("ADZUNA_APP_KEY", "").strip()
    if not app_id or not app_key:
        raise JobProviderError(
            "Set ADZUNA_APP_ID and ADZUNA_APP_KEY to use Adzuna."
        )

    data = _get_json(
        f"{ADZUNA_API_URL}/de/search/1",
        params={
            "app_id": app_id,
            "app_key": app_key,
            "results_per_page": size,
            "what": keyword,
            "where": location,
            "content-type": "application/json",
        },
        headers={"Accept": "application/json"},
        provider="Adzuna",
    )
    if not isinstance(data, dict) or not isinstance(data.get("results"), list):
        raise JobProviderError(
            "Adzuna API returned an unexpected response format."
        )

    jobs = []
    for raw in data["results"]:
        location_data = raw.get("location") or {}
        company_data = raw.get("company") or {}
        listing = normalize_listing({
            "id": raw.get("id"),
            "title": raw.get("title"),
            "company": company_data.get("display_name"),
            "location": location_data.get("display_name"),
            "url": raw.get("redirect_url"),
            "date": raw.get("created"),
            "description": raw.get("description"),
        }, "adzuna")
        listing["description_complete"] = False
        jobs.append(listing)
    return jobs


def search_jooble(keyword, location="", size=10):
    api_key = os.getenv("JOOBLE_API_KEY", "").strip()
    if not api_key:
        raise JobProviderError(
            "Set JOOBLE_API_KEY to use the Jooble API."
        )

    endpoint = f"{JOOBLE_API_URL}/{api_key}"
    try:
        response = requests.post(
            endpoint,
            json={
                "keywords": keyword,
                "location": location,
                "ResultOnPage": size,
                "page": 1,
            },
            headers={"Content-Type": "application/json"},
            timeout=30,
        )
        response.raise_for_status()
        data = response.json()
    except requests.exceptions.RequestException as error:
        status = getattr(error.response, "status_code", None)
        status_message = f" (HTTP {status})" if status else ""
        raise JobProviderError(
            f"Jooble API request failed{status_message}."
        ) from None
    except ValueError:
        raise JobProviderError("Jooble API returned invalid JSON.") from None

    if not isinstance(data, dict) or not isinstance(data.get("jobs"), list):
        raise JobProviderError(
            "Jooble API returned an unexpected response format."
        )

    jobs = []
    for raw in data["jobs"][:size]:
        listing = normalize_listing({
            "id": raw.get("id") or raw.get("link"),
            "title": raw.get("title"),
            "company": raw.get("company"),
            "location": raw.get("location"),
            "url": raw.get("link"),
            "date": raw.get("updated"),
            "description": raw.get("snippet"),
        }, "jooble")
        listing["description_complete"] = False
        jobs.append(listing)
    return jobs


def normalize_listing(raw, provider):
    if not isinstance(raw, dict):
        return None

    return {
        "job_id": str(
            raw.get("job_id")
            or raw.get("id")
            or raw.get("jobKey")
            or raw.get("reference")
            or ""
        ).strip() or None,
        "job_title": raw.get("job_title") or raw.get("title"),
        "company": raw.get("company")
        or raw.get("company_name")
        or raw.get("employer")
        or "Not specified",
        "location": raw.get("location") or "Not specified",
        "remote_possible": bool(raw.get("remote_possible", False)),
        "application_url": raw.get("application_url") or raw.get("url"),
        "published_date": raw.get("published_date") or raw.get("date"),
        "full_description": raw.get("full_description")
        or raw.get("description")
        or raw.get("content")
        or "",
        "description_complete": raw.get("description_complete", True),
        "source": raw.get("source") or provider,
    }


def import_manual_listings(data):
    if isinstance(data, list):
        raw_listings = data
    elif isinstance(data, dict):
        raw_listings = data.get("jobs") or data.get("listings")
    else:
        raise JobProviderError("Manual listing data must be a JSON array or object.")

    if not isinstance(raw_listings, list):
        raise JobProviderError("Manual listing data has no jobs/listings array.")

    listings = []
    for raw in raw_listings:
        listing = normalize_listing(raw, "manual")
        if listing and listing["job_title"]:
            listings.append(listing)
    if not listings:
        raise JobProviderError("No usable listings were found in the supplied data.")
    return listings


def search_partner_api(keyword, location="", size=10):
    endpoint = os.getenv("JOB_PARTNER_API_URL", "").strip()
    if not endpoint:
        raise JobProviderError(
            "JOB_PARTNER_API_URL is not configured. Set it to an authorized "
            "job-search API endpoint before using --provider approved_partner."
        )

    headers = {}
    api_key = os.getenv("JOB_PARTNER_API_KEY", "").strip()
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    try:
        response = requests.get(
            endpoint,
            headers=headers,
            params={
                "keyword": keyword,
                "location": location,
                "size": size,
            },
            timeout=30,
        )
        response.raise_for_status()
        data = response.json()
    except requests.exceptions.RequestException as error:
        raise JobProviderError(
            f"Approved partner API request failed: {error}"
        ) from error
    except ValueError as error:
        raise JobProviderError(
            "Approved partner API returned invalid JSON."
        ) from error

    if isinstance(data, dict):
        raw_listings = data.get("jobs") or data.get("listings") or []
    elif isinstance(data, list):
        raw_listings = data
    else:
        raw_listings = []

    listings = []
    for raw in raw_listings:
        listing = normalize_listing(raw, "approved_partner")
        if listing and listing["job_title"]:
            listings.append(listing)
    return listings
