import { useRef, useState } from "react";

import Spinner from "./Spinner.jsx";

const MODES = [
  { id: "text", label: "Paste text" },
  { id: "file", label: "Upload file" },
];

export default function JobForm({ onCreate }) {
  const [mode, setMode] = useState("text");
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [file, setFile] = useState(null);
  const [busy, setBusy] = useState(false);
  const fileRef = useRef(null);

  const hasDescription = mode === "file" ? Boolean(file) : Boolean(description.trim());
  const canSubmit = Boolean(title.trim()) && hasDescription && !busy;

  function clearFile() {
    setFile(null);
    // The file input is uncontrolled, so clear it by hand.
    if (fileRef.current) fileRef.current.value = "";
  }

  async function handleSubmit(event) {
    event.preventDefault();
    if (!canSubmit) return;

    setBusy(true);
    try {
      // The server rejects a bad file, so keep the form filled in unless it
      // actually created the job.
      const created = await onCreate(
        title,
        mode === "file" ? { file } : { description }
      );
      if (created) {
        setTitle("");
        setDescription("");
        clearFile();
      }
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

      <div className="field-head">
        <span className="field-label">Description</span>
        <div className="segmented" role="group" aria-label="Description source">
          {MODES.map((option) => (
            <button
              key={option.id}
              type="button"
              className={mode === option.id ? "segment on" : "segment"}
              aria-pressed={mode === option.id}
              onClick={() => setMode(option.id)}
            >
              {option.label}
            </button>
          ))}
        </div>
      </div>

      {mode === "text" ? (
        <textarea
          id="job-description"
          aria-label="Job description"
          rows={6}
          value={description}
          onChange={(e) => setDescription(e.target.value)}
          placeholder="Required skills, responsibilities, years of experience..."
        />
      ) : (
        <>
          <input
            ref={fileRef}
            type="file"
            aria-label="Job description file"
            accept=".pdf,.txt"
            onChange={(e) => setFile(e.target.files[0] ?? null)}
          />
          <p className="muted">
            PDF or plain text, up to 10 MB. The text is read out of the file and
            stored as the description.
          </p>
        </>
      )}

      <button type="submit" disabled={!canSubmit}>
        {busy && <Spinner />}
        {busy ? "Creating..." : "Create job"}
      </button>
    </form>
  );
}
