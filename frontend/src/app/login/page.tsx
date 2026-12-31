"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { api } from "@/lib/api";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [otpCode, setOtpCode] = useState("");
  const [recoveryCode, setRecoveryCode] = useState("");
  const [needs2fa, setNeeds2fa] = useState(false);
  const [devOtp, setDevOtp] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    setError(null);
    setMessage(null);
    try {
      const res = await api.login({
        email,
        password,
        otp_code: otpCode || undefined,
        recovery_code: recoveryCode || undefined,
      });
      if (res.status === "2fa_required") {
        setNeeds2fa(true);
        setMessage(res.message);
        if (res.dev_email_otp) setDevOtp(res.dev_email_otp);
        return;
      }
      if (res.status === "bot_check_required") {
        setError(res.message);
        return;
      }
      if (res.access_token) window.localStorage.setItem("veritas_token", res.access_token);
      if (res.status === "2fa_setup_required") {
        router.push("/account");
        return;
      }
      router.push("/");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sign in failed.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div style={{ maxWidth: 440, display: "grid", gap: 18 }}>
      <div>
        <h1 className="serif" style={{ margin: "0 0 6px", fontSize: 30 }}>Sign in</h1>
        <p className="muted" style={{ margin: 0, fontSize: 14 }}>
          Two-step verification is required for every account.
        </p>
      </div>

      {message && <div className="info-box">{message}</div>}
      {devOtp && <div className="callout">Development email 2FA code: <strong>{devOtp}</strong> (expires in 5 minutes)</div>}
      {error && <div className="error-box">{error}</div>}

      <form onSubmit={handleSubmit} className="card" style={{ display: "grid", gap: 12 }}>
        <label style={{ display: "grid", gap: 4, fontSize: 13 }}>
          <strong>Email</strong>
          <input className="input" type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
        </label>
        <label style={{ display: "grid", gap: 4, fontSize: 13 }}>
          <strong>Password</strong>
          <input className="input" type="password" value={password} onChange={(e) => setPassword(e.target.value)} required />
        </label>

        {needs2fa && (
          <>
            <label style={{ display: "grid", gap: 4, fontSize: 13 }}>
              <strong>6-digit verification code</strong>
              <input className="input" placeholder="123456" value={otpCode} onChange={(e) => setOtpCode(e.target.value)} />
            </label>
            <label style={{ display: "grid", gap: 4, fontSize: 13 }}>
              <span>Or one-time recovery code</span>
              <input className="input" placeholder="AB12-CD34" value={recoveryCode} onChange={(e) => setRecoveryCode(e.target.value)} />
            </label>
          </>
        )}

        <button type="submit" className="btn btn-primary" disabled={loading}>
          {loading ? "Signing in..." : needs2fa ? "Verify & sign in" : "Continue"}
        </button>

        <div style={{ display: "flex", justifyContent: "space-between", fontSize: 13, marginTop: 4 }}>
          <Link href="/reset-password">Forgot password?</Link>
          <Link href="/signup">Create account</Link>
        </div>
      </form>
    </div>
  );
}
