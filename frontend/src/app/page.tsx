"use client";

import Link from "next/link";
import { Bookmark, Download, ExternalLink, Search, AlertTriangle } from "lucide-react";
import { useState } from "react";
import { api, Claim, Evidence, formatVerdict, ResearchReport } from "@/lib/api";

const EXAMPLES = [
  "Does coffee consumption improve cardiovascular outcomes?",
  "Do mRNA vaccines alter human DNA?",
  "Solar power cost and payback trends",
  "Does vitamin C prevent the common cold in the general population?",
];

function EvidenceItemCard({ ev }: { ev: Evidence }) {
  return (
    <div
      id={`cite-${ev.id}`}
      style={{
        border: "1px solid var(--border)",
        borderRadius: 6,
        padding: 12,
        background: "#fcfbf8",
        display: "grid",
        gap: 6,
      }}
    >
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8 }}>
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <span className="citation-chip">{ev.citation_label}</span>
          <span style={{ fontSize: 12, color: "var(--muted)" }}>{ev.source.provider}</span>
        </div>
        <span style={{ fontSize: 12, color: "var(--muted)", fontVariantNumeric: "tabular-nums" }}>
          Quality {Math.round(ev.source.quality_score * 100)}%
        </span>
      </div>
      <Link href={`/sources/${ev.source.id}`} style={{ fontWeight: 600, fontSize: 14, color: "var(--ink)" }}>
        {ev.source.title}
      </Link>
      <blockquote style={{ margin: 0, fontSize: 13, color: "#363530", borderLeft: "2px solid var(--border-strong)", paddingLeft: 10 }}>
        &ldquo;{ev.excerpt}&rdquo;
      </blockquote>
      <div className="meta-row" style={{ fontSize: 12 }}>
        <span>{ev.source.published_at || "Date unknown"}</span>
        <a href={ev.source.url} target="_blank" rel="noreferrer" style={{ display: "inline-flex", alignItems: "center", gap: 3 }}>
          Source <ExternalLink size={12} strokeWidth={1.75} />
        </a>
      </div>
    </div>
  );
}

function ClaimCard({ claim, onCommentAdded }: { claim: Claim; onCommentAdded: () => void }) {
  const supporting = claim.evidence_items.filter((e) => e.stance === "SUPPORTS");
  const contradicting = claim.evidence_items.filter((e) => e.stance === "REFUTES");
  const neutral = claim.evidence_items.filter((e) => e.stance === "NOT_ENOUGH_INFO");

  const [body, setBody] = useState("");
  const [url, setUrl] = useState("");
  const [stance, setStance] = useState("NOTE");
  const [submitting, setSubmitting] = useState(false);

  async function submitComment(e: React.FormEvent) {
    e.preventDefault();
    if (!body.trim()) return;
    setSubmitting(true);
    try {
      await api.addComment(claim.id, { body, author_name: "Reader", submitted_url: url || undefined, stance });
      setBody("");
      setUrl("");
      onCommentAdded();
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <section className="card" style={{ display: "grid", gap: 16 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 16 }}>
        <div>
          <h3 className="serif" style={{ margin: "0 0 6px", fontSize: 19, fontWeight: 600 }}>
            {claim.text}
          </h3>
          <p className="muted" style={{ margin: 0, fontSize: 14 }}>
            {claim.rationale}
          </p>
        </div>
        <div style={{ display: "flex", flexDirection: "column", alignItems: "flex-end", gap: 4 }}>
          <span className={`badge badge-${claim.verdict}`}>{formatVerdict(claim.verdict)}</span>
          <span className="muted" style={{ fontSize: 12, fontVariantNumeric: "tabular-nums" }}>
            {Math.round(claim.confidence * 100)}% confidence
          </span>
        </div>
      </div>

      {claim.uncertainty_note && (
        <div className="callout" style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <AlertTriangle size={15} strokeWidth={1.75} />
          <span>{claim.uncertainty_note}</span>
        </div>
      )}

      <div className="grid-2">
        <div style={{ display: "grid", gap: 10, alignContent: "start" }}>
          <div style={{ fontSize: 13, fontWeight: 600, color: "var(--support-fg)" }}>
            Supporting evidence ({supporting.length})
          </div>
          {supporting.length === 0 ? (
            <div className="muted" style={{ fontSize: 13, padding: 12, border: "1px dashed var(--border)", borderRadius: 6 }}>
              No directly supporting sources matched.
            </div>
          ) : (
            supporting.map((ev) => <EvidenceItemCard key={ev.id} ev={ev} />)
          )}
        </div>

        <div style={{ display: "grid", gap: 10, alignContent: "start" }}>
          <div style={{ fontSize: 13, fontWeight: 600, color: "var(--refute-fg)" }}>
            Contradicting evidence ({contradicting.length})
          </div>
          {contradicting.length === 0 ? (
            <div className="muted" style={{ fontSize: 13, padding: 12, border: "1px dashed var(--border)", borderRadius: 6 }}>
              No directly contradicting sources matched.
            </div>
          ) : (
            contradicting.map((ev) => <EvidenceItemCard key={ev.id} ev={ev} />)
          )}
        </div>
      </div>

      {neutral.length > 0 && (
        <div style={{ display: "grid", gap: 8 }}>
          <div className="muted" style={{ fontSize: 13, fontWeight: 600 }}>
            Context & insufficient excerpts ({neutral.length})
          </div>
          <div className="grid-2">
            {neutral.map((ev) => (
              <EvidenceItemCard key={ev.id} ev={ev} />
            ))}
          </div>
        </div>
      )}

      <div style={{ borderTop: "1px solid var(--border)", paddingTop: 14, display: "grid", gap: 10 }}>
        <div style={{ fontSize: 13, fontWeight: 600 }}>Community notes & submitted evidence ({claim.comments.length})</div>
        {claim.comments.map((c) => (
          <div key={c.id} style={{ fontSize: 13, padding: "8px 10px", background: "#f8f7f4", borderRadius: 5 }}>
            <strong>{c.author_name}</strong>{" "}
            <span className="muted">({c.stance})</span>: {c.body}
            {c.submitted_url && (
              <>
                {" "}
                <a href={c.submitted_url} target="_blank" rel="noreferrer">
                  [link]
                </a>
              </>
            )}
          </div>
        ))}
        <form onSubmit={submitComment} style={{ display: "grid", gridTemplateColumns: "1fr 220px 130px auto", gap: 8 }}>
          <input
            className="input"
            placeholder="Add a verification note or caveat"
            value={body}
            onChange={(e) => setBody(e.target.value)}
            required
          />
          <input
            className="input"
            placeholder="Source URL (optional)"
            value={url}
            onChange={(e) => setUrl(e.target.value)}
          />
          <select className="select" value={stance} onChange={(e) => setStance(e.target.value)}>
            <option value="NOTE">Note</option>
            <option value="SUPPORTS">Supports</option>
            <option value="REFUTES">Refutes</option>
          </select>
          <button type="submit" className="btn btn-sm" disabled={submitting}>
            Add
          </button>
        </form>
      </div>
    </section>
  );
}

export default function HomePage() {
  const [query, setQuery] = useState("");
  const [useLive, setUseLive] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [report, setReport] = useState<ResearchReport | null>(null);

  async function runQuery(targetQuery?: string) {
    const q = (targetQuery ?? query).trim();
    if (q.length < 3) return;
    if (targetQuery) setQuery(targetQuery);
    setLoading(true);
    setError(null);
    try {
      const data = await api.runResearch(q, useLive);
      setReport(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not reach backend API.");
    } finally {
      setLoading(false);
    }
  }

  async function refreshReport() {
    if (!report) return;
    const updated = await api.getReport(report.id);
    setReport(updated);
  }

  async function handleSave() {
    if (!report) return;
    const updated = await api.toggleSave(report.id);
    setReport({ ...report, is_saved: updated.is_saved });
  }

  return (
    <div style={{ display: "grid", gap: 28 }}>
      <section style={{ maxWidth: 760 }}>
        <h1 className="serif" style={{ fontSize: 34, lineHeight: 1.2, margin: "0 0 10px", fontWeight: 600, letterSpacing: "-0.02em" }}>
          Verify claims with traceable evidence.
        </h1>
        <p className="muted" style={{ margin: "0 0 20px", fontSize: 16 }}>
          Enter a question or public claim. Veritas Desk retrieves supporting and contradicting sources, flags uncertainty, and links every finding to its original excerpt.
        </p>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            runQuery();
          }}
          style={{ display: "flex", gap: 10 }}
        >
          <input
            className="input"
            style={{ fontSize: 15, padding: "12px 14px" }}
            placeholder="e.g. Does coffee consumption improve cardiovascular outcomes?"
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
              <button key={ex} type="button" className="btn btn-sm" onClick={() => runQuery(ex)} style={{ fontSize: 12 }}>
                {ex}
              </button>
            ))}
          </div>
          <label className="muted" style={{ fontSize: 12, display: "inline-flex", alignItems: "center", gap: 6, cursor: "pointer" }}>
            <input type="checkbox" checked={useLive} onChange={(e) => setUseLive(e.target.checked)} />
            Query live external APIs
          </label>
        </div>
      </section>

      {error && <div className="error-box">{error}</div>}

      {report && (
        <div style={{ display: "grid", gap: 20 }}>
          <section className="card" style={{ display: "grid", gap: 14 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 16, flexWrap: "wrap" }}>
              <div>
                <div className="meta-row" style={{ marginBottom: 6 }}>
                  <span className={`badge badge-${report.overall_verdict}`}>{formatVerdict(report.overall_verdict)}</span>
                  <span style={{ fontVariantNumeric: "tabular-nums" }}>{Math.round(report.confidence * 100)}% confidence</span>
                  <span>{report.latency_ms} ms</span>
                  <span>{report.providers_used.join(", ")}</span>
                </div>
                <h2 className="serif" style={{ margin: 0, fontSize: 22, fontWeight: 600 }}>
                  {report.query}
                </h2>
              </div>

              <div style={{ display: "flex", gap: 8 }}>
                <button className="btn btn-sm" onClick={handleSave}>
                  <Bookmark size={14} strokeWidth={1.75} fill={report.is_saved ? "currentColor" : "none"} />
                  {report.is_saved ? "Saved" : "Save"}
                </button>
                <a className="btn btn-sm" href={api.exportUrl(report.id, "markdown")} target="_blank" rel="noreferrer">
                  <Download size={14} strokeWidth={1.75} />
                  Markdown
                </a>
                <a className="btn btn-sm" href={api.exportUrl(report.id, "json")} target="_blank" rel="noreferrer">
                  JSON
                </a>
              </div>
            </div>

            <p style={{ margin: 0, fontSize: 15 }}>
              {report.summary.split(/(\[\d+\])/).map((part, idx) => {
                if (/^\[\d+\]$/.test(part)) {
                  const firstMatch = report.claims.flatMap((c) => c.evidence_items).find((e) => e.citation_label === part);
                  return firstMatch ? (
                    <a key={idx} href={`#cite-${firstMatch.id}`} className="citation-chip" style={{ margin: "0 2px" }}>
                      {part}
                    </a>
                  ) : (
                    part
                  );
                }
                return <span key={idx}>{part}</span>;
              })}
            </p>

            {report.uncertainty_notes.length > 0 && (
              <div className="callout" style={{ display: "grid", gap: 4 }}>
                <strong>Uncertainty & caveats</strong>
                {report.uncertainty_notes.map((note, i) => (
                  <span key={i}>• {note}</span>
                ))}
              </div>
            )}
          </section>

          {report.claims.map((claim) => (
            <ClaimCard key={claim.id} claim={claim} onCommentAdded={refreshReport} />
          ))}
        </div>
      )}
    </div>
  );
}
