"""Local pytest configuration and workbook reporting for the golden suite."""

import json
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from .fixtures import Budget
from .quota import RequestPacer
from .schema import load_cases
from .settings import load_settings

HERE = Path(__file__).resolve().parent


class EvalRun:
    def __init__(self, settings):
        self.cases = load_cases()
        live = settings.mode != "offline"
        generation_key = settings.generation_key if live else ""
        self.credential_error = None
        if live and not generation_key:
            self.credential_error = "Configure BDR_AI_GENERATION_KEY or GEMINI_API_KEY in the assignment .env before running live generation."
        self.secrets = (generation_key,) if generation_key else ()
        self.pacer = RequestPacer(settings.minimum_request_seconds)
        self.config = {"mode": "live" if live else "control", "key": generation_key,
                       "model": settings.model, "fallback_models": settings.fallback_models if live else (),
                       "pacer": self.pacer}
        self.budget = Budget(settings.max_calls, settings.max_tokens, settings.max_seconds)
        self.selected_cases = set()
        now = datetime.now(timezone.utc)
        ident = now.strftime("%Y%m%dT%H%M%S.%fZ")
        self.events = []
        self.manifest = {
            "run_id": ident, "started_at": now.isoformat(),
            "mode": "Localhost HTTP with live Gemini" if live else "Localhost HTTP simulation; no live model",
            "generation_model": settings.model if live else None,
            "generation_fallback_models": settings.fallback_models if live else (),
            "cases": [case.model_dump(mode="json") for case in self.cases],
            "provider_limits": {"generation_calls": settings.max_calls,
                                "minimum_request_spacing_seconds": settings.minimum_request_seconds,
                                "token_reservation_per_generation_budget": settings.max_tokens,
                                "seconds_for_starting_calls": settings.max_seconds},
            "cost": "Unknown. Observed provider token use is recorded when returned.",
        }

    def record(self, event_type, row):
        event = {"type": event_type, **row}
        if self.secrets:
            event = self.redact(event)
        self.events.append(json.loads(json.dumps(event, allow_nan=False)))

    def redact(self, value):
        if isinstance(value, str):
            for secret in self.secrets:
                value = value.replace(secret, "[redacted]")
        elif isinstance(value, dict):
            return {key: self.redact(item) for key, item in value.items()}
        elif isinstance(value, (tuple, list)):
            return [self.redact(item) for item in value]
        return value

    def finish(self, exitstatus):
        from .report import write_report

        self.record("run", {
            "finished_at": datetime.now(timezone.utc).isoformat(), "pytest_exit_status": int(exitstatus),
            "selected_cases": sorted(self.selected_cases),
            "generation_calls": self.budget.calls,
            "provider_pacing": self.pacer.summary(),
        })
        return write_report(self.manifest, self.events)


def has_eval_boundary(config):
    cutdir = config.getoption("confcutdir", default=None)
    if cutdir:
        return Path(cutdir).resolve() == HERE
    return config.inipath == HERE / "pytest.ini"


def pytest_addoption(parser):
    parser.addoption(
        "--harness-checks", action="store_true",
        help="Run only the AI evaluation harness checks without provider access or a workbook.",
    )


@pytest.hookimpl(tryfirst=True)
def pytest_configure(config):
    if has_eval_boundary(config):
        if config.getoption("numprocesses", 0):
            raise pytest.UsageError("Run the AI evaluation suite in one process to share its budgets and report.")
        config.pluginmanager.set_blocked("deepeval")
        config.pluginmanager.set_blocked("cacheprovider")


def pytest_ignore_collect(collection_path, config):
    if collection_path.parent == HERE and collection_path.name.startswith("test_"):
        if not has_eval_boundary(config):
            return True
        is_case_file = collection_path.name == "test_cases.py"
        if config.getoption("harness_checks"):
            return collection_path.name not in {"test_report.py", "test_localhost.py"}
        return not is_case_file
    return None


def pytest_sessionstart(session):
    if (has_eval_boundary(session.config) and not session.config.option.collectonly
            and not session.config.getoption("harness_checks")):
        try:
            settings = load_settings()
        except ValueError as exc:
            raise pytest.UsageError(str(exc)) from None
        session.config._bdr_ai_run = EvalRun(settings)


def pytest_collection_finish(session):
    run = getattr(session.config, "_bdr_ai_run", None)
    if not run:
        return
    for item in session.items:
        callspec = getattr(item, "callspec", None)
        if item.name.startswith("test_golden[") and callspec:
            run.selected_cases.add(callspec.params["case"].case_id)


@pytest.fixture(scope="session")
def ai_run(pytestconfig):
    return pytestconfig._bdr_ai_run


@pytest.fixture
def eval_tmp_path():
    with TemporaryDirectory(prefix="bdr-ai-eval-test-") as directory:
        yield Path(directory)


def pytest_sessionfinish(session, exitstatus):
    run = getattr(session.config, "_bdr_ai_run", None)
    if run:
        session.config._bdr_ai_workbook = run.finish(exitstatus)


@pytest.hookimpl(tryfirst=True)
def pytest_report_teststatus(report):
    if report.when != "call":
        return None
    status = next((value for key, value in report.user_properties if key == "bdr_ai_status"), None)
    if status:
        category = {"passed": ("passed", "."), "failed": ("failed", "F"), "skipped": ("skipped", "s")}
        return (*category[report.outcome], status)
    return None


def pytest_terminal_summary(terminalreporter, config):
    run = getattr(config, "_bdr_ai_run", None)
    blocked = run.pacer.summary()["blocked_models"] if run else []
    if blocked:
        terminalreporter.write_line(
            "Gemini HTTP 429 stopped requests for the affected credential/model pairs: "
            + ", ".join(blocked) + "."
        )
        terminalreporter.write_line("Review quota before starting a new run.")
    workbook = getattr(config, "_bdr_ai_workbook", None)
    if workbook:
        terminalreporter.write_line(f"BDR AI evaluation workbook: {workbook}")
