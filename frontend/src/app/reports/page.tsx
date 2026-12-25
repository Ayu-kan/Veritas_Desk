"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api, formatVerdict, ReportSummary } from "@/lib/api";

export default function ReportsPage() {
  const [reports, setReports] = useState<ReportSummary[]>([]);
  const [savedOnly, setSavedOnly] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .listReports(savedOnly)
      .then(setReports)
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load reports"));
  }, [savedOnly]);

  return (
    <div style={{ display: "grid", gap: 20 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <div>
          <h1 className="serif" style={{ margin: "0 0 4px", fontSize: 28 }}>
            Research reports
          </h1>
          <p className="muted" style={{ margin: 0, fontSize: 14 }}>
            Saved and recent verification runs.
          </p>
        </div>
        <div style={{ display: "flex", gap: 8 }}>
          <button className={`btn btn-sm ${!savedOnly ? "btn-primary" : ""}`} onClick={() => setSavedOnly(false)}>
            All
          </button>
          <button className={`btn btn-sm ${savedOnly ? "btn-primary" : ""}`} onClick={() => setSavedOnly(true)}>
            Saved only
          </button>
        </div>
      </div>

      {error && <div className="error-box">{error}</div>}

      <div className="card" style={{ padding: 0, overflow: "hidden" }}>
        <table className="table">
          <thead>
            <tr>
              <th>Query</th>
              <th>Verdict</th>
              <th>Confidence</th>
              <th>Latency</th>
              <th>Saved</th>
              <th>Export</th>
            </tr>
          </thead>
          <tbody>
            {reports.length === 0 ? (
              <tr>
                <td colSpan={6} className="muted">
                  No reports yet. Run a check on the <Link href="/">Research</Link> page.
                </td>
              </tr>
            ) : (
              reports.map((r) => (
                <tr key={r.id}>
                  <td style={{ fontWeight: 500 }}>{r.query}</td>
                  <td>
                    <span className={`badge badge-${r.overall_verdict}`}>{formatVerdict(r.overall_verdict)}</span>
                  </td>
                  <td style={{ fontVariantNumeric: "tabular-nums" }}>{Math.round(r.confidence * 100)}%</td>
                  <td className="muted" style={{ fontVariantNumeric: "tabular-nums" }}>
                    {r.latency_ms} ms
                  </td>
                  <td>{r.is_saved ? "Yes" : "No"}</td>
                  <td>
                    <a href={api.exportUrl(r.id, "markdown")} target="_blank" rel="noreferrer">
                      Markdown
                    </a>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
