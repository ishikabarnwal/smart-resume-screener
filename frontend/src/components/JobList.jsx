export default function JobList({ jobs, selectedJobId, onSelect, onDelete }) {
  function handleDelete(job) {
    const message = `Delete "${job.title}" and every resume uploaded against it?`;
    if (window.confirm(message)) onDelete(job.id);
  }

  return (
    <section className="card">
      <h2>Jobs</h2>

      {jobs.length === 0 ? (
        <p className="muted">No jobs yet. Create one to get started.</p>
      ) : (
        <ul className="job-list">
          {jobs.map((job) => (
            <li key={job.id} className="job-row">
              <button
                type="button"
                className={job.id === selectedJobId ? "job selected" : "job"}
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
