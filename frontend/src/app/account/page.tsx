"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { AlertInfo, api, SessionInfo, User } from "@/lib/api";

export default function AccountPage() {
  const [user, setUser] = useState<User | null>(null);
  const [sessions, setSessions] = useState<SessionInfo[]>([]);
  const [alerts, setAlerts] = useState<AlertInfo[]>([]);
  const [method, setMethod] = useState<"totp" | "email">("totp");
  const [secret, setSecret] = useState<string | null>(null);
  const [otpauthUri, setOtpauthUri] = useState<string | null>(null);
  const [devEmailCode, setDevEmailCode] = useState<string | null>(null);
  const [code, setCode] = useState("");
  const [recoveryCodes, setRecoveryCodes] = useState<string[] | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const me = await api.me();
      setUser(me);
      api.listSessions().then(setSessions).catch(() => {});
      api.myAlerts().then(setAlerts).catch(() => {});
    } catch {
      setUser(null);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function start2fa() {
    setError(null);
    setMessage(null);
    try {
      const res = await api.setup2fa(method);
      setSecret(res.secret || null);
      setOtpauthUri(res.otpauth_uri || null);
      setDevEmailCode(res.dev_email_code || null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start 2FA setup.");
    }
  }

  async function confirm2fa(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      const res = await api.confirm2fa(method, code);
      setRecoveryCodes(res.recovery_codes);
      setSecret(null);
      setDevEmailCode(null);
      setCode("");
      setMessage("Two-step verification enabled. Save your 10 one-time recovery codes now — they will not be shown again.");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Invalid verification code.");
    }
  }

  async function revoke(id: number) {
    await api.revokeSession(id);
    setSessions((prev) => prev.filter((s) => s.id !== id));
  }

  async function appeal(alertId: number) {
    const reason = window.prompt("Explain why this alert should be reviewed by a different moderator (7-day window):");
    if (!reason || reason.trim().length < 5) return;
    setError(null);
    try {
      await api.appealAlert(alertId, reason);
      setMessage("Appeal submitted for review by a different moderator.");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not submit appeal.");
    }
  }

  async function handleExport() {
    const data = await api.exportData();
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "veritas-my-data.json";
    a.click();
    URL.revokeObjectURL(url);
  }

  async function handleDelete() {
    const pw = window.prompt("Confirm your password to permanently delete your account:");
    if (!pw) return;
    const otp = window.prompt("Enter your current 6-digit 2FA code:");
    if (!otp) return;
    setError(null);
    try {
      await api.deleteAccount(pw, otp);
      window.localStorage.removeItem("veritas_token");
      setUser(null);
      setMessage("Account deleted.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not delete account.");
    }
  }

  if (!user) {
    return (
      <div className="card" style={{ maxWidth: 460, display: "grid", gap: 12 }}>
        <h1 className="serif" style={{ margin: 0, fontSize: 24 }}>Account &amp; Security</h1>
        <p className="muted" style={{ margin: 0 }}>Please <Link href="/login">sign in</Link> to manage two-step verification, devices, alerts, and data export.</p>
      </div>
    );
  }

  return (
    <div style={{ display: "grid", gap: 20, maxWidth: 820 }}>
      <div>
        <h1 className="serif" style={{ margin: "0 0 6px", fontSize: 30 }}>Account &amp; Security</h1>
        <div className="meta-row">
          <span><strong>{user.name}</strong></span>
          <span>Role: {user.role}</span>
          <span>2FA: {user.two_fa_enabled ? `Enabled (${user.two_fa_method})` : "Required — not set up"}</span>
          <span>Alerts: {user.alert_count} / 3</span>
        </div>
      </div>

      {user.posting_frozen && (
        <div className="error-box">
          Posting is frozen while your third alert / appeal is pending review.
        </div>
      )}
      {message && <div className="info-box">{message}</div>}
      {error && <div className="error-box">{error}</div>}

      {recoveryCodes && (
        <section className="callout" style={{ display: "grid", gap: 8 }}>
          <strong>One-time recovery codes (shown ONCE — store safely)</strong>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(2, 1fr)", gap: 6, fontFamily: "monospace", fontSize: 13 }}>
            {recoveryCodes.map((rc) => <div key={rc}>{rc}</div>)}
          </div>
        </section>
      )}

      <section className="card" style={{ display: "grid", gap: 12 }}>
        <h2 className="serif" style={{ margin: 0, fontSize: 20 }}>Two-step verification (required)</h2>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <select className="select" style={{ width: 260 }} value={method} onChange={(e) => setMethod(e.target.value as "totp" | "email")}>
            <option value="totp">Authenticator app (TOTP)</option>
            {user.role === "user" && <option value="email">Emailed 6-digit code (fallback)</option>}
          </select>
          <button className="btn btn-primary" onClick={start2fa}>Start setup</button>
        </div>
        {secret && (
          <div className="info-box" style={{ display: "grid", gap: 6, fontSize: 13 }}>
            <div><strong>Secret key:</strong> <code>{secret}</code></div>
            {otpauthUri && <div style={{ wordBreak: "break-all" }}><strong>URI:</strong> <code>{otpauthUri}</code></div>}
          </div>
        )}
        {devEmailCode && <div className="callout">Development email code: <strong>{devEmailCode}</strong></div>}
        {(secret || devEmailCode) && (
          <form onSubmit={confirm2fa} style={{ display: "flex", gap: 8 }}>
            <input className="input" style={{ maxWidth: 200 }} placeholder="6-digit code" value={code} onChange={(e) => setCode(e.target.value)} required />
            <button type="submit" className="btn btn-primary">Confirm &amp; enable 2FA</button>
          </form>
        )}
      </section>

      <section className="card" style={{ display: "grid", gap: 10 }}>
        <h2 className="serif" style={{ margin: 0, fontSize: 20 }}>Active devices &amp; sessions ({sessions.length})</h2>
        <p className="muted" style={{ margin: 0, fontSize: 13 }}>Sessions expire after 30 minutes of inactivity or 7 days in total.</p>
        {sessions.length === 0 ? <p className="muted" style={{ margin: 0, fontSize: 13 }}>No active sessions listed.</p> : (
          <table className="table">
            <thead>
              <tr>
                <th>Device</th>
                <th>IP</th>
                <th>Last active</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {sessions.map((s) => (
                <tr key={s.id}>
                  <td style={{ fontSize: 13 }}>{s.device_label}</td>
                  <td className="muted" style={{ fontSize: 13 }}>{s.ip_address}</td>
                  <td className="muted" style={{ fontSize: 13 }}>{new Date(s.last_active_at).toLocaleString()}</td>
                  <td><button className="btn btn-sm" onClick={() => revoke(s.id)}>Sign out</button></td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      <section className="card" style={{ display: "grid", gap: 10 }}>
        <h2 className="serif" style={{ margin: 0, fontSize: 20 }}>My alerts &amp; appeals ({alerts.length})</h2>
        {alerts.length === 0 ? <p className="muted" style={{ margin: 0, fontSize: 13 }}>No alerts on your account.</p> : alerts.map((a) => (
          <div key={a.id} style={{ borderTop: "1px solid var(--border)", paddingTop: 10, fontSize: 13, display: "grid", gap: 4 }}>
            <div><strong>Alert #{a.alert_number}</strong> · status: <code>{a.status}</code> · appeal deadline: {new Date(a.appeal_deadline).toLocaleDateString()}</div>
            <div>{a.reason} — <a href={a.evidence_url} target="_blank" rel="noreferrer">Evidence</a></div>
            {a.appeal_response && <div className="muted">Appeal decision: {a.appeal_response}</div>}
            {a.status === "active" && (
              <button className="btn btn-sm" onClick={() => appeal(a.id)} style={{ justifySelf: "start" }}>Appeal (7-day window)</button>
            )}
          </div>
        ))}
      </section>

      <section className="card" style={{ display: "flex", gap: 10, flexWrap: "wrap", alignItems: "center", justifyContent: "space-between" }}>
        <div>
          <strong>Your data &amp; privacy</strong>
          <div className="muted" style={{ fontSize: 13 }}>Download a JSON copy of your submissions, or permanently delete your account.</div>
        </div>
        <div style={{ display: "flex", gap: 8 }}>
          <button className="btn btn-sm" onClick={handleExport}>Download my data</button>
          <button className="btn btn-sm" onClick={handleDelete} style={{ color: "var(--refute-fg)", borderColor: "var(--refute-bd)" }}>Delete account</button>
        </div>
      </section>
    </div>
  );
}
