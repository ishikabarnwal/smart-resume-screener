function ScoreBadge({ score }) {
  if (score === null || score === undefined) {
    return <span className="score unscored">not scored</span>;
  }

  const band = score >= 8 ? "high" : score >= 5 ? "mid" : "low";
  return <span className={`score ${band}`}>{score}/10</span>;
}

function Facts({ label, items, render }) {
  if (!items || items.length === 0) return null;

  return (
    <div className="facts">
      <h4>{label}</h4>
      <ul>
        {items.map((item, index) => (
          <li key={index}>{render(item)}</li>
        ))}
      </ul>
    </div>
  );
}

function CandidateCard({ candidate, onScore, scoring }) {
  const scored = candidate.match_score !== null;

  return (
    <li className="card candidate">
      <div className="candidate-head">
        <div>
          <strong>{candidate.filename}</strong>
          <span className="muted"> · candidate {candidate.id}</span>
        </div>
        <ScoreBadge score={candidate.match_score} />
      </div>

      {candidate.justification && (
        <p className="justification">{candidate.justification}</p>
      )}

      {candidate.extracted_skills.length > 0 && (
        <div className="facts">
          <h4>Skills</h4>
          <div className="chips">
            {candidate.extracted_skills.map((skill) => (
              <span className="chip" key={skill}>
                {skill}
              </span>
            ))}
          </div>
        </div>
      )}

      <Facts
        label="Experience"
        items={candidate.extracted_experience}
        render={(role) => (
          <>
            <strong>{role.title}</strong>
            {role.company ? ` · ${role.company}` : ""}
            {role.duration ? ` · ${role.duration}` : ""}
            {role.summary && <div className="muted">{role.summary}</div>}
          </>
        )}
      />

      <Facts
        label="Education"
        items={candidate.extracted_education}
        render={(entry) => (
          <>
            <strong>{entry.degree}</strong>
            {entry.institution ? ` · ${entry.institution}` : ""}
            {entry.year ? ` · ${entry.year}` : ""}
          </>
        )}
      />

      <button type="button" onClick={() => onScore(candidate.id)} disabled={scoring}>
        {scoring ? "Scoring..." : scored ? "Score again" : "Score this resume"}
      </button>
    </li>
  );
}

export default function Shortlist({ candidates, onScore, scoringId }) {
  if (candidates.length === 0) {
    return (
      <section>
        <h2>Shortlist</h2>
        <p className="muted">No resumes uploaded for this job yet.</p>
      </section>
    );
  }

  const unscored = candidates.filter((c) => c.match_score === null).length;

  return (
    <section>
      <h2>Shortlist</h2>
      <p className="muted">
        Ranked by match score, best first.
        {unscored > 0 && ` ${unscored} not scored yet, shown last.`}
      </p>

      <ul className="candidate-list">
        {candidates.map((candidate) => (
          <CandidateCard
            key={candidate.id}
            candidate={candidate}
            onScore={onScore}
            scoring={scoringId === candidate.id}
          />
        ))}
      </ul>
    </section>
  );
}
