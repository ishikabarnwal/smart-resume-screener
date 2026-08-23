const API_BASE = import.meta.env.VITE_API_URL || "http://localhost:8000";

async function request(path, options = {}) {
  const response = await fetch(`${API_BASE}${path}`, options);

  if (!response.ok) {
    // FastAPI puts the readable reason in `detail`; fall back to the status.
    let detail = `Request failed (${response.status})`;
    try {
      const body = await response.json();
      if (body.detail) {
        detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
      }
    } catch {
      // A non-JSON error body leaves the status-based message in place.
    }
    throw new Error(detail);
  }

  // 204 replies (delete) carry no body to parse.
  if (response.status === 204) return null;

  return response.json();
}

export function listJobs() {
  return request("/jobs");
}

/**
 * Create a job from either pasted text or an uploaded .pdf/.txt.
 *
 * A file goes up as multipart and the server extracts its text; pasted text
 * goes up as JSON. Either way the job is stored with a plain description.
 */
export function createJob(title, { description, file }) {
  if (file) {
    const form = new FormData();
    form.append("title", title);
    form.append("file", file);
    return request("/jobs", { method: "POST", body: form });
  }

  return request("/jobs", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ title, description }),
  });
}

export function deleteJob(jobId) {
  return request(`/jobs/${jobId}`, { method: "DELETE" });
}

export function uploadResume(jobId, file) {
  const form = new FormData();
  form.append("file", file);
  return request(`/jobs/${jobId}/candidates`, { method: "POST", body: form });
}

export function getShortlist(jobId) {
  return request(`/jobs/${jobId}/candidates/shortlist`);
}

export function scoreCandidate(candidateId) {
  return request(`/candidates/${candidateId}/score`, { method: "POST" });
}
