// App.jsx -- the whole clickable interface.
//
// React idea in one line: "state" is data the screen depends on. When you change
// state (via the set... functions), React automatically re-draws the parts that use it.
// So you never manually update the page; you update state and the UI follows.

import { useState } from "react";
import { searchJobs, tailorForJob } from "./api";

export default function App() {
  // --- state: the pieces of data this screen cares about ---
  const [prefs, setPrefs] = useState(
    "new-grad forward-deployed or applied-AI roles in the Bay Area, no senior titles"
  );
  const [jobs, setJobs] = useState([]);        // results from /search
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [question, setQuestion] = useState("What makes you a strong fit for this role?");
  const [tailored, setTailored] = useState(null); // { title, resume, answer } from /tailor

  // --- when the user clicks "Find jobs": call the backend, store the results ---
  async function onSearch() {
    setLoading(true);
    setError("");
    setTailored(null);
    try {
      const data = await searchJobs(prefs); // <-- the API call to the backend
      setJobs(data.jobs || []);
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
        Pulls jobs, scores fit, and tailors your material from your own facts. You review &amp; apply.
      </p>

      <label>What jobs do you want?</label>
      <textarea value={prefs} onChange={(e) => setPrefs(e.target.value)} rows={2} />
      <button onClick={onSearch} disabled={loading}>
        {loading ? "Working…" : "Find jobs"}
      </button>

      {error && <div className="error">{error}</div>}

      {/* draw one card per job by mapping the jobs array to UI */}
      {jobs.map((job, i) => (
        <div className="card" key={i}>
          <div className="row">
            <span className="score">{job.score}</span>
            <a href={job.url} target="_blank" rel="noreferrer">{job.title}</a>
            <span className="co">{job.company} · {job.location}</span>
          </div>
          <div className="verdict">{job.verdict}</div>
          <div className="meta"><b>Fits:</b> {(job.reasons || []).join(" | ")}</div>
          <div className="meta"><b>Gaps:</b> {(job.gaps || []).join(" | ")}</div>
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
