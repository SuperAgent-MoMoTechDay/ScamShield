import { AuthApiError, requestJson } from "./auth";

export type ChatbotModuleType =
  | "fraud"
  | "real-estate"
  | "venture"
  | "cashflow"
  | "stock"
  | "gold"
  | "generic";

export type ImportableFirebaseModule = "real-estate" | "fraud" | "venture";
export type ChatbotIntentType = "module_routing" | "report_qa" | "general";
export type ChatbotModeType = "auto" | "module_router" | "report_qa";

export interface ChatHistoryTurn {
  role: "user" | "assistant";
  content: string;
}

export interface ModuleSuggestion {
  module: "fraud" | "real-estate" | "venture" | "cashflow" | "stock" | "gold";
  title: string;
  short_label: string;
  description: string;
  route: string;
  cta_label: string;
  available_in_ui: boolean;
  confidence: number;
  reason: string;
  prefill?: string | null;
}

export interface ReportContextMeta {
  module: ChatbotModuleType;
  module_label: string;
  title: string;
  conversation_id?: string | null;
  analysis_id?: string | null;
  verdict?: string | null;
  verdict_label?: string | null;
  risk_score?: number | null;
  summary: string;
  source: "firebase" | "inline";
  starter_questions: string[];
}

export interface InlineReportContextPayload {
  module: ChatbotModuleType;
  title?: string | null;
  conversation_id?: string | null;
  analysis_id?: string | null;
  report: Record<string, unknown>;
}

export interface ImportReportSourcePayload {
  module: ImportableFirebaseModule;
  conversation_id: string;
  analysis_id: string;
  title?: string | null;
}

export interface ChatbotChatRequest {
  message: string;
  mode?: ChatbotModeType;
  conversation_id?: string | null;
  conversation_title?: string | null;
  history?: ChatHistoryTurn[] | null;
  report_context?: InlineReportContextPayload | null;
  import_source?: ImportReportSourcePayload | null;
  persist_to_firebase?: boolean;
}

export interface ChatbotChatResponse {
  reply: string;
  intent: ChatbotIntentType;
  suggested_modules: ModuleSuggestion[];
  follow_up_questions: string[];
  used_llm: boolean;
  model?: string | null;
  history_window_used: number;
  conversation_id?: string | null;
  persistence_scheduled: boolean;
  report_meta?: ReportContextMeta | null;
}

export interface ImportReportRequest {
  module: ImportableFirebaseModule;
  conversation_id: string;
  analysis_id: string;
  title?: string | null;
  chatbot_conversation_id?: string | null;
  create_chatbot_conversation?: boolean;
}

export interface ImportReportResponse {
  report_meta: ReportContextMeta;
  report: Record<string, unknown>;
  chatbot_conversation_id?: string | null;
}

export interface ChatbotConversation {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
  last_message_preview: string;
  context_module?: string | null;
  context_conversation_id?: string | null;
  context_analysis_id?: string | null;
  context_title?: string | null;
  context_verdict?: string | null;
  context_risk_score?: number | null;
  context_summary?: string | null;
  context_snapshot?: Record<string, unknown> | null;
  archived: boolean;
  schema_version: number;
}

export interface ChatbotConversationListResponse {
  items: ChatbotConversation[];
  next_page_token: string | null;
}

export interface ChatbotMessageItem {
  id: string;
  role: "user" | "assistant";
  content: string;
  intent: ChatbotIntentType;
  suggested_modules: ModuleSuggestion[];
  follow_up_questions: string[];
  reply_to_message_id?: string | null;
  request_id?: string | null;
  created_at: string;
}

export interface ChatbotMessageListResponse {
  items: ChatbotMessageItem[];
  next_page_token: string | null;
}

export interface ActivePageReport {
  module: ChatbotModuleType;
  title: string;
  conversationId?: string | null;
  analysisId?: string | null;
  report: Record<string, unknown>;
}

export interface PendingChatbotReportHandoff extends ActivePageReport {
  savedAt: number;
}

export const CHATBOT_MODULE_LABELS: Record<string, string> = {
  fraud: "Kiểm tra hợp đồng",
  "real-estate": "Thẩm định BĐS",
  venture: "Tư vấn khởi nghiệp",
  cashflow: "Dòng tiền",
  stock: "Cổ phiếu VN50",
  gold: "Định lượng Vàng",
  generic: "Báo cáo ScamShield",
};

const VALID_DOC_ID_RE = /^[A-Za-z0-9_-]{1,128}$/;

function sanitizeDocId(value?: string | null): string | null {
  if (!value) return null;
  const trimmed = value.trim();
  return VALID_DOC_ID_RE.test(trimmed) ? trimmed : null;
}

export function buildInlineReportMeta(
  module: ChatbotModuleType,
  title: string,
  report: Record<string, unknown>,
  conversationId?: string | null,
  analysisId?: string | null
): ReportContextMeta {
  const risk =
    report.risk && typeof report.risk === "object"
      ? (report.risk as Record<string, unknown>)
      : null;
  const rawVerdict =
    typeof report.verdict === "string"
      ? report.verdict
      : risk && typeof risk.verdict === "string"
        ? risk.verdict
        : null;
  const rawScore =
    typeof report.risk_score === "number"
      ? report.risk_score
      : risk && typeof risk.risk_score === "number"
        ? risk.risk_score
        : null;

  const summaryParts: string[] = [];
  if (rawVerdict) summaryParts.push(`Kết luận: ${rawVerdict}`);
  if (rawScore !== null) summaryParts.push(`Điểm rủi ro: ${Math.round(rawScore)}/100`);

  const starterByModule: Record<string, string[]> = {
    "real-estate": [
      "Giải thích chi tiết các rủi ro pháp lý nghiêm trọng nhất trong hồ sơ BĐS này?",
      "Tôi cần xác minh những giấy tờ nào trước khi đặt cọc?",
      "Thông tin nào đang bị thiếu hoặc chưa rõ trong báo cáo này?",
    ],
    fraud: [
      "Những điều khoản nào trong hợp đồng này có dấu hiệu bất lợi hoặc rủi ro cao?",
      "Kết quả kiểm tra pháp nhân / doanh nghiệp trong báo cáo nói lên điều gì?",
      "Tôi nên yêu cầu sửa đổi hoặc xác minh những điểm nào trước khi ký?",
    ],
    venture: [
      "Giải thích kết quả mô phỏng Monte Carlo và điểm hòa vốn của phương án này?",
      "Các rủi ro lớn nhất khiến phương án dễ thua lỗ là gì?",
      "Tôi nên kiểm chứng phương án này với ngân sách thử nhỏ như thế nào?",
    ],
  };

  return {
    module,
    module_label: CHATBOT_MODULE_LABELS[module] ?? "Báo cáo ScamShield",
    title: title.trim().slice(0, 200) || "Báo cáo ScamShield",
    conversation_id: sanitizeDocId(conversationId),
    analysis_id: sanitizeDocId(analysisId),
    verdict: rawVerdict,
    verdict_label: rawVerdict,
    risk_score: rawScore,
    summary: summaryParts.join(" · ") || "Đã nhập dữ liệu báo cáo để hỏi đáp",
    source: "inline",
    starter_questions: starterByModule[module] ?? [
      "Tóm tắt các điểm rủi ro quan trọng nhất trong báo cáo này?",
      "Tôi cần xác minh thêm những điểm nào trước khi ra quyết định?",
    ],
  };
}

export function describeChatbotError(err: unknown, fallback: string): string {
  if (err instanceof AuthApiError) {
    if (err.status === 0) return err.message;
    if (err.status === 401) {
      return "Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.";
    }
    if (err.status === 403) {
      return "Chưa có quyền truy cập lịch sử trò chuyện trên Firebase (cần publish firestore.rules).";
    }
    if (err.status === 503 && err.detail && err.detail !== "Service Unavailable") {
      return err.detail;
    }
    if (err.status === 504) {
      return "Trợ lý AI phản hồi quá chậm. Vui lòng thử lại sau giây lát.";
    }
    if (err.detail && err.status >= 400 && err.status < 500) {
      // Surface concrete Vietnamese validation messages from backend when present
      if (/[àáảãạăằắẳẵặâầấẩẫậđèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵ]/i.test(err.detail)) {
        return err.detail;
      }
    }
    return err.message || fallback;
  }
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

const HANDOFF_STORAGE_KEY = "scamshield_chatbot_pending_report_v1";
const HANDOFF_TTL_MS = 10 * 60 * 1000;

export function savePendingChatbotReport(payload: ActivePageReport): void {
  try {
    const entry: PendingChatbotReportHandoff = {
      ...payload,
      savedAt: Date.now(),
    };
    window.sessionStorage.setItem(HANDOFF_STORAGE_KEY, JSON.stringify(entry));
  } catch {
    // Ignore storage quota / private-mode restrictions; URL query fallback still works for logged-in users.
  }
}

export function consumePendingChatbotReport(): PendingChatbotReportHandoff | null {
  try {
    const raw = window.sessionStorage.getItem(HANDOFF_STORAGE_KEY);
    if (!raw) return null;
    window.sessionStorage.removeItem(HANDOFF_STORAGE_KEY);
    const parsed = JSON.parse(raw) as PendingChatbotReportHandoff;
    if (
      !parsed ||
      typeof parsed !== "object" ||
      typeof parsed.savedAt !== "number" ||
      Date.now() - parsed.savedAt > HANDOFF_TTL_MS ||
      !parsed.report ||
      typeof parsed.report !== "object"
    ) {
      return null;
    }
    return parsed;
  } catch {
    return null;
  }
}

export function buildChatbotReportUrl(options: {
  module: ImportableFirebaseModule;
  conversationId?: string | null;
  analysisId?: string | null;
  title?: string | null;
}): string {
  const params = new URLSearchParams();
  if (options.conversationId && options.analysisId) {
    params.set("importModule", options.module);
    params.set("importConversation", options.conversationId);
    params.set("importAnalysis", options.analysisId);
    if (options.title) {
      params.set("importTitle", options.title.slice(0, 140));
    }
  }
  const qs = params.toString();
  return qs ? `/chatbot?${qs}` : "/chatbot";
}

export async function sendChatMessage(
  payload: ChatbotChatRequest,
  idToken?: string | null
): Promise<ChatbotChatResponse> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
  };
  if (idToken) {
    headers.Authorization = `Bearer ${idToken}`;
  }

  const sanitizedBody: ChatbotChatRequest = {
    message: payload.message.trim().slice(0, 4000),
    mode: payload.mode ?? "auto",
    conversation_id: sanitizeDocId(payload.conversation_id),
    conversation_title: payload.conversation_title
      ? payload.conversation_title.trim().slice(0, 200)
      : null,
    history: Array.isArray(payload.history)
      ? payload.history
          .filter((item) => item.content && item.content.trim().length > 0)
          .slice(-10)
          .map((item) => ({
            role: item.role,
            content: item.content.trim().slice(0, 12000),
          }))
      : null,
    report_context: payload.report_context
      ? {
          module: payload.report_context.module,
          title: payload.report_context.title
            ? payload.report_context.title.trim().slice(0, 200)
            : null,
          conversation_id: sanitizeDocId(payload.report_context.conversation_id),
          analysis_id: sanitizeDocId(payload.report_context.analysis_id),
          report: payload.report_context.report,
        }
      : null,
    import_source: payload.import_source ?? null,
    persist_to_firebase: payload.persist_to_firebase ?? true,
  };

  return requestJson<ChatbotChatResponse>("/api/chatbot/chat", {
    method: "POST",
    headers,
    body: JSON.stringify(sanitizedBody),
  });
}

export async function detectChatbotModule(
  message: string,
  allowLlmFallback = false
): Promise<ChatbotChatResponse> {
  return requestJson<ChatbotChatResponse>("/api/chatbot/detect-module", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      message: message.trim().slice(0, 2000),
      allow_llm_fallback: allowLlmFallback,
    }),
  });
}

export async function importReportForChatbot(
  payload: ImportReportRequest,
  idToken: string
): Promise<ImportReportResponse> {
  return requestJson<ImportReportResponse>("/api/chatbot/import-report", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${idToken}`,
    },
    body: JSON.stringify({
      ...payload,
      title: payload.title ? payload.title.trim().slice(0, 200) : null,
      chatbot_conversation_id: sanitizeDocId(payload.chatbot_conversation_id),
    }),
  });
}

export async function listChatbotConversations(
  idToken: string,
  options?: { limit?: number; pageToken?: string | null }
): Promise<ChatbotConversationListResponse> {
  const params = new URLSearchParams();
  params.set("limit", String(options?.limit ?? 30));
  if (options?.pageToken) {
    params.set("page_token", options.pageToken);
  }
  return requestJson<ChatbotConversationListResponse>(
    `/api/chatbot/conversations?${params.toString()}`,
    {
      method: "GET",
      headers: {
        Authorization: `Bearer ${idToken}`,
      },
    }
  );
}

export async function getChatbotConversation(
  idToken: string,
  conversationId: string
): Promise<ChatbotConversation> {
  return requestJson<ChatbotConversation>(
    `/api/chatbot/conversations/${encodeURIComponent(conversationId)}`,
    {
      method: "GET",
      headers: {
        Authorization: `Bearer ${idToken}`,
      },
    }
  );
}

export async function listChatbotMessages(
  idToken: string,
  conversationId: string,
  options?: { limit?: number; pageToken?: string | null }
): Promise<ChatbotMessageListResponse> {
  const params = new URLSearchParams();
  params.set("limit", String(options?.limit ?? 50));
  if (options?.pageToken) {
    params.set("page_token", options.pageToken);
  }
  return requestJson<ChatbotMessageListResponse>(
    `/api/chatbot/conversations/${encodeURIComponent(conversationId)}/messages?${params.toString()}`,
    {
      method: "GET",
      headers: {
        Authorization: `Bearer ${idToken}`,
      },
    }
  );
}
