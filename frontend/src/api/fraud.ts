import { getApiBaseUrl, requestJson } from "./auth";
import type {
  CompanyVerificationResult,
  RiskSeverity,
  RiskVerdict,
  TriggeredRuleItem,
} from "./realEstate";

export const MAX_FRAUD_FILES = 12;
export const MAX_FRAUD_PAGES = 20;
export const MAX_FRAUD_BYTES = 20 * 1024 * 1024;
export const MAX_FRAUD_TEXT_LENGTH = 200_000;

export const ACCEPTED_FRAUD_MIME_TYPES = new Set([
  "application/pdf",
  "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  "text/plain",
  "text/markdown",
  "image/png",
  "image/jpeg",
  "image/webp",
]);

export const ACCEPTED_FRAUD_EXTENSIONS = [
  ".pdf",
  ".docx",
  ".txt",
  ".md",
  ".png",
  ".jpg",
  ".jpeg",
  ".webp",
] as const;

export type FraudContractType =
  | "investment_contract"
  | "employment_contract"
  | "rental_contract";

export type FraudDocumentType = FraudContractType | "real_estate";

export type FraudOperation = "analyze_file" | "analyze_text" | "evaluate";

export type FraudVerificationOrigin =
  | "backend_lookup"
  | "client_supplied"
  | "none";

export type FraudRiskVerdict = RiskVerdict;
export type FraudRiskSeverity = RiskSeverity;
export type FraudTriggeredRule = TriggeredRuleItem;
export type FraudCompanyVerification = CompanyVerificationResult;

export interface FraudLlmFinding {
  category?: string;
  severity: FraudRiskSeverity;
  description: string;
  evidence?: string | null;
  evidence_text?: string | null;
  source_page?: number | null;
  requires_verification?: boolean;
  counted_in_score?: boolean;
}

export interface FraudRiskEvaluation {
  pipeline_type: FraudDocumentType | (string & {});
  risk_score: number;
  verdict: FraudRiskVerdict;
  triggered_rules: FraudTriggeredRule[];
  llm_risk_findings: FraudLlmFinding[];
  verification_checklist?: string[];
  company_verification?: FraudCompanyVerification | null;
}

export interface FraudReportMeta {
  include_web?: boolean;
  model?: string | null;
  latency_s?: number | null;
  company_verification_latency_s?: number | null;
  rule_config_hash?: string | null;
  operation?: FraudOperation | string;
  [key: string]: unknown;
}

export interface FraudReport {
  contract_type?: FraudDocumentType | (string & {});
  document: Record<string, unknown>;
  risk: FraudRiskEvaluation;
  company_verification: FraudCompanyVerification | null;
  verification_checklist: string[];
  file_count?: number | null;
  meta?: FraudReportMeta;
}

export class FraudApiError extends Error {
  status: number;
  detail: string;

  constructor(message: string, status: number, detail = message) {
    super(message);
    this.name = "FraudApiError";
    this.status = status;
    this.detail = detail;
  }
}

export function isSupportedFraudFile(file: File): boolean {
  if (file.type && ACCEPTED_FRAUD_MIME_TYPES.has(file.type.toLowerCase())) {
    return true;
  }
  const lower = file.name.toLowerCase();
  return ACCEPTED_FRAUD_EXTENSIONS.some((ext) => lower.endsWith(ext));
}

export interface FraudAnalysisRequestOptions {
  signal?: AbortSignal;
  idToken?: string;
  conversationId?: string | null;
  conversationTitle?: string | null;
}

export interface FraudAnalysisCallResult {
  report: FraudReport;
  documentType: FraudDocumentType;
  operation: FraudOperation;
  conversationId: string | null;
  analysisId: string | null;
}

function extractApiErrorDetail(payload: unknown, fallback: string): string {
  if (!payload || typeof payload !== "object") return fallback;
  const detail = (payload as { detail?: unknown }).detail;
  if (typeof detail === "string" && detail.trim()) {
    return detail;
  }
  if (Array.isArray(detail) && detail.length > 0) {
    const first = detail[0];
    if (first && typeof first === "object" && "msg" in first) {
      const msg = (first as { msg?: unknown }).msg;
      if (typeof msg === "string" && msg.trim()) return msg;
    }
  }
  return fallback;
}

function normalizeDocumentType(
  raw: unknown,
  fallback: FraudDocumentType = "investment_contract"
): FraudDocumentType {
  if (
    raw === "investment_contract" ||
    raw === "employment_contract" ||
    raw === "rental_contract" ||
    raw === "real_estate"
  ) {
    return raw;
  }
  return fallback;
}

/**
 * Main Endpoint 1: POST /api/fraud/contracts/analyze-file
 * Upload PDF/DOCX/TXT/MD/PNG/JPEG/WEBP -> OCR/Text -> LLM Extraction -> Company Verification -> Fraud Rules
 */
export async function analyzeFraudContractFiles(
  contractType: FraudContractType,
  files: File[],
  includeWeb: boolean,
  options?: FraudAnalysisRequestOptions
): Promise<FraudAnalysisCallResult> {
  const body = new FormData();
  body.set("contract_type", contractType);
  body.set("include_web", String(includeWeb));
  files.forEach((file) => body.append("files", file));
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
    response = await fetch(`${getApiBaseUrl()}/api/fraud/contracts/analyze-file`, {
      method: "POST",
      headers,
      body,
      signal: options?.signal,
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") {
      throw err;
    }
    throw new FraudApiError(
      "Không kết nối được với máy chủ phân tích hợp đồng. Vui lòng kiểm tra kết nối mạng hoặc trạng thái backend và thử lại.",
      0
    );
  }

  const payload = await response.json().catch(() => null);
  if (!response.ok || !payload?.document || !payload?.risk) {
    const detail = extractApiErrorDetail(
      payload,
      "Chưa nhận được kết quả rà soát hợp lệ từ hệ thống. Hãy thử lại."
    );
    throw new FraudApiError(detail, response.status, detail);
  }

  const report: FraudReport = {
    contract_type: payload.contract_type ?? contractType,
    document: payload.document,
    risk: payload.risk,
    company_verification:
      payload.company_verification ?? payload.risk.company_verification ?? null,
    verification_checklist: Array.isArray(payload.verification_checklist)
      ? payload.verification_checklist
      : Array.isArray(payload.risk.verification_checklist)
        ? payload.risk.verification_checklist
        : [],
    file_count:
      typeof payload.file_count === "number" ? payload.file_count : files.length,
    meta: {
      ...(payload.meta ?? {}),
      include_web: includeWeb,
      operation: "analyze_file",
    },
  };

  return {
    report,
    documentType: normalizeDocumentType(
      payload.contract_type ?? payload.risk?.pipeline_type,
      contractType
    ),
    operation: "analyze_file",
    conversationId: response.headers.get("X-Fraud-Conversation-Id"),
    analysisId: response.headers.get("X-Fraud-Analysis-Id"),
  };
}

/**
 * Main Endpoint 2: POST /api/fraud/contracts/analyze-text
 * Analyze raw contract text -> LLM Extraction -> Company Verification -> Fraud Rules
 */
export async function analyzeFraudContractText(
  contractType: FraudContractType,
  contractText: string,
  includeWeb: boolean,
  options?: FraudAnalysisRequestOptions
): Promise<FraudAnalysisCallResult> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
  };
  if (options?.idToken?.trim()) {
    headers.Authorization = `Bearer ${options.idToken.trim()}`;
  }

  const requestBody: Record<string, unknown> = {
    contract_type: contractType,
    contract_text: contractText,
    include_web: includeWeb,
  };
  if (options?.conversationId) {
    requestBody.conversation_id = options.conversationId;
  }
  if (options?.conversationTitle?.trim()) {
    requestBody.conversation_title = options.conversationTitle.trim().slice(0, 200);
  }

  let response: Response;
  try {
    response = await fetch(`${getApiBaseUrl()}/api/fraud/contracts/analyze-text`, {
      method: "POST",
      headers,
      body: JSON.stringify(requestBody),
      signal: options?.signal,
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") {
      throw err;
    }
    throw new FraudApiError(
      "Không kết nối được với máy chủ phân tích hợp đồng. Vui lòng kiểm tra kết nối mạng hoặc trạng thái backend và thử lại.",
      0
    );
  }

  const payload = await response.json().catch(() => null);
  if (!response.ok || !payload?.document || !payload?.risk) {
    const detail = extractApiErrorDetail(
      payload,
      "Chưa nhận được kết quả rà soát văn bản hợp lệ. Hãy thử lại."
    );
    throw new FraudApiError(detail, response.status, detail);
  }

  const report: FraudReport = {
    contract_type: payload.contract_type ?? contractType,
    document: payload.document,
    risk: payload.risk,
    company_verification:
      payload.company_verification ?? payload.risk.company_verification ?? null,
    verification_checklist: Array.isArray(payload.verification_checklist)
      ? payload.verification_checklist
      : Array.isArray(payload.risk.verification_checklist)
        ? payload.risk.verification_checklist
        : [],
    file_count: null,
    meta: {
      ...(payload.meta ?? {}),
      include_web: includeWeb,
      operation: "analyze_text",
    },
  };

  return {
    report,
    documentType: normalizeDocumentType(
      payload.contract_type ?? payload.risk?.pipeline_type,
      contractType
    ),
    operation: "analyze_text",
    conversationId: response.headers.get("X-Fraud-Conversation-Id"),
    analysisId: response.headers.get("X-Fraud-Analysis-Id"),
  };
}

/**
 * Main Endpoint 3: POST /api/fraud/evaluate
 * Deterministic rule evaluation (+ optional Gate 2 web verification) on extracted document JSON
 */
export async function evaluateFraudDocument(
  documentPayload: Record<string, unknown>,
  params: {
    documentType?: FraudDocumentType | null;
    includeWeb: boolean;
    companyVerification?: FraudCompanyVerification | null;
  },
  options?: FraudAnalysisRequestOptions
): Promise<FraudAnalysisCallResult> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
  };
  if (options?.idToken?.trim()) {
    headers.Authorization = `Bearer ${options.idToken.trim()}`;
  }

  const requestBody: Record<string, unknown> = {
    document: documentPayload,
    include_web: params.includeWeb,
  };
  if (params.documentType) {
    requestBody.document_type = params.documentType;
  }
  if (params.companyVerification) {
    requestBody.company_verification = params.companyVerification;
  }
  if (options?.conversationId) {
    requestBody.conversation_id = options.conversationId;
  }
  if (options?.conversationTitle?.trim()) {
    requestBody.conversation_title = options.conversationTitle.trim().slice(0, 200);
  }

  let response: Response;
  try {
    response = await fetch(`${getApiBaseUrl()}/api/fraud/evaluate`, {
      method: "POST",
      headers,
      body: JSON.stringify(requestBody),
      signal: options?.signal,
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") {
      throw err;
    }
    throw new FraudApiError(
      "Không kết nối được với máy chủ chấm điểm gian lận. Vui lòng kiểm tra kết nối mạng hoặc trạng thái backend và thử lại.",
      0
    );
  }

  const payload = await response.json().catch(() => null);
  if (!response.ok || !payload || typeof payload.risk_score !== "number") {
    const detail = extractApiErrorDetail(
      payload,
      "Không thể chấm điểm rủi ro từ JSON tài liệu đã cung cấp."
    );
    throw new FraudApiError(detail, response.status, detail);
  }

  const risk = payload as FraudRiskEvaluation;
  const resolvedType = normalizeDocumentType(
    risk.pipeline_type,
    params.documentType ?? "investment_contract"
  );

  const report: FraudReport = {
    contract_type: resolvedType,
    document: documentPayload,
    risk,
    company_verification:
      risk.company_verification ?? params.companyVerification ?? null,
    verification_checklist: Array.isArray(risk.verification_checklist)
      ? risk.verification_checklist
      : [],
    file_count: null,
    meta: {
      include_web: params.includeWeb,
      operation: "evaluate",
    },
  };

  return {
    report,
    documentType: resolvedType,
    operation: "evaluate",
    conversationId: response.headers.get("X-Fraud-Conversation-Id"),
    analysisId: response.headers.get("X-Fraud-Analysis-Id"),
  };
}

/* ==========================================================================
   Fraud Detection Conversation History APIs (Bearer Firebase ID Token)
   - POST /api/fraud/conversations
   - GET  /api/fraud/conversations
   - GET  /api/fraud/conversations/{id}/messages
   - GET  /api/fraud/conversations/{id}/analyses/{analysis_id}
   ========================================================================== */

export interface FraudConversation {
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

export interface FraudConversationListResponse {
  items: FraudConversation[];
  next_page_token: string | null;
}

export interface FraudAttachment {
  attachment_id: string;
  filename: string;
  content_type: string;
  size_bytes: number;
  order: number;
  storage_path: string | null;
}

export type FraudMessageRole = "user" | "assistant";
export type FraudMessageType =
  | "text"
  | "document_upload"
  | "structured_input"
  | "analysis_result";
export type FraudMessageStatus = "pending" | "streaming" | "completed" | "failed";

export interface FraudMessage {
  id: string;
  role: FraudMessageRole;
  type: FraudMessageType;
  content: string | null;
  attachments: FraudAttachment[];
  analysis_ids: string[];
  reply_to_message_id: string | null;
  request_id: string | null;
  status: FraudMessageStatus;
  created_at: string;
}

export interface FraudMessageListResponse {
  items: FraudMessage[];
  next_page_token: string | null;
}

export type FraudAnalysisStatus = "processing" | "completed" | "failed";

export interface FraudAnalysisError {
  code: string;
  message: string;
}

export interface FraudAnalysis {
  id: string;
  source_message_id: string;
  request_id: string;
  operation: FraudOperation;
  document_type: FraudDocumentType;
  status: FraudAnalysisStatus;
  include_web: boolean;
  verification_origin: FraudVerificationOrigin;
  created_at: string;
  completed_at: string | null;
  result: FraudReport | null;
  error: FraudAnalysisError | null;
  schema_version: number;
}

export interface FraudHistoryListOptions {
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

export async function createFraudConversation(
  idToken: string,
  title?: string,
  options?: { signal?: AbortSignal }
): Promise<FraudConversation> {
  const trimmed = title?.trim();
  const payload = trimmed ? { title: trimmed.slice(0, 200) } : {};

  return requestJson<FraudConversation>("/api/fraud/conversations", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${idToken.trim()}`,
    },
    body: JSON.stringify(payload),
    signal: options?.signal,
  });
}

export async function listFraudConversations(
  idToken: string,
  options?: FraudHistoryListOptions
): Promise<FraudConversationListResponse> {
  const query = buildPaginationQuery(options);
  return requestJson<FraudConversationListResponse>(
    `/api/fraud/conversations${query}`,
    {
      method: "GET",
      headers: {
        Authorization: `Bearer ${idToken.trim()}`,
      },
      signal: options?.signal,
    }
  );
}

export async function listFraudMessages(
  idToken: string,
  conversationId: string,
  options?: FraudHistoryListOptions
): Promise<FraudMessageListResponse> {
  const query = buildPaginationQuery(options);
  return requestJson<FraudMessageListResponse>(
    `/api/fraud/conversations/${encodeURIComponent(conversationId)}/messages${query}`,
    {
      method: "GET",
      headers: {
        Authorization: `Bearer ${idToken.trim()}`,
      },
      signal: options?.signal,
    }
  );
}

export async function getFraudAnalysis(
  idToken: string,
  conversationId: string,
  analysisId: string,
  options?: { signal?: AbortSignal }
): Promise<FraudAnalysis> {
  return requestJson<FraudAnalysis>(
    `/api/fraud/conversations/${encodeURIComponent(conversationId)}/analyses/${encodeURIComponent(analysisId)}`,
    {
      method: "GET",
      headers: {
        Authorization: `Bearer ${idToken.trim()}`,
      },
      signal: options?.signal,
    }
  );
}

const DOC_TYPE_SHORT_TITLES: Record<FraudDocumentType, string> = {
  investment_contract: "HĐ đầu tư",
  employment_contract: "HĐ lao động",
  rental_contract: "HĐ thuê nhà",
  real_estate: "Hồ sơ BĐS",
};

function readStringField(obj: unknown, key: string): string {
  if (!obj || typeof obj !== "object") return "";
  const val = (obj as Record<string, unknown>)[key];
  return typeof val === "string" ? val.trim() : "";
}

export function buildFraudConversationTitle(
  documentType: FraudDocumentType,
  report: FraudReport,
  fallbackFilename?: string
): string {
  const prefix = DOC_TYPE_SHORT_TITLES[documentType] ?? "Kiểm tra gian lận";
  const doc = report.document ?? {};

  let subject = "";
  if (documentType === "investment_contract") {
    subject =
      readStringField(doc.parties, "counterparty_name") ||
      readStringField(doc.contract, "contract_type");
  } else if (documentType === "employment_contract") {
    subject =
      readStringField(doc.parties, "employer_name") ||
      readStringField(doc.parties, "job_title") ||
      readStringField(doc.contract, "contract_type");
  } else if (documentType === "rental_contract") {
    subject =
      readStringField(doc.parties_and_property, "property_address") ||
      readStringField(doc.parties_and_property, "landlord_name");
  } else if (documentType === "real_estate") {
    subject = readStringField(doc.property_info, "address");
  }

  if (!subject && fallbackFilename) {
    subject = fallbackFilename.replace(/\.[^.]+$/, "").trim();
  }

  if (!subject) {
    subject = `Rà soát ${new Date().toLocaleDateString("vi-VN")}`;
  }

  return `${prefix} — ${subject}`.replace(/\s+/g, " ").trim().slice(0, 200);
}
