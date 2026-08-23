import { useState } from "react";

import Spinner from "./Spinner.jsx";

export default function JobForm({ onCreate }) {
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [busy, setBusy] = useState(false);

  const canSubmit = title.trim() && description.trim() && !busy;

  async function handleSubmit(event) {
    event.preventDefault();
    if (!canSubmit) return;

    setBusy(true);
    try {
      await onCreate(title, description);
      setTitle("");
      setDescription("");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="card" onSubmit={handleSubmit}>
      <h2>New job</h2>

      <label htmlFor="job-title">Title</label>
      <input
        id="job-title"
        value={title}
        onChange={(e) => setTitle(e.target.value)}
        placeholder="Senior Backend Engineer"
      />

      <label htmlFor="job-description">Description</label>
      <textarea
        id="job-description"
        rows={6}
        value={description}
        onChange={(e) => setDescription(e.target.value)}
        placeholder="Required skills, responsibilities, years of experience..."
      />

      <button type="submit" disabled={!canSubmit}>
        {busy && <Spinner />}
        {busy ? "Creating..." : "Create job"}
      </button>
    </form>
  );
}
