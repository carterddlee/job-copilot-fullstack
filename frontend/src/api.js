// api.js -- the ONLY place the frontend talks to the backend.
// Each function sends an HTTP request to a backend endpoint and returns the JSON reply.
// This "arrow from frontend to backend" is the API call you wanted.

// Use 127.0.0.1 (IPv4) explicitly, not "localhost". On macOS the browser often
// resolves "localhost" to IPv6 (::1), but uvicorn listens on IPv4 (127.0.0.1) --
// that mismatch causes a "NetworkError when attempting to fetch". 127.0.0.1 avoids it.
const BASE = "http://127.0.0.1:8000"; // where the FastAPI backend is running

export async function searchJobs({ role, location, experience }) {
  const res = await fetch(`${BASE}/search`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ role, location, experience }), // send filters as JSON
  });
  if (!res.ok) throw new Error(`Backend error ${res.status}`);
  return res.json(); // -> { count, jobs: [...], error? }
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
