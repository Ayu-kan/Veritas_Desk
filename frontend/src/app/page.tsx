"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { Search } from "lucide-react";
import { useEffect, useState } from "react";
import { api, formatStatus, PaperSummary } from "@/lib/api";

const EXAMPLES = [
  { label: "By title: Attention Is All You Need", value: "Attention Is All You Need" },
  { label: "By partial name: NumPy array", value: "NumPy array programming" },
  { label: "DOI: 10.1038/s41586-020-2649-2", value: "10.1038/s41586-020-2649-2" },
  { label: "Retracted DOI (Lancet 1998)", value: "10.1016/s0140-6736(97)11096-0" },
];

export default function HomePage() {
  const router = useRouter();
  const [query, setQuery] = useState("");
  const [useLive, setUseLive] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [papers, setPapers] = useState<PaperSummary[]>([]);

  useEffect(() => {
    api.listPapers().then(setPapers).catch(() => {});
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

  return (
    <div style={{ display: "grid", gap: 32 }}>
      <section style={{ maxWidth: 760 }}>
        <h1 className="serif" style={{ fontSize: 34, lineHeight: 1.2, margin: "0 0 10px", fontWeight: 600, letterSpacing: "-0.02em" }}>
          Verify research papers and articles.
        </h1>
        <p className="muted" style={{ margin: "0 0 20px", fontSize: 16 }}>
          Enter a DOI, arXiv ID, paper title (or related name), or a paper/news URL. We verify matching records and show related papers on the same topic.
        </p>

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

        <div className="info-box" style={{ marginTop: 16 }}>
          <strong>Note:</strong> &ldquo;Source verified&rdquo; means the bibliographic record is genuine, not that its findings are scientifically proven. Read our <Link href="/rules">public rules</Link> for how checks and moderation work.
        </div>
      </section>

      {error && <div className="error-box">{error}</div>}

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
                  <td colSpan={4} className="muted">No papers checked yet. Try one of the example identifiers above.</td>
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
    </div>
  );
}
