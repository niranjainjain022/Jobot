# AI Exec Hub — Design Document (v2, Python Rebuild)

## 1. Purpose

Automate the mundane parts of a high-level job search — pulling postings, scoring them
against your resume, and producing a tailored, ATS-ready application — while:

- Never inventing claims your resume doesn't support (authenticity guardrail)
- Never auto-submitting an application (you always "ship" it yourself)
- Costing as little in AI tokens as possible, by design, not as an afterthought

This doc covers the full flow, the folder-by-folder build plan, and the token-cost
strategy baked into the architecture itself.

---

## 2. End-to-End Flow

```
┌─────────────┐     ┌──────────────┐     ┌──────────────┐     ┌─────────────┐
│  1. Fetch   │ --> │  2. Score    │ --> │  3. Tailor   │ --> │  4. Ship    │
│  jobs from  │     │  vs resume   │     │  resume +    │     │  (you click │
│  Adzuna     │     │  (cached)    │     │  cover ltr   │     │   apply)    │
└─────────────┘     └──────────────┘     └──────────────┘     └─────────────┘
      │                    │                    │
      │                    │                    │
   no AI call         1 cheap AI call      1 AI call (only
   (pure fetch +      per NEW job/resume   for jobs you
   normalize)          pair, cached after   actually pursue)
```

Key point: **AI is only called twice per job, at most, and only if you choose to** —
once to score (cheap), once to tailor (only for jobs worth pursuing). Fetching and
listing jobs never touches the AI at all.

---

## 3. Token-Cost Strategy (read this before writing any AI code)

This is the part that's easy to build carelessly and expensive to run. Bake these in
from day one:

1. **Cache by hash, always.** Before any AI call, hash `(resume_text + job_description)`.
   If that hash has been scored/tailored before, return the cached result — zero new
   tokens spent. This is not optional; it's the single biggest cost lever.

2. **Score before you tailor.** Scoring is a short prompt (job description + resume →
   number + one sentence) — cheap. Tailoring is a long prompt (full resume rewrite +
   cover letter) — expensive. Never auto-tailor every fetched job; only tailor the ones
   that scored well and you clicked into. This alone can cut spend by 80%+ since you'll
   score 20 jobs and tailor maybe 2-3.

3. **Use a cheaper model for scoring, a stronger model for tailoring.** Scoring is a
   simple classification/reasoning task — a smaller/cheaper model handles it fine.
   Tailoring needs more care (grounding, no hallucination) — spend the stronger model's
   tokens only there. Concretely: use Claude Haiku for scoring, Claude Sonnet for
   tailoring. This alone is often a 5-10x cost difference for the scoring step.

4. **Truncate job descriptions before sending them to the AI.** Many postings have
   boilerplate (company boilerplate, EEO statements, benefits blurbs) that adds tokens
   without adding signal. Strip that out (a fixed set of section headers to drop) before
   building the prompt.

5. **Batch nothing you don't need to.** Don't build a "score all jobs automatically on
   fetch" feature — that silently multiplies AI calls by however many jobs the feed
   returns, every single refresh. Scoring should always be a deliberate user action per
   job, or an explicit "score all" batch the user triggers once, not an automatic
   background job.

6. **No AI call for fetching/aggregation.** Job pulling and normalizing is pure code —
   parsing JSON fields into a shared schema. Resist the temptation to "let the AI clean
   up messy job data" — a few lines of Python string handling do this for free.

7. **Set a token/character ceiling in code, not just in the prompt.** Enforce a max
   length on the resume text and job description you send (e.g. truncate to N
   characters) so a single unusually long posting or resume can't spike a request's
   cost unexpectedly.

---

## 4. Repo Layout

```
ai-exec-hub/
├── backend/
│   ├── main.py
│   ├── requirements.txt
│   ├── Dockerfile
│   ├── config.py
│   │
│   ├── jobs/
│   ├── resume/
│   ├── scoring/
│   ├── tailoring/
│   ├── ai/
│   └── storage/
│
├── frontend/
│   ├── index.html
│   └── app.js
│
├── .github/workflows/deploy.yml
│
└── data/
    └── app.db
```

Each backend folder below can be built and tested **independently** — that's the point
of this structure. Build them in this order; each one is usable/testable on its own
before the next depends on it.

---

## 5. Folder-by-Folder Build Guide

### 5.1 `backend/jobs/` — Job Search & Aggregation (build first, no AI needed)

**Purpose:** Pull job postings from Adzuna, normalize into a common schema. No AI
involved at all — this is the cheapest, simplest piece, and a good first build to prove
the plumbing works.

**Files:**
- `schema.py` — defines the `Job` shape (pydantic model): `id`, `title`, `company`,
  `location`, `description`, `url`, `posted_date`, `source`.
- `adzuna_client.py` — calls the Adzuna API (needs `ADZUNA_APP_ID` + `ADZUNA_APP_KEY`),
  maps their response fields onto `Job`.
- `router.py` — exposes `GET /jobs` (optionally with query params like `title`,
  `location`) → returns a list of `Job`.

**Build/test independently:**
```bash
cd backend
uvicorn jobs.router:app --reload   # or test via a standalone pytest hitting adzuna_client directly
pytest jobs/
```

**Done when:** hitting `GET /jobs` returns a real list of normalized jobs from Adzuna,
with no crashes on missing/odd fields.

---

### 5.2 `backend/resume/` — Resume Ingestion (build second, no AI needed)

**Purpose:** Accept a resume file (PDF or DOCX), extract plain text. Also no AI — pure
parsing.

**Files:**
- `parser.py` — `parse_pdf(bytes) -> str` (pypdf), `parse_docx(bytes) -> str`
  (python-docx), and a dispatcher that picks based on file extension/mimetype.
- `router.py` — exposes `POST /resume/upload` → returns extracted plain text (and/or
  stores it, see `storage/`).

**Build/test independently:**
```bash
pytest resume/   # feed it a sample PDF and DOCX, assert text comes out
```

**Done when:** you can upload your real resume and get back clean, readable plain text.

---

### 5.3 `backend/ai/` — Shared AI Client (build third; everything downstream needs this)

**Purpose:** One place that talks to the Anthropic API. Both scoring and tailoring call
through here — never call the Anthropic SDK directly from those folders.

**Files:**
- `client.py` — thin wrapper: `call_model(prompt, model, max_tokens) -> str`. Handles
  retries on transient failures (once, per the original app's reliability approach),
  and is the single place a model name gets chosen — so scoring and tailoring pass in
  which model they want (Haiku vs Sonnet), rather than hardcoding it in five places.

**Build/test independently:**
```bash
pytest ai/   # mock the API call, assert retry logic works
```

**Done when:** you can call `call_model("say hi", model="cheap")` and get text back,
with a fake/mock test proving the retry-once behavior works without hitting the real API.

---

### 5.4 `backend/storage/` — Persistence & Caching (build fourth)

**Purpose:** SQLite-backed storage for jobs, cached scores, cached tailored drafts —
and the hash-based cache lookup that keeps token costs down.

**Files:**
- `db.py` — SQLite connection + schema setup (tables: `scores`, `tailored_drafts`).
- `cache.py` — `make_hash(resume_text, job_description) -> str`, `get_cached(hash) ->
  result | None`, `set_cached(hash, result)`.

**Build/test independently:**
```bash
pytest storage/   # assert: same input -> same hash -> cache hit; different input -> cache miss
```

**Done when:** calling the same (resume, job) pair twice returns a cached result the
second time — provably, in a test, without needing the AI client at all.

---

### 5.5 `backend/scoring/` — Resume Scoring (build fifth; depends on ai/ + storage/)

**Purpose:** Given a job + resume, return a 0–100 score and a one-line reason. Uses the
**cheap model** (Haiku).

**Files:**
- `scorer.py` — builds a short prompt (truncated job description + resume), calls
  `ai/client.py` with `model="cheap"`, parses the response into `{score, reason}`.
- `router.py` — exposes `POST /score {job_id, resume_text}`. Checks
  `storage/cache.py` first; only calls `scorer.py` on a cache miss.

**Build/test independently:**
```bash
pytest scoring/   # mock ai/client, assert prompt is built correctly and cache is checked first
```

**Done when:** scoring the same job twice only calls the AI once (verify via a test that
mocks the AI client and asserts it's called exactly once across two identical requests).

---

### 5.6 `backend/tailoring/` — Tailored Application (build sixth; depends on ai/ + storage/)

**Purpose:** Given a job + resume, produce a rewritten resume and cover letter, grounded
strictly in the resume's actual content. Uses the **stronger model** (Sonnet).

**Files:**
- `tailor_engine.py` — builds the guardrail prompt (explicit instruction: every claim
  must trace to the resume; unmet requirements are flagged as gaps, never invented),
  calls `ai/client.py` with `model="strong"`, parses out `{tailored_resume,
  cover_letter, gaps}`.
- `router.py` — exposes `POST /tailor {job_id, resume_text}`. Cache-checked the same
  way as scoring.

**Build/test independently:**
```bash
pytest tailoring/   # assert the guardrail instruction is present in every prompt built
```

**Done when:** running it on a real job + your real resume produces a cover letter and
resume you'd actually be comfortable sending, with no claims you can't back up.

---

### 5.7 `backend/main.py` — Wiring (build last)

**Purpose:** Mount all routers, configure CORS, serve the frontend static files.

```python
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from jobs.router import router as jobs_router
from resume.router import router as resume_router
from scoring.router import router as scoring_router
from tailoring.router import router as tailoring_router

app = FastAPI()
app.include_router(jobs_router)
app.include_router(resume_router)
app.include_router(scoring_router)
app.include_router(tailoring_router)
app.mount("/", StaticFiles(directory="../frontend", html=True), name="frontend")
```

**Done when:** one `uvicorn main:app` command runs the entire app, frontend included.

---

### 5.8 `frontend/` — Minimal UI

**Purpose:** List jobs, let you score/tailor one at a time, show results.

**Files:**
- `index.html` — a table/list of jobs with Score and Tailor buttons per row.
- `app.js` — `fetch()` calls to `/jobs`, `/score`, `/tailor`; renders results inline.

No framework, no build step — open `index.html` in effect through the FastAPI server
and it works.

---

## 6. Suggested Build Order (mirrors section 5)

1. `jobs/` — prove you can pull real data
2. `resume/` — prove you can parse a real resume
3. `ai/` — prove you can call the model reliably
4. `storage/` — prove caching actually prevents duplicate calls
5. `scoring/` — cheap-model scoring, cache-gated
6. `tailoring/` — strong-model tailoring, cache-gated
7. `main.py` + `frontend/` — wire it all together
8. CI/CD — lint + test on push, build Docker image, deploy

Each step is independently testable before the next depends on it — you should have a
working, demoable piece after every step, not just at the very end.

---

## 7. CI/CD (minimal, single pipeline)

`.github/workflows/deploy.yml`:
1. On push to `main`: `ruff check .` + `pytest`
2. Build Docker image (backend + frontend static files, one image)
3. Deploy to Railway or Fly.io (single target)

Per-folder tests (`pytest jobs/`, `pytest scoring/`, etc.) all run together in step 1 —
you get the benefit of "each component tested independently" without needing separate
pipelines yet. If a folder later becomes its own deployed service, its tests and
Dockerfile move with it into its own repo — nothing about how it was written needs to
change.

---

## 8. What's deliberately deferred (not in this build)

- Kanban board / application status tracking
- Settings page (search title/location config)
- Pricing / monetization
- Multiple job providers beyond Adzuna
- Auto-submitting applications (never in scope, by design)

These can each be added as their own folder later, following the same
build-independently-then-wire-in pattern used above.