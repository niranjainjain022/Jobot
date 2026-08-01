import aggregate
from schema import Job


def _job(id, title, company, source):
    return Job(
        id=id,
        title=title,
        company=company,
        location="",
        description="",
        requirements_text="",
        url="",
        posted_date="",
        salary_min=None,
        salary_max=None,
        source=source,
    )


def test_concatenates_both_sources(monkeypatch):
    monkeypatch.setattr(
        aggregate.normalize_adzuna,
        "load_jobs",
        lambda: [_job("1", "Data Engineer", "Acme", "adzuna")],
    )
    monkeypatch.setattr(
        aggregate.normalize_usajobs,
        "load_jobs",
        lambda: [_job("2", "Data Scientist", "CPSC", "usajobs")],
    )

    jobs = aggregate.get_all_jobs()

    assert len(jobs) == 2
    assert {job.source for job in jobs} == {"adzuna", "usajobs"}


def test_one_source_failing_does_not_break_the_other(monkeypatch):
    def broken():
        raise RuntimeError("Adzuna output dir missing")

    monkeypatch.setattr(aggregate.normalize_adzuna, "load_jobs", broken)
    monkeypatch.setattr(
        aggregate.normalize_usajobs,
        "load_jobs",
        lambda: [_job("2", "Data Scientist", "CPSC", "usajobs")],
    )

    jobs = aggregate.get_all_jobs()

    assert len(jobs) == 1
    assert jobs[0].source == "usajobs"


def test_both_sources_failing_returns_empty_list(monkeypatch):
    def broken():
        raise RuntimeError("boom")

    monkeypatch.setattr(aggregate.normalize_adzuna, "load_jobs", broken)
    monkeypatch.setattr(aggregate.normalize_usajobs, "load_jobs", broken)

    jobs = aggregate.get_all_jobs()

    assert jobs == []


def test_cross_source_dedupe_keeps_first_seen(monkeypatch):
    monkeypatch.setattr(
        aggregate.normalize_adzuna,
        "load_jobs",
        lambda: [_job("1", "Data Engineer", "Acme", "adzuna")],
    )
    monkeypatch.setattr(
        aggregate.normalize_usajobs,
        "load_jobs",
        lambda: [_job("2", "Data Engineer", "Acme", "usajobs")],
    )

    jobs = aggregate.get_all_jobs()

    assert len(jobs) == 1
    assert jobs[0].source == "adzuna"
