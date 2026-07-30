// api.js -- the ONLY place the frontend talks to the backend.
// Each function sends an HTTP request to a backend endpoint and returns the JSON reply.
// This "arrow from frontend to backend" is the API call you wanted.

const BASE = "http://localhost:8000"; // where the FastAPI backend is running

export async function searchJobs(prefs) {
  const res = await fetch(`${BASE}/search`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ prefs }), // send { prefs: "..." } as JSON
  });
  if (!res.ok) throw new Error(`Backend error ${res.status}`);
  return res.json(); // -> { count, jobs: [...] }
}

export async function tailorForJob(jd, question) {
  const res = await fetch(`${BASE}/tailor`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ jd, question }),
  });
  if (!res.ok) throw new Error(`Backend error ${res.status}`);
  return res.json(); // -> { resume, answer }
}
