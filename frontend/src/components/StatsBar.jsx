function Stat({ label, value, note }) {
  return (
    <div className="stat">
      <span className="stat-label">{label}</span>
      <span className="stat-value">{value}</span>
      <span className="stat-note">{note}</span>
    </div>
  );
}

/**
 * Headline numbers for the dashboard, derived from data the page already has.
 *
 * Only the selected job's shortlist is ever fetched, so the candidate figures
 * are scoped to that job rather than to every job at once; the note under each
 * tile says which.
 */
export default function StatsBar({ jobs, candidates, hasSelection, pending }) {
  const scored = candidates.filter((c) => c.match_score !== null);
  const average =
    scored.length > 0
      ? scored.reduce((total, c) => total + c.match_score, 0) / scored.length
      : null;

  // A figure that is still being fetched reads as a dash, not a misleading zero.
  const countNote = pending
    ? "loading..."
    : hasSelection
      ? "in this job"
      : "select a job";

  return (
    <div className="stats">
      <Stat
        label="Jobs"
        value={pending && jobs.length === 0 ? "--" : jobs.length}
        note={jobs.length === 1 ? "1 role open" : "roles open"}
      />
      <Stat
        label="Candidates"
        value={hasSelection && !pending ? candidates.length : "--"}
        note={countNote}
      />
      <Stat
        label="Avg match score"
        value={average === null ? "--" : `${average.toFixed(1)}/10`}
        note={
          pending
            ? "loading..."
            : average === null
              ? "nothing scored yet"
              : `across ${scored.length} scored`
        }
      />
    </div>
  );
}
