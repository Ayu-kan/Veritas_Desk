"use client";

import { useEffect, useState } from "react";
import { api, RuleVersion } from "@/lib/api";

const SECTION_TITLES: Record<string, string> = {
  verification: "Verification rules",
  ranking: "Ranking & separation rules",
  moderation: "Moderation rules",
  anti_abuse: "Anti-abuse & account rules",
  ai_disclosure: "AI disclosure",
  privacy: "Privacy & data collected",
};

export default function RulesPage() {
  const [versions, setVersions] = useState<RuleVersion[]>([]);
  const [selected, setSelected] = useState<RuleVersion | null>(null);

  useEffect(() => {
    api.listRules().then((rows) => {
      setVersions(rows);
      if (rows.length > 0) setSelected(rows[0]);
    });
  }, []);

  if (!selected) return <p className="muted">Loading published rules...</p>;

  return (
    <div style={{ display: "grid", gap: 24, maxWidth: 820 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 16, flexWrap: "wrap" }}>
        <div>
          <h1 className="serif" style={{ margin: "0 0 6px", fontSize: 30 }}>Public rules &amp; disclosures</h1>
          <p className="muted" style={{ margin: 0, fontSize: 15 }}>
            No hidden rules, secret weighting, or undisclosed promotion. Old rule versions stay visible below.
          </p>
        </div>
        <select
          className="select"
          style={{ width: 220 }}
          value={selected.version}
          onChange={(e) => {
            const found = versions.find((v) => v.version === e.target.value);
            if (found) setSelected(found);
          }}
        >
          {versions.map((v) => (
            <option key={v.id} value={v.version}>
              v{v.version} ({v.published_at})
            </option>
          ))}
        </select>
      </div>

      <div className="info-box">
        <strong>Version {selected.version}</strong> · Published {selected.published_at} — {selected.summary}
      </div>

      {Object.entries(selected.rules).map(([key, items]) => (
        <section key={key} className="card" style={{ display: "grid", gap: 12 }}>
          <h2 className="serif" style={{ margin: 0, fontSize: 20 }}>
            {SECTION_TITLES[key] || key}
          </h2>
          {items.map((item) => (
            <div key={item.slug} style={{ borderTop: "1px solid var(--border)", paddingTop: 10 }}>
              <div style={{ display: "flex", justifyContent: "space-between", gap: 8, marginBottom: 4 }}>
                <strong>{item.title}</strong>
                <code className="muted" style={{ fontSize: 12 }}>{item.slug}</code>
              </div>
              <p style={{ margin: 0, fontSize: 14, color: "#2d2c28" }}>{item.text}</p>
            </div>
          ))}
        </section>
      ))}
    </div>
  );
}
