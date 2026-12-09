import { createClient, type SupabaseClient } from "@supabase/supabase-js";

const url = (import.meta.env.VITE_SUPABASE_URL || "").replace(/\/+$/, "");
const key = import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY || "";
const api = (import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000").replace(/\/+$/, "");

export const configured = Boolean(url || key);
export const valid =
  /^https:\/\/[a-z0-9]{20}\.supabase\.co$/.test(url) &&
  /^sb_publishable_[A-Za-z0-9_-]+$/.test(key) &&
  (/^(http:\/\/(localhost|127\.0\.0\.1):\d{1,5}|https:\/\/[a-zA-Z0-9.-]+(?::\d{1,5})?)$/.test(api));

let client: SupabaseClient | undefined;

export function hosted(): SupabaseClient {
  if (!valid) throw Error("Hosted development configuration is incomplete.");
  return (client ??= createClient(url, key, {
    auth: {
      storage: window.sessionStorage,
      persistSession: true,
      autoRefreshToken: true,
      detectSessionInUrl: true,
    },
  }));
}

export type Profile = {
  id: string;
  campus_id: string;
  display_name: string;
  role: "admin" | "user";
  locale: string;
};

export type ReportSummary = {
  id: string;
  name: string;
  kind: "lost" | "found";
  status: "draft" | "open" | "invalid" | "cancelled" | "recovered";
  revision: number;
};

export type ReportPage = {
  items: ReportSummary[];
  next_cursor: string | null;
};

export type HostedReport = ReportSummary & {
  category: string;
  zone: string;
  summary: string;
  attributes: string;
  time: string;
  stage: string;
  photo_ids: string[];
};

export type HostedMatchSummary = {
  id: string;
  lost_report_id: string;
  found_report_id: string;
  components: (number | null)[];
  score: number;
  coverage: number;
  contradiction: string | null;
  explanation: string;
  status: string;
  lost_name: string;
  found_name: string;
  found_zone: string;
  found_time: string;
  found_attributes: string;
  found_photo_id: string | null;
  is_lost_owner: boolean;
  claim_id: string | null;
  claim_status: string | null;
  handover_id: string | null;
  handover_status: string | null;
};

export type HostedEvent = {
  case_id: string;
  agent: string;
  summary: string;
  outcome: string;
  status: string;
  time: string;
};

export type HostedNotice = {
  id: string;
  kind: string;
  title: string;
  target: string;
  read: boolean;
  time: string;
};

export type HostedWorkspace = {
  profile: Profile;
  ai_mode: "gemini" | "deterministic_fallback";
  reports: HostedReport[];
  matches: HostedMatchSummary[];
  events: HostedEvent[];
  notices: HostedNotice[];
};

export type HostedInvestigation = {
  report: HostedReport & { is_owner: boolean };
  photos: { id: string; mime_type: string; width: number | null; height: number | null; state: string }[];
  observations: { field: string; value: string; confidence: number; provenance: string }[];
  events: Omit<HostedEvent, "case_id">[];
  matches: {
    id: string;
    name: string;
    score: number;
    coverage: number;
    status: string;
    claim_id: string | null;
    claim_status: string | null;
  }[];
};

export type HostedMatchDetail = {
  id: string;
  components: (number | null)[];
  score: number;
  coverage: number;
  contradiction: string | null;
  explanation: string;
  status: string;
  can_claim: boolean;
  lost: { id: string; name: string; zone: string; time: string; attributes: string; photo_id: string | null };
  found: { id: string; name: string; zone: string; time: string; attributes: string; photo_id: string | null };
  claim_id: string | null;
  claim_status: string | null;
  handover_id: string | null;
  handover_status: string | null;
};

export type HostedClaim = {
  id: string;
  match_id: string;
  status: string;
  questions: { id: string; prompt: string }[];
  item_name: string;
  decision_note: string | null;
  handover_id: string | null;
  handover_status: string | null;
};

export type HostedHandover = {
  id: string;
  claim_id: string;
  collection_point: string;
  pickup_window: string;
  status: string;
  receipt_id: string | null;
  confirmed_at: string | null;
  item_name: string;
  can_reveal_token: boolean;
};

export type AdminClaimItem = {
  id: string;
  match_id: string;
  status: string;
  assessment: { recommendation?: string; confidence?: number; summary?: string; mode?: string } | null;
  decision_reason: string | null;
  created_at: string;
  item_name: string;
  handover_id: string | null;
  handover_status: string | null;
  receipt_id: string | null;
};

export type AdminClaimEvidence = {
  id: string;
  status: string;
  questions: { id: string; prompt: string }[];
  answers: { question_id: string; text: string }[];
  assessment: { recommendation?: string; confidence?: number; summary?: string; mode?: string } | null;
  lost_item: string;
  found_item: string;
  match_score: number;
  match_explanation: string;
  lost_private_details: string[];
  found_private_details: string[];
};

export class HostedApiError extends Error {
  status: number;
  code?: string;

  constructor(message: string, status: number, code?: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

async function requestHosted<T>(
  path: string,
  token: string,
  options: {
    method?: string;
    body?: BodyInit;
    headers?: Record<string, string>;
    signal?: AbortSignal;
  } = {},
): Promise<T> {
  if (!valid) throw Error("Hosted development configuration is incomplete.");
  const headers: Record<string, string> = {
    Authorization: "Bearer " + token,
    ...(options.headers ?? {}),
  };
  const response = await fetch(api + "/v1/" + path, {
    method: options.method ?? "GET",
    body: options.body,
    signal: options.signal,
    headers,
    cache: "no-store",
    redirect: "error",
  });
  if (!response.ok) {
    let code: string | undefined;
    let detail: string | undefined;
    try {
      const body = (await response.json()) as { code?: string; message?: string };
      code = body.code;
      detail = body.message;
    } catch {
      // Ignore non-JSON error payloads.
    }
    const message =
      detail ||
      (response.status === 403
        ? "Campus enrollment or staff authorization is required."
        : response.status === 401
          ? "Session expired. Sign in again."
          : response.status === 404
            ? "Resource unavailable or access denied."
            : "Hosted data is unavailable.");
    throw new HostedApiError(message, response.status, code);
  }
  return response.json() as Promise<T>;
}

export async function readHosted<T>(
  path: string,
  token: string,
  signal: AbortSignal,
): Promise<T> {
  return requestHosted<T>(path, token, { signal });
}

function pagePath(base: string, cursor?: string | null): string {
  if (!cursor) return base;
  const params = new URLSearchParams({ cursor });
  return `${base}?${params.toString()}`;
}

export const hostedApi = {
  getProfile(token: string, signal?: AbortSignal): Promise<Profile> {
    return requestHosted<Profile>("me", token, { signal });
  },
  getWorkspace(token: string, signal?: AbortSignal): Promise<HostedWorkspace> {
    return requestHosted<HostedWorkspace>("workspace", token, { signal });
  },
  listReports(token: string, signal?: AbortSignal, cursor?: string | null): Promise<ReportPage> {
    return requestHosted<ReportPage>(pagePath("reports", cursor), token, { signal });
  },
  getReport(token: string, reportId: string, signal?: AbortSignal): Promise<ReportSummary> {
    return requestHosted<ReportSummary>(`reports/${encodeURIComponent(reportId)}`, token, { signal });
  },
  createReport(
    token: string,
    payload: {
      kind: "lost" | "found";
      name: string;
      category: string;
      zone: string;
      summary: string;
      attributes: string;
      event_time: string;
      private_detail: string;
      submit: boolean;
    },
  ): Promise<{ id: string; status: string; revision: number }> {
    return requestHosted("reports", token, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },
  uploadPhoto(token: string, reportId: string, file: File): Promise<{ id: string }> {
    const form = new FormData();
    form.append("file", file);
    return requestHosted(`reports/${encodeURIComponent(reportId)}/photos`, token, {
      method: "POST",
      body: form,
    });
  },
  submitReport(token: string, reportId: string): Promise<{ id: string; status: string; stage: string }> {
    return requestHosted(`reports/${encodeURIComponent(reportId)}/submit`, token, {
      method: "POST",
    });
  },
  getInvestigation(token: string, reportId: string, signal?: AbortSignal): Promise<HostedInvestigation> {
    return requestHosted<HostedInvestigation>(`investigations/${encodeURIComponent(reportId)}`, token, { signal });
  },
  getPhotoAccess(token: string, photoId: string, signal?: AbortSignal): Promise<{ url: string; expires_in: number }> {
    return requestHosted(`photos/${encodeURIComponent(photoId)}/access`, token, { signal });
  },
  getMatch(token: string, matchId: string, signal?: AbortSignal): Promise<HostedMatchDetail> {
    return requestHosted<HostedMatchDetail>(`matches/${encodeURIComponent(matchId)}`, token, { signal });
  },
  startClaim(token: string, matchId: string): Promise<{ id: string }> {
    return requestHosted(`matches/${encodeURIComponent(matchId)}/claims`, token, { method: "POST" });
  },
  getClaim(token: string, claimId: string, signal?: AbortSignal): Promise<HostedClaim> {
    return requestHosted<HostedClaim>(`claims/${encodeURIComponent(claimId)}`, token, { signal });
  },
  submitAnswers(
    token: string,
    claimId: string,
    answers: { question_id: string; text: string }[],
  ): Promise<{ id: string; status: string }> {
    return requestHosted(`claims/${encodeURIComponent(claimId)}/answers`, token, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ answers }),
    });
  },
  markNotificationRead(token: string, notificationId: string): Promise<{ id: string; read: boolean }> {
    return requestHosted(`notifications/${encodeURIComponent(notificationId)}`, token, {
      method: "PATCH",
    });
  },
  getHandover(token: string, handoverId: string, signal?: AbortSignal): Promise<HostedHandover> {
    return requestHosted<HostedHandover>(`handovers/${encodeURIComponent(handoverId)}`, token, { signal });
  },
  revealHandoverToken(token: string, handoverId: string): Promise<{ id: string; token: string }> {
    return requestHosted(`handovers/${encodeURIComponent(handoverId)}/token`, token, { method: "POST" });
  },
  listAdminCases(token: string, signal?: AbortSignal, cursor?: string | null): Promise<ReportPage> {
    return requestHosted<ReportPage>(pagePath("admin/cases", cursor), token, { signal });
  },
  listAdminClaims(token: string, signal?: AbortSignal): Promise<{ items: AdminClaimItem[] }> {
    return requestHosted("admin/claims", token, { signal });
  },
  getAdminClaimEvidence(token: string, claimId: string, signal?: AbortSignal): Promise<AdminClaimEvidence> {
    return requestHosted(`admin/claims/${encodeURIComponent(claimId)}/evidence`, token, { signal });
  },
  decideClaim(
    token: string,
    claimId: string,
    payload: { decision: "approve" | "reject" | "request_proof"; reason: string; collection_point: string; pickup_window: string },
  ): Promise<{ id: string; decision: string; handover_id: string | null }> {
    return requestHosted(`admin/claims/${encodeURIComponent(claimId)}/decision`, token, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },
  confirmHandover(
    token: string,
    handoverId: string,
    pickupToken: string,
  ): Promise<{ id: string; status: string; receipt_id: string }> {
    return requestHosted(`admin/handovers/${encodeURIComponent(handoverId)}/confirm`, token, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ token: pickupToken }),
    });
  },
};
