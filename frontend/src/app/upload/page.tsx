"use client";

import { useRouter } from "next/navigation";
import { Upload } from "lucide-react";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";

export default function UploadPage() {
  const router = useRouter();
  const [proofUrl, setProofUrl] = useState("");
  const [title, setTitle] = useState("");
  const [authors, setAuthors] = useState("");
  const [year, setYear] = useState("");
  const [venue, setVenue] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [useLive, setUseLive] = useState(true);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.health().then((h) => setUseLive(h.live_providers_enabled)).catch(() => {});
  }, []);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const form = new FormData();
      form.append("proof_url", proofUrl);
      if (title) form.append("title", title);
      if (authors) form.append("authors", authors);
      if (year) form.append("year", year);
      if (venue) form.append("venue", venue);
      form.append("use_live", String(useLive));
      if (file) form.append("file", file);
      const detail = await api.uploadPaper(form);
      router.push(`/papers/${detail.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed. Make sure you are signed in with a verified email.");
      setLoading(false);
    }
  }

  return (
    <div style={{ maxWidth: 680, display: "grid", gap: 20 }}>
      <div>
        <h1 className="serif" style={{ margin: "0 0 6px", fontSize: 30 }}>Upload a paper with proof</h1>
        <p className="muted" style={{ margin: 0, fontSize: 15 }}>
          Every upload must include a source link or identifier others can check. Uploads remain <strong>Unverified</strong> until Step 1 matches a scholarly source.
        </p>
      </div>

      {error && <div className="error-box">{error}</div>}

      <form onSubmit={handleSubmit} className="card" style={{ display: "grid", gap: 14 }}>
        <label style={{ display: "grid", gap: 4, fontSize: 13 }}>
          <strong>Source link or identifier (required)</strong>
          <input
            className="input"
            placeholder="DOI (10.1038/...), arXiv ID (1706.03762), or publisher URL"
            value={proofUrl}
            onChange={(e) => setProofUrl(e.target.value)}
            required
          />
        </label>

        <label style={{ display: "grid", gap: 4, fontSize: 13 }}>
          <strong>PDF file (optional, max 15 MB)</strong>
          <input
            className="input"
            type="file"
            accept="application/pdf"
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
          />
        </label>

        <label style={{ display: "grid", gap: 4, fontSize: 13 }}>
          <span>Title (optional — helps match metadata)</span>
          <input className="input" value={title} onChange={(e) => setTitle(e.target.value)} />
        </label>

        <div className="grid-2">
          <label style={{ display: "grid", gap: 4, fontSize: 13 }}>
            <span>Authors (comma-separated)</span>
            <input className="input" value={authors} onChange={(e) => setAuthors(e.target.value)} />
          </label>
          <label style={{ display: "grid", gap: 4, fontSize: 13 }}>
            <span>Year</span>
            <input className="input" type="number" value={year} onChange={(e) => setYear(e.target.value)} />
          </label>
        </div>

        <label style={{ display: "grid", gap: 4, fontSize: 13 }}>
          <span>Venue / Journal</span>
          <input className="input" value={venue} onChange={(e) => setVenue(e.target.value)} />
        </label>

        <label className="muted" style={{ fontSize: 13, display: "inline-flex", alignItems: "center", gap: 6 }}>
          <input type="checkbox" checked={useLive} onChange={(e) => setUseLive(e.target.checked)} />
          Query live scholarly APIs during upload
        </label>

        <button className="btn btn-primary" type="submit" disabled={loading} style={{ justifySelf: "start" }}>
          <Upload size={15} strokeWidth={1.75} />
          {loading ? "Uploading & checking..." : "Upload & verify"}
        </button>
      </form>
    </div>
  );
}
