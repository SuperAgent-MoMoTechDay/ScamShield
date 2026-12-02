import { AuthApiError, getApiBaseUrl, requestJson } from "./auth";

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
  context_module?: ChatbotModuleType | null;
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

  if (module === "stock") {
    const cfFit =
      report.cashflow_fit && typeof report.cashflow_fit === "object"
        ? (report.cashflow_fit as Record<string, unknown>)
        : null;
    const sc =
      report.fundamental_scorecard && typeof report.fundamental_scorecard === "object"
        ? (report.fundamental_scorecard as Record<string, unknown>)
        : null;
    const qm =
      report.quant_metrics && typeof report.quant_metrics === "object"
        ? (report.quant_metrics as Record<string, unknown>)
        : null;

    const rawVerdict =
      typeof report.suitability_status === "string"
        ? report.suitability_status
        : cfFit && typeof cfFit.suitability_status === "string"
          ? cfFit.suitability_status
          : null;
    const stockVerdictLabels: Record<string, string> = {
      SUITABLE: "Phù hợp ví tiền",
      CAUTION: "Cần cân nhắc kỹ",
      NOT_SUITABLE: "Chưa phù hợp lúc này",
      BLOCKED: "Không nên mua lúc này",
    };
    const verdictLabel = rawVerdict ? stockVerdictLabels[rawVerdict] ?? rawVerdict : null;

    const symbol =
      typeof report.symbol === "string" && report.symbol.trim()
        ? report.symbol.trim().toUpperCase()
        : "mã này";
    const hasCashflow = Boolean(
      (report.personal_cashflow && typeof report.personal_cashflow === "object") ||
        report.cashflow_checked
    );

    const summaryParts: string[] = [];
    if (verdictLabel) summaryParts.push(verdictLabel);
    if (sc && typeof sc.overall_score === "number") {
      summaryParts.push(`Cơ bản ${sc.overall_score.toFixed(1)}/100`);
    }
    if (qm && typeof qm.quant_stability_score === "number") {
      summaryParts.push(`Độ êm giá ${qm.quant_stability_score.toFixed(1)}/100`);
    }
    if (hasCashflow) summaryParts.push("Kèm dòng tiền cá nhân");

    return {
      module,
      module_label: CHATBOT_MODULE_LABELS[module] ?? "Cổ phiếu VN50",
      title: title.trim().slice(0, 200) || `Phân tích cổ phiếu ${symbol}`,
      conversation_id: sanitizeDocId(conversationId),
      analysis_id: sanitizeDocId(analysisId),
      verdict: rawVerdict,
      verdict_label: verdictLabel,
      risk_score: null,
      summary: summaryParts.join(" · ") || "Đã nhập báo cáo cổ phiếu để hỏi đáp",
      source: "inline",
      starter_questions: hasCashflow
        ? [
            `Với dòng tiền hiện tại của tôi, mức tiền dự định mua ${symbol} có an toàn không và nên chia đợt thế nào?`,
            `Tóm tắt dễ hiểu điểm mạnh, điểm yếu và rủi ro giá đáng chú ý nhất của ${symbol}?`,
            `Nếu gặp tháng xấu nhất và thu nhập giảm cùng lúc thì quỹ dự phòng của tôi bị ảnh hưởng ra sao?`,
          ]
        : [
            `Tóm tắt dễ hiểu điểm mạnh, điểm yếu và rủi ro giá đáng chú ý nhất của ${symbol}?`,
            `Giải thích dễ hiểu vùng biến động 1 tháng tới và các chỉ số tài chính chính của ${symbol}?`,
            `Với mức tiền dự định mua ${symbol}, tôi cần lưu ý những rủi ro nào trước khi đặt lệnh?`,
          ],
    };
  }

  if (module === "gold") {
    const cfFit =
      report.cashflow_fit && typeof report.cashflow_fit === "object"
        ? (report.cashflow_fit as Record<string, unknown>)
        : null;
    const order =
      report.order_reality && typeof report.order_reality === "object"
        ? (report.order_reality as Record<string, unknown>)
        : null;
    const quant =
      report.quant && typeof report.quant === "object"
        ? (report.quant as Record<string, unknown>)
        : null;
    const quantSummary =
      quant?.summary && typeof quant.summary === "object"
        ? (quant.summary as Record<string, unknown>)
        : null;

    const rawVerdict =
      typeof report.suitability_status === "string"
        ? report.suitability_status
        : cfFit && typeof cfFit.suitability_status === "string"
          ? cfFit.suitability_status
          : null;
    const goldVerdictLabels: Record<string, string> = {
      SUITABLE: "Phù hợp ví tiền",
      CAUTION: "Cần cân nhắc kỹ",
      NOT_SUITABLE: "Chưa phù hợp lúc này",
      BLOCKED: "Không nên mua lúc này",
    };
    const verdictLabel = rawVerdict ? goldVerdictLabels[rawVerdict] ?? rawVerdict : null;
    const productName =
      typeof report.product_name === "string" && report.product_name.trim()
        ? report.product_name.trim()
        : "loại vàng này";
    const hasCashflow = Boolean(
      (report.personal_cashflow && typeof report.personal_cashflow === "object") ||
        report.cashflow_checked
    );

    const summaryParts: string[] = [];
    if (verdictLabel) summaryParts.push(verdictLabel);
    if (order && typeof order.spread_pct === "number") {
      summaryParts.push(`Chênh lệch ${order.spread_pct.toFixed(2)}%`);
    }
    if (quantSummary && typeof quantSummary.probability_of_loss_after_spread === "number") {
      summaryParts.push(
        `XS lỗ ${(quantSummary.probability_of_loss_after_spread * 100).toFixed(1)}%`
      );
    }
    if (hasCashflow) summaryParts.push("Kèm dòng tiền cá nhân");

    return {
      module,
      module_label: CHATBOT_MODULE_LABELS[module] ?? "Thị trường vàng",
      title: title.trim().slice(0, 200) || `Phân tích vàng — ${productName}`,
      conversation_id: sanitizeDocId(conversationId),
      analysis_id: sanitizeDocId(analysisId),
      verdict: rawVerdict,
      verdict_label: verdictLabel,
      risk_score: null,
      summary: summaryParts.join(" · ") || "Đã nhập báo cáo phân tích vàng để hỏi đáp",
      source: "inline",
      starter_questions: hasCashflow
        ? [
            `Với dòng tiền cá nhân hiện tại, tôi có nên mua ${productName} với mức tiền này không và nên mua khoảng bao nhiêu chỉ/lượng?`,
            `Chênh lệch mua–bán hiện tại của ${productName} có đang quá rộng không, giá cần tăng bao nhiêu để hòa vốn?`,
            `Nếu giá vàng giảm theo kịch bản xấu nhất hoặc tôi cần tiền đột xuất thì quỹ dự phòng bị ảnh hưởng thế nào?`,
          ]
        : [
            `Chênh lệch mua–bán hôm nay của ${productName} có đang giãn rộng bất thường không?`,
            `Giải thích dễ hiểu xác suất lỗ sau chênh lệch và kịch bản cú sốc kép lịch sử của ${productName}?`,
            `Tôi nên nắm giữ ${productName} bao lâu để hạn chế bị chênh lệch mua–bán ăn mòn lợi nhuận?`,
          ],
    };
  }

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

export interface ChatStreamMetaEvent {
  intent?: ChatbotIntentType;
  used_llm?: boolean;
  model?: string | null;
  conversation_id?: string | null;
  report_meta?: ReportContextMeta | null;
}

export interface ChatStreamCallbacks {
  onMeta?: (meta: ChatStreamMetaEvent) => void;
  onDelta: (text: string) => void;
}

function sanitizeChatRequest(payload: ChatbotChatRequest): ChatbotChatRequest {
  return {
    message: payload.message.trim().slice(0, 4000),
    mode: payload.mode ?? "auto",
    context_module: payload.context_module ?? null,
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
            content: item.content.trim().slice(0, 3000),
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

  return requestJson<ChatbotChatResponse>("/api/chatbot/chat", {
    method: "POST",
    headers,
    body: JSON.stringify(sanitizeChatRequest(payload)),
  });
}

function parseSseFrame(rawFrame: string): { event: string; data: string } | null {
  let eventName = "message";
  const dataLines: string[] = [];
  for (const rawLine of rawFrame.split(/\r?\n/)) {
    if (!rawLine || rawLine.startsWith(":")) continue;
    if (rawLine.startsWith("event:")) {
      eventName = rawLine.slice(6).trim() || "message";
    } else if (rawLine.startsWith("data:")) {
      dataLines.push(rawLine.slice(5).trimStart());
    }
  }
  if (dataLines.length === 0) return null;
  return { event: eventName, data: dataLines.join("\n") };
}

export async function sendChatMessageStream(
  payload: ChatbotChatRequest,
  idToken: string | null | undefined,
  callbacks: ChatStreamCallbacks,
  signal?: AbortSignal
): Promise<ChatbotChatResponse> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    Accept: "text/event-stream",
  };
  if (idToken) {
    headers.Authorization = `Bearer ${idToken}`;
  }

  let response: Response;
  try {
    response = await fetch(`${getApiBaseUrl()}/api/chatbot/chat/stream`, {
      method: "POST",
      headers,
      body: JSON.stringify(sanitizeChatRequest(payload)),
      signal,
    });
  } catch (err) {
    if (
      signal?.aborted ||
      (err instanceof DOMException && err.name === "AbortError")
    ) {
      throw err;
    }
    throw new AuthApiError(
      "Không kết nối được tới máy chủ API. Hãy kiểm tra backend (port 8000) đã chạy chưa.",
      0,
      "NETWORK_ERROR"
    );
  }

  if (!response.ok) {
    let detail = response.statusText || "Request failed";
    try {
      const body = (await response.json()) as { detail?: string };
      if (typeof body.detail === "string" && body.detail.trim()) {
        detail = body.detail.trim();
      }
    } catch {
      // ignore non-JSON error body
    }
    throw new AuthApiError(detail, response.status, detail);
  }

  const contentType = (response.headers.get("content-type") || "").toLowerCase();
  if (!contentType.includes("text/event-stream") || !response.body) {
    const jsonRes = (await response.json()) as ChatbotChatResponse;
    if (jsonRes.reply) {
      callbacks.onDelta(jsonRes.reply);
    }
    return jsonRes;
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";
  let accumulated = "";
  const streamState: {
    doneResponse: ChatbotChatResponse | null;
    lastMeta: ChatStreamMetaEvent | null;
  } = {
    doneResponse: null,
    lastMeta: null,
  };

  const processFrame = (rawFrame: string) => {
    const parsed = parseSseFrame(rawFrame);
    if (!parsed) return;
    let obj: Record<string, unknown>;
    try {
      obj = JSON.parse(parsed.data) as Record<string, unknown>;
    } catch {
      return;
    }

    if (parsed.event === "meta") {
      streamState.lastMeta = obj as ChatStreamMetaEvent;
      callbacks.onMeta?.(streamState.lastMeta);
    } else if (parsed.event === "delta") {
      const text = typeof obj.text === "string" ? obj.text : "";
      if (text) {
        accumulated += text;
        callbacks.onDelta(text);
      }
    } else if (parsed.event === "done") {
      streamState.doneResponse = obj as unknown as ChatbotChatResponse;
    } else if (parsed.event === "error") {
      const detail =
        typeof obj.detail === "string" && obj.detail.trim()
          ? obj.detail.trim()
          : "Không thể kết nối dịch vụ AI lúc này. Vui lòng thử lại.";
      const code = typeof obj.status === "number" ? obj.status : 502;
      throw new AuthApiError(detail, code, detail);
    }
  };

  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      const frames = buffer.split(/\r?\n\r?\n/);
      buffer = frames.pop() ?? "";
      for (const frame of frames) {
        if (frame.trim()) {
          processFrame(frame);
        }
      }
    }

    buffer += decoder.decode();
    if (buffer.trim()) {
      for (const frame of buffer.split(/\r?\n\r?\n/)) {
        if (frame.trim()) {
          processFrame(frame);
        }
      }
    }
  } finally {
    reader.releaseLock();
  }

  if (streamState.doneResponse) {
    return streamState.doneResponse;
  }

  if (accumulated.trim()) {
    const meta = streamState.lastMeta;
    return {
      reply: accumulated.trim(),
      intent: meta?.intent ?? "general",
      suggested_modules: [],
      follow_up_questions: [],
      used_llm: meta?.used_llm ?? true,
      model: meta?.model ?? null,
      history_window_used: 0,
      conversation_id:
        meta?.conversation_id ??
        response.headers.get("X-Chatbot-Conversation-Id"),
      persistence_scheduled: false,
      report_meta: meta?.report_meta ?? null,
    };
  }

  throw new AuthApiError(
    "Không nhận được phản hồi từ trợ lý AI. Vui lòng thử lại.",
    502,
    "EMPTY_STREAM"
  );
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
