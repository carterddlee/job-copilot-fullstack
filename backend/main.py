"""
main.py -- the BACKEND.

This is a web server. It does NOT draw anything on screen. It sits and waits for
requests from the frontend, does the work (fetch jobs, call the AI), and sends back
data as JSON. Your secret API key lives here and never reaches the browser.

It exposes two "endpoints" (named doors the frontend can knock on):
    POST /search  -> find + score jobs
    POST /tailor  -> tailor resume + draft an answer for one job

Run it with:   uvicorn main:app --reload --port 8000
Then visit     http://localhost:8000/docs   for an auto-generated test page.
"""

import re
import json
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from dotenv import load_dotenv

load_dotenv()                      # read ANTHROPIC_API_KEY etc. from .env
from anthropic import Anthropic    # imported after load_dotenv so the key is set

import job_agent as ja             # your existing discovery logic
import tailor                      # your existing tailoring logic

app = FastAPI(title="Job Co-Pilot API")

# CORS = the browser's safety rule that a page at one address may only call another
# address if that server says it's allowed. Our React dev server runs at :5173, so we
# explicitly permit it. Without this, the frontend's fetch() calls would be blocked.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000"],
    allow_methods=["*"],
    allow_headers=["*"],
)

PROFILE = Path(__file__).parent / "profile"


def load(name: str) -> str:
    p = PROFILE / name
    return p.read_text() if p.exists() else ""


# ---- Request shapes. Pydantic checks the incoming JSON has the right fields. --------
class SearchBody(BaseModel):
    prefs: str = ""            # plain-English "what jobs I want"


class TailorBody(BaseModel):
    jd: str                    # the job description text
    question: str = "What makes you a strong fit for this role?"


def parse_prefs(text: str) -> dict:
    """One cheap AI call: turn 'what I want' into include/exclude/location filters."""
    sys_p = (
        "Convert the user's job preferences into JSON with keys include (array of keyword "
        "strings), exclude (array), locations (array of lowercase location substrings; [] "
        "means anywhere). Return ONLY JSON."
    )
    msg = Anthropic().messages.create(
        model="claude-haiku-4-5-20251001", max_tokens=300, system=sys_p,
        messages=[{"role": "user", "content": text}],
    )
    raw = re.sub(r"^```(json)?|```$", "", msg.content[0].text.strip(), flags=re.M).strip()
    return json.loads(raw)


# ---- Endpoint 1: a health check. Visiting the base URL confirms the server is up. ---
@app.get("/")
def root():
    return {"status": "ok", "message": "Job Co-Pilot backend is running"}


# ---- Endpoint 2: search. The frontend POSTs prefs; we return scored jobs. -----------
@app.post("/search")
def search(body: SearchBody):
    # 1. turn plain-English prefs into filters (optional)
    if body.prefs.strip():
        try:
            p = parse_prefs(body.prefs)
            ja.INCLUDE_KEYWORDS = p.get("include", ja.INCLUDE_KEYWORDS)
            ja.EXCLUDE_KEYWORDS = p.get("exclude", ja.EXCLUDE_KEYWORDS)
            ja.LOCATIONS = p.get("locations", ja.LOCATIONS)
        except Exception:
            pass  # if parsing fails, just use the defaults in job_agent.py

    resume = load("master_resume.md")
    client = Anthropic()

    # 2. pull postings from every company's ATS feed
    jobs = []
    for c in ja.COMPANIES:
        fetch = ja.ATS_FETCHERS.get(c["ats"])
        if not fetch:
            continue
        try:
            for j in fetch(c["board"]):
                j["company"] = c["name"]
                jobs.append(j)
        except Exception:
            continue

    # 3. cheap keyword/location filter, then score the rest with the AI
    fresh = [j for j in jobs if j["url"] and ja.passes_prefilter(j)][: ja.MAX_TO_SCORE]
    results = []
    for j in fresh:
        r = ja.score_job(client, resume, j)
        if r["score"] >= ja.MIN_SCORE_TO_SHOW:
            results.append({**j, **r})
    results.sort(key=lambda r: r["score"], reverse=True)

    # 4. hand the list back to the frontend as JSON
    return {"count": len(results), "jobs": results}


# ---- Endpoint 3: tailor. The frontend POSTs a JD; we return tailored material. ------
@app.post("/tailor")
def tailor_endpoint(body: TailorBody):
    facts = load("facts.md")
    resume_out = tailor.tailor_resume(body.jd, load("master_resume.md"), facts)
    answer_out = tailor.draft_answer(body.question, body.jd, load("answers.md"),
                                     load("stories.md"), facts)
    return {"resume": resume_out, "answer": answer_out}
