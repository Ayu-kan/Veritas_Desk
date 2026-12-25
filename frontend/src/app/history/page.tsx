"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api, formatVerdict, HistoryItem } from "@/lib/api";

export default function HistoryPage() {
  const [items, setItems] = useState<HistoryItem[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .getHistory()
      .then(setItems)
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load history"));
  }, []);

  return (
    <div style={{ display: "grid", gap: 20 }}>
      <div>
        <h1 className="serif" style={{ margin: "0 0 4px", fontSize: 28 }}>
          Search history
        </h1>
        <p className="muted" style={{ margin: 0, fontSize: 14 }}>
          Recent queries executed against the verification workflow.
        </p>
      </div>

      {error && <div className="error-box">{error}</div>}

      <div className="card" style={{ padding: 0, overflow: "hidden" }}>
        <table className="table">
          <thead>
            <tr>
              <th>Query</th>
              <th>Verdict</th>
              <th>Date</th>
            </tr>
          </thead>
          <tbody>
            {items.length === 0 ? (
              <tr>
                <td colSpan={3} className="muted">
                  No searches recorded yet. Go to <Link href="/">Research</Link> to start.
                </td>
              </tr>
            ) : (
              items.map((item) => (
                <tr key={item.id}>
                  <td>{item.query}</td>
                  <td>
                    <span className={`badge badge-${item.verdict}`}>{formatVerdict(item.verdict)}</span>
                  </td>
                  <td className="muted">{new Date(item.created_at).toLocaleString()}</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
