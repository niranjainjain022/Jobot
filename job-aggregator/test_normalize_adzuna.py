import csv

import normalize_adzuna

FIELDS = [
    "id",
    "title",
    "company",
    "location",
    "area",
    "latitude",
    "longitude",
    "salary_min",
    "salary_max",
    "salary_average",
    "salary_is_predicted",
    "contract_type",
    "contract_time",
    "category",
    "created",
    "days_since_posted",
    "redirect_url",
    "adref",
    "description",
]


def _write_csv(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def _row(**overrides):
    row = {field: "" for field in FIELDS}
    row.update(overrides)
    return row


def test_maps_fields_correctly(tmp_path):
    csv_path = tmp_path / "jobs.csv"
    _write_csv(
        csv_path,
        [
            _row(
                id="123",
                title="Data Engineer",
                company="Acme",
                location="Remote",
                description="Build pipelines",
                redirect_url="http://example.com/123",
                created="2026-07-01",
                salary_min="90000",
                salary_max="120000",
            )
        ],
    )

    jobs = normalize_adzuna.load_jobs(csv_path)

    assert len(jobs) == 1
    job = jobs[0]
    assert job.id == "123"
    assert job.title == "Data Engineer"
    assert job.company == "Acme"
    assert job.location == "Remote"
    assert job.description == "Build pipelines"
    assert job.requirements_text == ""
    assert job.url == "http://example.com/123"
    assert job.posted_date == "2026-07-01"
    assert job.salary_min == 90000.0
    assert job.salary_max == 120000.0
    assert job.source == "adzuna"


def test_dedupes_by_id(tmp_path):
    csv_path = tmp_path / "jobs.csv"
    _write_csv(
        csv_path,
        [
            _row(id="1", title="First"),
            _row(id="1", title="First again from pagination"),
            _row(id="2", title="Second"),
        ],
    )

    jobs = normalize_adzuna.load_jobs(csv_path)

    assert len(jobs) == 2
    assert {job.id for job in jobs} == {"1", "2"}


def test_handles_missing_and_none_fields_gracefully(tmp_path):
    csv_path = tmp_path / "jobs.csv"
    _write_csv(
        csv_path,
        [
            _row(
                id="1",
                title="No Salary",
                salary_min="None",
                salary_max="",
                description="None",
            )
        ],
    )

    jobs = normalize_adzuna.load_jobs(csv_path)

    assert len(jobs) == 1
    job = jobs[0]
    assert job.salary_min is None
    assert job.salary_max is None
    assert job.description == ""
    assert "None" not in job.description


def test_returns_empty_list_when_no_csv_present(tmp_path):
    empty_dir = tmp_path / "output"
    empty_dir.mkdir()
    latest = normalize_adzuna.find_latest_csv(empty_dir)
    assert latest is None


def test_find_latest_csv_picks_most_recent_by_timestamp(tmp_path):
    (tmp_path / "jobs_us_data-engineer_20260101_000000.csv").write_text("a")
    (tmp_path / "jobs_us_data-engineer_20260725_130441.csv").write_text("b")
    (tmp_path / "jobs_us_data-engineer_20260601_120000.csv").write_text("c")

    latest = normalize_adzuna.find_latest_csv(tmp_path)

    assert latest.name == "jobs_us_data-engineer_20260725_130441.csv"
