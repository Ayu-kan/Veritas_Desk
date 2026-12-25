"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Scale, User as UserIcon } from "lucide-react";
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
      const res =
        mode === "login"
          ? await api.login(email, password)
          : await api.register(email, name, password);
      window.localStorage.setItem("veritas_token", res.access_token);
      setUser(res.user);
      setOpen(false);
      setPassword("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    }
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
            <Scale size={19} strokeWidth={1.75} />
            <span>Veritas Desk</span>
          </Link>
          <nav className="nav">
            <Link href="/" className={pathname === "/" ? "active" : ""}>
              Research
            </Link>
            <Link href="/reports" className={pathname.startsWith("/reports") ? "active" : ""}>
              Reports
            </Link>
            <Link href="/history" className={pathname.startsWith("/history") ? "active" : ""}>
              History
            </Link>
            {user ? (
              <button className="btn btn-sm" onClick={logout} title={user.email}>
                <UserIcon size={14} strokeWidth={1.75} />
                {user.name} (Sign out)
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
            <h2 className="serif" style={{ marginTop: 0, marginBottom: 4 }}>
              {mode === "login" ? "Sign in" : "Create account"}
            </h2>
            <p className="muted" style={{ marginTop: 0, fontSize: 13 }}>
              Optional account to attribute saved reports and evidence notes.
            </p>
            <form onSubmit={submitAuth} style={{ display: "grid", gap: 12 }}>
              {mode === "register" && (
                <input
                  className="input"
                  placeholder="Full name"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  required
                />
              )}
              <input
                className="input"
                type="email"
                placeholder="Email address"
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
          </div>
        </div>
      )}
    </>
  );
}
