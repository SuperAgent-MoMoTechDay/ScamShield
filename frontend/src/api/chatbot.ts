import { requestJson } from "./auth";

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

export interface PendingChatbotReportHandoff {
  module: ChatbotModuleType;
  title: string;
  conversationId?: string | null;
  analysisId?: string | null;
  report: Record<string, unknown>;
  savedAt: number;
}

const HANDOFF_STORAGE_KEY = "scamshield_chatbot_pending_report_v1";
const HANDOFF_TTL_MS = 10 * 60 * 1000;

export function savePendingChatbotReport(
  payload: Omit<PendingChatbotReportHandoff, "savedAt">
): void {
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
  const headers: Record<string, string> = {};
  if (idToken) {
    headers.Authorization = `Bearer ${idToken}`;
  }
  return requestJson<ChatbotChatResponse>("/api/chatbot/chat", {
    method: "POST",
    headers,
    body: JSON.stringify(payload),
  });
}

export async function detectChatbotModule(
  message: string,
  allowLlmFallback = false
): Promise<ChatbotChatResponse> {
  return requestJson<ChatbotChatResponse>("/api/chatbot/detect-module", {
    method: "POST",
    body: JSON.stringify({
      message,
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
      Authorization: `Bearer ${idToken}`,
    },
    body: JSON.stringify(payload),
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
