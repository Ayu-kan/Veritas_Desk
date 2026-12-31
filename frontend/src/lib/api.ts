// Same-origin relative URLs route through the Next.js /api rewrite to the backend, avoiding CORS and IPv6 localhost mismatches.
export const API_URL = process.env.NEXT_PUBLIC_API_URL || "";

export interface User {
  id: number;
  name: string;
  role: string;
  email_verified: boolean;
  two_fa_enabled: boolean;
  two_fa_method: string | null;
  alert_count: number;
  posting_frozen: boolean;
  suspended_permanently: boolean;
  created_at: string;
}

export interface AuthResult {
  status: "authenticated" | "2fa_required" | "2fa_setup_required" | "bot_check_required";
  message: string;
  access_token?: string | null;
  user?: User | null;
  dev_email_otp?: string | null;
}

export interface SessionInfo {
  id: number;
  device_id: string;
  device_label: string;
  ip_address: string;
  created_at: string;
  last_active_at: string;
  expires_at: string;
}

export interface AlertInfo {
  id: number;
  user_id: number;
  moderator_id: number;
  target_type: string;
  target_id: number;
  alert_number: number;
  reason: string;
  evidence_url: string;
  status: string;
  appeal_reason: string | null;
  appeal_moderator_id: number | null;
  appeal_response: string | null;
  appeal_deadline: string;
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

function getDeviceId(): string {
  if (typeof window === "undefined") return "server";
  let id = window.localStorage.getItem("veritas_device_id");
  if (!id) {
    id = crypto.randomUUID ? crypto.randomUUID() : String(Math.random()).slice(2);
    window.localStorage.setItem("veritas_device_id", id);
  }
  return id;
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
    credentials: "include",
    headers: {
      ...(isFormData ? {} : { "Content-Type": "application/json" }),
      "X-Device-Id": getDeviceId(),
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
  health: () =>
    apiFetch<{ status: string; service: string; database: string; live_providers_enabled: boolean }>("/api/health"),

  register: (email: string, name: string, password: string, acceptedRules: boolean) =>
    apiFetch<{ message: string; dev_verification_token?: string | null }>("/api/auth/register", {
      method: "POST",
      body: JSON.stringify({ email, name, password, accepted_rules: acceptedRules }),
    }),
  verifyEmail: (token: string) =>
    apiFetch<User>("/api/auth/verify-email", {
      method: "POST",
      body: JSON.stringify({ token }),
    }),
  login: (payload: { email: string; password: string; otp_code?: string; recovery_code?: string }) =>
    apiFetch<AuthResult>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ ...payload, device_id: getDeviceId() }),
    }),
  logout: () => apiFetch<{ ok: boolean }>("/api/auth/logout", { method: "POST" }),
  forgotPassword: (email: string) =>
    apiFetch<{ message: string; dev_reset_token?: string | null }>("/api/auth/forgot-password", {
      method: "POST",
      body: JSON.stringify({ email }),
    }),
  resetPassword: (token: string, newPassword: string) =>
    apiFetch<{ message: string }>("/api/auth/reset-password", {
      method: "POST",
      body: JSON.stringify({ token, new_password: newPassword }),
    }),
  me: () => apiFetch<User>("/api/auth/me"),

  setup2fa: (method: "totp" | "email") =>
    apiFetch<{ method: string; secret?: string | null; otpauth_uri?: string | null; dev_email_code?: string | null }>(
      `/api/account/2fa/setup?method=${method}`,
      { method: "POST" }
    ),
  confirm2fa: (method: "totp" | "email", code: string) =>
    apiFetch<{ enabled: boolean; method: string; recovery_codes: string[] }>("/api/account/2fa/confirm", {
      method: "POST",
      body: JSON.stringify({ method, code }),
    }),
  listSessions: () => apiFetch<SessionInfo[]>("/api/account/sessions"),
  revokeSession: (id: number) => apiFetch<{ ok: boolean }>(`/api/account/sessions/${id}`, { method: "DELETE" }),
  myAlerts: () => apiFetch<AlertInfo[]>("/api/account/alerts"),
  appealAlert: (alertId: number, reason: string) =>
    apiFetch<AlertInfo>(`/api/account/alerts/${alertId}/appeal`, {
      method: "POST",
      body: JSON.stringify({ reason }),
    }),
  exportData: () => apiFetch<Record<string, unknown>>("/api/account/export"),
  deleteAccount: (password: string, otpCode: string) =>
    apiFetch<{ deleted: boolean }>("/api/account", {
      method: "DELETE",
      body: JSON.stringify({ password, otp_code: otpCode }),
    }),

  verifyPaper: (query: string, useLive?: boolean) =>
    apiFetch<PaperDetail>("/api/papers/verify", {
      method: "POST",
      body: JSON.stringify(useLive === undefined ? { query } : { query, use_live: useLive }),
    }),
  uploadPaper: (form: FormData) =>
    apiFetch<PaperDetail>("/api/papers/upload", {
      method: "POST",
      body: form,
    }),
  recheckPaper: (id: number | string, useLive?: boolean) =>
    apiFetch<PaperDetail>(
      `/api/papers/${id}/recheck${useLive === undefined ? "" : `?use_live=${useLive}`}`,
      { method: "POST" }
    ),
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
    apiFetch<{ reports: ReportItem[]; disputes: ProofVote[]; appeals: AppealItem[]; alert_appeals: AlertInfo[] }>("/api/moderator/queue"),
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
  resolveAlertAppeal: (id: number, decision: "overturned" | "final", response: string) =>
    apiFetch<AlertInfo>(`/api/moderator/alerts/${id}/resolve`, {
      method: "POST",
      body: JSON.stringify({ decision, response }),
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
