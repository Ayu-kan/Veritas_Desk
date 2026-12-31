"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { Search } from "lucide-react";
import { useEffect, useState } from "react";
import { api, formatStatus, PaperSummary, User } from "@/lib/api";

const EXAMPLES = [
  { label: "By title: Attention Is All You Need", value: "Attention Is All You Need" },
  { label: "By partial name: NumPy array", value: "NumPy array programming" },
  { label: "DOI: 10.1038/s41586-020-2649-2", value: "10.1038/s41586-020-2649-2" },
  { label: "Retracted DOI (Lancet 1998)", value: "10.1016/s0140-6736(97)11096-0" },
];

export default function HomePage() {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [checkedAuth, setCheckedAuth] = useState(false);
  const [query, setQuery] = useState("");
  const [useLive, setUseLive] = useState(true);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [papers, setPapers] = useState<PaperSummary[]>([]);

  useEffect(() => {
    api.health().then((h) => setUseLive(h.live_providers_enabled)).catch(() => {});
    api
      .me()
      .then((me) => {
        setUser(me);
        if (me.email_verified && me.two_fa_enabled) {
          api.listPapers().then(setPapers).catch(() => {});
        }
      })
      .catch(() => setUser(null))
      .finally(() => setCheckedAuth(true));
  }, []);

  async function runVerify(target?: string) {
    const q = (target ?? query).trim();
    if (q.length < 3) return;
    setLoading(true);
    setError(null);
    try {
      const detail = await api.verifyPaper(q, useLive);
      router.push(`/papers/${detail.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not verify paper.");
      setLoading(false);
    }
  }

  const canUseApp = Boolean(user?.email_verified && user?.two_fa_enabled && !user?.suspended_permanently);

  return (
    <div style={{ display: "grid", gap: 32 }}>
      <section style={{ maxWidth: 760 }}>
        <h1 className="serif" style={{ fontSize: 34, lineHeight: 1.2, margin: "0 0 10px", fontWeight: 600, letterSpacing: "-0.02em" }}>
          Verify research papers and articles.
        </h1>
        <p className="muted" style={{ margin: "0 0 20px", fontSize: 16 }}>
          Check DOIs, arXiv IDs, paper titles, or article URLs against scholarly sources. Source status and community opinion are always shown separately.
        </p>

        {!checkedAuth ? (
          <p className="muted">Loading...</p>
        ) : !canUseApp ? (
          <div className="card" style={{ display: "grid", gap: 12 }}>
            <div style={{ fontSize: 14 }}>
              {user && !user.two_fa_enabled ? (
                <>
                  <strong>Two-step verification required.</strong> Complete setup on your <Link href="/account">Account &amp; Security</Link> page to verify papers and participate.
                </>
              ) : (
                <>
                  <strong>Registered access only.</strong> Only email-verified users with two-step verification enabled can use the verification tools. Visitors may review the{" "}
                  <Link href="/rules">Rules</Link> and <Link href="/privacy">Privacy notice</Link>.
                </>
              )}
            </div>
            <div style={{ display: "flex", gap: 8 }}>
              {user ? (
                <Link href="/account" className="btn btn-primary btn-sm">Set up 2FA</Link>
              ) : (
                <>
                  <Link href="/signup" className="btn btn-primary btn-sm">Create account</Link>
                  <Link href="/login" className="btn btn-sm">Sign in</Link>
                </>
              )}
            </div>
          </div>
        ) : (
          <>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                runVerify();
              }}
              style={{ display: "flex", gap: 10 }}
            >
              <input
                className="input"
                style={{ fontSize: 15, padding: "12px 14px" }}
                placeholder="Paper title, related keywords, DOI, arXiv ID, or paper/news URL"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                required
              />
              <button type="submit" className="btn btn-primary" disabled={loading} style={{ padding: "0 20px", whiteSpace: "nowrap" }}>
                <Search size={16} strokeWidth={1.75} />
                {loading ? "Checking..." : "Verify"}
              </button>
            </form>

            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: 12, marginTop: 12 }}>
              <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
                {EXAMPLES.map((ex) => (
                  <button key={ex.value} type="button" className="btn btn-sm" onClick={() => runVerify(ex.value)} style={{ fontSize: 12 }}>
                    {ex.label}
                  </button>
                ))}
              </div>
              <label className="muted" style={{ fontSize: 12, display: "inline-flex", alignItems: "center", gap: 6, cursor: "pointer" }}>
                <input type="checkbox" checked={useLive} onChange={(e) => setUseLive(e.target.checked)} />
                Query live scholarly APIs
              </label>
            </div>
          </>
        )}

        <div className="info-box" style={{ marginTop: 16 }}>
          <strong>Note:</strong> &ldquo;Source verified&rdquo; means the bibliographic record is genuine, not that its findings are scientifically proven. Read our <Link href="/rules">public rules</Link>.
        </div>
      </section>

      {error && <div className="error-box">{error}</div>}

      {canUseApp && (
        <section style={{ display: "grid", gap: 12 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline" }}>
            <h2 className="serif" style={{ margin: 0, fontSize: 21 }}>Recently checked papers</h2>
            <Link href="/upload" style={{ fontSize: 13 }}>Upload PDF with proof →</Link>
          </div>
          <div className="card" style={{ padding: 0, overflow: "hidden" }}>
            <table className="table">
              <thead>
                <tr>
                  <th>Paper</th>
                  <th>Source status</th>
                  <th>Community relevance</th>
                  <th>Last checked</th>
                </tr>
              </thead>
              <tbody>
                {papers.length === 0 ? (
                  <tr>
                    <td colSpan={4} className="muted">No papers checked yet.</td>
                  </tr>
                ) : (
                  papers.map((p) => (
                    <tr key={p.id}>
                      <td>
                        <Link href={`/papers/${p.id}`} style={{ fontWeight: 500, color: "var(--ink)" }}>
                          {p.title}
                        </Link>
                        <div className="muted" style={{ fontSize: 12 }}>{p.identifier}</div>
                      </td>
                      <td>
                        <span className={`badge badge-${p.source_status}`}>{formatStatus(p.source_status)}</span>
                      </td>
                      <td className="muted" style={{ fontSize: 13, fontVariantNumeric: "tabular-nums" }}>
                        {p.relevant_count} relevant · {p.not_relevant_count} not · {p.review_count} reviews
                      </td>
                      <td className="muted" style={{ fontSize: 13 }}>
                        {new Date(p.last_checked_at).toLocaleDateString()}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </div>
  );
}
