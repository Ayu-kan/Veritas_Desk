# Software Requirements Specification (SRS) & Architecture

## 1. Functional Requirements

- **FR-1 Query & Research Execution:** Accept a natural-language question or claim, decompose into sub-queries, extract atomic claims, and execute multi-provider evidence retrieval.
- **FR-2 Source Collection & Provenance:** Fetch, clean, normalize, extract titles/dates, deduplicate by canonical URL and content hash, and persist full source metadata.
- **FR-3 Hybrid Retrieval & Stance Verification:** Combine dense similarity (pgvector in PostgreSQL; cosine fallback in SQLite) with keyword BM25-style scoring via Reciprocal Rank Fusion (RRF), rerank snippets, and classify each evidence item as `SUPPORTS`, `REFUTES`, or `NOT_ENOUGH_INFO`.
- **FR-4 Contradiction & Uncertainty Reporting:** Explicitly flag conflicting sources, outdated evidence, low source diversity, and insufficient evidence instead of fabricating consensus.
- **FR-5 Citation-Grounded Reports:** Every factual statement in a generated report links to persisted claim and source IDs with exact quoted excerpts.
- **FR-6 User Workspace:** Authentication, search history, saved reports, source detail pages, user comments/evidence submissions, and Markdown/JSON export.

## 2. Non-Functional Requirements

- **Provenance First:** Never emit uncited factual assertions; degrade gracefully to `NOT_ENOUGH_INFO` when evidence is weak.
- **Portability:** Works with PostgreSQL + pgvector + Redis in production (`docker-compose.yml`), and zero-config SQLite locally for rapid development and CI tests.
- **Security:** Scrypt password hashing, HMAC-signed bearer tokens, strict Pydantic validation, parameterized SQLAlchemy queries, CORS allowlist, and no hardcoded secrets.
- **Observability:** Structured JSON-friendly logging, per-request latency tracking, and estimated API cost tracking per research run.

## 3. System Architecture

```mermaid
flowchart LR
    U[Next.js + TypeScript Frontend] -->|REST JSON| API[FastAPI Backend]
    API --> WF[Agentic Research Workflow]
    WF --> P[Plan & Decompose]
    P --> S1[Google Fact Check]
    P --> S2[Semantic Scholar]
    P --> S3[Crossref / OpenAlex]
    P --> S4[Web Search & Extractor]
    S1 & S2 & S3 & S4 --> DEDUP[Normalize & Deduplicate]
    DEDUP --> RET[Hybrid Search + Rerank]
    RET --> VER[Stance & Contradiction Analysis]
    VER --> REF[Self-Reflection & Retry]
    REF --> REP[Citation-Grounded Report]
    API --> DB[(PostgreSQL + pgvector / SQLite)]
    API --> REDIS[(Redis Cache - Optional)]
```

## 4. Initial Application Workflow

1. User enters a claim or research question on `/`.
2. Backend creates a research run, decomposes the query, and runs parallel provider lookups.
3. Sources are extracted, cleaned, deduplicated, and stored with quality scores.
4. Claims are matched to evidence chunks via hybrid search and reranking.
5. Stance classification identifies supporting, contradicting, and neutral/insufficient items.
6. Self-reflection checks evidence coverage and triggers one targeted retry if coverage is below threshold.
7. Structured report with claim-level citations, uncertainty indicators, latency, and cost is persisted and returned to the dashboard.
