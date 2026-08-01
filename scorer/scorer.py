import json
import re
import sys
from pathlib import Path
from typing import Optional

# scorer/ depends on job-aggregator's Job schema (its output contract), not on
# any of job-aggregator's internal modules (aggregate.py, normalize_*.py).
sys.path.insert(0, str(Path(__file__).parent.parent / "job-aggregator"))
from schema import Job  # noqa: E402

import ai_client
import cache

CHEAP_MODEL = "claude-haiku-4-5-20251001"
MAX_JOB_TEXT_CHARS = 2000
MAX_RESUME_CHARS = 4000

PROMPT_TEMPLATE = """You are screening a job posting against a candidate's resume.

Resume:
{resume}

Job posting (description + requirements):
{job_text}

Respond with ONLY a JSON object in this exact shape, no other text:
{{"score": <integer 0-100 fit score>, "reason": "<one sentence reason>"}}
"""


def _build_job_text(job: Job) -> str:
    combined = "\n".join(part for part in (job.description, job.requirements_text) if part)
    return combined[:MAX_JOB_TEXT_CHARS]


def _parse_response(text: str) -> dict:
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if match:
        try:
            parsed = json.loads(match.group(0))
            score = int(parsed["score"])
            reason = str(parsed["reason"])
            return {"score": score, "reason": reason}
        except (json.JSONDecodeError, KeyError, TypeError, ValueError):
            pass
    return {"score": 0, "reason": "Could not parse model response"}


def score_job(
    job: Job, resume_text: str, db_path: Optional[Path] = None
) -> dict:
    db_path = db_path or cache.DEFAULT_DB_PATH
    job_text = _build_job_text(job)
    resume_text = resume_text[:MAX_RESUME_CHARS]

    hash_ = cache.make_hash(resume_text, job_text)
    cached = cache.get_cached(hash_, db_path=db_path)
    if cached is not None:
        return cached

    prompt = PROMPT_TEMPLATE.format(resume=resume_text, job_text=job_text)
    response_text = ai_client.call_model(prompt, model=CHEAP_MODEL, max_tokens=200)
    result = _parse_response(response_text)

    cache.set_cached(hash_, result, db_path=db_path)
    return result
