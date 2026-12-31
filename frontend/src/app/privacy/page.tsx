import Link from "next/link";

export default function PrivacyPage() {
  return (
    <div style={{ maxWidth: 780, display: "grid", gap: 20 }}>
      <div>
        <h1 className="serif" style={{ margin: "0 0 6px", fontSize: 30 }}>Privacy &amp; Data Security</h1>
        <p className="muted" style={{ margin: 0, fontSize: 15 }}>
          Plain-language summary of what Veritas Papers collects, protects, and never sells.
        </p>
      </div>

      <section className="card" style={{ display: "grid", gap: 10, fontSize: 14 }}>
        <h2 className="serif" style={{ margin: 0, fontSize: 20 }}>What we collect</h2>
        <ul style={{ margin: 0, paddingLeft: 18, display: "grid", gap: 6 }}>
          <li>Your display name, email address (login and verification only — never published), and salted Argon2id password hash.</li>
          <li>Two-step verification settings (TOTP secret or single-use emailed code hashes) and hashed one-time recovery codes.</li>
          <li>Active session metadata (device label, IP address, last active time) so you can view and sign out devices.</li>
          <li>Public papers, proof votes, reviews, comments, and reports you submit.</li>
        </ul>
      </section>

      <section className="card" style={{ display: "grid", gap: 10, fontSize: 14 }}>
        <h2 className="serif" style={{ margin: 0, fontSize: 20 }}>How we protect it</h2>
        <ul style={{ margin: 0, paddingLeft: 18, display: "grid", gap: 6 }}>
          <li>Passwords are stored only as salted Argon2id hashes. Logs never record passwords, reset tokens, or 2FA codes.</li>
          <li>Sessions use HttpOnly, SameSite cookies and expire after 30 minutes of inactivity or 7 days total.</li>
          <li>Uploaded proof PDFs are type-checked (`%PDF-`) and size-capped at 15 MB.</li>
          <li>Only a protected email fingerprint is retained after deletion if an account was permanently banned under the three-alert rule.</li>
        </ul>
      </section>

      <section className="card" style={{ fontSize: 14 }}>
        You can download or delete your data anytime on your <Link href="/account">Account &amp; Security</Link> page. Full rules are on <Link href="/rules">Public Rules</Link>.
      </section>
    </div>
  );
}
