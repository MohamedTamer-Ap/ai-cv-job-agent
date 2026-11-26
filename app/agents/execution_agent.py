import json
import logging
import os
import re
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import pymupdf

from app.application_verifier import verify_application_materials


LOGGER = logging.getLogger(__name__)
_AUDIT_LOCK = threading.Lock()
_KILL_SWITCH = threading.Event()
_RUNS_LOCK = threading.Lock()

_BLOCKED_DOMAINS = {"linkedin.com", "indeed.com"}
_DEFAULT_AUDIT_PATH = Path("outputs/execution_audit.jsonl")
_DEFAULT_SCREENSHOT_DIR = Path("outputs/execution_screenshots")
_FIELD_SELECTOR = (
    "input:not([type=hidden]):not([type=submit]):not([type=button]), "
    "textarea, select"
)
_RECEIPT_REFERENCE_PATTERN = re.compile(
    r"\bReference ID\s*:\s*([A-Za-z0-9-]+)\b",
    re.IGNORECASE,
)


class ExecutionError(RuntimeError):
    """Raised when an execution run must stop without submitting."""


class UnknownFormFieldsError(ExecutionError):
    def __init__(self, fields):
        self.fields = fields
        super().__init__(
            "The application form has unanswered fields: "
            + ", ".join(field["label"] for field in fields)
        )


@dataclass(frozen=True)
class ExecutionConfig:
    mode: str = "FILL_AND_PAUSE"
    allowed_domains: tuple = ()
    kill_switch: bool = False
    rate_limit_per_hour: int = 5
    confirmation_timeout_seconds: int = 1800
    audit_path: Path = _DEFAULT_AUDIT_PATH
    screenshot_dir: Path = _DEFAULT_SCREENSHOT_DIR
    allow_localhost: bool = False

    @classmethod
    def from_env(cls):
        mode = os.getenv("JOB_EXECUTION_MODE", "FILL_AND_PAUSE").upper()
        if mode not in {"DRY_RUN", "FILL_AND_PAUSE", "AUTO_SUBMIT"}:
            raise ValueError(f"Unsupported job execution mode: {mode}")
        allowed_domains = tuple(
            domain.strip().lower().rstrip(".")
            for domain in os.getenv(
                "JOB_EXECUTION_ALLOWED_DOMAINS", ""
            ).split(",")
            if domain.strip()
        )
        return cls(
            mode=mode,
            allowed_domains=allowed_domains,
            kill_switch=_is_true(
                os.getenv("JOB_EXECUTION_KILL_SWITCH", "false")
            ),
            rate_limit_per_hour=int(
                os.getenv("JOB_EXECUTION_RATE_LIMIT_PER_HOUR", "5")
            ),
            confirmation_timeout_seconds=int(
                os.getenv("JOB_EXECUTION_CONFIRMATION_TIMEOUT", "1800")
            ),
            allow_localhost=_is_true(
                os.getenv("JOB_EXECUTION_ALLOW_LOCALHOST", "false")
            ),
            audit_path=Path(
                os.getenv(
                    "JOB_EXECUTION_AUDIT_PATH",
                    str(_DEFAULT_AUDIT_PATH),
                )
            ),
            screenshot_dir=Path(
                os.getenv(
                    "JOB_EXECUTION_SCREENSHOT_DIR",
                    str(_DEFAULT_SCREENSHOT_DIR),
                )
            ),
        )


@dataclass
class ExecutionRun:
    run_id: str
    status: str = "running"
    result: dict = field(default_factory=dict)
    unknown_fields: list = field(default_factory=list)
    error: str | None = None
    _confirmation: threading.Event = field(default_factory=threading.Event)
    _cancel: threading.Event = field(default_factory=threading.Event)
    _thread: threading.Thread | None = None


class ExecutionAgent:
    def __init__(self, config=None):
        self.config = config or ExecutionConfig.from_env()
        if self.config.mode not in {
            "DRY_RUN",
            "FILL_AND_PAUSE",
            "AUTO_SUBMIT",
        }:
            raise ValueError(f"Unsupported job execution mode: {self.config.mode}")
        if self.config.rate_limit_per_hour < 1:
            raise ValueError("The hourly execution limit must be at least one.")

    def run(
        self,
        application,
        profile,
        answers,
        verification,
        *,
        on_status=None,
        confirmation_event=None,
        cancel_event=None,
        explicit_answers_confirmed=False,
    ):
        run_id = str(uuid.uuid4())
        mode = self.config.mode
        screenshot_paths = []
        status = "failed"
        error_message = None
        started = datetime.now(timezone.utc)
        page = None
        receipt = None

        def report_status(value, **details):
            if on_status:
                on_status(value, **details)
            if value == "awaiting_confirmation":
                self._write_audit_entry(
                    {
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                        "run_id": run_id,
                        "job": {
                            "title": application.get("job_title"),
                            "company": application.get("company"),
                            "host": _safe_url_host(
                                application.get("application_url")
                            ),
                        },
                        "mode": mode,
                        "status": value,
                        "screenshot_paths": details.get(
                            "screenshot_paths", []
                        ),
                        "error": None,
                    }
                )

        try:
            self._validate_preflight(
                application,
                profile,
                answers,
                verification,
                explicit_answers_confirmed,
            )
            target_url = _application_url_with_identity(application)
            hostname = self._validate_url(target_url, mode)
            username = os.getenv("JOB_EXECUTION_USERNAME")
            password = os.getenv("JOB_EXECUTION_PASSWORD")
            if bool(username) != bool(password):
                raise ExecutionError(
                    "Both execution username and password environment "
                    "variables must be set together."
                )
            if username and hostname not in self.config.allowed_domains:
                raise ExecutionError(
                    "Execution credentials may be used only with an exact "
                    "allow-listed hostname."
                )
            if _kill_switch_active(self.config):
                raise ExecutionError("Application execution is disabled.")
            self._reserve_rate_slot(
                started,
                {
                    "timestamp": started.isoformat(),
                    "run_id": run_id,
                    "job": {
                        "title": application.get("job_title"),
                        "company": application.get("company"),
                        "host": hostname,
                    },
                    "mode": mode,
                    "status": "started",
                    "screenshot_paths": [],
                    "error": None,
                },
            )

            from playwright.sync_api import sync_playwright

            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(headless=True)
                try:
                    context_options = {}
                    if username and password:
                        context_options["http_credentials"] = {
                            "username": username,
                            "password": password,
                        }
                    context = browser.new_context(**context_options)
                    page = context.new_page()
                    page.goto(target_url, wait_until="domcontentloaded")
                    self._validate_url(page.url, mode)
                    self._check_for_captcha(page)
                    self._fill_form(
                        page,
                        application,
                        profile,
                        answers,
                    )
                    self._advance_steps(page, application, profile, answers)
                    self._check_for_captcha(page)
                    screenshot_paths.append(
                        self._capture_screenshot(page, run_id, "ready")
                    )
                    if _kill_switch_active(self.config):
                        raise ExecutionError(
                            "Application execution was stopped by the kill "
                            "switch."
                        )

                    if mode == "DRY_RUN":
                        status = "dry_run_complete"
                    elif mode == "FILL_AND_PAUSE":
                        report_status(
                            "awaiting_confirmation",
                            screenshot_paths=list(screenshot_paths),
                        )
                        if confirmation_event is None:
                            raise ExecutionError(
                                "FILL_AND_PAUSE requires a dashboard "
                                "confirmation event."
                            )
                        if not confirmation_event.wait(
                            self.config.confirmation_timeout_seconds
                        ):
                            status = "confirmation_timed_out"
                        elif cancel_event and cancel_event.is_set():
                            status = "cancelled"
                        else:
                            if _kill_switch_active(self.config):
                                raise ExecutionError(
                                    "Application execution was stopped by the "
                                    "kill switch."
                                )
                            self._submit(page)
                            self._check_for_captcha(page)
                            receipt = _read_submission_receipt(page, application)
                            screenshot_label = (
                                "confirmation" if receipt else "unconfirmed"
                            )
                            screenshot_paths.append(
                                self._capture_screenshot(
                                    page, run_id, screenshot_label
                                )
                            )
                            status = "submitted" if receipt else "unconfirmed"
                    else:
                        if _kill_switch_active(self.config):
                            raise ExecutionError(
                                "Application execution was stopped by the "
                                "kill switch."
                            )
                        self._submit(page)
                        self._check_for_captcha(page)
                        receipt = _read_submission_receipt(page, application)
                        screenshot_label = (
                            "confirmation" if receipt else "unconfirmed"
                        )
                        screenshot_paths.append(
                            self._capture_screenshot(
                                page, run_id, screenshot_label
                            )
                        )
                        status = "submitted" if receipt else "unconfirmed"

                    result = {
                        "run_id": run_id,
                        "status": status,
                        "mode": mode,
                        "execution_timestamp": datetime.now(
                            timezone.utc
                        ).isoformat(),
                        "screenshot_paths": screenshot_paths,
                        "host": hostname,
                        "job": {
                            "id": application.get("job_id", ""),
                            "title": application.get("job_title", ""),
                            "company": application.get("company", ""),
                        },
                        "receipt": receipt,
                    }
                    return result
                except UnknownFormFieldsError as error:
                    status = "needs_user_input"
                    error_message = _redact_sensitive(str(error))
                    if page and not screenshot_paths:
                        screenshot_paths.append(
                            self._capture_screenshot(
                                page, run_id, "needs_input"
                            )
                        )
                    report_status(
                        "needs_user_input",
                        screenshot_paths=list(screenshot_paths),
                        unknown_fields=error.fields,
                    )
                    raise
                except Exception as error:
                    error_message = _redact_sensitive(str(error))
                    if page and not screenshot_paths:
                        screenshot_paths.append(
                            self._capture_screenshot(page, run_id, "stopped")
                        )
                    report_status(
                        "failed",
                        screenshot_paths=list(screenshot_paths),
                    )
                    raise
                finally:
                    browser.close()
        except UnknownFormFieldsError as error:
            status = "needs_user_input"
            error_message = _redact_sensitive(str(error))
            raise
        except Exception as error:
            error_message = _redact_sensitive(str(error))
            raise
        finally:
            if not screenshot_paths:
                try:
                    screenshot_paths.append(
                        self._capture_safety_screenshot(
                            run_id,
                            mode,
                            error_message or "Execution completed without a browser page.",
                        )
                    )
                except (OSError, pymupdf.FileDataError) as screenshot_error:
                    LOGGER.warning(
                        "Could not capture execution status screenshot: %s",
                        _redact_sensitive(str(screenshot_error)),
                    )
            self._write_audit_entry(
                {
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "run_id": run_id,
                    "job": {
                        "title": application.get("job_title"),
                        "company": application.get("company"),
                        "host": _safe_url_host(
                            application.get("application_url")
                        ),
                    },
                    "mode": mode,
                    "status": status,
                    "screenshot_paths": screenshot_paths,
                    "error": error_message,
                    "receipt": receipt,
                    "job_id": application.get("job_id", ""),
                    "verification_warnings": (
                        verification.get("warnings", []) if verification else []
                    ),
                }
            )

    def _validate_preflight(
        self,
        application,
        profile,
        answers,
        verification,
        explicit_answers_confirmed,
    ):
        if _kill_switch_active(self.config):
            raise ExecutionError("Application execution is disabled.")
        if not application.get("submission_approved"):
            raise ExecutionError(
                "Approve this application in the dashboard before execution."
            )
        if not verification:
            raise ExecutionError(
                "The Verifier must pass the CV, cover letter, and form answers "
                "before execution."
            )
        if not verification.get("passed"):
            verification_errors = verification.get("errors") or []
            detail = "; ".join(str(error) for error in verification_errors)
            raise ExecutionError(
                "The Verifier must pass the CV, cover letter, and form answers "
                "before execution."
                + (f" Details: {detail}" if detail else "")
            )
        fresh_verification = verify_application_materials(
            application,
            profile,
            answers,
            explicit_answers_confirmed=explicit_answers_confirmed,
        )
        if not fresh_verification["passed"]:
            raise ExecutionError(
                "The Verifier rejected this application: "
                + "; ".join(fresh_verification["errors"])
            )

    def _validate_url(self, target_url, mode):
        if not target_url:
            raise ExecutionError("The application has no application URL.")
        parsed = urlparse(target_url)
        hostname = (parsed.hostname or "").lower().rstrip(".")
        if not hostname:
            raise ExecutionError("The application URL has no valid hostname.")
        if parsed.username or parsed.password:
            raise ExecutionError(
                "Application URLs must not contain embedded credentials."
            )
        if any(
            hostname == domain or hostname.endswith("." + domain)
            for domain in _BLOCKED_DOMAINS
        ):
            raise ExecutionError(
                "Automation is disabled for LinkedIn and Indeed."
            )
        is_localhost = hostname in {"localhost", "127.0.0.1", "::1"}
        if parsed.scheme != "https" and not (
            self.config.allow_localhost and is_localhost
            and parsed.scheme == "http"
        ):
            raise ExecutionError(
                "Application pages must use HTTPS; HTTP is allowed only for "
                "the local mock portal."
            )
        if mode == "AUTO_SUBMIT" and hostname not in self.config.allowed_domains:
            raise ExecutionError(
                f"AUTO_SUBMIT is disabled for non-allow-listed domain: "
                f"{hostname}"
            )
        return hostname

    def _reserve_rate_slot(self, now, entry):
        path = self.config.audit_path
        cutoff = now - timedelta(hours=1)
        path.parent.mkdir(parents=True, exist_ok=True)
        with _AUDIT_LOCK:
            recent_runs = set()
            if path.exists():
                with path.open(encoding="utf-8") as audit_file:
                    for line_number, line in enumerate(audit_file, start=1):
                        if not line.strip():
                            continue
                        try:
                            audit_entry = json.loads(line)
                            timestamp = datetime.fromisoformat(
                                audit_entry["timestamp"]
                            )
                        except (
                            json.JSONDecodeError,
                            KeyError,
                            ValueError,
                        ) as error:
                            raise ExecutionError(
                                f"Execution audit log is invalid at line "
                                f"{line_number}: {error}"
                            ) from error
                        if (
                            timestamp >= cutoff
                            and audit_entry.get("status") == "started"
                        ):
                            recent_runs.add(audit_entry.get("run_id"))
            if len(recent_runs) >= self.config.rate_limit_per_hour:
                raise ExecutionError(
                    "The hourly application execution limit has been reached."
                )
            with path.open("a", encoding="utf-8") as audit_file:
                audit_file.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def _write_audit_entry(self, entry):
        path = self.config.audit_path
        path.parent.mkdir(parents=True, exist_ok=True)
        with _AUDIT_LOCK, path.open("a", encoding="utf-8") as audit_file:
            audit_file.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def _capture_screenshot(self, page, run_id, label):
        directory = self.config.screenshot_dir
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"{run_id}_{label}.png"
        page.screenshot(path=str(path), full_page=True)
        return str(path)

    def _capture_safety_screenshot(self, run_id, mode, message):
        directory = self.config.screenshot_dir
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"{run_id}_blocked.png"
        safe_message = _redact_sensitive(message).encode(
            "ascii", errors="replace"
        ).decode("ascii")
        with pymupdf.open() as document:
            page = document.new_page(width=700, height=240)
            page.insert_textbox(
                (36, 36, 664, 204),
                f"Execution status: {mode}\n\n{safe_message}",
                fontname="helv",
                fontsize=12,
            )
            page.get_pixmap().save(str(path))
        return str(path)

    def _fill_form(self, page, application, profile, answers):
        fields = page.locator(_FIELD_SELECTOR)
        unknown = []
        for index in range(fields.count()):
            field_locator = fields.nth(index)
            if not field_locator.is_visible():
                continue
            details = field_locator.evaluate(
                """element => {
                    const byFor = element.id
                      ? document.querySelector(`label[for="${element.id}"]`)
                      : null;
                    const parentLabel = element.closest('label');
                    const group = element.closest('fieldset');
                    return {
                      name: element.name || '',
                      id: element.id || '',
                      type: element.type || element.tagName.toLowerCase(),
                      label: (byFor || parentLabel)?.innerText
                        || group?.querySelector('legend')?.innerText
                        || element.getAttribute('aria-label')
                        || element.placeholder
                        || element.name
                        || element.id
                        || ''
                    };
                }"""
            )
            label = " ".join(details["label"].split())
            kind = details["type"].lower()
            if kind == "file":
                document_path = _document_for_field(label, application)
                if document_path:
                    field_locator.set_input_files(str(document_path))
                else:
                    unknown.append(
                        {"label": label or f"Upload field {index + 1}"}
                    )
                continue
            value = _resolve_field_value(label, details, profile, answers)
            if value is None:
                unknown.append(
                    {"label": label or f"Form field {index + 1}"}
                )
                continue
            if kind == "checkbox":
                if isinstance(value, bool):
                    field_locator.set_checked(value)
                else:
                    normalized = str(value).strip().casefold()
                    if normalized not in {"yes", "no", "true", "false"}:
                        unknown.append({"label": label})
                    else:
                        field_locator.set_checked(
                            normalized in {"yes", "true"}
                        )
            elif kind == "radio":
                field_locator.check()
            elif kind == "select-one":
                field_locator.select_option(label=str(value))
            else:
                field_locator.fill(str(value))
        if unknown:
            raise UnknownFormFieldsError(unknown)

    def _advance_steps(self, page, application, profile, answers):
        for _ in range(10):
            next_button = _visible_next_button(page)
            if next_button is None:
                return
            next_button.click()
            page.wait_for_timeout(100)
            self._validate_url(page.url, self.config.mode)
            self._check_for_captcha(page)
            self._fill_form(page, application, profile, answers)
        raise ExecutionError(
            "Application form exceeded the 10-step safety limit."
        )

    def _check_for_captcha(self, page):
        captcha_selector = (
            "iframe[src*='captcha' i], iframe[title*='captcha' i], "
            ".g-recaptcha, [data-sitekey], [id*='captcha' i]"
        )
        body_text = page.locator("body").inner_text().casefold()
        if page.locator(captcha_selector).count() or any(
            phrase in body_text
            for phrase in (
                "verify you are human",
                "complete the captcha",
                "captcha challenge",
            )
        ):
            raise ExecutionError(
                "A CAPTCHA was detected. Execution stopped; no CAPTCHA "
                "bypass was attempted."
            )

    def _submit(self, page):
        controls = page.locator(
            "button[type='submit'], input[type='submit']"
        )
        submit = None
        for index in range(controls.count()):
            control = controls.nth(index)
            label = (
                control.inner_text()
                or control.get_attribute("value")
                or ""
            )
            if re.search(r"\b(submit|apply|send application)\b", label, re.I):
                submit = control
                break
        if submit is None:
            raise ExecutionError(
                "No clearly labelled final submit control was found; "
                "application was not sent."
            )
        if not submit.is_visible() or not submit.is_enabled():
            raise ExecutionError(
                "The final submit control is unavailable; application was "
                "not sent."
            )
        submit.click()
        page.wait_for_load_state("domcontentloaded", timeout=5000)


class ExecutionRunManager:
    def __init__(self, agent=None):
        self.agent = agent or ExecutionAgent()
        self._runs = {}
        self._lock = _RUNS_LOCK

    def start(
        self,
        application,
        profile,
        answers,
        verification,
        *,
        explicit_answers_confirmed=False,
        mode=None,
    ):
        agent = self.agent
        if mode and mode != self.agent.config.mode:
            config = ExecutionConfig(
                **{**self.agent.config.__dict__, "mode": mode}
            )
            agent = ExecutionAgent(config)
        run = ExecutionRun(run_id=str(uuid.uuid4()))
        with self._lock:
            self._runs[run.run_id] = run

        def update_status(status, **details):
            run.result.update(details)
            if status == "needs_user_input":
                run.unknown_fields = details.get("unknown_fields", [])
            run.status = status

        def execute():
            try:
                run.result = agent.run(
                    application,
                    profile,
                    answers,
                    verification,
                    on_status=update_status,
                    confirmation_event=run._confirmation,
                    cancel_event=run._cancel,
                    explicit_answers_confirmed=explicit_answers_confirmed,
                )
                run.status = run.result["status"]
            except UnknownFormFieldsError as error:
                run.unknown_fields = error.fields
                run.error = _redact_sensitive(str(error))
                run.status = "needs_user_input"
            except Exception as error:
                safe_error = _redact_sensitive(str(error))
                LOGGER.warning("Application execution stopped: %s", safe_error)
                run.error = safe_error
                run.status = "failed"

        run._thread = threading.Thread(target=execute, daemon=True)
        run._thread.start()
        return run.run_id

    def get(self, run_id):
        with self._lock:
            return self._runs.get(run_id)

    def confirm(self, run_id):
        run = self.get(run_id)
        if not run or run.status != "awaiting_confirmation":
            raise ExecutionError(
                "This execution run is not waiting for confirmation."
            )
        run.status = "confirmation_received"
        run._confirmation.set()

    def cancel(self, run_id):
        run = self.get(run_id)
        if not run:
            raise ExecutionError("Execution run was not found.")
        run._cancel.set()
        run._confirmation.set()


_DEFAULT_MANAGER = None
_DEFAULT_MANAGER_LOCK = threading.Lock()


def get_execution_run_manager():
    global _DEFAULT_MANAGER
    with _DEFAULT_MANAGER_LOCK:
        if _DEFAULT_MANAGER is None:
            _DEFAULT_MANAGER = ExecutionRunManager()
        return _DEFAULT_MANAGER


def set_execution_kill_switch(enabled):
    if enabled:
        _KILL_SWITCH.set()
    else:
        _KILL_SWITCH.clear()


def _kill_switch_active(config):
    return (
        config.kill_switch
        or _KILL_SWITCH.is_set()
        or _is_true(os.getenv("JOB_EXECUTION_KILL_SWITCH", "false"))
    )


def _resolve_field_value(label, details, profile, answers):
    label_key = _normalize(label)
    answer_values = {
        _normalize(key): value for key, value in (answers or {}).items()
    }
    if label_key in answer_values:
        return answer_values[label_key]

    field_key = _normalize(details.get("name", "") + " " + details.get("id", ""))
    combined = f"{label_key} {field_key}"
    if any(token in combined for token in ("email", "e mail")):
        return profile.get("email")
    if any(token in combined for token in ("phone", "telephone", "mobile")):
        return profile.get("phone") or profile.get("phone_number")
    if "first name" in combined or "given name" in combined:
        return _name_part(profile.get("name", ""), first=True)
    if "last name" in combined or "family name" in combined:
        return _name_part(profile.get("name", ""), first=False)
    if any(token in combined for token in ("full name", "candidate name", "your name")):
        return profile.get("name")
    if any(token in combined for token in ("city", "location", "address")):
        return profile.get("city") or profile.get("location")

    for key, value in answer_values.items():
        if key and (key in label_key or label_key in key):
            return value
    return None


def _document_for_field(label, application):
    normalized = _normalize(label)
    documents = application.get("documents") or {}
    if any(token in normalized for token in ("cover letter", "coverletter")):
        return documents.get("cover_letter")
    if any(token in normalized for token in ("cv", "resume", "curriculum")):
        return documents.get("tailored_cv")
    return None


def _visible_next_button(page):
    buttons = page.locator("button, input[type='button']")
    for index in range(buttons.count()):
        button = buttons.nth(index)
        if not button.is_visible() or not button.is_enabled():
            continue
        label = (button.inner_text() or button.get_attribute("value") or "")
        if re.fullmatch(r"\s*(next|continue)\s*(step)?\s*", label, re.I):
            return button
    return None


def _normalize(value):
    return re.sub(r"[^a-z0-9]+", " ", str(value or "").casefold()).strip()


def _name_part(name, *, first):
    parts = str(name or "").split()
    if not parts:
        return None
    return parts[0] if first else parts[-1]


def _is_true(value):
    return str(value).strip().casefold() in {"1", "true", "yes", "on"}


def _safe_url_host(target_url):
    if not target_url:
        return None
    try:
        return urlparse(target_url).hostname
    except ValueError:
        return None


def _application_url_with_identity(application):
    target_url = application.get("application_url")
    if not target_url:
        return target_url
    parsed = urlparse(target_url)
    query = [
        (key, value)
        for key, value in parse_qsl(parsed.query, keep_blank_values=True)
        if key not in {"job_id", "job_title", "company"}
    ]
    query.extend(
        [
            ("job_id", str(application.get("job_id") or "")),
            ("job_title", str(application.get("job_title") or "")),
            ("company", str(application.get("company") or "")),
        ]
    )
    return urlunparse(parsed._replace(query=urlencode(query)))


def _read_submission_receipt(page, application):
    text = page.locator("body").inner_text()
    reference = _RECEIPT_REFERENCE_PATTERN.search(text)
    if not reference:
        return None

    receipt = {
        "reference_id": reference.group(1),
        "job_id": _receipt_value(text, "Job ID"),
        "job_title": _receipt_value(text, "Job title"),
        "company": _receipt_value(text, "Company"),
        "timestamp": _receipt_value(text, "Timestamp"),
        "uploads": {},
    }
    if not receipt["timestamp"]:
        return None
    try:
        datetime.fromisoformat(receipt["timestamp"])
    except ValueError:
        return None

    for key, label, document_key in (
        ("cv", "CV", "tailored_cv"),
        ("cover_letter", "Cover letter", "cover_letter"),
    ):
        match = re.search(
            rf"(?im)^\s*{re.escape(label)}\s*:\s*(.+?)\s*"
            r"\((\d+)\s+bytes?\)\s*$",
            text,
        )
        if not match:
            return None
        expected_path = Path(
            str(
                (application.get("documents") or {}).get(document_key) or ""
            )
        )
        filename = match.group(1).strip()
        if filename != expected_path.name:
            return None
        receipt["uploads"][key] = {
            "filename": filename,
            "size_bytes": int(match.group(2)),
        }

    for key in ("job_id", "job_title", "company"):
        expected = str(application.get(key) or "").strip()
        actual = receipt[key].strip()
        if not expected or actual.casefold() != expected.casefold():
            return None
    return receipt


def _receipt_value(text, label):
    match = re.search(
        rf"(?im)^\s*{re.escape(label)}\s*:\s*(.*?)\s*$",
        text,
    )
    return match.group(1).strip() if match else ""


def get_execution_history(path=None):
    audit_path = Path(
        path
        or os.getenv("JOB_EXECUTION_AUDIT_PATH")
        or _DEFAULT_AUDIT_PATH
    )
    if not audit_path.exists():
        return []
    latest = {}
    with audit_path.open(encoding="utf-8") as audit_file:
        for line_number, line in enumerate(audit_file, start=1):
            if not line.strip():
                continue
            try:
                entry = json.loads(line)
                run_id = entry["run_id"]
                entry["timestamp"]
            except (json.JSONDecodeError, KeyError) as error:
                raise ValueError(
                    f"Execution audit log is invalid at line {line_number}: "
                    f"{error}"
                ) from error
            latest[run_id] = entry
    return sorted(
        latest.values(),
        key=lambda entry: entry["timestamp"],
        reverse=True,
    )


def _redact_sensitive(message):
    def redact_url(match):
        parsed = urlparse(match.group(0))
        hostname = parsed.hostname
        if not hostname:
            return "[REDACTED URL]"
        host = f"[{hostname}]" if ":" in hostname else hostname
        try:
            port = f":{parsed.port}" if parsed.port else ""
        except ValueError:
            port = ""
        return f"{parsed.scheme}://{host}{port}{parsed.path}"

    message = re.sub(
        r"https?://[^\s'\"<>]+",
        redact_url,
        message,
    )
    message = re.sub(
        r"(?i)(https?://)[^\s/@]+:[^\s/@]+@",
        r"\1[REDACTED]@",
        message,
    )
    return re.sub(
        r"(?i)(password|passwd|token|secret|api[_-]?key|authorization)"
        r"([=:]\s*)[^&\s,;]+",
        r"\1\2[REDACTED]",
        message,
    )
