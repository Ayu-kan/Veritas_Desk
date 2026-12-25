# Research Landscape & Benchmark Summary (Phase 1)

## Reference Platforms Studied

| Platform | Strength | Gap Addressed by This Platform |
|---|---|---|
| Google Fact Check Explorer | Aggregates ClaimReview schema entries from verified publishers | Limited to pre-checked claims; no open-ended multi-source synthesis |
| Full Fact | Strong automated claim monitoring and editorial transparency | Narrow domain/region coverage; closed editorial workflow |
| Consensus AI | Fast academic paper retrieval with yes/no/possibly meter | Focused only on academic papers; weaker on recent web/news contradictions |
| Elicit | Structured extraction across research papers | Less emphasis on explicit refutation / claim-level uncertainty |
| Ground News | Surfaces blindspots and source bias distribution | News framing focus rather than claim-level evidence verification |

## Benchmark Papers & Datasets

- **FEVER (Thorne et al., 2018):** 185,445 claims generated from Wikipedia and labeled `SUPPORTS`, `REFUTES`, or `NOT ENOUGH INFO` with sentence-level evidence provenance. Key takeaway: claim verification must pair label prediction with retrieved evidence accuracy (FEVER score).
- **SciFact (Wadden et al., 2020):** 1,409 expert-written scientific claims paired with abstracts and sentence-level rationales. Key takeaway: domain-specific evidence often requires hybrid lexical + dense retrieval and careful handling of insufficient evidence.

## Target Users & Use Cases

1. **Journalists & Fact-Checkers:** Rapidly verify public claims with traceable primary sources and visible contradictions.
2. **Researchers & Analysts:** Synthesize supporting vs. refuting literature across Semantic Scholar, Crossref, and OpenAlex.
3. **Informed Readers & Policy Teams:** Evaluate controversial claims with explicit uncertainty indicators rather than single-voice summaries.

## MVP Scope

- Multi-provider search (Web, Google Fact Check, Semantic Scholar, Crossref, OpenAlex) with extraction and deduplication.
- Claim extraction, query decomposition, hybrid retrieval (vector + keyword + reranking), and stance detection (`SUPPORTS`, `REFUTES`, `NOT_ENOUGH_INFO`).
- Agentic verification workflow with planning, parallel search, evidence matching, contradiction analysis, source quality scoring, self-reflection/retry, and citation-grounded reports.
- Evaluation harness using FEVER-style fixtures and scenarios (contradictory, outdated, insufficient evidence) tracking precision, recall, accuracy, citation correctness, faithfulness, latency, and estimated cost.
- Next.js + TypeScript UI with search, claim-level evidence cards, supporting/contradicting columns, clickable citations, source detail, history, saved reports, auth, comments/submissions, and export.
