import type {
  AgentRunRecord,
  CommandCentreData,
  CompareSelection,
  EvidenceFinding,
  ImportFlowData,
  OpportunityDetail,
  OpportunitySummary,
  PinnedEvidence,
  PromoteCandidateResponse,
  ResearchAskResponse,
  ResearchHistoryItem,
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

async function apiPut<TReq, TRes>(path: string, body: TReq): Promise<TRes> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!response.ok) {
    throw new Error(`HTTP ${response.status} on ${path}`);
  }
  return (await response.json()) as TRes;
}

async function apiDelete<TRes>(path: string): Promise<TRes> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    method: "DELETE",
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

export function fetchResearchHistory(limit = 25): Promise<ResearchHistoryItem[]> {
  return apiGet<ResearchHistoryItem[]>(`/api/v1/research/history?limit=${limit}`);
}

export function fetchPinnedEvidence(): Promise<PinnedEvidence[]> {
  return apiGet<PinnedEvidence[]>("/api/v1/research/pins");
}

export function pinEvidenceFinding(findingId: string, note?: string): Promise<PinnedEvidence> {
  return apiPost<{ note?: string }, PinnedEvidence>(
    `/api/v1/research/pins/${encodeURIComponent(findingId)}`,
    note ? { note } : {}
  );
}

export function unpinEvidenceFinding(findingId: string): Promise<{ unpinned: boolean }> {
  return apiDelete<{ unpinned: boolean }>(`/api/v1/research/pins/${encodeURIComponent(findingId)}`);
}

export function fetchCompareSelection(): Promise<CompareSelection> {
  return apiGet<CompareSelection>("/api/v1/research/compare");
}

export function saveCompareSelection(opportunityIds: string[]): Promise<CompareSelection> {
  return apiPut<{ opportunity_ids: string[] }, CompareSelection>("/api/v1/research/compare", {
    opportunity_ids: opportunityIds,
  });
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

export function fetchImportFlows(params?: {
  period?: string;
  hs_code?: string;
  origin_filter?: string;
  min_china_share?: number;
}): Promise<ImportFlowData> {
  const qs = new URLSearchParams();
  if (params?.period) qs.set("period", params.period);
  if (params?.hs_code) qs.set("hs_code", params.hs_code);
  if (params?.origin_filter) qs.set("origin_filter", params.origin_filter);
  if (params?.min_china_share !== undefined) {
    qs.set("min_china_share", String(params.min_china_share));
  }
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return apiGet<ImportFlowData>(`/api/v1/trade/flows${suffix}`);
}

export function runImportIntelligenceAgent(payload?: {
  periods?: string[];
  hs_codes?: string[];
  use_live_comtrade?: boolean;
}): Promise<AgentRunRecord> {
  return apiPost<typeof payload, AgentRunRecord>(
    "/api/v1/agents/import-intelligence/run",
    payload ?? {}
  );
}

export function fetchAgentRuns(): Promise<AgentRunRecord[]> {
  return apiGet<AgentRunRecord[]>("/api/v1/agents/runs");
}
