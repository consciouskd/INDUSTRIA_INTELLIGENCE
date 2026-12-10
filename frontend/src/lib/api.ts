import type {
  AgentRunRecord,
  CommandCentreData,
  CompareSelection,
  DeduplicationReport,
  EvidenceFinding,
  ExternalSourceRegistryItem,
  ExternalSyncRunItem,
  FeasibilityComputeRequest,
  FeasibilityContextResponse,
  FeasibilityScenarioDetail,
  FindingReviewRequest,
  FindingReviewResponse,
  HsConcordanceItem,
  HsConcordanceResolution,
  ImportFlowData,
  ManufacturingEvaluationResponse,
  MaterialToMarketChainResponse,
  MineralSupplyMatrixResponse,
  OpportunityApprovalRequest,
  OpportunityApprovalResponse,
  OpportunityDetail,
  OpportunitySummary,
  PinnedEvidence,
  PolicyAuthority,
  PolicyInstrumentType,
  PolicyRegulationItem,
  PolicyReviewRequest,
  PromoteCandidateResponse,
  RecyclingRouteComparisonResponse,
  ResearchAskResponse,
  ResearchHistoryItem,
  ResearchNote,
  ScoreScenarioRequest,
  ScoreScenarioResponse,
  SectorVertical,
  SharedPipelineRunResponse,
  SourceRecord,
  TradeAnalyticsResponse,
  UsgsSyncRequest,
  UsgsSyncResponse,
} from "@/types/domain";
import type { SystemStatusResponse } from "@/types/system";

export const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/$/, "") ?? "http://localhost:8000";

export class ApiHttpError extends Error {
  readonly status: number;
  readonly detail: unknown;

  constructor(status: number, path: string, detail: unknown) {
    const message =
      typeof detail === "object" && detail !== null && "message" in detail
        ? String((detail as { message: unknown }).message)
        : typeof detail === "string"
          ? detail
          : `HTTP ${status} on ${path}`;
    super(message);
    this.name = "ApiHttpError";
    this.status = status;
    this.detail = detail;
  }
}

async function parseErrorDetail(response: Response): Promise<unknown> {
  try {
    const data = (await response.json()) as { detail?: unknown };
    return data?.detail ?? data;
  } catch {
    return null;
  }
}

async function apiGet<T>(path: string): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    cache: "no-store",
  });
  if (!response.ok) {
    throw new ApiHttpError(response.status, path, await parseErrorDetail(response));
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
    throw new ApiHttpError(response.status, path, await parseErrorDetail(response));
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
    throw new ApiHttpError(response.status, path, await parseErrorDetail(response));
  }
  return (await response.json()) as TRes;
}

async function apiDelete<TRes>(path: string): Promise<TRes> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    method: "DELETE",
  });
  if (!response.ok) {
    throw new ApiHttpError(response.status, path, await parseErrorDetail(response));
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

export interface FetchFindingsParams {
  page?: number;
  pageSize?: number;
  category?: string;
  agentId?: string;
  status?: string;
  conflictsOnly?: boolean;
  staleOnly?: boolean;
  search?: string;
  findingIds?: string[];
  sortBy?: "finding_id" | "retrieved_at" | "confidence_score" | "status";
  sortDir?: "asc" | "desc";
}

export function fetchFindingsPage(
  params: FetchFindingsParams = {}
): Promise<import("@/types/domain").FindingsPageResponse> {
  const qs = new URLSearchParams();
  if (params.page) qs.set("page", String(params.page));
  if (params.pageSize) qs.set("page_size", String(params.pageSize));
  if (params.category && params.category !== "all") qs.set("category", params.category);
  if (params.agentId && params.agentId !== "all") qs.set("agent_id", params.agentId);
  if (params.status && params.status !== "all") qs.set("status", params.status);
  if (params.conflictsOnly) qs.set("conflicts_only", "true");
  if (params.staleOnly) qs.set("stale_only", "true");
  if (params.search && params.search.trim()) qs.set("search", params.search.trim());
  if (params.findingIds && params.findingIds.length > 0) {
    qs.set("finding_ids", params.findingIds.join(","));
  }
  if (params.sortBy) qs.set("sort_by", params.sortBy);
  if (params.sortDir) qs.set("sort_dir", params.sortDir);
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return apiGet<import("@/types/domain").FindingsPageResponse>(`/api/v1/findings${suffix}`);
}

export async function fetchFindings(category?: string): Promise<EvidenceFinding[]> {
  const res = await fetchFindingsPage({ category, page: 1, pageSize: 50 });
  return res.items;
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

export function fetchAgentRunsPage(params?: {
  page?: number;
  pageSize?: number;
  agentId?: string;
  status?: string;
}): Promise<import("@/types/domain").AgentRunsPageResponse> {
  const qs = new URLSearchParams();
  if (params?.page) qs.set("page", String(params.page));
  if (params?.pageSize) qs.set("page_size", String(params.pageSize));
  if (params?.agentId && params.agentId !== "all") qs.set("agent_id", params.agentId);
  if (params?.status && params.status !== "all") qs.set("status", params.status);
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return apiGet<import("@/types/domain").AgentRunsPageResponse>(`/api/v1/agents/runs${suffix}`);
}

export async function fetchAgentRuns(agentId?: string): Promise<AgentRunRecord[]> {
  const res = await fetchAgentRunsPage({ agentId, page: 1, pageSize: 20 });
  return res.items;
}

export function runAdvancedRecyclingAgent(payload?: {
  verticals?: Array<"li_ion_lfp" | "solar_pv" | "ewaste_pcb">;
  use_live_literature?: boolean;
}): Promise<AgentRunRecord> {
  return apiPost<typeof payload, AgentRunRecord>(
    "/api/v1/agents/advanced-recycling/run",
    payload ?? {}
  );
}

export function fetchRecyclingRoutes(params?: {
  vertical?: string;
  material?: string;
}): Promise<RecyclingRouteComparisonResponse> {
  const qs = new URLSearchParams();
  if (params?.vertical) qs.set("vertical", params.vertical);
  if (params?.material) qs.set("material", params.material);
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return apiGet<RecyclingRouteComparisonResponse>(`/api/v1/recycling/routes${suffix}`);
}

export function runManufacturingOpportunityAgent(payload?: {
  corridors?: Array<"li_ion_cathode_battery" | "solar_pv" | "ewaste_pcb">;
  refresh_upstream?: boolean;
}): Promise<AgentRunRecord> {
  return apiPost<typeof payload, AgentRunRecord>(
    "/api/v1/agents/manufacturing-opportunity/run",
    payload ?? {}
  );
}

export function fetchManufacturingOpportunities(): Promise<ManufacturingEvaluationResponse> {
  return apiGet<ManufacturingEvaluationResponse>("/api/v1/manufacturing/opportunities");
}

export function runSharedIntelligencePipeline(payload?: {
  use_live_comtrade?: boolean;
  use_live_literature?: boolean;
  periods?: string[];
}): Promise<SharedPipelineRunResponse> {
  return apiPost<typeof payload, SharedPipelineRunResponse>(
    "/api/v1/intelligence/pipeline/run",
    payload ?? {}
  );
}

export function fetchMaterialToMarketChain(
  corridorId = "corridor-li-ion-lfp"
): Promise<MaterialToMarketChainResponse> {
  return apiGet<MaterialToMarketChainResponse>(
    `/api/v1/intelligence/material-chain?corridor_id=${encodeURIComponent(corridorId)}`
  );
}

export function fetchWorkspaceDuplicates(): Promise<DeduplicationReport> {
  return apiGet<DeduplicationReport>("/api/v1/intelligence/duplicates");
}

export function reviewFinding(
  findingId: string,
  payload: FindingReviewRequest
): Promise<FindingReviewResponse> {
  return apiPost<FindingReviewRequest, FindingReviewResponse>(
    `/api/v1/findings/${encodeURIComponent(findingId)}/review`,
    payload
  );
}

export function reviewOpportunity(
  opportunityId: string,
  payload: OpportunityApprovalRequest
): Promise<OpportunityApprovalResponse> {
  return apiPost<OpportunityApprovalRequest, OpportunityApprovalResponse>(
    `/api/v1/opportunities/${encodeURIComponent(opportunityId)}/review`,
    payload
  );
}

export function simulateScoreScenario(
  opportunityId: string,
  payload: ScoreScenarioRequest
): Promise<ScoreScenarioResponse> {
  return apiPost<ScoreScenarioRequest, ScoreScenarioResponse>(
    `/api/v1/opportunities/${encodeURIComponent(opportunityId)}/score-scenario`,
    payload
  );
}

export function fetchFeasibilityContext(
  opportunityId: string
): Promise<FeasibilityContextResponse> {
  return apiGet<FeasibilityContextResponse>(
    `/api/v1/feasibility/context/${encodeURIComponent(opportunityId)}`
  );
}

export function evaluateFeasibilityScenario(
  payload: FeasibilityComputeRequest
): Promise<FeasibilityScenarioDetail> {
  return apiPost<FeasibilityComputeRequest, FeasibilityScenarioDetail>(
    "/api/v1/feasibility/evaluate",
    payload
  );
}

export function fetchFeasibilityScenarios(
  opportunityId?: string
): Promise<FeasibilityScenarioDetail[]> {
  const qs = opportunityId ? `?opportunity_id=${encodeURIComponent(opportunityId)}` : "";
  return apiGet<FeasibilityScenarioDetail[]>(`/api/v1/feasibility/scenarios${qs}`);
}

export function deleteFeasibilityScenario(
  scenarioId: string
): Promise<{ deleted: boolean; scenario_id: string }> {
  return apiDelete<{ deleted: boolean; scenario_id: string }>(
    `/api/v1/feasibility/scenarios/${encodeURIComponent(scenarioId)}`
  );
}


export function fetchSourceRegistry(domain?: string): Promise<ExternalSourceRegistryItem[]> {
  const qs = domain ? `?domain=${encodeURIComponent(domain)}` : "";
  return apiGet<ExternalSourceRegistryItem[]>(`/api/v1/sources/registry${qs}`);
}

export function fetchSyncRuns(sourceKey?: string, limit = 30): Promise<ExternalSyncRunItem[]> {
  const params = new URLSearchParams();
  if (sourceKey) params.set("source_key", sourceKey);
  params.set("limit", String(limit));
  return apiGet<ExternalSyncRunItem[]>(`/api/v1/sources/sync-runs?${params.toString()}`);
}

export function fetchStrategicHsCatalog(
  sectorVertical?: SectorVertical
): Promise<HsConcordanceItem[]> {
  const qs = sectorVertical ? `?sector_vertical=${encodeURIComponent(sectorVertical)}` : "";
  return apiGet<HsConcordanceItem[]>(`/api/v1/trade/catalog${qs}`);
}

export function resolveHsConcordance(code: string): Promise<HsConcordanceResolution> {
  return apiGet<HsConcordanceResolution>(
    `/api/v1/trade/concordance/${encodeURIComponent(code.trim())}`
  );
}

export function fetchTradeAnalytics(
  sectorVertical?: SectorVertical,
  includeIllustrative = true
): Promise<TradeAnalyticsResponse> {
  const params = new URLSearchParams();
  if (sectorVertical) params.set("sector_vertical", sectorVertical);
  params.set("include_illustrative", String(includeIllustrative));
  return apiGet<TradeAnalyticsResponse>(`/api/v1/trade/analytics?${params.toString()}`);
}

export function fetchPolicyRegulations(
  authority?: PolicyAuthority,
  instrumentType?: PolicyInstrumentType
): Promise<PolicyRegulationItem[]> {
  const params = new URLSearchParams();
  if (authority) params.set("authority", authority);
  if (instrumentType) params.set("instrument_type", instrumentType);
  const qs = params.toString();
  return apiGet<PolicyRegulationItem[]>(`/api/v1/policy/regulations${qs ? `?${qs}` : ""}`);
}

export function reviewPolicyRegulation(
  regulationId: string,
  payload: PolicyReviewRequest
): Promise<PolicyRegulationItem> {
  return apiPost<PolicyReviewRequest, PolicyRegulationItem>(
    `/api/v1/policy/regulations/${encodeURIComponent(regulationId)}/review`,
    payload
  );
}


export function syncUsgsMinerals(payload: UsgsSyncRequest = {}): Promise<UsgsSyncResponse> {
  return apiPost<UsgsSyncRequest, UsgsSyncResponse>(
    "/api/v1/ingestion/minerals/usgs-sync",
    payload
  );
}

export function fetchMineralsMatrix(): Promise<MineralSupplyMatrixResponse> {
  return apiGet<MineralSupplyMatrixResponse>("/api/v1/minerals/matrix");
}

export function fetchIbmMineralsStatus(): Promise<
  import("@/types/domain").IbmMineralsStatusResponse
> {
  return apiGet<import("@/types/domain").IbmMineralsStatusResponse>(
    "/api/v1/minerals/india-status"
  );
}

export function importIbmMinerals(
  payload: import("@/types/domain").IbmIngestRequest
): Promise<import("@/types/domain").IbmIngestResponse> {
  return apiPost<
    import("@/types/domain").IbmIngestRequest,
    import("@/types/domain").IbmIngestResponse
  >("/api/v1/ingestion/minerals/ibm-import", payload);
}
