"use client";

import { useEffect, useState } from "react";
import { api, ModerationActionItem } from "@/lib/api";

export default function ModerationLogPage() {
  const [items, setItems] = useState<ModerationActionItem[]>([]);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function load() {
    const data = await api.getModerationLog();
    setItems(data);
  }

  useEffect(() => {
    load().catch((err) => setError(err instanceof Error ? err.message : "Failed to load log"));
  }, []);

  async function handleAppeal(actionId: number) {
    const reason = window.prompt("Why are you appealing this moderator action?");
    if (!reason || reason.trim().length < 5) return;
    setError(null);
    setNotice(null);
    try {
      await api.submitAppeal(actionId, reason);
      setNotice("Appeal submitted and appended to the public log.");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sign in with a verified email to submit an appeal.");
    }
  }

  return (
    <div style={{ display: "grid", gap: 20 }}>
      <div>
        <h1 className="serif" style={{ margin: "0 0 6px", fontSize: 30 }}>Public moderation log</h1>
        <p className="muted" style={{ margin: 0, fontSize: 15 }}>
          Every moderator action is recorded publicly with the published rule cited, the reason given, and any user appeals.
        </p>
      </div>

      {notice && <div className="info-box">{notice}</div>}
      {error && <div className="error-box">{error}</div>}

      <div className="card" style={{ padding: 0, overflow: "hidden" }}>
        <table className="table">
          <thead>
            <tr>
              <th>Date</th>
              <th>Action</th>
              <th>Target</th>
              <th>Rule cited</th>
              <th>Reason &amp; Appeals</th>
              <th>Appeal</th>
            </tr>
          </thead>
          <tbody>
            {items.length === 0 ? (
              <tr>
                <td colSpan={6} className="muted">No moderation actions recorded yet.</td>
              </tr>
            ) : (
              items.map((m) => (
                <tr key={m.id}>
                  <td className="muted" style={{ fontSize: 13 }}>{new Date(m.created_at).toLocaleDateString()}</td>
                  <td style={{ fontWeight: 500 }}>{m.action}</td>
                  <td style={{ fontSize: 13 }}>{m.target_type} #{m.target_id}</td>
                  <td><code style={{ fontSize: 12 }}>{m.rule_slug}</code></td>
                  <td style={{ fontSize: 13 }}>
                    <div>{m.reason}</div>
                    <div className="muted" style={{ fontSize: 12 }}>By {m.moderator_name}</div>
                    {m.appeals.map((a) => (
                      <div key={a.id} style={{ marginTop: 6, paddingLeft: 10, borderLeft: "2px solid var(--border-strong)" }}>
                        <strong>Appeal ({a.status}):</strong> {a.reason}
                        {a.moderator_response && <div className="muted">Response: {a.moderator_response}</div>}
                      </div>
                    ))}
                  </td>
                  <td>
                    <button className="btn btn-sm" onClick={() => handleAppeal(m.id)}>Appeal</button>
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
