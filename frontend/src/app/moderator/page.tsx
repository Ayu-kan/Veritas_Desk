"use client";

import { useEffect, useState } from "react";
import { AlertInfo, api, AppealItem, ProofVote, ReportItem } from "@/lib/api";

export default function ModeratorPage() {
  const [reports, setReports] = useState<ReportItem[]>([]);
  const [disputes, setDisputes] = useState<ProofVote[]>([]);
  const [appeals, setAppeals] = useState<AppealItem[]>([]);
  const [alertAppeals, setAlertAppeals] = useState<AlertInfo[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  async function load() {
    try {
      const q = await api.getModeratorQueue();
      setReports(q.reports);
      setDisputes(q.disputes);
      setAppeals(q.appeals);
      setAlertAppeals(q.alert_appeals || []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Moderator access (with TOTP 2FA) required.");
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

  async function resolveAlert(alertId: number, decision: "overturned" | "final") {
    const resp = window.prompt("Written decision (logged publicly; must be a different moderator):");
    if (!resp || resp.trim().length < 5) return;
    setError(null);
    try {
      await api.resolveAlertAppeal(alertId, decision, resp);
      setNotice(`Alert appeal marked ${decision}.`);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not resolve alert appeal.");
    }
  }

  return (
    <div style={{ display: "grid", gap: 24 }}>
      <div>
        <h1 className="serif" style={{ margin: "0 0 6px", fontSize: 30 }}>Moderator queue</h1>
        <p className="muted" style={{ margin: 0, fontSize: 15 }}>
          All actions must follow the published rules and are logged publicly. Moderator accounts require TOTP 2FA.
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

      <section className="card" style={{ display: "grid", gap: 10 }}>
        <h2 className="serif" style={{ margin: 0, fontSize: 19 }}>Open alert appeals ({alertAppeals.length})</h2>
        {alertAppeals.length === 0 ? <p className="muted" style={{ margin: 0, fontSize: 13 }}>No open alert appeals.</p> : alertAppeals.map((a) => (
          <div key={a.id} style={{ borderTop: "1px solid var(--border)", paddingTop: 10, display: "flex", justifyContent: "space-between", gap: 12 }}>
            <div style={{ fontSize: 14 }}>
              <strong>Alert #{a.alert_number}</strong> (user #{a.user_id}) — issued by mod #{a.moderator_id}
              <div>{a.appeal_reason || a.reason}</div>
            </div>
            <div style={{ display: "flex", gap: 6 }}>
              <button className="btn btn-sm" onClick={() => resolveAlert(a.id, "overturned")}>Overturn</button>
              <button className="btn btn-sm" onClick={() => resolveAlert(a.id, "final")}>Reject (final)</button>
            </div>
          </div>
        ))}
      </section>
    </div>
  );
}
