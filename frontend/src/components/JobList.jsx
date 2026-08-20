export default function JobList({ jobs, selectedJobId, onSelect }) {
  return (
    <section className="card">
      <h2>Jobs</h2>

      {jobs.length === 0 ? (
        <p className="muted">No jobs yet. Create one to get started.</p>
      ) : (
        <ul className="job-list">
          {jobs.map((job) => (
            <li key={job.id}>
              <button
                type="button"
                className={job.id === selectedJobId ? "job selected" : "job"}
                onClick={() => onSelect(job.id)}
              >
                <span className="job-title">{job.title}</span>
                <span className="muted">{job.description}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
