export interface ProviderHealth {
  provider: string;
  status: "ok" | "degraded" | "unavailable";
  paid_api_required: boolean;
  detail: string;
}

export interface SystemStatusResponse {
  app_name: string;
  app_env: string;
  spec_version: string;
  status: "ok";
  data_mode: "illustrative_fixture" | "live_db";
  ai_provider: ProviderHealth;
  timestamp_utc: string;
}
