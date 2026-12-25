# Technical Documentation

## API Reference

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/api/health` | Service status, DB backend, and live-provider flag |
| `POST` | `/api/auth/register` | Create user account and issue bearer token |
| `POST` | `/api/auth/login` | Authenticate user and issue bearer token |
| `GET` | `/api/auth/me` | Return current authenticated user |
| `POST` | `/api/research` | Run full verification workflow and persist report |
| `GET` | `/api/reports` | List reports (`?saved_only=true`) |
| `GET` | `/api/reports/{id}` | Fetch full report with claims, evidence, sources, comments |
| `POST` | `/api/reports/{id}/save` | Toggle saved status |
| `GET` | `/api/reports/{id}/export` | Export report as `?fmt=markdown` or `?fmt=json` |
| `POST` | `/api/sources/collect` | Collect, extract, deduplicate, and persist sources |
| `GET` | `/api/sources/{id}` | Source metadata, full content, quality score and reasons |
| `GET` | `/api/history` | Recent search history |
| `POST` | `/api/claims/{id}/comments` | Add note or user-submitted evidence URL to a claim |

## Retrieval & Verification Pipeline

1. **Plan & Decompose:** Split compound input into atomic claims and sub-queries (`extract_claims`, `decompose_query`).
2. **Multi-Provider Search:** Query Google Fact Check, Semantic Scholar, Crossref, OpenAlex, and configured Web Search APIs when `live_providers_enabled=true` or `use_live=true`, with graceful fallback to the curated local corpus for offline testing and dev.
3. **Deduplication & Extraction:** Canonicalize URLs (strip tracking params), extract title/body/date via BeautifulSoup, and deduplicate by canonical URL and normalized content hash.
4. **Hybrid Scoring & Reranking:** Combine dense cosine similarity (`embed_text`, compatible with `pgvector` in PostgreSQL) and lexical overlap (`keyword_score`), then rerank using source quality and excerpt relevance.
5. **Stance & Contradiction Analysis:** Classify evidence items as `SUPPORTS`, `REFUTES`, or `NOT_ENOUGH_INFO`, flag mixed/contradictory evidence, and surface outdated source warnings.
6. **Self-Reflection & Retry:** Automatically perform one broadened retry search when initial coverage is below two unique sources.
7. **Citation Grounding:** Assign stable `[n]` citation labels to persisted sources and ensure reports never fabricate consensus when evidence is absent.

## Security & Limits

- Passwords hashed with `hashlib.scrypt` and per-user random salt.
- Bearer tokens signed with HMAC-SHA256 (`SECRET_KEY` must be set to a strong secret in production).
- **Shortcut notes:** Default local SQLite stores embeddings as JSON float arrays for portability; switch to `DATABASE_URL=postgresql+psycopg://...` with `pgvector` and `requirements-ml.txt` for production scale.
