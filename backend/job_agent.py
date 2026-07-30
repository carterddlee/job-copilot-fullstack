#!/usr/bin/env python3
"""
job_agent.py  --  a "co-pilot" job-discovery agent.

WHAT IT DOES (three stages, all safe to automate):
  1. PULL   postings directly from company ATS feeds (Greenhouse / Lever / Ashby).
  2. FILTER cheaply by keyword + location, and skip anything you've already seen.
  3. SCORE  each new posting against your resume with one Anthropic API call,
            then write a ranked digest (HTML + CSV) you review by hand.

It deliberately does NOT auto-submit applications. You stay on the submit button.

------------------------------------------------------------------------------
SETUP
  python3 -m venv venv && source venv/bin/activate
  pip install anthropic requests
  export ANTHROPIC_API_KEY=sk-ant-...        # your key
  # put your master resume as plain text next to this file:
  #   resume.txt   (paste your full resume; more detail = better scoring)
  python job_agent.py

RUN ON A SCHEDULE (every weekday at 8am) with cron:
  crontab -e
  0 8 * * 1-5  cd /path/to/agent && ./venv/bin/python job_agent.py >> run.log 2>&1

Then just open digest.html each morning.
------------------------------------------------------------------------------
FINDING A COMPANY'S ATS + BOARD ID
  Open a company's careers page and look at the job URL / network tab:
    greenhouse -> boards.greenhouse.io/<board>        (board = the slug)
    lever      -> jobs.lever.co/<board>
    ashby      -> jobs.ashbyhq.com/<board>
  Add a row to COMPANIES below. That's the only maintenance this needs.
"""

import csv
import html
import json
import os
import re
import sys
import time
from pathlib import Path

import requests

# ----------------------------------------------------------------------------
# CONFIG  -- edit this block
# ----------------------------------------------------------------------------

RESUME_PATH = "resume.txt"          # plain-text master resume
MODEL = "claude-sonnet-5"           # good judgment; use a haiku model to cut cost.
                                    # verify the current model string at docs.claude.com
MAX_TO_SCORE = 40                   # cap LLM calls per run (cost control)
MIN_SCORE_TO_SHOW = 55              # only surface jobs scoring >= this

# Keyword pre-filter (cheap, runs before any LLM call).
# A posting must match at least one INCLUDE term and no EXCLUDE term.
INCLUDE_KEYWORDS = [
    "forward deployed", "applied ai", "ai engineer", "solutions engineer",
    "software engineer", "machine learning", "llm", "genai", "new grad",
]
EXCLUDE_KEYWORDS = ["senior", "staff", "principal", "director", "manager", "intern"]

# Location filter (substring match, case-insensitive). Empty list = allow all.
LOCATIONS = ["san francisco", "south san francisco", "bay area", "remote", "palo alto", "seattle"]

# Companies to watch. ats is one of: greenhouse | lever | ashby
COMPANIES = [
    {"name": "Faros AI",   "ats": "ashby",      "board": "faros-ai"},
    {"name": "Simular",    "ats": "ashby",      "board": "simular"},
    {"name": "NinjaTech",  "ats": "ashby",      "board": "ninjatech.ai"},
    {"name": "Zipline",    "ats": "greenhouse", "board": "zipline"},
    # add your own: {"name": "...", "ats": "lever", "board": "..."},
]

SEEN_PATH = "seen.json"             # remembers URLs already surfaced
DIGEST_HTML = "digest.html"
DIGEST_CSV = "digest.csv"

# ----------------------------------------------------------------------------
# ATS FETCHERS  -- each returns a list of normalized dicts:
#   {company, title, location, url, description}
# ----------------------------------------------------------------------------

TIMEOUT = 20
HEADERS = {"User-Agent": "job-agent/1.0"}


def _strip_html(s: str) -> str:
    """Turn an HTML job description into readable plain text."""
    if not s:
        return ""
    s = html.unescape(s)
    s = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", s, flags=re.S | re.I)
    s = re.sub(r"<[^>]+>", " ", s)          # drop tags
    s = re.sub(r"\s+", " ", s)              # collapse whitespace
    return s.strip()


def fetch_greenhouse(board: str):
    url = f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true"
    r = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
    r.raise_for_status()
    out = []
    for j in r.json().get("jobs", []):
        out.append({
            "title": j.get("title", ""),
            "location": (j.get("location") or {}).get("name", ""),
            "url": j.get("absolute_url", ""),
            "description": _strip_html(j.get("content", "")),
        })
    return out


def fetch_lever(board: str):
    url = f"https://api.lever.co/v0/postings/{board}?mode=json"
    r = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
    r.raise_for_status()
    out = []
    for j in r.json():
        out.append({
            "title": j.get("text", ""),
            "location": (j.get("categories") or {}).get("location", ""),
            "url": j.get("hostedUrl", ""),
            "description": _strip_html(j.get("descriptionPlain") or j.get("description", "")),
        })
    return out


def fetch_ashby(board: str):
    url = f"https://api.ashbyhq.com/posting-api/job-board/{board}?includeCompensation=true"
    r = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
    r.raise_for_status()
    out = []
    for j in r.json().get("jobs", []):
        loc = j.get("location") or j.get("locationName") or ""
        desc = j.get("descriptionPlain") or j.get("descriptionHtml") or j.get("description", "")
        out.append({
            "title": j.get("title", ""),
            "location": loc if isinstance(loc, str) else str(loc),
            "url": j.get("jobUrl") or j.get("applyUrl", ""),
            "description": _strip_html(desc),
        })
    return out


ATS_FETCHERS = {
    "greenhouse": fetch_greenhouse,
    "lever": fetch_lever,
    "ashby": fetch_ashby,
}

# ----------------------------------------------------------------------------
# FILTERING
# ----------------------------------------------------------------------------

def passes_prefilter(job: dict) -> bool:
    hay = f"{job['title']} {job['description']}".lower()
    if INCLUDE_KEYWORDS and not any(k in hay for k in INCLUDE_KEYWORDS):
        return False
    title = job["title"].lower()
    if any(k in title for k in EXCLUDE_KEYWORDS):   # only exclude on the TITLE
        return False
    if LOCATIONS:
        loc = job["location"].lower()
        if loc and not any(l in loc for l in LOCATIONS):
            return False
    return True


def load_seen() -> set:
    if Path(SEEN_PATH).exists():
        return set(json.loads(Path(SEEN_PATH).read_text()))
    return set()


def save_seen(seen: set):
    Path(SEEN_PATH).write_text(json.dumps(sorted(seen)))

# ----------------------------------------------------------------------------
# SCORING  (one Anthropic call per job)
# ----------------------------------------------------------------------------

SYSTEM_PROMPT = (
    "You are a precise, calibrated job-fit evaluator. Given a candidate resume and one "
    "job description, return ONLY a JSON object (no markdown fences, no prose) with keys: "
    '"score" (integer 0-100, how well THIS candidate matches THIS job), '
    '"verdict" (<=12 words), '
    '"reasons" (array of up to 3 short strings on why it fits), '
    '"gaps" (array of up to 3 short strings on what is missing). '
    "Be honest; do not inflate. A new grad applying to a senior role should score low."
)


def score_job(client, resume: str, job: dict) -> dict:
    jd = job["description"][:6000]      # truncate to control token cost
    user = (
        f"RESUME:\n{resume}\n\n"
        f"JOB TITLE: {job['title']}\n"
        f"LOCATION: {job['location']}\n"
        f"JOB DESCRIPTION:\n{jd}"
    )
    try:
        msg = client.messages.create(
            model=MODEL,
            max_tokens=700,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user}],
        )
        raw = msg.content[0].text.strip()
        raw = re.sub(r"^```(json)?|```$", "", raw.strip(), flags=re.M).strip()
        data = json.loads(raw)
        data["score"] = int(data.get("score", 0))
        return data
    except Exception as e:                      # never let one bad call kill the run
        return {"score": 0, "verdict": f"scoring error: {e}", "reasons": [], "gaps": []}

# ----------------------------------------------------------------------------
# OUTPUT
# ----------------------------------------------------------------------------

def write_digest(rows: list):
    rows.sort(key=lambda r: r["score"], reverse=True)

    with open(DIGEST_CSV, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["score", "company", "title", "location", "verdict", "gaps", "url"])
        for r in rows:
            w.writerow([r["score"], r["company"], r["title"], r["location"],
                        r["verdict"], " | ".join(r["gaps"]), r["url"]])

    cards = []
    for r in rows:
        color = "#1a7f37" if r["score"] >= 75 else "#9a6700" if r["score"] >= 60 else "#57606a"
        cards.append(f"""
        <div class="card">
          <div class="top">
            <span class="score" style="background:{color}">{r['score']}</span>
            <a href="{html.escape(r['url'])}" target="_blank">{html.escape(r['title'])}</a>
            <span class="co">{html.escape(r['company'])} &middot; {html.escape(r['location'])}</span>
          </div>
          <div class="verdict">{html.escape(r['verdict'])}</div>
          <div class="meta"><b>Fits:</b> {html.escape(' | '.join(r['reasons']))}</div>
          <div class="meta"><b>Gaps:</b> {html.escape(' | '.join(r['gaps']))}</div>
        </div>""")

    doc = f"""<!doctype html><meta charset="utf-8">
    <title>Job digest</title>
    <style>
      body{{font:15px/1.5 -apple-system,Segoe UI,Roboto,sans-serif;max-width:760px;margin:32px auto;padding:0 16px;color:#1f2328}}
      h1{{font-size:20px}} .sub{{color:#57606a;margin-bottom:20px}}
      .card{{border:1px solid #d0d7de;border-radius:10px;padding:14px 16px;margin:10px 0}}
      .top{{display:flex;align-items:center;gap:10px;flex-wrap:wrap}}
      .top a{{font-weight:600;font-size:16px;color:#0969da;text-decoration:none}}
      .score{{color:#fff;font-weight:700;border-radius:6px;padding:2px 9px;font-size:13px}}
      .co{{color:#57606a;font-size:13px}} .verdict{{margin:6px 0;font-style:italic;color:#374151}}
      .meta{{font-size:13px;color:#57606a}}
    </style>
    <h1>Job digest &mdash; {len(rows)} new match{'es' if len(rows)!=1 else ''}</h1>
    <div class="sub">Generated {time.strftime('%Y-%m-%d %H:%M')} &middot; sorted by fit. You review &amp; apply.</div>
    {''.join(cards) if cards else '<p>No new matches above threshold today.</p>'}
    """
    Path(DIGEST_HTML).write_text(doc)

# ----------------------------------------------------------------------------
# MAIN
# ----------------------------------------------------------------------------

def main():
    if not Path(RESUME_PATH).exists():
        sys.exit(f"Put your resume at {RESUME_PATH} first.")
    resume = Path(RESUME_PATH).read_text()

    # 1. PULL
    jobs = []
    for c in COMPANIES:
        fetch = ATS_FETCHERS.get(c["ats"])
        if not fetch:
            print(f"  ! unknown ATS for {c['name']}: {c['ats']}"); continue
        try:
            found = fetch(c["board"])
            for j in found:
                j["company"] = c["name"]
            jobs += found
            print(f"  {c['name']}: {len(found)} postings")
        except Exception as e:
            print(f"  ! {c['name']} fetch failed: {e}")

    # 2. FILTER + dedupe against history
    seen = load_seen()
    fresh = [j for j in jobs if j["url"] and j["url"] not in seen and passes_prefilter(j)]
    print(f"{len(fresh)} new postings pass the pre-filter")

    fresh = fresh[:MAX_TO_SCORE]

    # 3. SCORE
    from anthropic import Anthropic
    client = Anthropic()   # reads ANTHROPIC_API_KEY
    rows = []
    for j in fresh:
        r = score_job(client, resume, j)
        seen.add(j["url"])
        if r["score"] >= MIN_SCORE_TO_SHOW:
            rows.append({**j, **r})
        print(f"  [{r['score']:>3}] {j['company']}: {j['title']}")

    save_seen(seen)
    write_digest(rows)
    print(f"\nDone. {len(rows)} matches written to {DIGEST_HTML}")


if __name__ == "__main__":
    main()
