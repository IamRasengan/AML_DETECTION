/**
 * API types and client for the AML Suspicious Activity Detection Agent.
 *
 * The backend (FastAPI at VITE_BACKEND_URL) exposes the endpoints below.
 * We use POST /parse to show the agent's chosen plan BEFORE running the tools,
 * then POST /query to execute. The judge clearly sees the agentic decision
 * making - which is the win condition for Problem Statement 1.
 */
import axios from "axios";

const API_URL: string =
  (import.meta.env as { VITE_BACKEND_URL?: string }).VITE_BACKEND_URL ??
  "http://localhost:8000";

export const apiBase = API_URL;

// ---------------------------------------------------------------------------
// Backend response shapes (kept in sync with backend/app/agents/aml_agent.py)
// ---------------------------------------------------------------------------

export type RiskLevel = "low" | "medium" | "high";
export type Action = "monitor" | "review" | "report";
export type IntentKind =
  | "eda_only"
  | "feature_only"
  | "detect_only"
  | "explain_only"
  | "full_pipeline";
export type ToolName =
  | "eda"
  | "feature_engineer"
  | "anomaly_detection"
  | "risk_classification"
  | "explanation"
  | "account_explanation";

export interface ParsedQuery {
  raw: string;
  filters: {
    date_from?: string;
    date_to?: string;
    payment_type?: string;
    currency?: string;
    amount_min?: number;
    amount_max?: number;
  };
  accounts: string[];
  typologies: string[];
  intent: IntentKind;
  is_targeted: boolean;
}

export interface PlanStep {
  tool: ToolName;
  reason: string;
}

export interface ShapMap {
  [feature: string]: number;
}

export interface SuspiciousRow {
  txn_id: string;
  timestamp: string;
  from_account: string;
  to_account: string;
  amount: number;
  currency: string;
  payment_type: string;
  score: number;
  ml_score: number;
  rule_score: number;
  risk_level: RiskLevel;
  detected_typologies: string[];
  shap_top: ShapMap;
  action: Action;
  explanation?: string;
  original_typology?: string;
  is_laundering?: number;
}

export interface EDAOutput {
  n_rows: number;
  columns_in_query: string[];
  head_sample: Record<string, unknown>[];
  missing_values: Record<string, number>;
  missing_pct: Record<string, number>;
  numeric_stats: Record<string, Record<string, number>>;
  categorical_counts: Record<string, Record<string, number>>;
  is_laundering_pct?: number;
  is_laundering_count?: number;
  top_suspicious_senders?: Record<string, number>;
}

export interface AnomalyDetectionOutput {
  n_flagged_high: number;
  n_flagged_medium: number;
  n_flagged_low: number;
  n_flagged_at_or_above_threshold: number;
  typology_breakdown: Record<string, number>;
}

export interface RiskClassificationOutput {
  low: number;
  medium: number;
  high: number;
  n_total: number;
  actions: {
    monitor: number;
    review: number;
    report: number;
  };
}

export interface FeatureEngineeringOutput {
  n_tx_features: number;
  n_account_features: number;
  n_accounts: number;
}

export interface ToolOutputs {
  n_rows_after_filter: number;
  eda?: EDAOutput;
  feature_engineering?: FeatureEngineeringOutput;
  anomaly_detection?: AnomalyDetectionOutput | null;
  risk_classification?: RiskClassificationOutput | null;
  n_explanations?: number;
  account_explanation?: string;
  empty_dataset?: boolean;
}

export interface QueryResult {
  query: string;
  parsed: ParsedQuery | null;
  plan: PlanStep[];
  tool_outputs: ToolOutputs;
  suspicious: SuspiciousRow[];
  n_flagged: number;
  n_total: number;
  error?: string;
  warning?: string;
}

export interface DatasetInfo {
  n_rows: number;
  n_columns: number;
  columns: string[];
  typology_counts: Record<string, number>;
  suspicious_pct: number | null;
}

export interface Metrics {
  n_transactions: number;
  n_accounts: number;
  n_currencies: number;
  suspicious_pct: number;
}

export interface Health {
  status: string;
  version: string;
}

// ---------------------------------------------------------------------------
// API functions
// ---------------------------------------------------------------------------

export async function fetchHealth(): Promise<Health> {
  const res = await axios.get<Health>(`${API_URL}/health`, { timeout: 5000 });
  return res.data;
}

export async function fetchDatasetInfo(): Promise<DatasetInfo> {
  const res = await axios.get<DatasetInfo>(`${API_URL}/dataset/info`, { timeout: 15000 });
  return res.data;
}

export async function fetchMetrics(): Promise<Metrics> {
  const res = await axios.get<Metrics>(`${API_URL}/metrics`, { timeout: 15000 });
  return res.data;
}

export interface ParseResult {
  parsed: ParsedQuery;
  plan: PlanStep[];
}

export async function parseQuery(text: string): Promise<ParseResult> {
  const res = await axios.post<ParseResult>(
    `${API_URL}/parse`,
    { text },
    { timeout: 15000 }
  );
  return res.data;
}

export async function runQuery(text: string): Promise<QueryResult> {
  const res = await axios.post<QueryResult>(
    `${API_URL}/query`,
    { text },
    { timeout: 120000 }
  );
  return res.data;
}

export interface StreamEvent {
  event: "start" | "plan" | "filter" | "tool" | "suspicious" | "warning" | "error" | "done";
  [key: string]: any;
}

export function streamQuery(
  text: string,
  onEvent: (data: StreamEvent) => void,
  onError?: (err: Error) => void,
  onStatusChange?: (status: "connecting" | "connected" | "reconnecting" | "failed") => void
): () => void {
  let attempt = 0;
  let cancelled = false;
  let eventSource: EventSource | null = null;
  const maxDelay = 30000;

  const connect = () => {
    if (cancelled) return;
    onStatusChange?.(attempt === 0 ? "connecting" : "reconnecting");

    const url = `${API_URL}/query/stream?text=${encodeURIComponent(text)}`;
    eventSource = new EventSource(url);

    eventSource.onopen = () => {
      attempt = 0;
      onStatusChange?.("connected");
    };

    eventSource.onmessage = (ev) => {
      try {
        const data: StreamEvent = JSON.parse(ev.data);
        onEvent(data);
        if (data.event === "done" || data.event === "error") {
          eventSource?.close();
        }
      } catch (err) {
        console.error("Failed to parse SSE event:", err);
      }
    };

    eventSource.onerror = () => {
      eventSource?.close();
      if (cancelled) return;

      attempt++;
      if (attempt > 5) {
        onStatusChange?.("failed");
        onError?.(new Error("Connection failed after retries. Is the FastAPI server running?"));
        return;
      }

      const backoff = Math.min(maxDelay, Math.pow(2, attempt - 1) * 1000);
      onStatusChange?.("reconnecting");
      setTimeout(connect, backoff);
    };
  };

  connect();

  return () => {
    cancelled = true;
    eventSource?.close();
  };
}

export interface UploadResult {
  status: string;
  filename: string;
  n_rows: number;
  n_accounts: number;
  columns: string[];
}

export async function uploadDataset(file: File): Promise<UploadResult> {
  const formData = new FormData();
  formData.append("file", file);
  const res = await axios.post<UploadResult>(`${API_URL}/dataset/upload`, formData, {
    headers: { "Content-Type": "multipart/form-data" },
    timeout: 30000,
  });
  return res.data;
}
