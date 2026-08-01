import logging

import normalize_adzuna
import normalize_usajobs
from schema import Job

logger = logging.getLogger(__name__)


def _load_source(name: str, load_fn) -> list[Job]:
    try:
        return load_fn()
    except Exception:
        logger.exception("Failed to load jobs from source: %s", name)
        return []


def get_all_jobs() -> list[Job]:
    adzuna_jobs = _load_source("adzuna", normalize_adzuna.load_jobs)
    usajobs_jobs = _load_source("usajobs", normalize_usajobs.load_jobs)

    seen: set[tuple[str, str]] = set()
    deduped: list[Job] = []
    for job in adzuna_jobs + usajobs_jobs:
        key = (job.title.strip().lower(), job.company.strip().lower())
        if key in seen:
            continue
        seen.add(key)
        deduped.append(job)

    return deduped


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    jobs = get_all_jobs()
    print(f"Loaded {len(jobs)} unique jobs across all sources")
