# Veritas Papers — Research Paper & Article Verification

A transparent web platform dedicated to verifying whether a research paper or article comes from a genuine source, separating **source status**, **community relevance votes**, and **reviews/comments/disputes** into three independent blocks.

## Key Principles

- **"Source verified" ≠ scientifically proven.** That disclaimer is shown directly on every result page.
- **Votes never change source status.**
- **Full transparency:** Every check run (source, pass/fail, reason, evidence link) is shown per paper. All rules (verification, ranking, moderation, anti-abuse, AI disclosure, privacy) are public and versioned on `/rules`, and every moderator action is logged publicly on `/moderation-log` with appeal support.
- **No secret weighting, paid results, or hidden AI.**

## Quick Start

### Backend (FastAPI + SQLAlchemy)

```powershell
cd backend
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

Run tests:

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```

### Frontend (Next.js + TypeScript)

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000`. Set `NEXT_PUBLIC_API_URL` if the backend runs on another origin, and `LIVE_PROVIDERS_ENABLED=true` in `.env` to query live Crossref, OpenAlex, Semantic Scholar, arXiv, and PubMed APIs.

## Pages

- `/` — Verify DOI, arXiv ID, or URL + list of recently checked papers
- `/papers/[id]` — Three strictly separate blocks (Source status & check log, Community relevance votes, Reviews/comments/disputes)
- `/upload` — Upload PDF or metadata with mandatory verifiable source link/identifier
- `/rules` — Public plain-language rules with dated version history, AI disclosure, and privacy disclosure
- `/moderation-log` — Public append-only moderator action log with user appeals
- `/moderator` — Role-gated queue for open reports, proof disputes, and appeals
