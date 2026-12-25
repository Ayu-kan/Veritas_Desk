export const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export type Stance = "SUPPORTS" | "REFUTES" | "NOT_ENOUGH_INFO";

export interface Source {
  id: number;
  title: string;
  url: string;
  canonical_url: string;
  domain: string;
  provider: string;
  source_type: string;
  published_at: string | null;
  authors: string[];
  snippet: string;
  content: string;
  quality_score: number;
  quality_reasons: string[];
  created_at: string;
}

export interface Evidence {
  id: number;
  claim_id: number;
  source_id: number;
  stance: Stance;
  excerpt: string;
  vector_score: number;
  keyword_score: number;
  hybrid_score: number;
  rerank_score: number;
  citation_label: string;
  source: Source;
}

export interface Comment {
  id: number;
  claim_id: number;
  author_name: string;
  body: string;
  submitted_url: string | null;
  stance: string;
  created_at: string;
}

export interface Claim {
  id: number;
  report_id: number;
  text: string;
  verdict: string;
  confidence: number;
  rationale: string;
  uncertainty_note: string | null;
  evidence_items: Evidence[];
  comments: Comment[];
}

export interface ResearchReport {
  id: number;
  query: string;
  normalized_query: string;
  sub_queries: string[];
  summary: string;
  overall_verdict: string;
  confidence: number;
  uncertainty_notes: string[];
  contradiction_detected: boolean;
  retry_count: number;
  latency_ms: number;
  estimated_cost_usd: number;
  workflow_trace: Array<Record<string, unknown>>;
  providers_used: string[];
  is_saved: boolean;
  created_at: string;
  claims: Claim[];
}

export interface ReportSummary {
  id: number;
  query: string;
  overall_verdict: string;
  confidence: number;
  contradiction_detected: boolean;
  is_saved: boolean;
  latency_ms: number;
  created_at: string;
}

export interface HistoryItem {
  id: number;
  query: string;
  report_id: number | null;
  verdict: string;
  created_at: string;
}

export interface User {
  id: number;
  email: string;
  name: string;
  role: string;
}

function authHeader(): Record<string, string> {
  if (typeof window === "undefined") return {};
  const token = window.localStorage.getItem("veritas_token");
  return token ? { Authorization: `Bearer ${token}` } : {};
}

async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_URL}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...authHeader(),
      ...(init?.headers || {}),
    },
    cache: "no-store",
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || `Request failed (${res.status})`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  runResearch: (query: string, useLive = false) =>
    apiFetch<ResearchReport>("/api/research", {
      method: "POST",
      body: JSON.stringify({ query, use_live: useLive }),
    }),
  listReports: (savedOnly = false) =>
    apiFetch<ReportSummary[]>(`/api/reports?saved_only=${savedOnly}`),
  getReport: (id: number | string) => apiFetch<ResearchReport>(`/api/reports/${id}`),
  toggleSave: (id: number) => apiFetch<ReportSummary>(`/api/reports/${id}/save`, { method: "POST" }),
  getSource: (id: number | string) => apiFetch<Source>(`/api/sources/${id}`),
  getHistory: () => apiFetch<HistoryItem[]>("/api/history"),
  addComment: (claimId: number, payload: { body: string; author_name: string; submitted_url?: string; stance: string }) =>
    apiFetch<Comment>(`/api/claims/${claimId}/comments`, {
      method: "POST",
      body: JSON.stringify({
        body: payload.body,
        author_name: payload.author_name || "Anonymous",
        submitted_url: payload.submitted_url || null,
        stance: payload.stance,
      }),
    }),
  register: (email: string, name: string, password: string) =>
    apiFetch<{ access_token: string; user: User }>("/api/auth/register", {
      method: "POST",
      body: JSON.stringify({ email, name, password }),
    }),
  login: (email: string, password: string) =>
    apiFetch<{ access_token: string; user: User }>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),
  me: () => apiFetch<User>("/api/auth/me"),
  exportUrl: (id: number, fmt: "markdown" | "json") => `${API_URL}/api/reports/${id}/export?fmt=${fmt}`,
};

export function formatVerdict(verdict: string): string {
  return verdict.replaceAll("_", " ");
}
