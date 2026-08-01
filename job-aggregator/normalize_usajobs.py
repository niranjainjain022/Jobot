import csv
import re
from datetime import date
from pathlib import Path
from typing import Optional

from schema import Job

OUTPUT_DIR = Path(__file__).parent / "usajobs" / "output"
TIMESTAMP_RE = re.compile(r"(\d{8}_\d{6})\.csv$")


def find_latest_csv(output_dir: Path = OUTPUT_DIR) -> Optional[Path]:
    csv_files = list(output_dir.glob("*.csv"))
    if not csv_files:
        return None

    def sort_key(path: Path) -> str:
        match = TIMESTAMP_RE.search(path.name)
        return match.group(1) if match else path.name

    csv_files.sort(key=sort_key)
    return csv_files[-1]


def _text(row: dict, field: str) -> str:
    value = row.get(field)
    if value is None:
        return ""
    value = value.strip()
    return "" if value.lower() == "none" else value


def _join(*parts: str) -> str:
    return " ".join(p for p in parts if p)


def _float(row: dict, field: str) -> Optional[float]:
    value = row.get(field)
    if value is None:
        return None
    value = value.strip()
    if value == "" or value.lower() == "none":
        return None
    try:
        return float(value)
    except ValueError:
        return None


def _is_closed(row: dict, today: date) -> bool:
    raw = _text(row, "position_close_date")
    if not raw:
        return False
    try:
        close_date = date.fromisoformat(raw[:10])
    except ValueError:
        return False
    return close_date < today


def load_jobs(
    csv_path: Optional[Path] = None, today: Optional[date] = None
) -> list[Job]:
    path = csv_path or find_latest_csv()
    if path is None:
        return []
    today = today or date.today()

    jobs: list[Job] = []

    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if _is_closed(row, today):
                continue

            description = _join(_text(row, "job_summary"), _text(row, "duties"))
            requirements_text = _join(
                _text(row, "qualification_summary"),
                _text(row, "education"),
                _text(row, "requirements"),
            )

            jobs.append(
                Job(
                    id=_text(row, "position_id"),
                    title=_text(row, "position_title"),
                    company=_text(row, "organization_name"),
                    location=_text(row, "location_display"),
                    description=description,
                    requirements_text=requirements_text,
                    url=_text(row, "apply_uri"),
                    posted_date=_text(row, "position_open_date"),
                    salary_min=_float(row, "min_salary"),
                    salary_max=_float(row, "max_salary"),
                    source="usajobs",
                )
            )

    return jobs


if __name__ == "__main__":
    jobs = load_jobs()
    print(f"Loaded {len(jobs)} jobs from USAJOBS")
