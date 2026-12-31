"use client";

import Link from "next/link";
import { useState } from "react";
import { api } from "@/lib/api";

export default function SignupPage() {
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [accepted, setAccepted] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [devToken, setDevToken] = useState<string | null>(null);
  const [verified, setVerified] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    setError(null);
    setMessage(null);
    try {
      const res = await api.register(email, name, password, accepted);
      setMessage(res.message);
      if (res.dev_verification_token) setDevToken(res.dev_verification_token);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not register.");
    } finally {
      setLoading(false);
    }
  }

  async function verifyDevEmail() {
    if (!devToken) return;
    setError(null);
    try {
      await api.verifyEmail(devToken);
      setVerified(true);
      setDevToken(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Verification failed.");
    }
  }

  return (
    <div style={{ maxWidth: 460, display: "grid", gap: 18 }}>
      <div>
        <h1 className="serif" style={{ margin: "0 0 6px", fontSize: 30 }}>Create account</h1>
        <p className="muted" style={{ margin: 0, fontSize: 14 }}>
          One account per person. Use a passphrase of at least 12 characters (spaces allowed, no forced symbols). Disposable emails are refused.
        </p>
      </div>

      {message && <div className="info-box">{message}</div>}
      {devToken && !verified && (
        <div className="callout" style={{ display: "grid", gap: 8 }}>
          <span>Development mode: single-use verification link issued (30-minute expiry).</span>
          <button type="button" className="btn btn-sm btn-primary" onClick={verifyDevEmail} style={{ justifySelf: "start" }}>
            Verify email now
          </button>
        </div>
      )}
      {verified && (
        <div className="info-box">
          Email verified. <Link href="/login"><strong>Sign in</strong></Link> to complete mandatory two-step verification setup.
        </div>
      )}
      {error && <div className="error-box">{error}</div>}

      <form onSubmit={handleSubmit} className="card" style={{ display: "grid", gap: 12 }}>
        <label style={{ display: "grid", gap: 4, fontSize: 13 }}>
          <strong>Full name</strong>
          <input className="input" value={name} onChange={(e) => setName(e.target.value)} required />
        </label>
        <label style={{ display: "grid", gap: 4, fontSize: 13 }}>
          <strong>Email (never published)</strong>
          <input className="input" type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
        </label>
        <label style={{ display: "grid", gap: 4, fontSize: 13 }}>
          <strong>Password (12+ characters, 64+ allowed)</strong>
          <input className="input" type="password" minLength={12} maxLength={128} value={password} onChange={(e) => setPassword(e.target.value)} required />
        </label>
        <label style={{ display: "flex", alignItems: "flex-start", gap: 8, fontSize: 13 }}>
          <input type="checkbox" checked={accepted} onChange={(e) => setAccepted(e.target.checked)} required />
          <span>
            I accept the <Link href="/rules">published rules</Link> and <Link href="/privacy">privacy notice</Link>.
          </span>
        </label>
        <button type="submit" className="btn btn-primary" disabled={loading}>
          {loading ? "Submitting..." : "Sign up"}
        </button>
        <div style={{ fontSize: 13 }}>
          Already have an account? <Link href="/login">Sign in</Link>
        </div>
      </form>
    </div>
  );
}
