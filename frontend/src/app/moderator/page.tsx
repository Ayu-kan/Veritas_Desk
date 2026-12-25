"use client";

import { useEffect, useState } from "react";
import { api, AppealItem, ProofVote, ReportItem } from "@/lib/api";

export default function ModeratorPage() {
  const [reports, setReports] = useState<ReportItem[]>([]);
  const [disputes, setDisputes] = useState<ProofVote[]>([]);
  const [appeals, setAppeals] = useState<AppealItem[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  async function load() {
    try {
      const q = await api.getModeratorQueue();
      setReports(q.reports);
      setDisputes(q.disputes);
      setAppeals(q.appeals);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Moderator access required.");
    }
  }

  useEffect(() => {
    load();
  }, []);

  async function act(targetType: string, targetId: number, action: string, defaultRule: string) {
    const reason = window.prompt(`Written reason (logged publicly under rule ${defaultRule}):`);
    if (!reason || reason.trim().length < 5) return;
    setError(null);
    await api.takeModeratorAction({ target_type: targetType, target_id: targetId, action, rule_slug: defaultRule, reason });
    setNotice("Action recorded in the public moderation log.");
    await load();
  }

  async function resolve(appealId: number, status: "upheld" | "denied") {
    const resp = window.prompt("Moderator response (logged publicly):");
    if (!resp || resp.trim().length < 5) return;
    await api.resolveAppeal(appealId, status, resp);
    setNotice(`Appeal ${status}.`);
    await load();
  }

  return (
    <div style={{ display: "grid", gap: 24 }}>
      <div>
        <h1 className="serif" style={{ margin: "0 0 6px", fontSize: 30 }}>Moderator queue</h1>
        <p className="muted" style={{ margin: 0, fontSize: 15 }}>
          All actions must follow the published rules and are logged publicly.
        </p>
      </div>

      {notice && <div className="info-box">{notice}</div>}
      {error && <div className="error-box">{error}</div>}

      <section className="card" style={{ display: "grid", gap: 10 }}>
        <h2 className="serif" style={{ margin: 0, fontSize: 19 }}>Open reports ({reports.length})</h2>
        {reports.length === 0 ? <p className="muted" style={{ margin: 0, fontSize: 13 }}>Queue clear.</p> : reports.map((r) => (
          <div key={r.id} style={{ borderTop: "1px solid var(--border)", paddingTop: 10, display: "flex", justifyContent: "space-between", gap: 12 }}>
            <div style={{ fontSize: 14 }}>
              <strong>{r.target_type} #{r.target_id}</strong> · <code>{r.rule_slug}</code>
              <div>{r.reason}</div>
            </div>
            <div style={{ display: "flex", gap: 6 }}>
              <button className="btn btn-sm" onClick={() => act("report", r.id, "uphold_report", r.rule_slug)}>Uphold</button>
              <button className="btn btn-sm" onClick={() => act("report", r.id, "dismiss_report", r.rule_slug)}>Dismiss</button>
            </div>
          </div>
        ))}
      </section>

      <section className="card" style={{ display: "grid", gap: 10 }}>
        <h2 className="serif" style={{ margin: 0, fontSize: 19 }}>Open proof disputes ({disputes.length})</h2>
        {disputes.length === 0 ? <p className="muted" style={{ margin: 0, fontSize: 13 }}>No open disputes.</p> : disputes.map((d) => (
          <div key={d.id} style={{ borderTop: "1px solid var(--border)", paddingTop: 10, display: "flex", justifyContent: "space-between", gap: 12 }}>
            <div style={{ fontSize: 14 }}>
              <strong>Paper #{d.paper_id}</strong> disputed by {d.author_name}
              <div>{d.reason}</div>
            </div>
            <button className="btn btn-sm" onClick={() => act("proof_vote", d.id, "resolve_dispute", "mod-invalid-proof")}>Mark resolved</button>
          </div>
        ))}
      </section>

      <section className="card" style={{ display: "grid", gap: 10 }}>
        <h2 className="serif" style={{ margin: 0, fontSize: 19 }}>Open appeals ({appeals.length})</h2>
        {appeals.length === 0 ? <p className="muted" style={{ margin: 0, fontSize: 13 }}>No open appeals.</p> : appeals.map((a) => (
          <div key={a.id} style={{ borderTop: "1px solid var(--border)", paddingTop: 10, display: "flex", justifyContent: "space-between", gap: 12 }}>
            <div style={{ fontSize: 14 }}>
              <strong>Action #{a.action_id}</strong> appealed by {a.author_name}
              <div>{a.reason}</div>
            </div>
            <div style={{ display: "flex", gap: 6 }}>
              <button className="btn btn-sm" onClick={() => resolve(a.id, "upheld")}>Uphold</button>
              <button className="btn btn-sm" onClick={() => resolve(a.id, "denied")}>Deny</button>
            </div>
          </div>
        ))}
      </section>
    </div>
  );
}
