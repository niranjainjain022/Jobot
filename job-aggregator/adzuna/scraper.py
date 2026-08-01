#!/usr/bin/env python3
"""
Adzuna Job Scraper
Reads every search parameter from config.json and dumps the results to CSV.
Run: python scraper.py [path/to/config.json]
"""

import csv
import json
import os
import sys
import time
from datetime import datetime

import requests
from dotenv import load_dotenv

HERE = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(HERE, ".env"))

API_BASE_URL = "http://api.adzuna.com/v1/api/jobs"
RESULTS_PER_PAGE = 20
REQUESTS_PER_MINUTE = 25

FIELDNAMES = [
    "id", "title", "company", "location", "area", "latitude", "longitude",
    "salary_min", "salary_max", "salary_average", "salary_is_predicted",
    "contract_type", "contract_time", "category", "created",
    "days_since_posted", "redirect_url", "adref", "description",
]


def load_config(path):
    with open(path, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    cfg.setdefault("country", "us")
    cfg.setdefault("keywords", "")
    cfg.setdefault("min_salary", None)
    cfg.setdefault("contract_type", None)
    cfg.setdefault("max_days_old", None)
    cfg.setdefault("max_results", 50)
    cfg.setdefault("output_dir", "output")
    if not os.path.isabs(cfg["output_dir"]):
        cfg["output_dir"] = os.path.join(HERE, cfg["output_dir"])
    return cfg


def build_params(app_id, app_key, cfg, page_size):
    params = {
        "app_id": app_id,
        "app_key": app_key,
        "what": cfg["keywords"],
        "results_per_page": page_size,
        "content-type": "application/json",
    }
    if cfg.get("min_salary"):
        params["salary_min"] = cfg["min_salary"]
    if cfg.get("contract_type"):
        params["contract_type"] = cfg["contract_type"]
    if cfg.get("max_days_old"):
        params["max_days_old"] = cfg["max_days_old"]
    return params


def fetch_jobs(app_id, app_key, cfg):
    country = cfg["country"].lower()
    max_results = cfg["max_results"]
    all_jobs = []
    page = 1
    requests_made = 0

    print(f">> Searching '{cfg['keywords']}' in {country.upper()} (up to {max_results} jobs)")

    while len(all_jobs) < max_results:
        page_size = min(RESULTS_PER_PAGE, max_results - len(all_jobs))
        url = f"{API_BASE_URL}/{country}/search/{page}"
        params = build_params(app_id, app_key, cfg, page_size)

        if requests_made and requests_made % REQUESTS_PER_MINUTE == 0:
            print("[..] Rate limit approached, waiting 60s...")
            time.sleep(60)

        try:
            resp = requests.get(url, params=params, timeout=30)
            requests_made += 1
        except requests.exceptions.RequestException as e:
            print(f"[X] Request failed: {e}")
            break

        if resp.status_code == 429:
            print("[!] Rate limited, waiting 5s and retrying...")
            time.sleep(5)
            continue
        if resp.status_code != 200:
            print(f"[X] API error {resp.status_code}: {resp.text}")
            break

        results = resp.json().get("results", [])
        if not results:
            break

        all_jobs.extend(results)
        print(f"[OK] page {page}: {len(all_jobs)} jobs so far")

        if len(results) < page_size:
            break
        page += 1
        time.sleep(0.5)

    return all_jobs


def days_since(date_string):
    if not date_string:
        return -1
    try:
        posted = datetime.fromisoformat(date_string.replace("Z", "+00:00"))
        return (datetime.now(posted.tzinfo) - posted).days
    except ValueError:
        return -1


def flatten(job):
    company = job.get("company") or {}
    location = job.get("location") or {}
    salary_min = job.get("salary_min", 0) or 0
    salary_max = job.get("salary_max", 0) or 0
    if salary_min and salary_max:
        salary_average = round((salary_min + salary_max) / 2, 2)
    else:
        salary_average = salary_min or salary_max or 0

    return {
        "id": job.get("id", ""),
        "title": (job.get("title") or "").strip(),
        "company": company.get("display_name", "Unknown"),
        "location": location.get("display_name", "Unknown"),
        "area": " > ".join(location.get("area", [])),
        "latitude": job.get("latitude", ""),
        "longitude": job.get("longitude", ""),
        "salary_min": salary_min,
        "salary_max": salary_max,
        "salary_average": salary_average,
        "salary_is_predicted": "Yes" if job.get("salary_is_predicted") else "No",
        "contract_type": job.get("contract_type", ""),
        "contract_time": job.get("contract_time", ""),
        "category": (job.get("category") or {}).get("label", ""),
        "created": job.get("created", ""),
        "days_since_posted": days_since(job.get("created", "")),
        "redirect_url": job.get("redirect_url", ""),
        "adref": job.get("adref", ""),
        "description": (job.get("description") or "").strip(),
    }


def write_csv(jobs, cfg):
    os.makedirs(cfg["output_dir"], exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_keywords = cfg["keywords"].replace(" ", "-").lower()
    filepath = os.path.join(
        cfg["output_dir"], f"jobs_{cfg['country']}_{safe_keywords}_{timestamp}.csv"
    )

    rows = [flatten(job) for job in jobs]
    with open(filepath, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
        writer.writeheader()
        writer.writerows(rows)

    return filepath, rows


def main():
    config_path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "config.json")
    cfg = load_config(config_path)

    app_id = cfg.get("app_id") or os.getenv("ADZUNA_APP_ID")
    app_key = cfg.get("app_key") or os.getenv("ADZUNA_APP_KEY")
    if not app_id or not app_key:
        print("[X] Missing ADZUNA_APP_ID / ADZUNA_APP_KEY (set in .env or config.json)")
        sys.exit(1)

    if not cfg["keywords"]:
        print("[X] config.json is missing 'keywords'")
        sys.exit(1)

    jobs = fetch_jobs(app_id, app_key, cfg)
    if not jobs:
        print("[!] No jobs found")
        return

    filepath, rows = write_csv(jobs, cfg)
    print(f"\n[OK] {len(rows)} jobs saved to: {filepath}")


if __name__ == "__main__":
    main()
