import csv
import re
from pathlib import Path
from typing import Optional

from schema import Job

OUTPUT_DIR = Path(__file__).parent / "adzuna" / "output"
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


def load_jobs(csv_path: Optional[Path] = None) -> list[Job]:
    path = csv_path or find_latest_csv()
    if path is None:
        return []

    seen_ids: set[str] = set()
    jobs: list[Job] = []

    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            job_id = _text(row, "id")
            if not job_id or job_id in seen_ids:
                continue
            seen_ids.add(job_id)

            jobs.append(
                Job(
                    id=job_id,
                    title=_text(row, "title"),
                    company=_text(row, "company"),
                    location=_text(row, "location"),
                    description=_text(row, "description"),
                    requirements_text="",
                    url=_text(row, "redirect_url"),
                    posted_date=_text(row, "created"),
                    salary_min=_float(row, "salary_min"),
                    salary_max=_float(row, "salary_max"),
                    source="adzuna",
                )
            )

    return jobs


if __name__ == "__main__":
    jobs = load_jobs()
    print(f"Loaded {len(jobs)} jobs from Adzuna")
