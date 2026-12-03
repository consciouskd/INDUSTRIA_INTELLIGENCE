import type {
  CommandCentreData,
  EvidenceFinding,
  OpportunityDetail,
  OpportunitySummary,
  PromoteCandidateResponse,
  ResearchAskResponse,
  ResearchNote,
  SourceRecord,
} from "@/types/domain";
import type { SystemStatusResponse } from "@/types/system";

export const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/$/, "") ?? "http://localhost:8000";

async function apiGet<T>(path: string): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    cache: "no-store",
  });
  if (!response.ok) {
    throw new Error(`HTTP ${response.status} on ${path}`);
  }
  return (await response.json()) as T;
}

async function apiPost<TReq, TRes>(path: string, body: TReq): Promise<TRes> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!response.ok) {
    throw new Error(`HTTP ${response.status} on ${path}`);
  }
  return (await response.json()) as TRes;
}

export function fetchSystemStatus(): Promise<SystemStatusResponse> {
  return apiGet<SystemStatusResponse>("/api/v1/system/status");
}

export function fetchCommandCentre(): Promise<CommandCentreData> {
  return apiGet<CommandCentreData>("/api/v1/command-centre");
}

export function fetchOpportunities(sector?: string): Promise<OpportunitySummary[]> {
  const query = sector ? `?sector=${encodeURIComponent(sector)}` : "";
  return apiGet<OpportunitySummary[]>(`/api/v1/opportunities${query}`);
}

export function fetchOpportunityDetail(opportunityId: string): Promise<OpportunityDetail> {
  return apiGet<OpportunityDetail>(`/api/v1/opportunities/${encodeURIComponent(opportunityId)}`);
}

export function fetchFindings(category?: string): Promise<EvidenceFinding[]> {
  const query = category ? `?category=${encodeURIComponent(category)}` : "";
  return apiGet<EvidenceFinding[]>(`/api/v1/findings${query}`);
}

export function fetchSources(): Promise<SourceRecord[]> {
  return apiGet<SourceRecord[]>("/api/v1/sources");
}

export function askResearchCanvas(
  question: string,
  opportunityId?: string
): Promise<ResearchAskResponse> {
  return apiPost<{ question: string; opportunity_id?: string }, ResearchAskResponse>(
    "/api/v1/research/ask",
    opportunityId ? { question, opportunity_id: opportunityId } : { question }
  );
}

export function fetchResearchNotes(): Promise<ResearchNote[]> {
  return apiGet<ResearchNote[]>("/api/v1/research/notes");
}

export function createResearchNote(payload: {
  title: string;
  body: string;
  pinned_finding_ids: string[];
  opportunity_id?: string;
}): Promise<ResearchNote> {
  return apiPost<typeof payload, ResearchNote>("/api/v1/research/notes", payload);
}

export function promoteFindingToCandidate(payload: {
  finding_id: string;
  title: string;
  sector: string;
  rationale: string;
}): Promise<PromoteCandidateResponse> {
  return apiPost<typeof payload, PromoteCandidateResponse>(
    "/api/v1/research/promote-candidate",
    payload
  );
}
