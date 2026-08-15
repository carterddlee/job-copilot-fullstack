# Job Co-Pilot (full-stack)

Two programs that talk to each other:
- **backend/** — FastAPI (Python). Holds the logic + your API key. Answers requests.
- **frontend/** — React (JavaScript). The page you click. Calls the backend with fetch().

```
frontend (React, :5173)  --HTTP/JSON-->  backend (FastAPI, :8000)  -->  Anthropic API + job feeds
```

## Run it (two terminals, both open at once)

**Terminal 1 — backend:**
```
cd backend
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # paste your ANTHROPIC_API_KEY into .env
uvicorn main:app --reload --port 8000
```
Check it alone first: open http://localhost:8000/docs and try the endpoints there.

**Terminal 2 — frontend:**
```
cd frontend
npm install                   # one-time: downloads React + Vite
npm run dev
```
Open the URL it prints (http://localhost:5173). Both must be running at the same time.

## Build order for learning
1. Get the backend green on its own at /docs (no frontend needed).
2. Then start the frontend and click "Find jobs".
3. Then "Tailor" on a result.

## Notes
- Edit search/filter logic in `backend/job_search.py`; edit your material in `backend/profile/`.
- `facts.md` is gitignored so personal data stays out of a public repo.
- Confirm model names in `.env` against docs.claude.com.
