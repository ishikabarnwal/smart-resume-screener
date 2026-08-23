import { useRef, useState } from "react";

import Spinner from "./Spinner.jsx";

export default function ResumeUpload({ disabled, onUpload }) {
  const inputRef = useRef(null);
  const [file, setFile] = useState(null);
  const [busy, setBusy] = useState(false);

  async function handleSubmit(event) {
    event.preventDefault();
    if (!file || busy) return;

    setBusy(true);
    try {
      await onUpload(file);
      setFile(null);
      // The file input is uncontrolled, so clear it by hand.
      if (inputRef.current) inputRef.current.value = "";
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="card" onSubmit={handleSubmit}>
      <h2>Upload a resume</h2>

      {disabled ? (
        <p className="muted">Select a job first.</p>
      ) : (
        <>
          <input
            ref={inputRef}
            type="file"
            accept=".pdf,.txt"
            onChange={(e) => setFile(e.target.files[0] ?? null)}
          />
          <p className="muted">PDF or plain text, up to 10 MB.</p>
          <button type="submit" disabled={!file || busy}>
            {busy && <Spinner />}
            {busy ? "Uploading..." : "Upload"}
          </button>
        </>
      )}
    </form>
  );
}
