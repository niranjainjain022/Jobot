#!/usr/bin/env python3
"""
usajobs/scraper.py

Scrapes federal job postings from the USAJOBS Search API
(https://developer.usajobs.gov/) based on parameters in config.json,
and writes the results to a timestamped CSV file.

Usage:
    python scraper.py [path/to/config.json]

If no config path is given, usajobs/config.json (next to this script) is used.

Requires a .env file (copy .env.example -> .env) with:
    USAJOBS_USER_AGENT   - your registered USAJOBS email
    USAJOBS_AUTH_KEY     - your USAJOBS API key
"""

import os
import sys
import csv
import json
import time
from datetime import datetime

import requests
from dotenv import load_dotenv

HERE = os.path.dirname(os.path.abspath(__file__))

load_dotenv(os.path.join(HERE, ".env"))

API_URL = "https://data.usajobs.gov/api/search"

# USAJOBS proactive rate-limit guardrails (no official published request/min cap,
# but we throttle ourselves to be a good citizen and avoid 429s on long pulls)
MAX_REQUESTS_BEFORE_COOLDOWN = 50
COOLDOWN_SECONDS = 60
RETRY_429_SLEEP_SECONDS = 15
MAX_PAGE_SIZE = 500

FIELDNAMES = [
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


def load_config(path):
    """Read config.json, fill in defaults for anything missing, resolve output_dir."""
    if not os.path.isfile(path):
        print(f"[X] Config file not found: {path}")
        sys.exit(1)

    with open(path, "r", encoding="utf-8") as f:
        try:
            config = json.load(f)
        except json.JSONDecodeError as e:
            print(f"[X] Config file is not valid JSON: {e}")
            sys.exit(1)

    config.setdefault("keyword", "")
    config.setdefault("location_name", "")
    config.setdefault("radius", 25)
    config.setdefault("organization", "")
    config.setdefault("job_category_code", "")
    config.setdefault("remote_only", False)
    config.setdefault("min_pay", 0)
    config.setdefault("who_may_apply", "public")
    config.setdefault("results_per_page", 250)
    config.setdefault("max_results", 1000)
    config.setdefault("output_dir", "output")

    if not os.path.isabs(config["output_dir"]):
        config["output_dir"] = os.path.join(HERE, config["output_dir"])

    config["results_per_page"] = min(int(config["results_per_page"]), MAX_PAGE_SIZE)

    return config


def get_credentials(config):
    """Env vars first, config.json can override if present."""
    user_agent = config.get("user_agent") or os.getenv("USAJOBS_USER_AGENT", "")
    auth_key = config.get("auth_key") or os.getenv("USAJOBS_AUTH_KEY", "")
    return user_agent, auth_key


def fetch_jobs(config, user_agent, auth_key):
    """Paginate through the USAJOBS Search API and return a list of raw job objects."""
    headers = {
        "Host": "data.usajobs.gov",
        "User-Agent": user_agent,
        "Authorization-Key": auth_key,
    }

    params = {
        "ResultsPerPage": config["results_per_page"],
        "Page": 1,
        "Fields": "Full",  # without this, UserArea.Details (full JD) comes back empty
    }
    if config.get("keyword"):
        params["Keyword"] = config["keyword"]
    if config.get("location_name"):
        params["LocationName"] = config["location_name"]
    if config.get("radius"):
        params["Radius"] = config["radius"]
    if config.get("organization"):
        params["Organization"] = config["organization"]
    if config.get("job_category_code"):
        params["JobCategoryCode"] = config["job_category_code"]
    if config.get("remote_only"):
        params["RemoteIndicator"] = "true"
    if config.get("min_pay"):
        params["PayGradeLow"] = config["min_pay"]
    if config.get("who_may_apply"):
        params["WhoMayApply"] = config["who_may_apply"]

    all_jobs = []
    page = 1
    request_count = 0

    while len(all_jobs) < config["max_results"]:
        if request_count >= MAX_REQUESTS_BEFORE_COOLDOWN:
            print(f"[!] Hit {MAX_REQUESTS_BEFORE_COOLDOWN} requests, cooling down for {COOLDOWN_SECONDS}s...")
            time.sleep(COOLDOWN_SECONDS)
            request_count = 0

        params["Page"] = page

        try:
            resp = requests.get(API_URL, headers=headers, params=params, timeout=30)
        except requests.exceptions.RequestException as e:
            print(f"[X] Request failed: {e}")
            break

        request_count += 1

        if resp.status_code == 429:
            print(f"[!] Rate limited (429), sleeping {RETRY_429_SLEEP_SECONDS}s and retrying...")
            time.sleep(RETRY_429_SLEEP_SECONDS)
            continue

        if resp.status_code != 200:
            print(f"[X] Non-200 response ({resp.status_code}): {resp.text[:300]}")
            break

        try:
            data = resp.json()
        except ValueError:
            print("[X] Response was not valid JSON, stopping.")
            break

        items = data.get("SearchResult", {}).get("SearchResultItems", [])
        if not items:
            print(f"[..] page {page}: no more results")
            break

        all_jobs.extend(items)
        print(f"[OK] page {page}: {len(all_jobs)} jobs so far")

        total_available = data.get("SearchResult", {}).get("SearchResultCountAll", 0)
        if len(all_jobs) >= total_available:
            break

        page += 1
        time.sleep(1)  # gentle pacing between requests

    return all_jobs[: config["max_results"]]


def flatten(job):
    """Map a raw USAJOBS job object into a flat dict matching FIELDNAMES."""
    descriptor = job.get("MatchedObjectDescriptor", {}) if isinstance(job, dict) else {}

    locations = descriptor.get("PositionLocation") or [{}]
    location = locations[0] if locations else {}

    categories = descriptor.get("JobCategory") or [{}]
    category_names = ", ".join(c.get("Name", "") for c in categories if c.get("Name")) or "Unknown"

    grades = descriptor.get("JobGrade") or [{}]
    grade_codes = ", ".join(g.get("Code", "") for g in grades if g.get("Code")) or "Unknown"

    schedules = descriptor.get("PositionSchedule") or [{}]
    schedule_names = ", ".join(s.get("Name", "") for s in schedules if s.get("Name")) or "Unknown"

    offering_types = descriptor.get("PositionOfferingType") or [{}]
    offering_names = ", ".join(o.get("Name", "") for o in offering_types if o.get("Name")) or "Unknown"

    remuneration = descriptor.get("PositionRemuneration") or [{}]
    pay = remuneration[0] if remuneration else {}

    apply_uris = descriptor.get("ApplyURI") or [""]

    user_area = descriptor.get("UserArea", {}) or {}
    details = user_area.get("Details", {}) or {}
    who_may_apply = details.get("WhoMayApply", {}) or {}

    def to_float(val, default=0.0):
        try:
            return float(val)
        except (TypeError, ValueError):
            return default

    def clean_html(text):
        """USAJOBS returns some detail fields with embedded HTML tags; strip them.
        Some fields (e.g. MajorDuties) come back as a list of strings instead of one string."""
        if not text:
            return ""
        if isinstance(text, list):
            text = " ".join(str(t) for t in text if t)
        import re
        return re.sub(r"<[^>]+>", " ", str(text)).replace("\r\n", " ").replace("\n", " ").strip()

    return {
        "position_id": descriptor.get("PositionID", "Unknown"),
        "position_title": descriptor.get("PositionTitle", "Unknown"),
        "organization_name": descriptor.get("OrganizationName", "Unknown"),
        "department_name": descriptor.get("DepartmentName", "Unknown"),
        "job_category": category_names,
        "job_grade": grade_codes,
        "position_schedule": schedule_names,
        "position_offering_type": offering_names,
        "location_display": descriptor.get("PositionLocationDisplay", "Unknown"),
        "city": location.get("CityName", ""),
        "state": location.get("CountrySubDivisionCode", ""),
        "country": location.get("CountryCode", ""),
        "remote_eligible": descriptor.get("RemoteIndicator", False),
        "min_salary": to_float(pay.get("MinimumRange")),
        "max_salary": to_float(pay.get("MaximumRange")),
        "salary_rate_interval": pay.get("RateIntervalCode", "Unknown"),
        "who_may_apply": who_may_apply.get("Name", "Unknown"),
        "position_open_date": descriptor.get("PublicationStartDate", ""),
        "position_close_date": descriptor.get("ApplicationCloseDate", ""),
        "position_uri": descriptor.get("PositionURI", ""),
        "apply_uri": apply_uris[0] if apply_uris else "",
        "job_summary": clean_html(details.get("JobSummary", "")),
        "duties": clean_html(details.get("MajorDuties", "")),
        "qualification_summary": clean_html(descriptor.get("QualificationSummary", "")),
        "education": clean_html(details.get("Education", "")),
        "requirements": clean_html(details.get("Requirements", "")),
        "evaluations": clean_html(details.get("Evaluations", "")),
        "how_to_apply": clean_html(details.get("HowToApply", "")),
        "what_to_expect_next": clean_html(details.get("WhatToExpect", "")),
        "required_documents": clean_html(details.get("RequiredDocuments", "")),
        "benefits": clean_html(details.get("Benefits", "")),
        "benefits_url": details.get("BenefitsUrl", ""),
        "other_information": clean_html(details.get("OtherInformation", "")),
    }


def write_csv(jobs, config):
    """Write flattened jobs to a timestamped CSV in output_dir."""
    output_dir = config["output_dir"]
    os.makedirs(output_dir, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    location_slug = (config.get("location_name") or "anywhere").strip().replace(" ", "-").replace(",", "")
    keyword_slug = (config.get("keyword") or "all").strip().replace(" ", "-")
    filename = f"jobs_{location_slug}_{keyword_slug}_{timestamp}.csv"
    filepath = os.path.join(output_dir, filename)

    with open(filepath, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
        writer.writeheader()
        for job in jobs:
            writer.writerow(flatten(job))

    return filepath


def main():
    config_path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "config.json")

    print(f"[..] Loading config from: {config_path}")
    config = load_config(config_path)

    user_agent, auth_key = get_credentials(config)

    if not user_agent or not auth_key:
        print("[X] Missing credentials. Set USAJOBS_USER_AGENT and USAJOBS_AUTH_KEY in .env")
        print("[X] (copy .env.example to .env and fill in your values)")
        sys.exit(1)

    print(f"[..] Searching USAJOBS for keyword='{config.get('keyword')}' "
          f"location='{config.get('location_name')}'")

    jobs = fetch_jobs(config, user_agent, auth_key)

    if not jobs:
        print("[!] No jobs found for the given search parameters.")
        sys.exit(0)

    filepath = write_csv(jobs, config)
    print(f"[OK] {len(jobs)} jobs saved to: {filepath}")


if __name__ == "__main__":
    main()
