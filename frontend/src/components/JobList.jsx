import { Loading } from "./Spinner.jsx";

export default function JobList({
  jobs,
  loading,
  selectedJobId,
  onSelect,
  onDelete,
}) {
  function handleDelete(job) {
    const message = `Delete "${job.title}" and every resume uploaded against it?`;
    if (window.confirm(message)) onDelete(job.id);
  }

  return (
    <section className="card">
      <h2>Jobs</h2>

      {loading ? (
        <Loading label="Loading jobs..." />
      ) : jobs.length === 0 ? (
        <div className="empty">
          <strong>No jobs yet</strong>
          <span>Create one to get started.</span>
        </div>
      ) : (
        <ul className="job-list">
          {jobs.map((job) => (
            <li key={job.id} className="job-row">
              <button
                type="button"
                className={job.id === selectedJobId ? "job selected" : "job"}
                aria-pressed={job.id === selectedJobId}
                onClick={() => onSelect(job.id)}
              >
                <span className="job-title">{job.title}</span>
                <span className="muted">{job.description}</span>
              </button>
              <button
                type="button"
                className="job-delete"
                title="Delete this job"
                aria-label={`Delete ${job.title}`}
                onClick={() => handleDelete(job)}
              >
                ×
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
