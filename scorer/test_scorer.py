import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "job-aggregator"))
from schema import Job  # noqa: E402

import ai_client
import scorer


def _job(description="Build data pipelines.", requirements_text="5 years Python."):
    return Job(
        id="1",
        title="Data Engineer",
        company="Acme",
        location="Remote",
        description=description,
        requirements_text=requirements_text,
        url="http://example.com",
        posted_date="2026-07-01",
        salary_min=None,
        salary_max=None,
        source="adzuna",
    )


def test_cache_miss_calls_ai_and_stores_result(tmp_path, monkeypatch):
    db_path = tmp_path / "cache.db"
    calls = []

    def fake_call_model(prompt, model, max_tokens=1024):
        calls.append((prompt, model))
        return '{"score": 82, "reason": "Good Python overlap"}'

    monkeypatch.setattr(ai_client, "call_model", fake_call_model)
    monkeypatch.setattr(scorer, "ai_client", ai_client)

    result = scorer.score_job(_job(), "resume text", db_path=db_path)

    assert result == {"score": 82, "reason": "Good Python overlap"}
    assert len(calls) == 1
    assert calls[0][1] == scorer.CHEAP_MODEL


def test_repeated_call_with_same_job_and_resume_hits_cache(tmp_path, monkeypatch):
    db_path = tmp_path / "cache.db"
    calls = []

    def fake_call_model(prompt, model, max_tokens=1024):
        calls.append(1)
        return '{"score": 70, "reason": "Decent fit"}'

    monkeypatch.setattr(ai_client, "call_model", fake_call_model)
    monkeypatch.setattr(scorer, "ai_client", ai_client)

    job = _job()
    first = scorer.score_job(job, "resume text", db_path=db_path)
    second = scorer.score_job(job, "resume text", db_path=db_path)

    assert first == second
    assert len(calls) == 1  # AI called exactly once across two identical requests


def test_different_resume_is_a_cache_miss(tmp_path, monkeypatch):
    db_path = tmp_path / "cache.db"
    calls = []

    def fake_call_model(prompt, model, max_tokens=1024):
        calls.append(1)
        return '{"score": 50, "reason": "Some fit"}'

    monkeypatch.setattr(ai_client, "call_model", fake_call_model)
    monkeypatch.setattr(scorer, "ai_client", ai_client)

    job = _job()
    scorer.score_job(job, "resume A", db_path=db_path)
    scorer.score_job(job, "resume B", db_path=db_path)

    assert len(calls) == 2


def test_job_text_is_truncated_before_building_prompt(tmp_path, monkeypatch):
    db_path = tmp_path / "cache.db"
    captured_prompts = []

    def fake_call_model(prompt, model, max_tokens=1024):
        captured_prompts.append(prompt)
        return '{"score": 60, "reason": "ok"}'

    monkeypatch.setattr(ai_client, "call_model", fake_call_model)
    monkeypatch.setattr(scorer, "ai_client", ai_client)

    huge_description = "x" * 10000
    job = _job(description=huge_description, requirements_text="")

    scorer.score_job(job, "resume text", db_path=db_path)

    assert len(captured_prompts) == 1
    assert huge_description not in captured_prompts[0]


def test_malformed_model_response_does_not_crash(tmp_path, monkeypatch):
    db_path = tmp_path / "cache.db"

    monkeypatch.setattr(ai_client, "call_model", lambda *a, **kw: "not json at all")
    monkeypatch.setattr(scorer, "ai_client", ai_client)

    result = scorer.score_job(_job(), "resume text", db_path=db_path)

    assert result["score"] == 0
    assert isinstance(result["reason"], str)
