import { useCallback, useEffect, useState } from "react";

import * as api from "./api.js";
import JobForm from "./components/JobForm.jsx";
import JobList from "./components/JobList.jsx";
import ResumeUpload from "./components/ResumeUpload.jsx";
import Shortlist from "./components/Shortlist.jsx";

export default function App() {
  const [jobs, setJobs] = useState([]);
  const [selectedJobId, setSelectedJobId] = useState(null);
  const [candidates, setCandidates] = useState([]);
  const [scoringId, setScoringId] = useState(null);
  const [error, setError] = useState(null);

  const refreshShortlist = useCallback(async (jobId) => {
    if (!jobId) {
      setCandidates([]);
      return;
    }
    setCandidates(await api.getShortlist(jobId));
  }, []);

  useEffect(() => {
    api.listJobs().then(setJobs).catch((e) => setError(e.message));
  }, []);

  useEffect(() => {
    refreshShortlist(selectedJobId).catch((e) => setError(e.message));
  }, [selectedJobId, refreshShortlist]);

  async function handleCreateJob(title, description) {
    setError(null);
    try {
      const job = await api.createJob(title, description);
      setJobs((current) => [job, ...current]);
      setSelectedJobId(job.id);
    } catch (e) {
      setError(e.message);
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
            selectedJobId={selectedJobId}
            onSelect={setSelectedJobId}
            onDelete={handleDeleteJob}
          />
          <ResumeUpload disabled={!selectedJobId} onUpload={handleUpload} />
        </div>

        <main className="content">
          {selectedJob ? (
            <>
              <h2 className="selected-job">{selectedJob.title}</h2>
              <Shortlist
                candidates={candidates}
                onScore={handleScore}
                scoringId={scoringId}
              />
            </>
          ) : (
            <p className="muted">Select a job to see its shortlist.</p>
          )}
        </main>
      </div>
    </div>
  );
}
