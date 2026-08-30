// App.jsx -- the whole clickable interface.
//
// React idea in one line: "state" is data the screen depends on. When you change
// state (via the set... functions), React automatically re-draws the parts that use it.
// So you never manually update the page; you update state and the UI follows.

import { useState } from "react";
import { searchJobs, tailorForJob } from "./api";

// The experience levels JSearch understands. value = what the API wants; label = shown.
const EXPERIENCE_LEVELS = [
  { value: "", label: "Any experience" },
  { value: "no_experience", label: "No experience needed" },
  { value: "under_3_years_experience", label: "Entry level (under 3 yrs)" },
  { value: "more_than_3_years_experience", label: "Senior (3+ yrs)" },
];

export default function App() {
  // --- state: the pieces of data this screen cares about ---
  const [role, setRole] = useState("AI engineer");     // the search bar
  const [location, setLocation] = useState("San Francisco");
  const [experience, setExperience] = useState("");    // one of EXPERIENCE_LEVELS values
  const [jobs, setJobs] = useState([]);        // results from /search
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [question, setQuestion] = useState("What makes you a strong fit for this role?");
  const [tailored, setTailored] = useState(null); // { title, resume, answer } from /tailor

  // --- when the user clicks "Search": call the backend, store the results ---
  async function onSearch() {
    setLoading(true);
    setError("");
    setTailored(null);
    try {
      const data = await searchJobs({ role, location, experience }); // API call to backend
      if (data.error) {           // backend sent a clear, human message (e.g. missing key)
        setError(data.error);
        setJobs([]);
      } else {
        setJobs(data.jobs || []);
      }
    } catch (e) {
      setError(String(e) + "  (is the backend running on :8000?)");
    } finally {
      setLoading(false);
    }
  }

  // --- when the user clicks "Tailor" on a job: ask the backend to tailor for it ---
  async function onTailor(job) {
    setLoading(true);
    setError("");
    try {
      const data = await tailorForJob(job.description, question);
      setTailored({ title: job.title, ...data });
    } catch (e) {
      setError(String(e));
    } finally {
      setLoading(false);
    }
  }

  // --- what to draw. JSX looks like HTML but can embed {values} and .map() lists. ---
  return (
    <div className="wrap">
      <h1>Job Co-Pilot</h1>
      <p className="sub">
        Search real, recent jobs by role, location, and experience. You review &amp; apply.
      </p>

      <label>Role</label>
      <input
        value={role}
        onChange={(e) => setRole(e.target.value)}
        placeholder="e.g. AI engineer"
        onKeyDown={(e) => e.key === "Enter" && onSearch()}
      />

      <label>Location</label>
      <input
        value={location}
        onChange={(e) => setLocation(e.target.value)}
        placeholder="e.g. San Francisco (leave blank for anywhere)"
        onKeyDown={(e) => e.key === "Enter" && onSearch()}
      />

      <label>Experience level</label>
      <select value={experience} onChange={(e) => setExperience(e.target.value)}>
        {EXPERIENCE_LEVELS.map((lvl) => (
          <option key={lvl.value} value={lvl.value}>{lvl.label}</option>
        ))}
      </select>

      <button onClick={onSearch} disabled={loading}>
        {loading ? "Searching…" : "Search"}
      </button>

      {error && <div className="error">{error}</div>}

      {!loading && jobs.length > 0 && (
        <p className="sub" style={{ marginTop: 16 }}>{jobs.length} jobs found</p>
      )}

      {/* draw one card per job by mapping the jobs array to UI */}
      {jobs.map((job, i) => (
        <div className="card" key={i}>
          <div className="row">
            <a href={job.url} target="_blank" rel="noreferrer">{job.title}</a>
            <span className="co">{job.company} · {job.location}</span>
            {job.pass !== undefined && (
              <span
                style={{
                  marginLeft: "auto",
                  fontWeight: 600,
                  color: job.pass ? "#1a7f37" : "#cf222e",
                }}
              >
                {job.pass ? "✅ Match" : "❌ No match"}
              </span>
            )}
          </div>
          <div className="meta">
            {job.employment_type ? job.employment_type.replace("_", " ") : ""}
            {job.salary ? ` · ${job.salary}` : ""}
            {job.posted ? ` · posted ${job.posted.slice(0, 10)}` : ""}
          </div>
          {job.reason && (
            <div className="meta" style={{ fontStyle: "italic" }}>
              {job.pass ? "Why it matches: " : "Why not: "}{job.reason}
            </div>
          )}
          <div className="verdict">
            {job.description ? job.description.slice(0, 280) + "…" : ""}
          </div>
          <button className="ghost" onClick={() => onTailor(job)} disabled={loading}>
            Tailor my resume + answer
          </button>
        </div>
      ))}

      {/* the tailored output for the last job you clicked */}
      {tailored && (
        <div className="tailored">
          <h2>Tailored for: {tailored.title}</h2>
          <label>Application question</label>
          <input value={question} onChange={(e) => setQuestion(e.target.value)} />
          <h3>Resume</h3>
          <pre>{tailored.resume}</pre>
          <h3>Answer</h3>
          <pre>{tailored.answer}</pre>
        </div>
      )}
    </div>
  );
}
