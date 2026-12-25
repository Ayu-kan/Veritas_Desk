"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { BookCheck, User as UserIcon } from "lucide-react";
import { useEffect, useState } from "react";
import { api, User } from "@/lib/api";

export function Header() {
  const pathname = usePathname();
  const [user, setUser] = useState<User | null>(null);
  const [open, setOpen] = useState(false);
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [devVerifyToken, setDevVerifyToken] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const token = window.localStorage.getItem("veritas_token");
    if (!token) return;
    api.me().then(setUser).catch(() => window.localStorage.removeItem("veritas_token"));
  }, []);

  async function submitAuth(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      if (mode === "login") {
        const res = await api.login(email, password);
        window.localStorage.setItem("veritas_token", res.access_token);
        setUser(res.user);
        setOpen(false);
        setPassword("");
      } else {
        const res = await api.register(email, name, password);
        window.localStorage.setItem("veritas_token", res.access_token);
        setUser(res.user);
        if (res.dev_verification_token) {
          setDevVerifyToken(res.dev_verification_token);
        } else {
          setOpen(false);
        }
        setPassword("");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    }
  }

  async function completeDevVerification() {
    if (!devVerifyToken) return;
    const updated = await api.verifyEmail(devVerifyToken);
    setUser(updated);
    setDevVerifyToken(null);
    setOpen(false);
  }

  function logout() {
    window.localStorage.removeItem("veritas_token");
    setUser(null);
  }

  return (
    <>
      <header className="header">
        <div className="container header-inner">
          <Link href="/" className="brand">
            <BookCheck size={19} strokeWidth={1.75} />
            <span>Veritas Papers</span>
          </Link>
          <nav className="nav">
            <Link href="/" className={pathname === "/" ? "active" : ""}>
              Verify
            </Link>
            <Link href="/upload" className={pathname.startsWith("/upload") ? "active" : ""}>
              Upload
            </Link>
            <Link href="/rules" className={pathname.startsWith("/rules") ? "active" : ""}>
              Rules
            </Link>
            <Link href="/moderation-log" className={pathname.startsWith("/moderation-log") ? "active" : ""}>
              Moderation Log
            </Link>
            {user?.role === "moderator" && (
              <Link href="/moderator" className={pathname.startsWith("/moderator") ? "active" : ""}>
                Moderator
              </Link>
            )}
            {user ? (
              <button className="btn btn-sm" onClick={logout}>
                <UserIcon size={14} strokeWidth={1.75} />
                {user.name}{!user.email_verified ? " (unverified)" : ""} · Sign out
              </button>
            ) : (
              <button className="btn btn-sm" onClick={() => setOpen(true)}>
                Sign in
              </button>
            )}
          </nav>
        </div>
      </header>

      {open && (
        <div className="modal-backdrop" onClick={() => setOpen(false)}>
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            {devVerifyToken ? (
              <div style={{ display: "grid", gap: 12 }}>
                <h2 className="serif" style={{ margin: 0 }}>Verify your email</h2>
                <p className="muted" style={{ margin: 0, fontSize: 13 }}>
                  Email verification is required before uploading, reviewing, commenting, or disputing proof. In local development, click below to confirm your token:
                </p>
                <button className="btn btn-primary" onClick={completeDevVerification}>
                  Verify email now
                </button>
                <button className="btn btn-sm" onClick={() => { setDevVerifyToken(null); setOpen(false); }}>
                  Skip for now
                </button>
              </div>
            ) : (
              <>
                <h2 className="serif" style={{ marginTop: 0, marginBottom: 4 }}>
                  {mode === "login" ? "Sign in" : "Create account"}
                </h2>
                <p className="muted" style={{ marginTop: 0, fontSize: 13 }}>
                  Your email address is never published. See <Link href="/rules" onClick={() => setOpen(false)}>Rules & Privacy</Link>.
                </p>
                <form onSubmit={submitAuth} style={{ display: "grid", gap: 12 }}>
                  {mode === "register" && (
                    <input
                      className="input"
                      placeholder="Display name"
                      value={name}
                      onChange={(e) => setName(e.target.value)}
                      required
                    />
                  )}
                  <input
                    className="input"
                    type="email"
                    placeholder="Email address (kept private)"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    required
                  />
                  <input
                    className="input"
                    type="password"
                    placeholder="Password (min 8 characters)"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    minLength={8}
                    required
                  />
                  {error && <div className="error-box">{error}</div>}
                  <button type="submit" className="btn btn-primary">
                    {mode === "login" ? "Sign in" : "Register"}
                  </button>
                </form>
                <div style={{ marginTop: 14, display: "flex", justifyContent: "space-between", fontSize: 13 }}>
                  <button
                    type="button"
                    onClick={() => setMode(mode === "login" ? "register" : "login")}
                    style={{ background: "none", border: "none", color: "var(--accent)", cursor: "pointer", padding: 0 }}
                  >
                    {mode === "login" ? "Need an account? Register" : "Already have an account? Sign in"}
                  </button>
                  <button
                    type="button"
                    onClick={() => setOpen(false)}
                    style={{ background: "none", border: "none", color: "var(--muted)", cursor: "pointer", padding: 0 }}
                  >
                    Close
                  </button>
                </div>
              </>
            )}
          </div>
        </div>
      )}
    </>
  );
}
