"""
job_eval.py -- ask the LLM to mark each job pass/fail against the user's filters,
and attach a short reason. Does not drop any jobs; just annotates them.
"""

import json

from anthropic import Anthropic

def _client():
    return Anthropic()  # reads ANTHROPIC_API_KEY


# System prompt: sets the assistant's role and behavior for every call.
SYSTEM = (
    "You are a job-relevance evaluator. For each job, decide whether it is a reasonable match "
    "for the user's filters. Apply these rules:\n"
    "- LOCATION: be lenient. Same metro area, nearby/commutable cities, or Remote all count as "
    "a match -- it does NOT have to be the exact city. Only fail on location if it is clearly a "
    "different region.\n"
    "- ROLE/TITLE: be lenient. The title does NOT have to match exactly. Related or adjacent "
    "roles count as long as the job description reasonably fits the kind of work the user wants.\n"
    "- EXPERIENCE: be strict. The seniority must fit. Titles like 'Senior', 'Staff', 'Principal', "
    "'Lead', 'Manager', or 'Director' do NOT match a no-experience or entry-level request.\n"
    "Be honest and do not inflate. Respond with ONLY the requested JSON, no other text."
)


def evaluate_jobs(jobs: list, role: str, location: str, experience: str) -> list:
    if not jobs:
        return jobs

    prompt = (
        f"The user wants jobs matching:\n"
        f"- role: {role}\n"
        f"- location: {location}\n"
        f"- experience: {experience}\n\n"
        f"Here are the jobs as JSON:\n{json.dumps(jobs)}\n\n"
        "For each job, IN THE SAME ORDER, return ONLY a JSON array like "
        '[{"pass": true, "reason": "<=15 words"}, ...] -- one entry per job, no other text.'
    )

    response = _client().messages.create(
        model="claude-sonnet-5",
        max_tokens=2048,
        thinking={"type": "disabled"},   # simple yes/no task -> skip thinking (cheaper + faster)
        system=SYSTEM,                   # standing instructions: who the AI is + how to behave
        messages=[{"role": "user", "content": prompt}],
    )

    # Sonnet 5 thinks by default, so content may start with a ThinkingBlock.
    # Grab only the text block(s), not content[0].
    text = "".join(block.text for block in response.content if block.type == "text")
    verdicts = json.loads(text)

    # pair each job with its verdict (same order) and attach pass + reason
    for job, verdict in zip(jobs, verdicts):
        job["pass"] = verdict["pass"]
        job["reason"] = verdict["reason"]

    return jobs
