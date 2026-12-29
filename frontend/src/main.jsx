import React, {useEffect, useState} from "react";
import {createRoot} from "react-dom/client";
import "./style.css";

const COMPLETE = "Let support operators filter tickets by status. Support open and closed.";
const AMBIGUOUS = "Let support operators filter tickets by status.";
const labels = {
  needs_clarification: "Needs clarification",
  awaiting_review: "Awaiting review",
  approved: "Approved",
  rejected: "Rejected",
  validation_failed: "Validation failed",
};

async function request(path, payload) {
  const response = await fetch(path, payload === undefined ? undefined : {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify(payload),
  });
  const result = await response.json();
  if (!response.ok) {
    throw new Error(typeof result.detail === "string" ? result.detail : "Check your input and try again.");
  }
  return result;
}

function App() {
  const [requirement, setRequirement] = useState(COMPLETE);
  const [clarification, setClarification] = useState("");
  const [run, setRun] = useState(null);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");
  const path = run ? "/api/runs/" + run.id : "";

  useEffect(() => {
    const saved = localStorage.getItem("sdlc-run");
    if (!saved) {
      setBusy(false);
      return;
    }
    request("/api/runs/" + encodeURIComponent(saved))
      .then(value => {
        setRun(value);
        setRequirement(value.requirement);
      })
      .catch(problem => setError(problem.message))
      .finally(() => setBusy(false));
  }, []);

  async function perform(url, payload) {
    setBusy(true);
    setError("");
    try {
      const value = await request(url, payload);
      setRun(value);
      localStorage.setItem("sdlc-run", value.id);
      setClarification("");
    } catch (problem) {
      setError(problem.message);
    } finally {
      setBusy(false);
    }
  }

  return <main>
    <header>
      <p className="eyebrow">Agentic SDLC</p>
      <h1>Ticket filtering</h1>
      <p className="intro">Turn a requirement into acceptance tests and a patch you can review.</p>
    </header>
    {error && <p className="error" role="alert">{error}</p>}
    <div className="workspace">
      <section className="panel">
        <form onSubmit={event => {
          event.preventDefault();
          void perform("/api/runs", {text: requirement});
        }}>
          <label htmlFor="requirement">Requirement</label>
          <textarea id="requirement" rows="5" maxLength="2000" required value={requirement}
            onChange={event => setRequirement(event.target.value)} disabled={busy} />
          <div className="sample-row">
            <button type="button" className="quiet" disabled={busy} onClick={() => setRequirement(COMPLETE)}>Complete example</button>
            <button type="button" className="quiet" disabled={busy} onClick={() => setRequirement(AMBIGUOUS)}>Ambiguous example</button>
          </div>
          <button disabled={busy || !requirement.trim()}>{busy ? "Working…" : "Run workflow"}</button>
        </form>
        {run?.trace.sources.length > 0 && <div className="evidence">
          <h2>Project evidence</h2>
          {run.trace.sources.map(source => <article key={source.source_id}>
            <code>{source.source_id}</code>
            <p>{source.text}</p>
          </article>)}
        </div>}
      </section>
      <section className="panel" aria-label="Workflow result">
        <div className="result-header">
          <h2>Review workspace</h2>
          {run && <span role="status" className="state" data-state={run.state}>{labels[run.state]}</span>}
        </div>
        {!run && <p className="muted">Run a requirement to see the story, validation and proposed patch here.</p>}
        {run?.state === "needs_clarification" && <form onSubmit={event => {
          event.preventDefault();
          void perform(path + "/clarify", {answer: clarification});
        }}>
          <label htmlFor="clarification">{run.question}</label>
          <textarea id="clarification" rows="3" maxLength="2000" required value={clarification} disabled={busy}
            onChange={event => setClarification(event.target.value)} placeholder="Support both open and closed." />
          <button disabled={busy || !clarification.trim()}>Continue with answer</button>
        </form>}
        {run?.draft && <>
          <h3>User story</h3>
          <p>{run.draft.story}</p>
          <h3>Acceptance tests</h3>
          <ul>{run.draft.acceptance_tests.map((test, index) => <li key={index}>{test}</li>)}</ul>
        </>}
        {run?.validation && <><h3>Validation</h3><p>{run.validation}</p></>}
        {run?.patch && <>
          <h3>Proposed patch</h3>
          <pre aria-label="Proposed code diff">{run.patch.split("\n").map((line, index) =>
            <span key={index} data-diff={line.startsWith("+") ? "add" : line.startsWith("-") ? "remove" : ""}>{line + "\n"}</span>
          )}</pre>
        </>}
        {run?.state === "awaiting_review" && <div className="actions">
          <button disabled={busy} onClick={() => perform(path + "/review", {decision: "approve", patch_sha256: run.patch_sha256})}>Approve this patch</button>
          <button disabled={busy} className="secondary" onClick={() => perform(path + "/review", {decision: "reject", patch_sha256: run.patch_sha256})}>Reject</button>
        </div>}
        {run?.state === "approved" && <div className="actions">
          <a className="download" href={path + "/export/patch"} download>Download patch</a>
          <a className="download" href={path + "/export/pr"} download>Download PR description</a>
        </div>}
      </section>
    </div>
  </main>;
}

createRoot(document.getElementById("root")).render(<App />);
