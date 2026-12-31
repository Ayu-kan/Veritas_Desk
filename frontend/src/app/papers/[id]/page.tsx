"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { ExternalLink, Flag, RefreshCw } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { api, formatStatus, PaperDetail, RelatedPaper } from "@/lib/api";

export default function PaperDetailPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const [paper, setPaper] = useState<PaperDetail | null>(null);
  const [related, setRelated] = useState<RelatedPaper[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [rechecking, setRechecking] = useState(false);

  // Proof vote form
  const [proofVerdict, setProofVerdict] = useState<"confirm" | "dispute">("confirm");
  const [proofReason, setProofReason] = useState("");
  const [proofEvidenceUrl, setProofEvidenceUrl] = useState("");

  // Review form
  const [topic, setTopic] = useState("");
  const [relevance, setRelevance] = useState<"relevant" | "not_relevant">("relevant");
  const [revReason, setRevReason] = useState("");
  const [citationUrl, setCitationUrl] = useState("");

  // Comment form
  const [commentBody, setCommentBody] = useState("");
  const [replyTo, setReplyTo] = useState<number | null>(null);

  const load = useCallback(async () => {
    if (!params?.id) return;
    try {
      const data = await api.getPaper(params.id);
      setPaper(data);
      api.getRelatedPapers(params.id).then(setRelated).catch(() => {});
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load paper.");
    }
  }, [params?.id]);

  async function verifyRelated(identifier: string) {
    setError(null);
    try {
      const detail = await api.verifyPaper(identifier);
      router.push(`/papers/${detail.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not verify related paper.");
    }
  }

  useEffect(() => {
    load();
  }, [load]);

  async function handleRecheck() {
    if (!paper) return;
    setRechecking(true);
    setError(null);
    try {
      const updated = await api.recheckPaper(paper.id);
      setPaper(updated);
      setNotice("Source checks re-run and last-checked timestamp updated.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Re-check failed.");
    } finally {
      setRechecking(false);
    }
  }

  async function handleProofVote(e: React.FormEvent) {
    e.preventDefault();
    if (!paper) return;
    setError(null);
    setNotice(null);
    try {
      await api.submitProofVote(paper.id, {
        verdict: proofVerdict,
        reason: proofReason,
        evidence_url: proofEvidenceUrl || undefined,
      });
      setProofReason("");
      setProofEvidenceUrl("");
      setNotice("Proof feedback recorded.");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sign in with a verified email to confirm or dispute proof.");
    }
  }

  async function handleReview(e: React.FormEvent) {
    e.preventDefault();
    if (!paper) return;
    setError(null);
    setNotice(null);
    try {
      await api.submitReview(paper.id, {
        topic,
        relevance,
        reason: revReason,
        citation_url: citationUrl || undefined,
      });
      setRevReason("");
      setCitationUrl("");
      setNotice("Review saved. Note that votes never change source status.");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sign in with a verified email to submit a review.");
    }
  }

  async function handleComment(e: React.FormEvent) {
    e.preventDefault();
    if (!paper || !commentBody.trim()) return;
    setError(null);
    setNotice(null);
    try {
      await api.submitComment(paper.id, commentBody, replyTo);
      setCommentBody("");
      setReplyTo(null);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sign in with a verified email to post comments.");
    }
  }

  async function handleReport(targetType: string, targetId: number) {
    const reason = window.prompt("Reason for reporting (must relate to a published rule):");
    if (!reason || reason.trim().length < 5) return;
    setError(null);
    try {
      await api.submitReport({ target_type: targetType, target_id: targetId, rule_slug: "mod-spam-abuse", reason });
      setNotice("Report submitted to the moderator queue.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sign in with a verified email to report misuse.");
    }
  }

  if (!paper && !error) return <p className="muted">Loading paper verification record...</p>;
  if (!paper) return <div className="error-box">{error || "Paper not found."}</div>;

  const src = paper.source_status_block;
  const votes = paper.community_votes_block;
  const disc = paper.discussions_block;
  const topComments = disc.comments.filter((c) => c.parent_id === null);

  return (
    <div style={{ display: "grid", gap: 24 }}>
      <div style={{ fontSize: 13 }}>
        <Link href="/">← Back to Verify</Link>
      </div>

      {notice && <div className="info-box">{notice}</div>}
      {error && <div className="error-box">{error}</div>}

      {/* SECTION 1: SOURCE STATUS (NEVER COMBINED WITH VOTES) */}
      <section className="card" style={{ display: "grid", gap: 16 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 16, flexWrap: "wrap" }}>
          <div>
            <div className="section-label">1. Source status (independent of user votes)</div>
            <h1 className="serif" style={{ margin: "0 0 8px", fontSize: 26, lineHeight: 1.25 }}>
              {src.title}
            </h1>
            <div className="meta-row">
              <span className={`badge badge-${src.source_status}`}>{formatStatus(src.source_status)}</span>
              <span>{src.identifier_type.toUpperCase()}: {src.identifier}</span>
              <span>Last checked: {new Date(src.last_checked_at).toLocaleString()}</span>
            </div>
          </div>
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            <button className="btn btn-sm" onClick={handleRecheck} disabled={rechecking}>
              <RefreshCw size={14} strokeWidth={1.75} />
              {rechecking ? "Checking..." : "Re-check"}
            </button>
            <a className="btn btn-sm" href={src.google_scholar_url} target="_blank" rel="noreferrer">
              Google Scholar <ExternalLink size={13} strokeWidth={1.75} />
            </a>
            {src.exact_google_scholar_url && (
              <a className="btn btn-sm" href={src.exact_google_scholar_url} target="_blank" rel="noreferrer">
                Exact Title on Scholar <ExternalLink size={13} strokeWidth={1.75} />
              </a>
            )}
          </div>
        </div>

        <div className={src.source_status === "retracted" || src.source_status === "not_found" ? "error-box" : "info-box"}>
          <strong>Genuine research paper?</strong> {src.genuineness_verdict || formatStatus(src.source_status)}
        </div>

        <div className="callout">{src.disclaimer}</div>

        {src.abstract && (
          <div style={{ borderLeft: "3px solid var(--accent)", paddingLeft: 14 }}>
            <div style={{ fontSize: 13, fontWeight: 600, marginBottom: 4 }}>What is in this paper (brief summary)</div>
            <p style={{ margin: 0, fontSize: 14, color: "#2d2c28" }}>{src.abstract}</p>
          </div>
        )}

        {src.title_match_note && (
          <div style={{ fontSize: 13, padding: "10px 12px", background: "#f8f7f4", border: "1px solid var(--border)", borderRadius: 6 }}>
            <strong>Title relevance check:</strong> {src.title_match_note}{" "}
            <span className="muted">(Google Scholar has no official API, so automated scraping is not used — click &ldquo;Exact Title on Scholar&rdquo; above to confirm manually.)</span>
          </div>
        )}

        {src.source_status !== "not_found" && src.source_status !== "unverified" ? (
          <div className="grid-2" style={{ fontSize: 14 }}>
            <div style={{ display: "grid", gap: 4 }}>
              <div><strong>Authors:</strong> {src.authors.length ? src.authors.join(", ") : "Unknown"}</div>
              <div><strong>Year / Date:</strong> {src.published_date || src.year || "Unknown"}</div>
              <div><strong>Venue:</strong> {src.venue || "Not reported"}</div>
              <div><strong>Publisher:</strong> {src.publisher || "Not reported"}</div>
            </div>
            <div style={{ display: "grid", gap: 4 }}>
              <div><strong>Cited references:</strong> {src.cited_references_count ?? "Not reported"}</div>
              <div><strong>Proof link:</strong> {src.proof_url ? <a href={src.proof_url} target="_blank" rel="noreferrer">{src.proof_url}</a> : "Direct identifier lookup"}</div>
              {src.pdf_filename && <div><strong>Uploaded PDF:</strong> {src.pdf_filename} (SHA-256: <code>{src.pdf_sha256?.slice(0, 12)}…</code>)</div>}
              <div><strong>Why this status:</strong> {src.source_status_reason}</div>
            </div>
          </div>
        ) : (
          <div style={{ display: "grid", gap: 4, fontSize: 14 }}>
            {src.proof_url && <div><strong>Proof link:</strong> <a href={src.proof_url} target="_blank" rel="noreferrer">{src.proof_url}</a></div>}
            {src.pdf_filename && <div><strong>Uploaded PDF:</strong> {src.pdf_filename} (SHA-256: <code>{src.pdf_sha256?.slice(0, 12)}…</code>)</div>}
            <div><strong>Why this status:</strong> {src.source_status_reason}</div>
          </div>
        )}

        <div>
          <h3 style={{ margin: "0 0 8px", fontSize: 14, fontWeight: 600 }}>Checks run (transparency log)</h3>
          <table className="table">
            <thead>
              <tr>
                <th>Source</th>
                <th>Result</th>
                <th>Matched fields</th>
                <th>Details</th>
                <th>Evidence</th>
              </tr>
            </thead>
            <tbody>
              {src.checks.map((c) => (
                <tr key={c.id}>
                  <td style={{ fontWeight: 500 }}>{c.source_name}</td>
                  <td>
                    <span className={`badge ${c.passed ? "badge-pass" : "badge-fail"}`}>
                      {c.passed ? "Pass" : "Fail"}
                    </span>
                  </td>
                  <td className="muted" style={{ fontSize: 13 }}>{c.matched_fields.join(", ") || "—"}</td>
                  <td style={{ fontSize: 13 }}>{c.details}</td>
                  <td style={{ fontSize: 13 }}>
                    {c.evidence_url ? (
                      <a href={c.evidence_url} target="_blank" rel="noreferrer">Link</a>
                    ) : (
                      <span className="muted">—</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {src.reading_instructions && src.reading_instructions.length > 0 && (
          <div style={{ borderTop: "1px solid var(--border)", paddingTop: 14 }}>
            <h3 style={{ margin: "0 0 8px", fontSize: 14, fontWeight: 600 }}>How to read this document</h3>
            <ul style={{ margin: 0, paddingLeft: 18, display: "grid", gap: 4, fontSize: 14, color: "#2d2c28" }}>
              {src.reading_instructions.map((step, i) => (
                <li key={i} style={{ listStyle: "none", marginLeft: -18 }}>{step}</li>
              ))}
            </ul>
          </div>
        )}
      </section>

      {/* SECTION 2: COMMUNITY RELEVANCE VOTES (SEPARATE BLOCK) */}
      <section className="card" style={{ display: "grid", gap: 12 }}>
        <div>
          <div className="section-label">2. Community relevance votes</div>
          <p className="muted" style={{ margin: 0, fontSize: 13 }}>{votes.disclaimer}</p>
        </div>
        <div style={{ display: "flex", gap: 28, flexWrap: "wrap", fontVariantNumeric: "tabular-nums" }}>
          <div>
            <div style={{ fontSize: 28, fontWeight: 600, color: "var(--support-fg)" }}>{votes.relevant_count}</div>
            <div className="muted" style={{ fontSize: 13 }}>Marked Relevant</div>
          </div>
          <div>
            <div style={{ fontSize: 28, fontWeight: 600, color: "var(--refute-fg)" }}>{votes.not_relevant_count}</div>
            <div className="muted" style={{ fontSize: 13 }}>Marked Not relevant</div>
          </div>
          <div>
            <div style={{ fontSize: 28, fontWeight: 600 }}>{votes.review_count}</div>
            <div className="muted" style={{ fontSize: 13 }}>Written reviews</div>
          </div>
        </div>
      </section>

      {/* SECTION 3: REVIEWS, COMMENTS, AND OPEN DISPUTES */}
      <section className="card" style={{ display: "grid", gap: 24 }}>
        <div className="section-label" style={{ marginBottom: -12 }}>3. Reviews, comments &amp; open disputes</div>

        {/* Proof confirm / dispute */}
        <div style={{ display: "grid", gap: 10 }}>
          <h2 className="serif" style={{ margin: 0, fontSize: 19 }}>
            Proof verification ({disc.proof_confirm_count} confirmed · {disc.proof_dispute_count} disputed · {disc.open_disputes.length} open disputes)
          </h2>
          {disc.proof_votes.map((pv) => (
            <div key={pv.id} style={{ padding: "10px 12px", border: "1px solid var(--border)", borderRadius: 6, fontSize: 13 }}>
              <div style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
                <span>
                  <strong>{pv.author_name}</strong>{" "}
                  <span className={`badge ${pv.verdict === "confirm" ? "badge-pass" : "badge-fail"}`}>{pv.verdict}</span>{" "}
                  <span className="muted">({pv.status})</span>
                </span>
                <button className="btn btn-sm" onClick={() => handleReport("proof_vote", pv.id)} title="Report misuse">
                  <Flag size={12} strokeWidth={1.75} />
                </button>
              </div>
              <p style={{ margin: "6px 0 0" }}>{pv.reason}</p>
              {pv.evidence_url && <a href={pv.evidence_url} target="_blank" rel="noreferrer" style={{ fontSize: 12 }}>Evidence link</a>}
            </div>
          ))}
          <form onSubmit={handleProofVote} style={{ display: "grid", gap: 8, background: "#f8f7f4", padding: 12, borderRadius: 6 }}>
            <div className="grid-2">
              <select className="select" value={proofVerdict} onChange={(e) => setProofVerdict(e.target.value as "confirm" | "dispute")}>
                <option value="confirm">Confirm upload proof is genuine</option>
                <option value="dispute">Dispute upload proof</option>
              </select>
              <input
                className="input"
                placeholder="Supporting evidence URL (optional)"
                value={proofEvidenceUrl}
                onChange={(e) => setProofEvidenceUrl(e.target.value)}
              />
            </div>
            <div style={{ display: "flex", gap: 8 }}>
              <input
                className="input"
                placeholder="Give a clear reason why this proof passes or fails"
                value={proofReason}
                onChange={(e) => setProofReason(e.target.value)}
                required
              />
              <button className="btn btn-sm btn-primary" type="submit" style={{ whiteSpace: "nowrap" }}>Submit</button>
            </div>
          </form>
        </div>

        {/* Reviews */}
        <div style={{ borderTop: "1px solid var(--border)", paddingTop: 18, display: "grid", gap: 10 }}>
          <h2 className="serif" style={{ margin: 0, fontSize: 19 }}>User reviews (one per user per paper)</h2>
          {disc.reviews.filter((r) => !r.is_hidden).length === 0 ? (
            <p className="muted" style={{ margin: 0, fontSize: 13 }}>No reviews yet.</p>
          ) : (
            disc.reviews
              .filter((r) => !r.is_hidden)
              .map((r) => (
                <div key={r.id} style={{ padding: "12px 14px", border: "1px solid var(--border)", borderRadius: 6, display: "grid", gap: 6 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                    <div className="meta-row">
                      <strong style={{ color: "var(--ink)" }}>{r.author_name}</strong>
                      <span className={`badge ${r.relevance === "relevant" ? "badge-pass" : "badge-fail"}`}>
                        {r.relevance === "relevant" ? "Relevant" : "Not relevant"}
                      </span>
                      <span className={`badge badge-${r.label}`}>{formatStatus(r.label)}</span>
                      <span>Topic: {r.topic}</span>
                    </div>
                    <button className="btn btn-sm" onClick={() => handleReport("review", r.id)} title="Report review">
                      <Flag size={12} strokeWidth={1.75} />
                    </button>
                  </div>
                  <p style={{ margin: 0, fontSize: 14 }}>{r.reason}</p>
                  {r.citation_url && (
                    <a href={r.citation_url} target="_blank" rel="noreferrer" style={{ fontSize: 12 }}>
                      Supporting citation →
                    </a>
                  )}
                </div>
              ))
          )}
          <form onSubmit={handleReview} style={{ display: "grid", gap: 8, background: "#f8f7f4", padding: 12, borderRadius: 6 }}>
            <div className="grid-2">
              <input className="input" placeholder="Stated topic (e.g. climate modeling)" value={topic} onChange={(e) => setTopic(e.target.value)} required />
              <select className="select" value={relevance} onChange={(e) => setRelevance(e.target.value as "relevant" | "not_relevant")}>
                <option value="relevant">Relevant for this topic</option>
                <option value="not_relevant">Not relevant for this topic</option>
              </select>
            </div>
            <input className="input" placeholder="Supporting citation URL (leave blank to label as Opinion)" value={citationUrl} onChange={(e) => setCitationUrl(e.target.value)} />
            <div style={{ display: "flex", gap: 8 }}>
              <input className="input" placeholder="Written reason for your relevance vote" value={revReason} onChange={(e) => setRevReason(e.target.value)} required />
              <button className="btn btn-sm btn-primary" type="submit" style={{ whiteSpace: "nowrap" }}>Save review</button>
            </div>
          </form>
        </div>

        {/* Comments & 1-level replies */}
        <div style={{ borderTop: "1px solid var(--border)", paddingTop: 18, display: "grid", gap: 10 }}>
          <h2 className="serif" style={{ margin: 0, fontSize: 19 }}>Comments &amp; replies</h2>
          {topComments.length === 0 ? (
            <p className="muted" style={{ margin: 0, fontSize: 13 }}>No comments yet.</p>
          ) : (
            topComments.map((c) => {
              const replies = disc.comments.filter((r) => r.parent_id === c.id);
              return (
                <div key={c.id} style={{ border: "1px solid var(--border)", borderRadius: 6, padding: "10px 12px", display: "grid", gap: 8 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <div style={{ fontSize: 13 }}>
                      <strong>{c.author_name}</strong>{" "}
                      <span className="muted">{new Date(c.created_at).toLocaleString()}</span>
                    </div>
                    <div style={{ display: "flex", gap: 6 }}>
                      {!c.is_hidden && (
                        <button className="btn btn-sm" onClick={() => setReplyTo(c.id)}>Reply</button>
                      )}
                      <button className="btn btn-sm" onClick={() => handleReport("comment", c.id)} title="Report comment">
                        <Flag size={12} strokeWidth={1.75} />
                      </button>
                    </div>
                  </div>
                  <p style={{ margin: 0, fontSize: 14, color: c.is_hidden ? "var(--muted)" : "var(--ink)", fontStyle: c.is_hidden ? "italic" : "normal" }}>
                    {c.is_hidden ? "[Hidden by moderator — see Moderation Log]" : c.body}
                  </p>
                  {replies.map((rep) => (
                    <div key={rep.id} style={{ marginLeft: 20, paddingLeft: 12, borderLeft: "2px solid var(--border-strong)", fontSize: 13 }}>
                      <strong>{rep.author_name}</strong>:{" "}
                      <span style={{ color: rep.is_hidden ? "var(--muted)" : "var(--ink)", fontStyle: rep.is_hidden ? "italic" : "normal" }}>
                        {rep.is_hidden ? "[Hidden by moderator — see Moderation Log]" : rep.body}
                      </span>
                    </div>
                  ))}
                </div>
              );
            })
          )}
          <form onSubmit={handleComment} style={{ display: "flex", gap: 8, alignItems: "center" }}>
            <input
              className="input"
              placeholder={replyTo ? `Replying to comment #${replyTo}...` : "Add a comment"}
              value={commentBody}
              onChange={(e) => setCommentBody(e.target.value)}
              required
            />
            {replyTo && (
              <button type="button" className="btn btn-sm" onClick={() => setReplyTo(null)}>Cancel</button>
            )}
            <button type="submit" className="btn btn-sm btn-primary">Post</button>
          </form>
        </div>
      </section>

      {/* RELATED PAPERS ON SAME TOPIC */}
      <section className="card" style={{ display: "grid", gap: 12 }}>
        <div>
          <div className="section-label">Related papers on the same topic</div>
          <p className="muted" style={{ margin: 0, fontSize: 13 }}>
            Discovered by topic match from scholarly records so you can cross-check related work.
          </p>
        </div>
        {related.length === 0 ? (
          <p className="muted" style={{ margin: 0, fontSize: 13 }}>No related papers found.</p>
        ) : (
          <div style={{ display: "grid", gap: 10 }}>
            {related.map((item) => (
              <div
                key={item.identifier}
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  gap: 12,
                  padding: "10px 12px",
                  border: "1px solid var(--border)",
                  borderRadius: 6,
                  flexWrap: "wrap",
                }}
              >
                <div style={{ minWidth: 220, flex: 1 }}>
                  <div style={{ fontWeight: 500, fontSize: 14 }}>{item.title}</div>
                  <div className="muted" style={{ fontSize: 12 }}>
                    {item.authors.join(", ") || "Unknown authors"}
                    {item.year ? ` · ${item.year}` : ""}
                    {item.venue ? ` · ${item.venue}` : ""}
                  </div>
                </div>
                <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                  <span className={`badge badge-${item.source_status}`}>{formatStatus(item.source_status)}</span>
                  <button className="btn btn-sm" onClick={() => verifyRelated(item.identifier)}>
                    Verify
                  </button>
                  <a className="btn btn-sm" href={item.url} target="_blank" rel="noreferrer">
                    <ExternalLink size={12} strokeWidth={1.75} />
                  </a>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
