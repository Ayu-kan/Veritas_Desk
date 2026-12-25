export const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export interface User {
  id: number;
  name: string;
  role: string;
  email_verified: boolean;
  created_at: string;
}

export interface VerificationCheck {
  id: number;
  source_name: string;
  passed: boolean;
  matched_fields: string[];
  details: string;
  evidence_url: string | null;
  checked_at: string;
}

export interface ProofVote {
  id: number;
  paper_id: number;
  author_name: string;
  verdict: "confirm" | "dispute";
  reason: string;
  evidence_url: string | null;
  status: string;
  created_at: string;
}

export interface Review {
  id: number;
  paper_id: number;
  author_name: string;
  topic: string;
  relevance: "relevant" | "not_relevant";
  reason: string;
  citation_url: string | null;
  label: "citation_backed" | "opinion";
  is_hidden: boolean;
  created_at: string;
  updated_at: string;
}

export interface CommentItem {
  id: number;
  paper_id: number;
  author_name: string;
  parent_id: number | null;
  body: string;
  is_hidden: boolean;
  created_at: string;
}

export interface PaperSummary {
  id: number;
  identifier: string;
  identifier_type: string;
  title: string;
  authors: string[];
  year: number | null;
  venue: string | null;
  source_status: string;
  last_checked_at: string;
  relevant_count: number;
  not_relevant_count: number;
  review_count: number;
}

export interface PaperDetail {
  id: number;
  source_status_block: {
    identifier: string;
    identifier_type: string;
    title: string;
    authors: string[];
    year: number | null;
    venue: string | null;
    publisher: string | null;
    published_date: string | null;
    cited_references_count: number | null;
    cited_references: string[];
    source_status: string;
    source_status_reason: string;
    genuineness_verdict: string;
    abstract: string | null;
    title_match_note: string | null;
    reading_instructions: string[];
    google_scholar_url: string;
    exact_google_scholar_url: string | null;
    proof_url: string | null;
    pdf_filename: string | null;
    pdf_sha256: string | null;
    last_checked_at: string;
    disclaimer: string;
    checks: VerificationCheck[];
  };
  community_votes_block: {
    relevant_count: number;
    not_relevant_count: number;
    review_count: number;
    disclaimer: string;
  };
  discussions_block: {
    proof_confirm_count: number;
    proof_dispute_count: number;
    open_disputes: ProofVote[];
    proof_votes: ProofVote[];
    reviews: Review[];
    comments: CommentItem[];
  };
}

export interface RuleItem {
  slug: string;
  title: string;
  text: string;
}

export interface RuleVersion {
  id: number;
  version: string;
  published_at: string;
  summary: string;
  rules: Record<string, RuleItem[]>;
}

export interface AppealItem {
  id: number;
  action_id: number;
  author_name: string;
  reason: string;
  status: string;
  moderator_response: string | null;
  created_at: string;
}

export interface ModerationActionItem {
  id: number;
  moderator_name: string;
  target_type: string;
  target_id: number;
  action: string;
  rule_slug: string;
  reason: string;
  created_at: string;
  appeals: AppealItem[];
}

export interface ReportItem {
  id: number;
  target_type: string;
  target_id: number;
  rule_slug: string;
  reason: string;
  status: string;
  created_at: string;
}

export interface RelatedPaper {
  identifier: string;
  title: string;
  authors: string[];
  year: number | null;
  venue: string | null;
  source_status: string;
  url: string;
}

function authHeader(): Record<string, string> {
  if (typeof window === "undefined") return {};
  const token = window.localStorage.getItem("veritas_token");
  return token ? { Authorization: `Bearer ${token}` } : {};
}

async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const isFormData = typeof FormData !== "undefined" && init?.body instanceof FormData;
  const res = await fetch(`${API_URL}${path}`, {
    ...init,
    headers: {
      ...(isFormData ? {} : { "Content-Type": "application/json" }),
      ...authHeader(),
      ...(init?.headers || {}),
    },
    cache: "no-store",
  });
  if (!res.ok) {
    const text = await res.text();
    let msg = text || `Request failed (${res.status})`;
    try {
      const parsed = JSON.parse(text);
      if (parsed.detail) msg = String(parsed.detail);
    } catch {
      // keep raw text
    }
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}

export const api = {
  register: (email: string, name: string, password: string) =>
    apiFetch<{ access_token: string; user: User; dev_verification_token?: string | null }>("/api/auth/register", {
      method: "POST",
      body: JSON.stringify({ email, name, password }),
    }),
  verifyEmail: (token: string) =>
    apiFetch<User>("/api/auth/verify-email", {
      method: "POST",
      body: JSON.stringify({ token }),
    }),
  login: (email: string, password: string) =>
    apiFetch<{ access_token: string; user: User }>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),
  me: () => apiFetch<User>("/api/auth/me"),

  verifyPaper: (query: string, useLive = false) =>
    apiFetch<PaperDetail>("/api/papers/verify", {
      method: "POST",
      body: JSON.stringify({ query, use_live: useLive }),
    }),
  uploadPaper: (form: FormData) =>
    apiFetch<PaperDetail>("/api/papers/upload", {
      method: "POST",
      body: form,
    }),
  recheckPaper: (id: number | string, useLive = false) =>
    apiFetch<PaperDetail>(`/api/papers/${id}/recheck?use_live=${useLive}`, { method: "POST" }),
  listPapers: (q = "") => apiFetch<PaperSummary[]>(`/api/papers?q=${encodeURIComponent(q)}`),
  getPaper: (id: number | string) => apiFetch<PaperDetail>(`/api/papers/${id}`),
  getRelatedPapers: (id: number | string, useLive?: boolean) =>
    apiFetch<RelatedPaper[]>(`/api/papers/${id}/related${useLive !== undefined ? `?use_live=${useLive}` : ""}`),

  submitProofVote: (paperId: number, payload: { verdict: "confirm" | "dispute"; reason: string; evidence_url?: string }) =>
    apiFetch<ProofVote>(`/api/papers/${paperId}/proof-votes`, {
      method: "POST",
      body: JSON.stringify({
        verdict: payload.verdict,
        reason: payload.reason,
        evidence_url: payload.evidence_url || null,
      }),
    }),
  submitReview: (
    paperId: number,
    payload: { topic: string; relevance: "relevant" | "not_relevant"; reason: string; citation_url?: string }
  ) =>
    apiFetch<Review>(`/api/papers/${paperId}/reviews`, {
      method: "POST",
      body: JSON.stringify({
        topic: payload.topic,
        relevance: payload.relevance,
        reason: payload.reason,
        citation_url: payload.citation_url || null,
      }),
    }),
  submitComment: (paperId: number, body: string, parentId?: number | null) =>
    apiFetch<CommentItem>(`/api/papers/${paperId}/comments`, {
      method: "POST",
      body: JSON.stringify({ body, parent_id: parentId ?? null }),
    }),
  submitReport: (payload: { target_type: string; target_id: number; rule_slug: string; reason: string }) =>
    apiFetch<ReportItem>("/api/reports", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listRules: () => apiFetch<RuleVersion[]>("/api/rules"),
  getModerationLog: () => apiFetch<ModerationActionItem[]>("/api/moderation-log"),
  submitAppeal: (actionId: number, reason: string) =>
    apiFetch<AppealItem>("/api/appeals", {
      method: "POST",
      body: JSON.stringify({ action_id: actionId, reason }),
    }),
  getModeratorQueue: () =>
    apiFetch<{ reports: ReportItem[]; disputes: ProofVote[]; appeals: AppealItem[] }>("/api/moderator/queue"),
  takeModeratorAction: (payload: {
    target_type: string;
    target_id: number;
    action: string;
    rule_slug: string;
    reason: string;
  }) =>
    apiFetch<ModerationActionItem>("/api/moderator/actions", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  resolveAppeal: (id: number, status: "upheld" | "denied", moderatorResponse: string) =>
    apiFetch<AppealItem>(`/api/moderator/appeals/${id}`, {
      method: "POST",
      body: JSON.stringify({ status, moderator_response: moderatorResponse }),
    }),
};

export function formatStatus(status: string): string {
  const map: Record<string, string> = {
    peer_reviewed: "Peer-reviewed",
    preprint: "Preprint",
    retracted: "Retracted",
    corrected: "Corrected",
    unverified: "Unverified",
    not_found: "Not found",
    citation_backed: "Citation-backed",
    opinion: "Opinion",
  };
  return map[status] || status.replaceAll("_", " ");
}
