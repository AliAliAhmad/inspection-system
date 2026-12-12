"""Two faults in the production log, 2026-12-08 .. 2026-12-12.

1. `create_followup_assignments` and `check_overdue_followups` were logged as
   FAILED on every run: `'int' object has no attribute 'get'`. The service
   functions return a plain count; the scheduler read it as a dict. The work
   itself was already saved — only the closing log line crashed.
2. Every translation first called `gemma-3-4b-it`, which Google's API now
   answers with 404. Gemini 2.5 Flash did the work after the failed call.
"""

import logging

import pytest

from app.services import scheduler_service
from app.services import translation_service as ts


class _FakeScheduler:
    def __init__(self):
        self.jobs = {}

    def add_job(self, fn, *args, id=None, **kwargs):
        self.jobs[id] = fn

    def get_jobs(self):
        return list(self.jobs)

    def __getattr__(self, name):
        return lambda *a, **k: None


@pytest.fixture
def tasks(app, monkeypatch, tmp_path):
    monkeypatch.setitem(app.config, "UPLOAD_FOLDER", str(tmp_path))
    fake = _FakeScheduler()
    monkeypatch.setattr(scheduler_service, "scheduler", fake)
    monkeypatch.setattr(scheduler_service.atexit, "register", lambda *a, **k: None)
    scheduler_service.init_scheduler(app)
    return fake.jobs


def _failures(caplog):
    return [
        r.getMessage()
        for r in caplog.records
        if r.levelno >= logging.ERROR and "failed" in r.getMessage()
    ]


class TestFollowupTasksLogTheirCount:
    def test_create_followup_assignments(self, tasks, caplog, monkeypatch):
        from app.services.monitor_followup_service import MonitorFollowupService

        monkeypatch.setattr(
            MonitorFollowupService,
            "create_followup_assignments_for_date",
            staticmethod(lambda d: 3),
        )
        with caplog.at_level(logging.INFO, logger=scheduler_service.logger.name):
            tasks["create_followup_assignments"]()
        assert _failures(caplog) == []
        assert any("3 created" in r.getMessage() for r in caplog.records)

    def test_check_overdue_followups(self, tasks, caplog, monkeypatch):
        from app.services.monitor_followup_service import MonitorFollowupService

        monkeypatch.setattr(
            MonitorFollowupService, "check_overdue_followups", staticmethod(lambda: 2)
        )
        with caplog.at_level(logging.INFO, logger=scheduler_service.logger.name):
            tasks["check_overdue_followups"]()
        assert _failures(caplog) == []
        assert any("2 newly overdue" in r.getMessage() for r in caplog.records)


class _Ok:
    status_code = 200

    def json(self):
        return {"candidates": [{"content": {"parts": [{"text": "فحص"}]}}]}


def test_translation_never_calls_the_retired_gemma_model(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    called = []
    monkeypatch.setattr(
        ts.requests, "post", lambda url, **kw: called.append(url) or _Ok()
    )
    out = ts.TranslationService._translate_gemini(
        "Inspection", "Translate to Arabic.", "ar"
    )
    assert out == "فحص"
    assert called and all("gemma" not in u for u in called)
    assert "gemini-2.5-flash" in called[0]


def test_ai_report_text_never_calls_the_retired_gemma_model(monkeypatch):
    from app.services import openai_service as svc
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    called = []
    monkeypatch.setattr(svc.requests, "post",
                        lambda url, **kw: called.append(url) or _Ok())
    assert svc._call_gemini_text("Summarise.") == "فحص"
    assert called and all("gemma" not in u for u in called)
