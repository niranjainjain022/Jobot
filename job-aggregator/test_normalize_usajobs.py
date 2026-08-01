import csv
from datetime import date

import normalize_usajobs

FIELDS = [
    "position_id",
    "position_title",
    "organization_name",
    "department_name",
    "job_category",
    "job_grade",
    "position_schedule",
    "position_offering_type",
    "location_display",
    "city",
    "state",
    "country",
    "remote_eligible",
    "min_salary",
    "max_salary",
    "salary_rate_interval",
    "who_may_apply",
    "position_open_date",
    "position_close_date",
    "position_uri",
    "apply_uri",
    "job_summary",
    "duties",
    "qualification_summary",
    "education",
    "requirements",
    "evaluations",
    "how_to_apply",
    "what_to_expect_next",
    "required_documents",
    "benefits",
    "benefits_url",
    "other_information",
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


def test_maps_and_concatenates_fields(tmp_path):
    csv_path = tmp_path / "jobs.csv"
    _write_csv(
        csv_path,
        [
            _row(
                position_id="P1",
                position_title="Data Scientist",
                organization_name="CPSC",
                location_display="Washington, DC",
                job_summary="Design pipelines.",
                duties="Own the warehouse.",
                qualification_summary="52 weeks experience.",
                education="Bachelor's required.",
                requirements="Must be a US citizen.",
                apply_uri="http://example.com/apply",
                position_open_date="2026-07-22T08:58:48.8700",
                position_close_date="2099-01-01T23:59:59.9970",
                min_salary="100000",
                max_salary="140000",
            )
        ],
    )

    jobs = normalize_usajobs.load_jobs(csv_path, today=date(2026, 7, 25))

    assert len(jobs) == 1
    job = jobs[0]
    assert job.id == "P1"
    assert job.title == "Data Scientist"
    assert job.company == "CPSC"
    assert job.location == "Washington, DC"
    assert job.description == "Design pipelines. Own the warehouse."
    assert job.requirements_text == (
        "52 weeks experience. Bachelor's required. Must be a US citizen."
    )
    assert job.url == "http://example.com/apply"
    assert job.posted_date == "2026-07-22T08:58:48.8700"
    assert job.salary_min == 100000.0
    assert job.salary_max == 140000.0
    assert job.source == "usajobs"


def test_filters_out_closed_positions(tmp_path):
    csv_path = tmp_path / "jobs.csv"
    _write_csv(
        csv_path,
        [
            _row(position_id="OPEN", position_close_date="2099-01-01T23:59:59.9970"),
            _row(position_id="CLOSED", position_close_date="2020-01-01T23:59:59.9970"),
        ],
    )

    jobs = normalize_usajobs.load_jobs(csv_path, today=date(2026, 7, 25))

    assert {job.id for job in jobs} == {"OPEN"}


def test_skips_empty_fields_without_inserting_none(tmp_path):
    csv_path = tmp_path / "jobs.csv"
    _write_csv(
        csv_path,
        [
            _row(
                position_id="P1",
                job_summary="None",
                duties="",
                qualification_summary="",
                education="None",
                requirements="Citizenship required.",
            )
        ],
    )

    jobs = normalize_usajobs.load_jobs(csv_path, today=date(2026, 7, 25))

    job = jobs[0]
    assert job.description == ""
    assert job.requirements_text == "Citizenship required."
    assert "None" not in job.description
    assert "None" not in job.requirements_text


def test_missing_close_date_is_not_treated_as_closed(tmp_path):
    csv_path = tmp_path / "jobs.csv"
    _write_csv(csv_path, [_row(position_id="P1", position_close_date="")])

    jobs = normalize_usajobs.load_jobs(csv_path, today=date(2026, 7, 25))

    assert len(jobs) == 1
