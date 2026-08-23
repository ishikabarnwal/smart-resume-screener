import { useCallback, useEffect, useState } from "react";

import * as api from "./api.js";
import JobForm from "./components/JobForm.jsx";
import JobList from "./components/JobList.jsx";
import ResumeUpload from "./components/ResumeUpload.jsx";
import Shortlist from "./components/Shortlist.jsx";
import StatsBar from "./components/StatsBar.jsx";

export default function App() {
  const [jobs, setJobs] = useState([]);
  const [jobsLoading, setJobsLoading] = useState(true);
  const [selectedJobId, setSelectedJobId] = useState(null);
  const [candidates, setCandidates] = useState([]);
  const [shortlistLoading, setShortlistLoading] = useState(false);
  const [scoringId, setScoringId] = useState(null);
  const [error, setError] = useState(null);

  const refreshShortlist = useCallback(async (jobId) => {
    if (!jobId) {
      setCandidates([]);
      return;
    }
    setShortlistLoading(true);
    try {
      setCandidates(await api.getShortlist(jobId));
    } finally {
      setShortlistLoading(false);
    }
  }, []);

  useEffect(() => {
    api
      .listJobs()
      .then(setJobs)
      .catch((e) => setError(e.message))
      .finally(() => setJobsLoading(false));
  }, []);

  useEffect(() => {
    // Drop the previous job's rows straight away so the panel shows its
    // loading placeholder rather than a stale shortlist.
    setCandidates([]);
    refreshShortlist(selectedJobId).catch((e) => setError(e.message));
  }, [selectedJobId, refreshShortlist]);

  /** Returns whether the job was created, so the form only clears on success. */
  async function handleCreateJob(title, source) {
    setError(null);
    try {
      const job = await api.createJob(title, source);
      setJobs((current) => [job, ...current]);
      setSelectedJobId(job.id);
      return true;
    } catch (e) {
      setError(e.message);
      return false;
    }
  }

  async function handleDeleteJob(jobId) {
    setError(null);
    try {
      await api.deleteJob(jobId);
      setJobs((current) => current.filter((job) => job.id !== jobId));
      if (jobId === selectedJobId) setSelectedJobId(null);
    } catch (e) {
      setError(e.message);
    }
  }

  async function handleUpload(file) {
    setError(null);
    try {
      await api.uploadResume(selectedJobId, file);
      await refreshShortlist(selectedJobId);
    } catch (e) {
      setError(e.message);
    }
  }

  async function handleScore(candidateId) {
    setError(null);
    setScoringId(candidateId);
    try {
      await api.scoreCandidate(candidateId);
      await refreshShortlist(selectedJobId);
    } catch (e) {
      setError(e.message);
    } finally {
      setScoringId(null);
    }
  }

  const selectedJob = jobs.find((job) => job.id === selectedJobId) ?? null;

  // A refresh that still has rows on screen keeps showing its numbers; only a
  // load with nothing on screen yet has no figures to report.
  const statsPending = jobsLoading || (shortlistLoading && candidates.length === 0);

  return (
    <div className="page">
      <header>
        <h1>Smart Resume Screener</h1>
        <p className="muted">
          Create a job, upload resumes against it, and rank them by match score.
        </p>
      </header>

      {error && (
        <div className="error" role="alert">
          {error}
          <button type="button" onClick={() => setError(null)}>
            dismiss
          </button>
        </div>
      )}

      <div className="columns">
        <div className="sidebar">
          <JobForm onCreate={handleCreateJob} />
          <JobList
            jobs={jobs}
            loading={jobsLoading}
            selectedJobId={selectedJobId}
            onSelect={setSelectedJobId}
            onDelete={handleDeleteJob}
          />
          <ResumeUpload disabled={!selectedJobId} onUpload={handleUpload} />
        </div>

        <main className="content">
          <StatsBar
            jobs={jobs}
            candidates={candidates}
            hasSelection={Boolean(selectedJob)}
            pending={statsPending}
          />

          {selectedJob ? (
            <section>
              <h2 className="selected-job">{selectedJob.title}</h2>
              <Shortlist
                key={selectedJob.id}
                candidates={candidates}
                loading={shortlistLoading}
                onScore={handleScore}
                scoringId={scoringId}
              />
            </section>
          ) : (
            <div className="empty">
              <strong>No job selected</strong>
              <span>
                {jobs.length === 0
                  ? "No jobs yet - create one to get started."
                  : "Pick a job from the list to see its shortlist."}
              </span>
            </div>
          )}
        </main>
      </div>
    </div>
  );
}
