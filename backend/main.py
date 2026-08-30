"""
main.py -- the BACKEND.

This is a web server. It does NOT draw anything on screen. It sits and waits for
requests from the frontend, does the work (fetch jobs, call the AI), and sends back
data as JSON. Your secret API key lives here and never reaches the browser.

It exposes two "endpoints" (named doors the frontend can knock on):
    POST /search  -> find real jobs by role + location + experience (via JSearch)
    POST /tailor  -> tailor resume + draft an answer for one job

Run it with:   uvicorn main:app --reload --port 8000
Then visit     http://localhost:8000/docs   for an auto-generated test page.
"""

from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from dotenv import load_dotenv

load_dotenv()                      # read ANTHROPIC_API_KEY + RAPIDAPI_KEY from .env

import job_search                  # search real jobs by role/location/experience
import job_eval                    # LLM pass/fail check of each job vs. the filters
import tailor                      # your existing tailoring logic (still uses Anthropic)

app = FastAPI(title="Job Co-Pilot API")

# CORS = the browser's safety rule that a page at one address may only call another
# address if that server says it's allowed. The dev frontend can show up under any of
# localhost / 127.0.0.1 / [::1] on various ports, so we permit any local origin. This
# regex matches "http://localhost:5173", "http://127.0.0.1:5173", "http://[::1]:5173", etc.
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"^http://(localhost|127\.0\.0\.1|\[::1\])(:\d+)?$",
    allow_methods=["*"],
    allow_headers=["*"],
)

PROFILE = Path(__file__).parent / "profile"


def load(name: str) -> str:
    p = PROFILE / name
    return p.read_text() if p.exists() else ""


# ---- Request shapes. Pydantic checks the incoming JSON has the right fields. --------
class SearchBody(BaseModel):
    role: str = ""             # the job title/role to search for, e.g. "AI engineer"
    location: str = ""         # e.g. "San Francisco" (blank = anywhere)
    experience: str = ""       # "", "no_experience", "under_3_years_experience", ...


class TailorBody(BaseModel):
    jd: str                    # the job description text
    question: str = "What makes you a strong fit for this role?"


# ---- Endpoint 1: a health check. Visiting the base URL confirms the server is up. ---
@app.get("/")
def root():
    return {"status": "ok", "message": "Job Co-Pilot backend is running"}


# ---- Endpoint 2: search. The frontend POSTs role/location/experience; we return jobs.
@app.post("/search")
def search(body: SearchBody):
    try:
        jobs = job_search.search(body.role, body.location, body.experience)
        jobs = job_eval.evaluate_jobs(jobs, body.role, body.location, body.experience)
    except (RuntimeError, ValueError) as e:
        # Send a clear, human message back to the frontend instead of a raw 500.
        return {"count": 0, "jobs": [], "error": str(e)}
    return {"count": len(jobs), "jobs": jobs}


# ---- Endpoint 3: tailor. The frontend POSTs a JD; we return tailored material. ------
@app.post("/tailor")
def tailor_endpoint(body: TailorBody):
    facts = load("facts.md")
    resume_out = tailor.tailor_resume(body.jd, load("master_resume.md"), facts)
    answer_out = tailor.draft_answer(body.question, body.jd, load("answers.md"),
                                     load("stories.md"), facts)
    return {"resume": resume_out, "answer": answer_out}
