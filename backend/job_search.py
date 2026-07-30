"""
job_search.py -- search REAL, recent jobs by role + location + experience.

This replaces the old "watch a fixed list of companies" approach. Instead of asking
"what jobs does company X have?", it asks a job-search API a single question:
"what jobs match this role, in this location, at this experience level?"

We use JSearch (via RapidAPI), which aggregates Google for Jobs -- so results come
from Indeed, LinkedIn, ZipRecruiter, Glassdoor, and more, all at once.

An LLM is deliberately NOT used to find the jobs: an LLM has no live data and would
invent fake listings. The API is the source of truth; the LLM (elsewhere) only helps
tailor your material to a job you picked.
"""

import os
import requests

# JSearch's search endpoint (v5 API) and the fixed host header RapidAPI requires.
# Note: the endpoint is "/search-v2" in the current version; the old "/search" is gone.
JSEARCH_URL = "https://jsearch.p.rapidapi.com/search-v2"
JSEARCH_HOST = "jsearch.p.rapidapi.com"

# The free tier allows ~200 searches/month, so we AVOID wasting them: identical
# searches within one server run are answered from this in-memory cache instead of
# hitting the API again. (It resets when you restart the backend -- that's fine for now.)
_cache: dict = {}

# The experience-level values JSearch understands, for its "job_requirements" filter.
# The frontend dropdown sends one of these keys (or "" for "any").
VALID_EXPERIENCE = {
    "no_experience",
    "under_3_years_experience",
    "more_than_3_years_experience",
    "no_degree",
}


def _normalize(job: dict) -> dict:
    """Turn one raw JSearch job into the simple, consistent shape our app uses."""
    if job.get("job_is_remote"):
        location = "Remote"
    else:
        # v5 provides a ready-made "City, ST"; fall back to city/state if it's missing.
        location = job.get("job_location") or ", ".join(
            p for p in [job.get("job_city") or "", job.get("job_state") or ""] if p
        ) or "Location not listed"
    return {
        "title": job.get("job_title", ""),
        "company": job.get("employer_name", ""),
        "location": location,
        "url": job.get("job_apply_link", ""),
        "description": job.get("job_description", "") or "",
        "posted": job.get("job_posted_at_datetime_utc", "") or "",
        "employment_type": job.get("job_employment_type", "") or "",
        "salary": job.get("job_salary_string", "") or "",
    }


def search(role: str, location: str = "", experience: str = "", country: str = "us") -> list:
    """
    Ask JSearch for real jobs. Returns a list of normalized job dicts.

    role       : free text, e.g. "AI engineer"
    location   : free text, e.g. "San Francisco" (blank = anywhere)
    experience : one of VALID_EXPERIENCE, or "" for any level.
    country    : 2-letter country code JSearch scopes the search to (default "us").
    """
    key = os.environ.get("RAPIDAPI_KEY", "").strip()
    if not key:
        raise RuntimeError(
            "No RAPIDAPI_KEY set. Get a free key from the JSearch API on rapidapi.com "
            "and put it in backend/.env as RAPIDAPI_KEY=..."
        )

    role = (role or "").strip()
    if not role:
        raise ValueError("Please enter a role to search for.")

    # JSearch takes ONE 'query' string; the convention is to fold the location into it.
    query = f"{role} in {location}".strip() if location.strip() else role

    # Cache key: same inputs -> same answer, no second API call.
    cache_key = (query.lower(), experience, country)
    if cache_key in _cache:
        return _cache[cache_key]

    params = {
        "query": query,
        "num_pages": "1",          # 1 page (~10 jobs) keeps free-tier usage low
        "country": country,        # v5 scopes results to a country code
        "date_posted": "month",    # favor recent postings
    }
    if experience in VALID_EXPERIENCE:
        params["job_requirements"] = experience

    headers = {"X-RapidAPI-Key": key, "X-RapidAPI-Host": JSEARCH_HOST}

    try:
        r = requests.get(JSEARCH_URL, headers=headers, params=params, timeout=25)
    except requests.exceptions.RequestException as e:
        raise RuntimeError(f"Could not reach JSearch: {e}")

    # Turn common failures into clear, human messages instead of a raw crash.
    if r.status_code == 429:
        raise RuntimeError("JSearch rate limit hit (free tier). Wait a bit and try again.")
    if r.status_code in (401, 403):
        raise RuntimeError(
            "JSearch rejected the key (401/403). Check RAPIDAPI_KEY in backend/.env, and make "
            "sure the key is subscribed to JSearch on rapidapi.com."
        )
    if r.status_code == 404:
        raise RuntimeError(
            "JSearch returned 404 \"endpoint does not exist\". This almost always means your "
            "RapidAPI key is NOT subscribed to JSearch. Go to the JSearch page on rapidapi.com, "
            "click \"Subscribe to Test\", choose the free Basic plan, then try again."
        )
    if not r.ok:
        raise RuntimeError(f"JSearch error {r.status_code}: {r.text[:200]}")

    # v5 nests the postings under data.jobs (older versions returned data as a list).
    payload = r.json().get("data") or {}
    raw_jobs = payload.get("jobs") if isinstance(payload, dict) else payload
    jobs = [_normalize(j) for j in (raw_jobs or []) if j.get("job_apply_link")]

    _cache[cache_key] = jobs
    return jobs
