# Evidence-Based Search & Validation Platform

An AI-powered evidence intelligence platform that takes a research question or claim, gathers evidence across multiple reliable providers, extracts atomic claims, classifies supporting vs. contradicting evidence, evaluates source quality, detects conflicts, and produces citation-grounded reports with explicit uncertainty indicators.

## Architecture

- **Backend (`backend/`):** Python, FastAPI, SQLAlchemy 2.0 (PostgreSQL + pgvector in production; SQLite fallback locally), hybrid vector + keyword retrieval, reranking, multi-node verification workflow (LangGraph-compatible state graph).
- **Frontend (`frontend/`):** Next.js (App Router), TypeScript, Tailwind CSS — editorial research-desk interface with claim-level evidence cards, supporting/contradicting columns, clickable citations, source detail views, history, saved reports, auth, comments, and Markdown/JSON export.
- **Evaluation (`backend/eval/`):** FEVER-style evaluation runner measuring claim classification accuracy, retrieval precision/recall, citation correctness, faithfulness, contradiction/outdated scenarios, latency, and estimated API cost.
- **Infrastructure:** Dockerfiles for backend and frontend, `docker-compose.yml` (PostgreSQL with `pgvector`, Redis, backend, frontend), and GitHub Actions CI.

## Quick Start (Local, Zero External Keys Required)

### 1. Backend

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

By default, the backend uses a local SQLite database (`sqlite:///./evidence.db`) and falls back to built-in offline/curated evidence adapters if live provider requests fail or no API keys are configured.

### 2. Frontend

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000`. Configure `NEXT_PUBLIC_API_URL` if the backend runs on another origin.

### 3. Tests & Evaluation

```bash
cd backend
pytest -v
python -m eval.run_eval
```

## Docker Compose (Production-like Stack)

```bash
cp .env.example .env
docker compose up --build
```

## Documentation

- [Research Notes & Benchmarks](docs/research_notes.md)
- [SRS & System Architecture](docs/srs_and_architecture.md)
- [Evaluation Report](docs/evaluation_report.md)
- [Technical Documentation](docs/technical_docs.md)
- [Implementation Plan](imp_plan.md)
