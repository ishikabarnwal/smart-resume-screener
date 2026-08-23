import { useState } from "react";

import Spinner, { Loading } from "./Spinner.jsx";

const SCORE_FLOORS = [2, 4, 6, 8];

function ScoreBadge({ score }) {
  if (score === null || score === undefined) {
    return <span className="score unscored">not scored</span>;
  }

  const band = score >= 7 ? "high" : score >= 4 ? "mid" : "low";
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
        <div className="candidate-name">
          <strong>{candidate.filename}</strong>
          <span className="muted">candidate {candidate.id}</span>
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

      <div className="candidate-action">
        <button type="button" onClick={() => onScore(candidate.id)} disabled={scoring}>
          {scoring && <Spinner />}
          {scoring ? "Scoring..." : scored ? "Score again" : "Score this resume"}
        </button>
      </div>
    </li>
  );
}

export default function Shortlist({ candidates, loading, onScore, scoringId }) {
  const [query, setQuery] = useState("");
  const [minScore, setMinScore] = useState("");

  if (loading && candidates.length === 0) {
    return (
      <section>
        <h2>Shortlist</h2>
        <Loading label="Loading shortlist..." />
      </section>
    );
  }

  if (candidates.length === 0) {
    return (
      <section>
        <h2>Shortlist</h2>
        <div className="empty">
          <strong>No candidates yet</strong>
          <span>Upload a resume to screen it against this job.</span>
        </div>
      </section>
    );
  }

  // Plain array filtering: filename substring, and a floor on the match score.
  // A score floor also hides candidates that have not been scored at all.
  const needle = query.trim().toLowerCase();
  const floor = minScore === "" ? null : Number(minScore);
  const visible = candidates.filter((candidate) => {
    if (needle && !candidate.filename.toLowerCase().includes(needle)) return false;
    if (floor !== null) {
      if (candidate.match_score === null) return false;
      if (candidate.match_score < floor) return false;
    }
    return true;
  });

  const filtered = visible.length !== candidates.length;
  const unscored = candidates.filter((c) => c.match_score === null).length;

  return (
    <section>
      <div className="shortlist-head">
        <h2>Shortlist</h2>
        {loading && (
          <p className="muted" role="status">
            <Spinner /> Refreshing...
          </p>
        )}
      </div>

      <p className="muted shortlist-note">
        Ranked by match score, best first.
        {unscored > 0 && ` ${unscored} not scored yet, shown last.`}
      </p>

      <div className="filters">
        <div className="field grow">
          <label htmlFor="filter-name">Filename</label>
          <input
            id="filter-name"
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search resumes..."
          />
        </div>

        <div className="field">
          <label htmlFor="filter-score">Min score</label>
          <select
            id="filter-score"
            value={minScore}
            onChange={(e) => setMinScore(e.target.value)}
          >
            <option value="">Any</option>
            {SCORE_FLOORS.map((floorOption) => (
              <option key={floorOption} value={floorOption}>
                {floorOption}+
              </option>
            ))}
          </select>
        </div>

        <button
          type="button"
          onClick={() => {
            setQuery("");
            setMinScore("");
          }}
          disabled={query === "" && minScore === ""}
        >
          Clear
        </button>
      </div>

      {filtered && (
        <p className="muted filter-count">
          Showing {visible.length} of {candidates.length} candidates.
        </p>
      )}

      {visible.length === 0 ? (
        <div className="empty spaced">
          <strong>No matches</strong>
          <span>No candidate matches this filter. Try widening it.</span>
        </div>
      ) : (
        <ul className="candidate-list">
          {visible.map((candidate) => (
            <CandidateCard
              key={candidate.id}
              candidate={candidate}
              onScore={onScore}
              scoring={scoringId === candidate.id}
            />
          ))}
        </ul>
      )}
    </section>
  );
}
