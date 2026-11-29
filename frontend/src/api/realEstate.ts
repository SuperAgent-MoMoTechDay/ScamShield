import { getApiBaseUrl, requestJson } from "./auth";

export const MAX_REAL_ESTATE_FILES = 12;
export const MAX_REAL_ESTATE_BYTES = 20 * 1024 * 1024;
export const ACCEPTED_REAL_ESTATE_MIME_TYPES = new Set([
  "application/pdf",
  "image/png",
  "image/jpeg",
]);
export const ACCEPTED_REAL_ESTATE_EXTENSIONS = [".pdf", ".png", ".jpg", ".jpeg"] as const;

export type RealEstateDocumentType =
  | "land_certificate"
  | "deposit_contract"
  | "sale_contract"
  | "project_document"
  | "other"
  | (string & {});

export type LegalCheckStatus =
  | "not_checked"
  | "verified"
  | "warning"
  | "unknown"
  | (string & {});

export type RiskVerdict = "SAFE" | "MEDIUM" | "HIGH" | "CRITICAL" | (string & {});

export type RiskSeverity = "low" | "medium" | "high" | "critical" | (string & {});

export type PlanningStatus =
  | "disabled"
  | "missing_location"
  | "unavailable"
  | "no_sources"
  | "sources_found"
  | "decision_reference_matched"
  | (string & {});

export interface RealEstatePropertyInfo {
  property_type: string | null;
  address: string | null;
  parcel_number: string | null;
  map_sheet_number: string | null;
  area_m2: number | null;
  residential_area_m2: number | null;
  land_use_type: string | null;
  land_use_expiry: string | null;
  coordinates_vn2000?: [number, number][] | number[][];
  [key: string]: unknown;
}

export interface RealEstateLegalInfo {
  owner_name: string | null;
  ownership_type: string | null;
  ownership_verified: LegalCheckStatus;
  mortgage_status: LegalCheckStatus;
  dispute_status: LegalCheckStatus;
  planning_status: LegalCheckStatus;
  transfer_eligibility: LegalCheckStatus;
  [key: string]: unknown;
}

export interface RealEstateInvestmentInfo {
  asking_price_vnd: number | null;
  deposit_vnd: number | null;
  payment_deadline: string | null;
  notarization_deadline: string | null;
  penalty_terms: string | null;
  [key: string]: unknown;
}

export interface PlanningReference {
  decision_number: string;
  issue_date: string;
  project_name: string;
}

export interface TriggeredRuleItem {
  rule_id: string;
  severity: RiskSeverity;
  title: string;
  detail: string;
  evidence_fields?: string[];
  verification_item?: string | null;
}

export interface LlmRiskFinding {
  category: string;
  severity: RiskSeverity;
  description: string;
  source_page: number | null;
  evidence_text: string | null;
  requires_verification?: boolean;
  counted_in_score?: boolean;
}

export interface CompanyVerificationResult {
  company_name: string | null;
  tax_id?: string | null;
  exists_status?: "active" | "inactive" | "not_found" | "mismatch" | "unknown" | (string & {});
  tax_id_matches_name?: boolean | null;
  company_status?: string | null;
  scam_alert_level?: "none" | "warning" | "high" | (string & {});
  scam_alerts?: string[];
  summary: string;
  sources: string[];
}

export interface PlanningSourceItem {
  title: string;
  url: string;
  snippet: string;
  decision_reference_matched: boolean;
}

export interface RealEstateReport {
  page_count: number;
  document: {
    document_type: RealEstateDocumentType;
    property_info: RealEstatePropertyInfo;
    legal_info: RealEstateLegalInfo;
    investment_info: RealEstateInvestmentInfo;
    missing_information: string[];
    planning_reference?: PlanningReference;
  };
  risk: {
    pipeline_type?: string;
    risk_score: number;
    verdict: RiskVerdict;
    triggered_rules: TriggeredRuleItem[];
    llm_risk_findings: LlmRiskFinding[];
    verification_checklist?: string[];
    company_verification?: CompanyVerificationResult;
  };
  planning: {
    status: PlanningStatus;
    sources: PlanningSourceItem[];
  };
  verification_checklist: string[];
}

export class RealEstateApiError extends Error {
  status: number;
  detail: string;

  constructor(message: string, status: number, detail = message) {
    super(message);
    this.name = "RealEstateApiError";
    this.status = status;
    this.detail = detail;
  }
}

export function isSupportedRealEstateFile(file: File): boolean {
  if (file.type && ACCEPTED_REAL_ESTATE_MIME_TYPES.has(file.type.toLowerCase())) {
    return true;
  }
  const lower = file.name.toLowerCase();
  return ACCEPTED_REAL_ESTATE_EXTENSIONS.some((ext) => lower.endsWith(ext));
}

export interface AnalyzeRealEstateOptions {
  signal?: AbortSignal;
  idToken?: string;
  conversationId?: string | null;
  conversationTitle?: string | null;
}

export interface AnalyzeRealEstateResult {
  report: RealEstateReport;
  conversationId: string | null;
  analysisId: string | null;
}

export async function analyzeRealEstate(
  files: File[],
  includeWeb: boolean,
  options?: AnalyzeRealEstateOptions
): Promise<AnalyzeRealEstateResult> {
  const body = new FormData();
  files.forEach((file) => body.append("files", file));
  body.set("include_web", String(includeWeb));
  if (options?.conversationId) {
    body.set("conversation_id", options.conversationId);
  }
  if (options?.conversationTitle?.trim()) {
    body.set("conversation_title", options.conversationTitle.trim().slice(0, 200));
  }

  const headers: Record<string, string> = {};
  if (options?.idToken?.trim()) {
    headers.Authorization = `Bearer ${options.idToken.trim()}`;
  }

  let response: Response;
  try {
    response = await fetch(`${getApiBaseUrl()}/api/real-estate/analyze`, {
      method: "POST",
      headers,
      body,
      signal: options?.signal,
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") {
      throw err;
    }
    throw new RealEstateApiError(
      "Không kết nối được với máy chủ phân tích hồ sơ. Vui lòng kiểm tra kết nối mạng hoặc trạng thái backend và thử lại.",
      0
    );
  }

  const result = await response.json().catch(() => null);
  if (!response.ok || !result?.document || !result?.planning || !result?.risk) {
    const detail =
      typeof result?.detail === "string"
        ? result.detail
        : "Chưa nhận được kết quả rà soát hợp lệ từ hệ thống. Hãy thử lại.";
    throw new RealEstateApiError(detail, response.status, detail);
  }

  return {
    report: result as RealEstateReport,
    conversationId: response.headers.get("X-Real-Estate-Conversation-Id"),
    analysisId: response.headers.get("X-Real-Estate-Analysis-Id"),
  };
}

/* ==========================================================================
   Real Estate Conversation History APIs (Bearer Firebase ID Token)
   - POST /api/real-estate/conversations
   - GET  /api/real-estate/conversations
   - GET  /api/real-estate/conversations/{id}/messages
   - GET  /api/real-estate/conversations/{id}/analyses/{analysis_id}
   ========================================================================== */

export interface RealEstateConversation {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
  last_message_preview: string;
  latest_analysis_id: string | null;
  active_analysis_id: string | null;
  archived: boolean;
  schema_version: number;
}

export interface RealEstateConversationListResponse {
  items: RealEstateConversation[];
  next_page_token: string | null;
}

export interface RealEstateAttachment {
  attachment_id: string;
  filename: string;
  content_type: string;
  size_bytes: number;
  order: number;
  storage_path: string | null;
}

export type RealEstateMessageRole = "user" | "assistant";
export type RealEstateMessageType =
  | "text"
  | "document_upload"
  | "analysis_result";
export type RealEstateMessageStatus =
  | "pending"
  | "streaming"
  | "completed"
  | "failed";

export interface RealEstateMessage {
  id: string;
  role: RealEstateMessageRole;
  type: RealEstateMessageType;
  content: string | null;
  attachments: RealEstateAttachment[];
  analysis_ids: string[];
  reply_to_message_id: string | null;
  request_id: string | null;
  status: RealEstateMessageStatus;
  created_at: string;
}

export interface RealEstateMessageListResponse {
  items: RealEstateMessage[];
  next_page_token: string | null;
}

export type RealEstateAnalysisStatus = "processing" | "completed" | "failed";

export interface RealEstateAnalysisError {
  code: string;
  message: string;
}

export interface RealEstateAnalysis {
  id: string;
  source_message_id: string;
  request_id: string;
  status: RealEstateAnalysisStatus;
  include_web: boolean;
  created_at: string;
  completed_at: string | null;
  result: RealEstateReport | null;
  error: RealEstateAnalysisError | null;
  schema_version: number;
}

export interface RealEstateHistoryListOptions {
  limit?: number;
  pageToken?: string | null;
  signal?: AbortSignal;
}

function buildPaginationQuery(options?: {
  limit?: number;
  pageToken?: string | null;
}): string {
  const params = new URLSearchParams();
  if (typeof options?.limit === "number") {
    params.set("limit", String(options.limit));
  }
  if (options?.pageToken) {
    params.set("page_token", options.pageToken);
  }
  const qs = params.toString();
  return qs ? `?${qs}` : "";
}

export async function createRealEstateConversation(
  idToken: string,
  title?: string,
  options?: { signal?: AbortSignal }
): Promise<RealEstateConversation> {
  const trimmed = title?.trim();
  const payload = trimmed ? { title: trimmed.slice(0, 200) } : {};

  return requestJson<RealEstateConversation>("/api/real-estate/conversations", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${idToken.trim()}`,
    },
    body: JSON.stringify(payload),
    signal: options?.signal,
  });
}

export async function listRealEstateConversations(
  idToken: string,
  options?: RealEstateHistoryListOptions
): Promise<RealEstateConversationListResponse> {
  const query = buildPaginationQuery(options);
  return requestJson<RealEstateConversationListResponse>(
    `/api/real-estate/conversations${query}`,
    {
      method: "GET",
      headers: {
        Authorization: `Bearer ${idToken.trim()}`,
      },
      signal: options?.signal,
    }
  );
}

export async function listRealEstateMessages(
  idToken: string,
  conversationId: string,
  options?: RealEstateHistoryListOptions
): Promise<RealEstateMessageListResponse> {
  const query = buildPaginationQuery(options);
  return requestJson<RealEstateMessageListResponse>(
    `/api/real-estate/conversations/${encodeURIComponent(conversationId)}/messages${query}`,
    {
      method: "GET",
      headers: {
        Authorization: `Bearer ${idToken.trim()}`,
      },
      signal: options?.signal,
    }
  );
}

export async function getRealEstateAnalysis(
  idToken: string,
  conversationId: string,
  analysisId: string,
  options?: { signal?: AbortSignal }
): Promise<RealEstateAnalysis> {
  return requestJson<RealEstateAnalysis>(
    `/api/real-estate/conversations/${encodeURIComponent(conversationId)}/analyses/${encodeURIComponent(analysisId)}`,
    {
      method: "GET",
      headers: {
        Authorization: `Bearer ${idToken.trim()}`,
      },
      signal: options?.signal,
    }
  );
}

const SHORT_DOC_TYPE_TITLES: Record<string, string> = {
  land_certificate: "Sổ đỏ / GCN",
  deposit_contract: "HĐ đặt cọc",
  sale_contract: "HĐ mua bán",
  project_document: "Hồ sơ dự án",
  other: "Hồ sơ BĐS",
};

export function buildRealEstateConversationTitle(
  report: RealEstateReport,
  fallbackFilename?: string
): string {
  const docPrefix =
    SHORT_DOC_TYPE_TITLES[report.document.document_type] ?? "Hồ sơ BĐS";
  const address = report.document.property_info.address?.trim();
  const projectName = report.document.planning_reference?.project_name?.trim();
  const parcel = report.document.property_info.parcel_number?.trim();
  const cleanFile = fallbackFilename
    ? fallbackFilename.replace(/\.[^.]+$/, "").trim()
    : "";

  const subject =
    address ||
    projectName ||
    (parcel ? `Thửa ${parcel}` : "") ||
    cleanFile ||
    `Thẩm định ${new Date().toLocaleDateString("vi-VN")}`;

  const combined = `${docPrefix} — ${subject}`.replace(/\s+/g, " ").trim();
  return combined.slice(0, 200);
}
