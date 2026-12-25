"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowLeft, ExternalLink } from "lucide-react";
import { useEffect, useState } from "react";
import { api, Source } from "@/lib/api";

export default function SourceDetailPage() {
  const params = useParams<{ id: string }>();
  const [source, setSource] = useState<Source | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!params?.id) return;
    api
      .getSource(params.id)
      .then(setSource)
      .catch((err) => setError(err instanceof Error ? err.message : "Source not found"));
  }, [params?.id]);

  if (error) return <div className="error-box">{error}</div>;
  if (!source) return <p className="muted">Loading source...</p>;

  return (
    <div style={{ display: "grid", gap: 20, maxWidth: 820 }}>
      <Link href="/" style={{ display: "inline-flex", alignItems: "center", gap: 6, fontSize: 14 }}>
        <ArrowLeft size={15} strokeWidth={1.75} />
        Back to research
      </Link>

      <article className="card" style={{ display: "grid", gap: 16 }}>
        <div className="meta-row">
          <span className="badge badge-NOT_ENOUGH_INFO">{source.provider}</span>
          <span>{source.source_type}</span>
          <span>{source.domain}</span>
          <span>{source.published_at || "Date unknown"}</span>
        </div>

        <h1 className="serif" style={{ margin: 0, fontSize: 28, lineHeight: 1.25 }}>
          {source.title}
        </h1>

        {source.authors.length > 0 && (
          <div className="muted" style={{ fontSize: 14 }}>
            Authors: {source.authors.join(", ")}
          </div>
        )}

        <div style={{ borderTop: "1px solid var(--border)", paddingTop: 14 }}>
          <div style={{ fontSize: 13, fontWeight: 600, marginBottom: 6 }}>Extracted content</div>
          <p style={{ margin: 0 }}>{source.content}</p>
        </div>

        <div style={{ borderTop: "1px solid var(--border)", paddingTop: 14 }}>
          <div style={{ fontSize: 13, fontWeight: 600, marginBottom: 6 }}>
            Source quality assessment ({Math.round(source.quality_score * 100)}%)
          </div>
          <ul style={{ margin: 0, paddingLeft: 18, fontSize: 14, color: "var(--muted)" }}>
            {source.quality_reasons.map((r, i) => (
              <li key={i}>{r}</li>
            ))}
          </ul>
        </div>

        <a href={source.url} target="_blank" rel="noreferrer" className="btn btn-primary" style={{ justifySelf: "start" }}>
          Open original source <ExternalLink size={14} strokeWidth={1.75} />
        </a>
      </article>
    </div>
  );
}
