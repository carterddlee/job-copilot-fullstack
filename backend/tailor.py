"""
tailor.py -- adapt the candidate's OWN material to a specific job.

Hard rule baked into the prompt: it may reorder, reword, and re-emphasize, but it must
never invent titles, employers, dates, metrics, or skills that aren't in the material.
Anything the job wants that the material doesn't support is flagged as a GAP.
"""

import os
from anthropic import Anthropic

# Judgment-heavy work -> use a strong model. Runs only on jobs you star, so cost stays small.
TAILOR_MODEL = os.environ.get("TAILOR_MODEL", "claude-opus-4-8")

GUARDRAIL = (
    "You tailor a candidate's application material to a specific job. "
    "HARD RULES: use ONLY facts, experiences, metrics, titles, employers, and skills present in "
    "the candidate material provided. NEVER invent, add, or exaggerate anything not present. You "
    "may reorder, reword, and re-emphasize to mirror the job's language. If the job wants something "
    "the material does not support, do NOT fabricate it; instead list it under a 'GAPS' heading for "
    "the candidate to address. Preserve the candidate's real, plain voice. Avoid AI-cliche phrasing."
)


def _client():
    return Anthropic()  # reads ANTHROPIC_API_KEY


def tailor_resume(jd: str, master_resume: str, facts: str) -> str:
    user = (
        f"GROUND-TRUTH FACTS (never contradict):\n{facts}\n\n"
        f"MASTER RESUME:\n{master_resume}\n\n"
        f"JOB DESCRIPTION:\n{jd[:6000]}\n\n"
        "Produce a tailored resume: a 3-sentence summary, reordered/reworded experience bullets "
        "that mirror this job's language, and a skills line. End with a 'GAPS' section listing "
        "anything the job asks for that my material does not support."
    )
    msg = _client().messages.create(
        model=TAILOR_MODEL, max_tokens=1500, system=GUARDRAIL,
        messages=[{"role": "user", "content": user}],
    )
    return msg.content[0].text


def draft_answer(question: str, jd: str, answer_bank: str, stories: str, facts: str) -> str:
    user = (
        f"GROUND-TRUTH FACTS:\n{facts}\n\n"
        f"MY ANSWER BANK:\n{answer_bank}\n\n"
        f"MY STORY BANK:\n{stories}\n\n"
        f"JOB DESCRIPTION (for context):\n{jd[:4000]}\n\n"
        f"APPLICATION QUESTION:\n{question}\n\n"
        "Draft a response grounded ONLY in my material, shaped to this question and company. "
        "Plain, human tone. No invented details. If I lack the material to answer well, say so."
    )
    msg = _client().messages.create(
        model=TAILOR_MODEL, max_tokens=900, system=GUARDRAIL,
        messages=[{"role": "user", "content": user}],
    )
    return msg.content[0].text
