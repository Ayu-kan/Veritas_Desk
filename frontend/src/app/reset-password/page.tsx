"use client";

import Link from "next/link";
import { useState } from "react";
import { api } from "@/lib/api";

export default function ResetPasswordPage() {
  const [email, setEmail] = useState("");
  const [token, setToken] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function requestReset(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setMessage(null);
    try {
      const res = await api.forgotPassword(email);
      setMessage(res.message);
      if (res.dev_reset_token) setToken(res.dev_reset_token);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not request reset.");
    }
  }

  async function confirmReset(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setMessage(null);
    try {
      const res = await api.resetPassword(token, newPassword);
      setMessage(res.message);
      setNewPassword("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not reset password.");
    }
  }

  return (
    <div style={{ maxWidth: 480, display: "grid", gap: 20 }}>
      <div>
        <h1 className="serif" style={{ margin: "0 0 6px", fontSize: 30 }}>Reset password</h1>
        <p className="muted" style={{ margin: 0, fontSize: 14 }}>
          Reset links are single use, expire in 15 minutes, sign out all devices, and do not bypass two-step verification.
        </p>
      </div>

      {message && <div className="info-box">{message}</div>}
      {error && <div className="error-box">{error}</div>}

      <form onSubmit={requestReset} className="card" style={{ display: "grid", gap: 12 }}>
        <h2 className="serif" style={{ margin: 0, fontSize: 18 }}>1. Request reset link</h2>
        <input className="input" type="email" placeholder="Your email address" value={email} onChange={(e) => setEmail(e.target.value)} required />
        <button type="submit" className="btn btn-primary">Send reset link</button>
      </form>

      <form onSubmit={confirmReset} className="card" style={{ display: "grid", gap: 12 }}>
        <h2 className="serif" style={{ margin: 0, fontSize: 18 }}>2. Set new password</h2>
        <input className="input" placeholder="Single-use reset token" value={token} onChange={(e) => setToken(e.target.value)} required />
        <input className="input" type="password" minLength={12} maxLength={128} placeholder="New password (12+ characters)" value={newPassword} onChange={(e) => setNewPassword(e.target.value)} required />
        <button type="submit" className="btn btn-primary">Update password</button>
        <Link href="/login" style={{ fontSize: 13 }}>Back to sign in</Link>
      </form>
    </div>
  );
}
