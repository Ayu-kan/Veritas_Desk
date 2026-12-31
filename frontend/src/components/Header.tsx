"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { BookCheck, ShieldCheck } from "lucide-react";
import { useEffect, useState } from "react";
import { api, User } from "@/lib/api";

export function Header() {
  const pathname = usePathname();
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);

  useEffect(() => {
    api.me().then(setUser).catch(() => setUser(null));
  }, [pathname]);

  async function handleLogout() {
    await api.logout().catch(() => {});
    window.localStorage.removeItem("veritas_token");
    setUser(null);
    router.push("/");
  }

  return (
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
          {user?.email_verified && user?.two_fa_enabled && (
            <Link href="/upload" className={pathname.startsWith("/upload") ? "active" : ""}>
              Upload
            </Link>
          )}
          <Link href="/rules" className={pathname.startsWith("/rules") ? "active" : ""}>
            Rules
          </Link>
          <Link href="/privacy" className={pathname.startsWith("/privacy") ? "active" : ""}>
            Privacy
          </Link>
          <Link href="/moderation-log" className={pathname.startsWith("/moderation-log") ? "active" : ""}>
            Moderation Log
          </Link>
          {(user?.role === "moderator" || user?.role === "admin") && (
            <Link href="/moderator" className={pathname.startsWith("/moderator") ? "active" : ""}>
              Moderator
            </Link>
          )}
          {user ? (
            <>
              <Link href="/account" className={pathname.startsWith("/account") ? "active" : ""} style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
                <ShieldCheck size={14} strokeWidth={1.75} />
                {user.name}{!user.two_fa_enabled ? " (set up 2FA)" : ""}
              </Link>
              <button className="btn btn-sm" onClick={handleLogout}>
                Sign out
              </button>
            </>
          ) : (
            <>
              <Link href="/login" className="btn btn-sm">Sign in</Link>
              <Link href="/signup" className="btn btn-sm btn-primary">Sign up</Link>
            </>
          )}
        </nav>
      </div>
    </header>
  );
}
