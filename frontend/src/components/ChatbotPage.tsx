import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type KeyboardEvent,
} from "react";
import {
  ArrowRight,
  Buildings,
  ChatCircleDots,
  ClockCounterClockwise,
  CloudCheck,
  FileMagnifyingGlass,
  FileText,
  FolderOpen,
  Lightbulb,
  PaperPlaneRight,
  Plus,
  SignIn,
  Sparkle,
  Wallet,
  X,
} from "@phosphor-icons/react";
import type { AuthSession } from "../api/auth";
import {
  consumePendingChatbotReport,
  getChatbotConversation,
  importReportForChatbot,
  listChatbotConversations,
  listChatbotMessages,
  sendChatMessage,
  type ChatHistoryTurn,
  type ChatbotConversation,
  type ChatbotIntentType,
  type ChatbotModuleType,
  type ImportableFirebaseModule,
  type ModuleSuggestion,
  type ReportContextMeta,
} from "../api/chatbot";
import { listFraudConversations } from "../api/fraud";
import { listRealEstateConversations } from "../api/realEstate";
import { listVentureConversations } from "../api/venture";
import { describeHistoryError, formatVietnamDateTime } from "../utils/formatters";
import { buildCaseUrl, type WorkspaceModuleKey } from "../utils/workspaceRouting";
import type { AuthMode } from "./AuthView";
import { WorkspaceShell, type CommandCaseItem } from "./WorkspaceShell";
import { RichMarkdown } from "./chatbot/RichMarkdown";
import { StatusBadge, type BadgeTone } from "./workspace/StatusBadge";
import { WorkspaceDialog } from "./workspace/WorkspaceDialog";
import {
  WorkspaceErrorCallout,
  WorkspaceSkeletonRows,
} from "./workspace/AsyncState";
import "./ChatbotPage.css";

export interface ChatbotRouteParams {
  conversationId: string | null;
  importModule: ImportableFirebaseModule | null;
  importConversationId: string | null;
  importAnalysisId: string | null;
  importTitle: string | null;
}

interface ChatbotPageProps {
  session: AuthSession | null;
  routeParams: ChatbotRouteParams;
  onSyncConversationUrl: (conversationId: string | null, replace?: boolean) => void;
  onNavigate: (path: string) => void;
  onOpenAuth: (mode?: AuthMode) => void;
  onOpenCashflow: () => void;
  onLogout: () => void;
}

interface LocalChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  intent?: ChatbotIntentType;
  suggestedModules?: ModuleSuggestion[];
  followUpQuestions?: string[];
  createdAt?: string;
}

interface ActiveReportState {
  meta: ReportContextMeta;
  report: Record<string, unknown>;
}

interface ImportableReportOption {
  id: string;
  module: ImportableFirebaseModule;
  conversationId: string;
  analysisId: string;
  title: string;
  preview: string;
  updatedAt: string;
}

const MAX_HISTORY_WINDOW = 10;

const MODULE_LABELS: Record<string, string> = {
  fraud: "Kiểm tra hợp đồng",
  "real-estate": "Thẩm định BĐS",
  venture: "Tư vấn khởi nghiệp",
  cashflow: "Dòng tiền",
  stock: "Cổ phiếu VN50",
  gold: "Định lượng Vàng",
  generic: "Báo cáo ScamShield",
};

const QUICK_INTENT_STARTERS = [
  {
    title: "Kiểm tra hợp đồng thuê nhà / đầu tư",
    prompt: "Tôi có hợp đồng thuê nhà và đặt cọc, muốn kiểm tra các điều khoản bất lợi và dấu hiệu lừa đảo.",
  },
  {
    title: "Thẩm định sổ đỏ & quy hoạch BĐS",
    prompt: "Tôi chuẩn bị đặt cọc mua đất, muốn thẩm định sổ đỏ và kiểm tra pháp lý, quy hoạch.",
  },
  {
    title: "Kiểm chứng ý tưởng khởi nghiệp",
    prompt: "Mình định mở xe cà phê mang đi với vốn 15 triệu và làm 20 giờ/tuần, nên kiểm tra rủi ro thế nào?",
  },
  {
    title: "Tính hạn mức đầu tư & quỹ dự phòng",
    prompt: "Tôi muốn kiểm tra dòng tiền cá nhân và tính quỹ dự phòng 6 tháng trước khi đầu tư.",
  },
];

function verdictTone(verdict?: string | null): BadgeTone {
  if (!verdict) return "neutral";
  if (verdict === "SAFE" || verdict === "GO_WITH_GUARDRAILS") return "positive";
  if (verdict === "MEDIUM" || verdict === "CAUTION") return "warning";
  return "danger";
}

function moduleIcon(module: string) {
  if (module === "real-estate") return Buildings;
  if (module === "fraud") return FileMagnifyingGlass;
  if (module === "venture") return Lightbulb;
  if (module === "cashflow") return Wallet;
  return FileText;
}

function buildInlineReportMeta(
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
    module_label: MODULE_LABELS[module] ?? "Báo cáo ScamShield",
    title,
    conversation_id: conversationId ?? null,
    analysis_id: analysisId ?? null,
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

export function ChatbotPage({
  session,
  routeParams,
  onSyncConversationUrl,
  onNavigate,
  onOpenAuth,
  onOpenCashflow,
  onLogout,
}: ChatbotPageProps) {
  const [conversations, setConversations] = useState<ChatbotConversation[]>([]);
  const [conversationsLoading, setConversationsLoading] = useState(false);
  const [conversationsError, setConversationsError] = useState<string | null>(null);

  const [activeConversationId, setActiveConversationId] = useState<string | null>(
    routeParams.conversationId
  );
  const [messages, setMessages] = useState<LocalChatMessage[]>([]);
  const [messagesLoading, setMessagesLoading] = useState(false);

  const [activeReport, setActiveReport] = useState<ActiveReportState | null>(null);
  const [reportLoading, setReportLoading] = useState(false);

  const [inputValue, setInputValue] = useState("");
  const [sending, setSending] = useState(false);
  const [syncNotice, setSyncNotice] = useState<string | null>(null);
  const [pageError, setPageError] = useState<string | null>(null);
  const [externalNotice, setExternalNotice] = useState<string | null>(null);

  const [mobileHistoryOpen, setMobileHistoryOpen] = useState(false);
  const [importDialogOpen, setImportDialogOpen] = useState(false);
  const [importTab, setImportTab] = useState<ImportableFirebaseModule>("real-estate");
  const [importOptions, setImportOptions] = useState<ImportableReportOption[]>([]);
  const [importOptionsLoading, setImportOptionsLoading] = useState(false);
  const [importOptionsError, setImportOptionsError] = useState<string | null>(null);
  const [importingId, setImportingId] = useState<string | null>(null);

  const messagesEndRef = useRef<HTMLDivElement | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);
  const consumedHandoffRef = useRef(false);
  const lastImportedQueryKeyRef = useRef<string | null>(null);

  const scrollToBottom = useCallback(() => {
    window.requestAnimationFrame(() => {
      messagesEndRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
    });
  }, []);

  useEffect(() => {
    scrollToBottom();
  }, [messages.length, sending, scrollToBottom]);

  // 1. Consume pending report passed from "Hỏi AI" button on module pages (works for guests & authed users)
  useEffect(() => {
    if (consumedHandoffRef.current) return;
    const pending = consumePendingChatbotReport();
    if (pending) {
      consumedHandoffRef.current = true;
      const meta = buildInlineReportMeta(
        pending.module,
        pending.title,
        pending.report,
        pending.conversationId,
        pending.analysisId
      );
      setActiveReport({ meta, report: pending.report });
      setActiveConversationId(null);
      setMessages([]);
      setExternalNotice(
        `Đã nhập báo cáo "${pending.title}" từ phân hệ ${meta.module_label}. Bạn có thể đặt câu hỏi ngay bên dưới.`
      );
      if (pending.conversationId && pending.analysisId) {
        lastImportedQueryKeyRef.current = `${pending.module}:${pending.conversationId}:${pending.analysisId}`;
      }
    }
  }, []);

  // 2. If URL has importModule + importConversation + importAnalysis and no inline report loaded, GET from Firebase
  useEffect(() => {
    const { importModule, importConversationId, importAnalysisId, importTitle } = routeParams;
    if (!importModule || !importConversationId || !importAnalysisId) return;

    const key = `${importModule}:${importConversationId}:${importAnalysisId}`;
    if (lastImportedQueryKeyRef.current === key) return;
    if (!session) {
      setExternalNotice(
        "Đăng nhập tài khoản sở hữu hồ sơ để tự động tải báo cáo đã lưu từ Firebase vào Trợ lý AI."
      );
      return;
    }

    lastImportedQueryKeyRef.current = key;
    let cancelled = false;
    setReportLoading(true);
    setPageError(null);

    (async () => {
      try {
        const res = await importReportForChatbot(
          {
            module: importModule,
            conversation_id: importConversationId,
            analysis_id: importAnalysisId,
            title: importTitle ?? undefined,
          },
          session.idToken
        );
        if (cancelled) return;
        setActiveReport({ meta: res.report_meta, report: res.report });
        setExternalNotice(
          `Đã tải báo cáo "${res.report_meta.title}" từ Firebase. Trợ lý AI sẽ trả lời dựa trên báo cáo này.`
        );
      } catch (err) {
        if (cancelled) return;
        setPageError(
          describeHistoryError(err, "Không thể tải báo cáo từ Firebase lúc này.")
        );
      } finally {
        if (!cancelled) setReportLoading(false);
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [routeParams, session]);

  // 3. Load Chatbot conversation list from Firebase
  const refreshConversations = useCallback(async () => {
    if (!session) {
      setConversations([]);
      setConversationsError(null);
      return;
    }
    setConversationsLoading(true);
    setConversationsError(null);
    try {
      const data = await listChatbotConversations(session.idToken, { limit: 30 });
      setConversations(data.items);
    } catch (err) {
      setConversationsError(
        describeHistoryError(err, "Không thể tải lịch sử trò chuyện.")
      );
    } finally {
      setConversationsLoading(false);
    }
  }, [session]);

  useEffect(() => {
    void refreshConversations();
  }, [refreshConversations]);

  // 4. Open a specific Firebase chatbot conversation
  const openConversation = useCallback(
    async (convId: string, syncUrl = true) => {
      if (!session) return;
      setMobileHistoryOpen(false);
      setActiveConversationId(convId);
      if (syncUrl) {
        onSyncConversationUrl(convId);
      }
      setMessagesLoading(true);
      setPageError(null);
      try {
        const [conv, msgRes] = await Promise.all([
          getChatbotConversation(session.idToken, convId),
          listChatbotMessages(session.idToken, convId, { limit: 50 }),
        ]);

        setMessages(
          msgRes.items.map((item) => ({
            id: item.id,
            role: item.role,
            content: item.content,
            intent: item.intent,
            suggestedModules: item.suggested_modules ?? [],
            followUpQuestions: item.follow_up_questions ?? [],
            createdAt: item.created_at,
          }))
        );

        // Restore attached report context if stored on Firebase
        if (conv.context_snapshot && conv.context_module) {
          const meta = buildInlineReportMeta(
            conv.context_module as ChatbotModuleType,
            conv.context_title || conv.title,
            conv.context_snapshot,
            conv.context_conversation_id,
            conv.context_analysis_id
          );
          if (conv.context_summary) meta.summary = conv.context_summary;
          if (conv.context_verdict) meta.verdict = conv.context_verdict;
          if (typeof conv.context_risk_score === "number") {
            meta.risk_score = conv.context_risk_score;
          }
          setActiveReport({ meta, report: conv.context_snapshot });
        } else if (
          conv.context_module &&
          (conv.context_module === "real-estate" ||
            conv.context_module === "fraud" ||
            conv.context_module === "venture") &&
          conv.context_conversation_id &&
          conv.context_analysis_id
        ) {
          try {
            const imported = await importReportForChatbot(
              {
                module: conv.context_module,
                conversation_id: conv.context_conversation_id,
                analysis_id: conv.context_analysis_id,
                title: conv.context_title ?? undefined,
              },
              session.idToken
            );
            setActiveReport({ meta: imported.report_meta, report: imported.report });
          } catch {
            setActiveReport(null);
          }
        } else {
          setActiveReport(null);
        }
      } catch (err) {
        setPageError(
          describeHistoryError(err, "Không thể tải báo cáo từ Firebase lúc này.")
        );
      } finally {
        setMessagesLoading(false);
      }
    },
    [onSyncConversationUrl, session]
  );

  // Sync when opening /chatbot?conversation=<id> directly
  useEffect(() => {
    if (
      session &&
      routeParams.conversationId &&
      routeParams.conversationId !== activeConversationId &&
      messages.length === 0
    ) {
      void openConversation(routeParams.conversationId, false);
    }
  }, [
    session,
    routeParams.conversationId,
    activeConversationId,
    messages.length,
    openConversation,
  ]);

  // 5. Load saved reports from Firebase when "Nhập báo cáo" dialog opens
  const loadImportableReports = useCallback(async () => {
    if (!session) return;
    setImportOptionsLoading(true);
    setImportOptionsError(null);
    try {
      const [reRes, fraudRes, ventureRes] = await Promise.allSettled([
        listRealEstateConversations(session.idToken, { limit: 20 }),
        listFraudConversations(session.idToken, { limit: 20 }),
        listVentureConversations(session.idToken, { limit: 20 }),
      ]);

      const rows: ImportableReportOption[] = [];
      if (reRes.status === "fulfilled") {
        for (const item of reRes.value.items) {
          const analysisId = item.active_analysis_id || item.latest_analysis_id;
          if (!analysisId) continue;
          rows.push({
            id: `re:${item.id}:${analysisId}`,
            module: "real-estate",
            conversationId: item.id,
            analysisId,
            title: item.title,
            preview: item.last_message_preview || "Báo cáo Thẩm định BĐS đã lưu",
            updatedAt: item.updated_at,
          });
        }
      }
      if (fraudRes.status === "fulfilled") {
        for (const item of fraudRes.value.items) {
          const analysisId = item.active_analysis_id || item.latest_analysis_id;
          if (!analysisId) continue;
          rows.push({
            id: `fraud:${item.id}:${analysisId}`,
            module: "fraud",
            conversationId: item.id,
            analysisId,
            title: item.title,
            preview: item.last_message_preview || "Báo cáo Kiểm tra hợp đồng đã lưu",
            updatedAt: item.updated_at,
          });
        }
      }
      if (ventureRes.status === "fulfilled") {
        for (const item of ventureRes.value.items) {
          const analysisId = item.active_analysis_id || item.latest_analysis_id;
          if (!analysisId) continue;
          rows.push({
            id: `venture:${item.id}:${analysisId}`,
            module: "venture",
            conversationId: item.id,
            analysisId,
            title: item.title,
            preview: item.last_message_preview || "Báo cáo Tư vấn khởi nghiệp đã lưu",
            updatedAt: item.updated_at,
          });
        }
      }
      setImportOptions(rows);
    } catch (err) {
      setImportOptionsError(
        describeHistoryError(err, "Không thể tải danh sách báo cáo đã lưu.")
      );
    } finally {
      setImportOptionsLoading(false);
    }
  }, [session]);

  const handleOpenImportDialog = () => {
    if (!session) {
      onOpenAuth("login");
      return;
    }
    setImportDialogOpen(true);
    void loadImportableReports();
  };

  const handleSelectImportReport = async (option: ImportableReportOption) => {
    if (!session) return;
    setImportingId(option.id);
    setImportOptionsError(null);
    try {
      const res = await importReportForChatbot(
        {
          module: option.module,
          conversation_id: option.conversationId,
          analysis_id: option.analysisId,
          title: option.title,
          chatbot_conversation_id: activeConversationId ?? undefined,
        },
        session.idToken
      );
      setActiveReport({ meta: res.report_meta, report: res.report });
      setImportDialogOpen(false);
      setExternalNotice(
        `Đã nhập báo cáo "${res.report_meta.title}". Mọi câu trả lời tiếp theo sẽ bám sát báo cáo này.`
      );
    } catch (err) {
      setImportOptionsError(
        describeHistoryError(err, "Không thể tải danh sách báo cáo đã lưu.")
      );
    } finally {
      setImportingId(null);
    }
  };

  const handleStartNewChat = () => {
    setActiveConversationId(null);
    setMessages([]);
    setPageError(null);
    setSyncNotice(null);
    onSyncConversationUrl(null, true);
    textareaRef.current?.focus();
  };

  const handleModuleSuggestionClick = (suggestion: ModuleSuggestion) => {
    if (suggestion.route === "action:cashflow") {
      onOpenCashflow();
      return;
    }
    onNavigate(suggestion.route);
  };

  // 6. Send chat message — returns AI answer immediately, Firebase persists asynchronously in background
  const handleSend = useCallback(
    async (overrideText?: string) => {
      const text = (overrideText ?? inputValue).trim();
      if (!text || sending) return;

      setPageError(null);
      setSyncNotice(null);
      if (!overrideText) {
        setInputValue("");
      }

      const historyWindow: ChatHistoryTurn[] = messages
        .slice(-MAX_HISTORY_WINDOW)
        .map((m) => ({ role: m.role, content: m.content }));

      const optimisticUserMsg: LocalChatMessage = {
        id: `user-${Date.now()}`,
        role: "user",
        content: text,
        createdAt: new Date().toISOString(),
      };

      setMessages((prev) => [...prev, optimisticUserMsg]);
      setSending(true);

      try {
        const res = await sendChatMessage(
          {
            message: text,
            mode: activeReport ? "report_qa" : "auto",
            conversation_id: activeConversationId,
            conversation_title: activeReport
              ? `Hỏi AI — ${activeReport.meta.title}`.slice(0, 190)
              : undefined,
            history: historyWindow,
            report_context: activeReport
              ? {
                  module: activeReport.meta.module,
                  title: activeReport.meta.title,
                  conversation_id: activeReport.meta.conversation_id ?? null,
                  analysis_id: activeReport.meta.analysis_id ?? null,
                  report: activeReport.report,
                }
              : null,
            persist_to_firebase: Boolean(session),
          },
          session?.idToken ?? null
        );

        const assistantMsg: LocalChatMessage = {
          id: `assistant-${Date.now()}`,
          role: "assistant",
          content: res.reply,
          intent: res.intent,
          suggestedModules: res.suggested_modules ?? [],
          followUpQuestions: res.follow_up_questions ?? [],
          createdAt: new Date().toISOString(),
        };

        // Display AI reply immediately first
        setMessages((prev) => [...prev, assistantMsg]);

        if (res.report_meta && activeReport) {
          setActiveReport({ meta: res.report_meta, report: activeReport.report });
        }

        // Background Firebase persistence was scheduled on the server; refresh sidebar softly afterwards
        if (res.conversation_id) {
          const nextConvId = res.conversation_id;
          if (nextConvId !== activeConversationId) {
            setActiveConversationId(nextConvId);
            onSyncConversationUrl(nextConvId, true);
          }
          if (res.persistence_scheduled && session) {
            setSyncNotice("Đã lưu nền vào Firebase");
            window.setTimeout(() => {
              void refreshConversations();
            }, 1200);
          }
        }
      } catch (err) {
        setPageError(
          describeHistoryError(err, "Không thể tải báo cáo từ Firebase lúc này.")
        );
      } finally {
        setSending(false);
      }
    },
    [
      activeConversationId,
      activeReport,
      inputValue,
      messages,
      onSyncConversationUrl,
      refreshConversations,
      sending,
      session,
    ]
  );

  const handleTextareaKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      void handleSend();
    }
  };

  const filteredImportOptions = useMemo(
    () => importOptions.filter((opt) => opt.module === importTab),
    [importOptions, importTab]
  );

  const commandCases = useMemo<CommandCaseItem[]>(
    () =>
      conversations.slice(0, 10).map((conv) => ({
        id: conv.id,
        label: conv.title,
        hint: `Trò chuyện AI · ${formatVietnamDateTime(conv.updated_at)}`,
        onSelect: () => {
          void openConversation(conv.id);
        },
      })),
    [conversations, openConversation]
  );

  const activeConversation = useMemo(
    () => conversations.find((c) => c.id === activeConversationId) ?? null,
    [activeConversationId, conversations]
  );

  const renderHistoryList = () => {
    if (!session) {
      return (
        <div className="cb-history-empty">
          <span>
            Đăng nhập để lưu và xem lại toàn bộ lịch sử trò chuyện AI của bạn trên Firebase.
          </span>
          <button
            type="button"
            className="ws-btn ws-btn-primary ws-btn-sm"
            onClick={() => onOpenAuth("login")}
          >
            <SignIn size={15} weight="regular" aria-hidden="true" />
            <span>Đăng nhập</span>
          </button>
        </div>
      );
    }
    if (conversationsLoading && conversations.length === 0) {
      return (
        <div style={{ padding: "8px" }}>
          <WorkspaceSkeletonRows rows={4} />
        </div>
      );
    }
    if (conversationsError) {
      return (
        <div style={{ padding: "8px" }}>
          <WorkspaceErrorCallout
            message={conversationsError}
            onRetry={() => void refreshConversations()}
          />
        </div>
      );
    }
    if (conversations.length === 0) {
      return (
        <div className="cb-history-empty">
          <span>
            Chưa có cuộc trò chuyện nào được lưu. Đặt câu hỏi đầu tiên để bắt đầu.
          </span>
        </div>
      );
    }

    return conversations.map((conv) => {
      const isActive = conv.id === activeConversationId;
      return (
        <button
          key={conv.id}
          type="button"
          className={`cb-history-item ${isActive ? "is-active" : ""}`}
          onClick={() => void openConversation(conv.id)}
        >
          <span className="cb-history-item-title">{conv.title}</span>
          {conv.last_message_preview && (
            <span className="cb-history-item-preview">
              {conv.last_message_preview}
            </span>
          )}
          <span className="cb-history-item-meta">
            <span>{formatVietnamDateTime(conv.updated_at)}</span>
            {conv.context_module && (
              <span className="cb-history-tag">
                {MODULE_LABELS[conv.context_module] ?? conv.context_module}
              </span>
            )}
          </span>
        </button>
      );
    });
  };

  return (
    <WorkspaceShell
      activeNav="ai-chat"
      title="Trợ lý AI ScamShield"
      subtitle="Gợi ý đúng phân hệ kiểm tra theo nhu cầu hoặc hỏi đáp chuyên sâu bám sát báo cáo đã thẩm định."
      breadcrumbCaseTitle={activeConversation?.title ?? activeReport?.meta.title ?? null}
      session={session}
      onNavigate={onNavigate}
      onOpenAuth={onOpenAuth}
      onOpenCashflow={onOpenCashflow}
      onLogout={onLogout}
      loadedCasesForSearch={commandCases}
      externalNotice={externalNotice}
      onClearExternalNotice={() => setExternalNotice(null)}
      topbarActions={
        <>
          <button
            type="button"
            className="ws-btn ws-btn-ghost ws-btn-sm cb-mobile-history-btn"
            onClick={() => setMobileHistoryOpen(true)}
          >
            <ClockCounterClockwise size={16} weight="regular" aria-hidden="true" />
            <span>
              Lịch sử
              {session && conversations.length > 0 ? ` (${conversations.length})` : ""}
            </span>
          </button>
          <button
            type="button"
            className="ws-btn ws-btn-secondary ws-btn-sm"
            onClick={handleOpenImportDialog}
          >
            <FolderOpen size={15} weight="regular" aria-hidden="true" />
            <span>{activeReport ? "Đổi báo cáo" : "Nhập báo cáo"}</span>
          </button>
          <button
            type="button"
            className="ws-btn ws-btn-primary ws-btn-sm"
            onClick={handleStartNewChat}
          >
            <Plus size={15} weight="bold" aria-hidden="true" />
            <span>Cuộc trò chuyện mới</span>
          </button>
        </>
      }
    >
      <div className="cb-layout">
        {/* Desktop History Rail */}
        <aside className="cb-history-rail" aria-label="Lịch sử trò chuyện AI">
          <div className="cb-history-head">
            <h2 className="cb-history-title">
              <ClockCounterClockwise size={16} weight="regular" aria-hidden="true" />
              <span>Lịch sử trò chuyện</span>
            </h2>
            {session && conversations.length > 0 && (
              <span className="cb-history-count">{conversations.length}</span>
            )}
          </div>
          <div className="cb-history-body">{renderHistoryList()}</div>
        </aside>

        {/* Main Chat Pane */}
        <section className="cb-main" aria-label="Khung trò chuyện AI">
          {/* Attached Report Context Banner */}
          {reportLoading ? (
            <div className="cb-context-banner">
              <div className="cb-context-info">
                <span className="cb-context-summary">
                  Đang tải nội dung báo cáo từ Firebase...
                </span>
              </div>
            </div>
          ) : activeReport ? (
            <div className="cb-context-banner is-attached">
              <div className="cb-context-info">
                <div className="cb-context-top">
                  <span className="cb-context-pill">
                    <FileText size={13} weight="bold" aria-hidden="true" />
                    {activeReport.meta.module_label}
                  </span>
                  {activeReport.meta.verdict && (
                    <StatusBadge tone={verdictTone(activeReport.meta.verdict)}>
                      {activeReport.meta.verdict_label || activeReport.meta.verdict}
                    </StatusBadge>
                  )}
                  {typeof activeReport.meta.risk_score === "number" && (
                    <StatusBadge tone="neutral">
                      Điểm rủi ro: {Math.round(activeReport.meta.risk_score)}/100
                    </StatusBadge>
                  )}
                </div>
                <p className="cb-context-title">{activeReport.meta.title}</p>
                <p className="cb-context-summary">
                  Trợ lý AI chỉ phân tích dựa trên dữ liệu có sẵn trong báo cáo này ·{" "}
                  {activeReport.meta.summary}
                </p>
              </div>
              <div className="cb-context-actions">
                {activeReport.meta.conversation_id &&
                  (activeReport.meta.module === "real-estate" ||
                    activeReport.meta.module === "fraud" ||
                    activeReport.meta.module === "venture") && (
                    <button
                      type="button"
                      className="ws-btn ws-btn-ghost ws-btn-sm"
                      onClick={() =>
                        onNavigate(
                          buildCaseUrl(
                            activeReport.meta.module as WorkspaceModuleKey,
                            {
                              conversationId: activeReport.meta.conversation_id,
                              analysisId: activeReport.meta.analysis_id,
                            }
                          )
                        )
                      }
                    >
                      <span>Mở báo cáo gốc</span>
                    </button>
                  )}
                <button
                  type="button"
                  className="ws-btn-icon"
                  aria-label="Gỡ báo cáo đang đính kèm"
                  title="Gỡ báo cáo đang đính kèm"
                  onClick={() => setActiveReport(null)}
                >
                  <X size={16} weight="bold" aria-hidden="true" />
                </button>
              </div>
            </div>
          ) : (
            <div className="cb-context-banner">
              <div className="cb-context-info">
                <p className="cb-context-title">Chế độ điều hướng & tư vấn phân hệ</p>
                <p className="cb-context-summary">
                  Mô tả tình huống của bạn để được gợi ý đúng công cụ, hoặc nhấn{" "}
                  <strong>Nhập báo cáo</strong> để hỏi sâu về báo cáo BĐS, Hợp đồng hay Khởi nghiệp.
                </p>
              </div>
              <div className="cb-context-actions">
                <button
                  type="button"
                  className="ws-btn ws-btn-secondary ws-btn-sm"
                  onClick={handleOpenImportDialog}
                >
                  <FolderOpen size={15} weight="regular" aria-hidden="true" />
                  <span>Nhập báo cáo</span>
                </button>
              </div>
            </div>
          )}

          {/* Status Strip */}
          <div className="cb-status-strip">
            <div className="cb-status-left">
              <span
                className={`cb-mode-dot ${activeReport ? "is-report" : ""}`}
                aria-hidden="true"
              />
              <span>
                {activeReport
                  ? "Hỏi đáp theo báo cáo · Ghi nhớ 10 tin nhắn gần nhất"
                  : "Nhận diện phân hệ tự động · Phản hồi tức thì"}
              </span>
            </div>
            {syncNotice && (
              <span className="cb-sync-badge">
                <CloudCheck size={15} weight="regular" aria-hidden="true" />
                <span>{syncNotice}</span>
              </span>
            )}
          </div>

          {/* Message Stream */}
          <div className="cb-messages" role="log" aria-live="polite">
            {messagesLoading ? (
              <WorkspaceSkeletonRows rows={4} />
            ) : messages.length === 0 ? (
              <div className="cb-welcome">
                <div className="cb-welcome-head">
                  <h2>
                    {activeReport
                      ? `Đặt câu hỏi về "${activeReport.meta.title}"`
                      : "Bạn cần ScamShield kiểm tra tình huống nào hôm nay?"}
                  </h2>
                  <p>
                    {activeReport
                      ? "Chọn nhanh một câu hỏi gợi ý bên dưới hoặc nhập thắc mắc cụ thể của bạn về bất kỳ điều khoản, chỉ số rủi ro hay checklist xác minh nào trong báo cáo."
                      : "Kể ngắn gọn tình huống bạn đang gặp (ví dụ: hợp đồng thuê nhà, sổ đỏ, ý tưởng kinh doanh, dòng tiền...). Trợ lý sẽ định tuyến đúng phân hệ hoặc giải đáp báo cáo đã nhập."}
                  </p>
                </div>

                {activeReport ? (
                  <div className="cb-starter-grid">
                    {activeReport.meta.starter_questions.map((question) => (
                      <button
                        key={question}
                        type="button"
                        className="cb-starter-card"
                        onClick={() => void handleSend(question)}
                      >
                        <strong>Câu hỏi gợi ý từ báo cáo</strong>
                        <span>{question}</span>
                      </button>
                    ))}
                  </div>
                ) : (
                  <div className="cb-starter-grid">
                    {QUICK_INTENT_STARTERS.map((starter) => (
                      <button
                        key={starter.title}
                        type="button"
                        className="cb-starter-card"
                        onClick={() => void handleSend(starter.prompt)}
                      >
                        <strong>{starter.title}</strong>
                        <span>{starter.prompt}</span>
                      </button>
                    ))}
                  </div>
                )}
              </div>
            ) : (
              messages.map((msg) => (
                <div
                  key={msg.id}
                  className={`cb-msg-row ${msg.role === "user" ? "is-user" : "is-assistant"}`}
                >
                  {msg.role === "assistant" && (
                    <span className="cb-msg-avatar" aria-hidden="true">
                      <Sparkle size={16} weight="fill" />
                    </span>
                  )}

                  <div className="cb-msg-bubble">
                    {msg.role === "user" ? (
                      <span>{msg.content}</span>
                    ) : (
                      <>
                        <RichMarkdown content={msg.content} />

                        {msg.suggestedModules && msg.suggestedModules.length > 0 && (
                          <div className="cb-module-cards">
                            {msg.suggestedModules.map((mod) => {
                              const Icon = moduleIcon(mod.module);
                              return (
                                <div key={mod.module} className="cb-module-card">
                                  <div className="cb-module-card-head">
                                    <span className="cb-module-card-title">
                                      <Icon
                                        size={17}
                                        weight="regular"
                                        aria-hidden="true"
                                      />
                                      <span>{mod.short_label}</span>
                                    </span>
                                    <span className="cb-module-card-conf">
                                      {Math.round(mod.confidence * 100)}% phù hợp
                                    </span>
                                  </div>
                                  <p className="cb-module-card-desc">
                                    {mod.description}
                                  </p>
                                  <div className="cb-module-card-foot">
                                    <button
                                      type="button"
                                      className="ws-btn ws-btn-primary ws-btn-sm"
                                      onClick={() =>
                                        handleModuleSuggestionClick(mod)
                                      }
                                    >
                                      <span>{mod.cta_label}</span>
                                      <ArrowRight
                                        size={14}
                                        weight="bold"
                                        aria-hidden="true"
                                      />
                                    </button>
                                  </div>
                                </div>
                              );
                            })}
                          </div>
                        )}

                        {msg.followUpQuestions && msg.followUpQuestions.length > 0 && (
                          <div className="cb-followups">
                            {msg.followUpQuestions.map((q) => (
                              <button
                                key={q}
                                type="button"
                                className="cb-chip"
                                disabled={sending}
                                onClick={() => void handleSend(q)}
                              >
                                {q}
                              </button>
                            ))}
                          </div>
                        )}
                      </>
                    )}
                  </div>
                </div>
              ))
            )}

            {sending && (
              <div className="cb-msg-row is-assistant">
                <span className="cb-msg-avatar" aria-hidden="true">
                  <Sparkle size={16} weight="fill" />
                </span>
                <div className="cb-msg-bubble">
                  <div className="cb-typing">
                    <span>Trợ lý AI đang phân tích</span>
                    <span className="cb-typing-dots" aria-hidden="true">
                      <span />
                      <span />
                      <span />
                    </span>
                  </div>
                </div>
              </div>
            )}

            {pageError && (
              <WorkspaceErrorCallout
                message={pageError}
                onRetry={() => setPageError(null)}
              />
            )}

            <div ref={messagesEndRef} />
          </div>

          {/* Composer */}
          <div className="cb-composer-wrap">
            <div className="cb-composer">
              <label htmlFor="cb-input" className="ws-sr-only">
                Nhập câu hỏi cho Trợ lý AI
              </label>
              <textarea
                ref={textareaRef}
                id="cb-input"
                rows={1}
                className="cb-textarea"
                value={inputValue}
                onChange={(e) => setInputValue(e.target.value)}
                onKeyDown={handleTextareaKeyDown}
                placeholder={
                  activeReport
                    ? `Hỏi chi tiết về "${activeReport.meta.title}"...`
                    : "Mô tả tình huống bạn cần kiểm tra (ví dụ: hợp đồng thuê nhà, sổ đỏ, ý tưởng kinh doanh)..."
                }
                disabled={sending}
                maxLength={4000}
              />
              <button
                type="button"
                className="ws-btn ws-btn-primary ws-btn-sm"
                disabled={sending || !inputValue.trim()}
                onClick={() => void handleSend()}
                aria-label="Gửi câu hỏi"
              >
                <PaperPlaneRight size={15} weight="bold" aria-hidden="true" />
                <span>Gửi</span>
              </button>
            </div>
            <div className="cb-composer-foot">
              <span>
                Nhấn <strong>Enter</strong> để gửi · <strong>Shift + Enter</strong> để xuống dòng.
              </span>
              <span>
                {activeReport
                  ? "Bám sát 100% báo cáo đã nhập"
                  : "Trả lời trước, đồng bộ Firebase nền"}
              </span>
            </div>
          </div>
        </section>
      </div>

      {/* Mobile History Drawer */}
      <WorkspaceDialog
        open={mobileHistoryOpen}
        onClose={() => setMobileHistoryOpen(false)}
        ariaLabel="Lịch sử trò chuyện AI"
        placement="drawer-right"
        panelClassName="ws-history-drawer"
      >
        <div className="ws-dialog-head">
          <h2 className="ws-dialog-title">Lịch sử trò chuyện</h2>
          <button
            type="button"
            className="ws-btn-icon"
            aria-label="Đóng lịch sử"
            onClick={() => setMobileHistoryOpen(false)}
          >
            <X size={18} weight="regular" aria-hidden="true" />
          </button>
        </div>
        <div className="cb-history-body" style={{ padding: "12px" }}>
          {renderHistoryList()}
        </div>
      </WorkspaceDialog>

      {/* Import Saved Report Dialog */}
      <WorkspaceDialog
        open={importDialogOpen}
        onClose={() => setImportDialogOpen(false)}
        ariaLabel="Nhập báo cáo từ Firebase vào Trợ lý AI"
        panelClassName="cb-import-dialog"
      >
        <div className="ws-dialog-head">
          <div>
            <h2 className="ws-dialog-title">Nhập báo cáo đã thẩm định</h2>
            <p className="ws-dialog-subtitle">
              Chọn một báo cáo đã lưu trên Firebase để Trợ lý AI đọc và giải đáp chi tiết.
            </p>
          </div>
          <button
            type="button"
            className="ws-btn-icon"
            aria-label="Đóng hộp thoại nhập báo cáo"
            onClick={() => setImportDialogOpen(false)}
          >
            <X size={18} weight="regular" aria-hidden="true" />
          </button>
        </div>

        <div className="cb-import-tabs" role="tablist" aria-label="Chọn phân hệ nguồn">
          {(
            [
              { id: "real-estate", label: "Thẩm định BĐS", icon: Buildings },
              { id: "fraud", label: "Kiểm tra hợp đồng", icon: FileMagnifyingGlass },
              { id: "venture", label: "Tư vấn khởi nghiệp", icon: Lightbulb },
            ] as const
          ).map((tab) => {
            const Icon = tab.icon;
            const active = importTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                role="tab"
                aria-selected={active}
                className={`ws-btn ws-btn-sm ${active ? "ws-btn-primary" : "ws-btn-secondary"}`}
                onClick={() => setImportTab(tab.id)}
              >
                <Icon size={15} weight="regular" aria-hidden="true" />
                <span>{tab.label}</span>
              </button>
            );
          })}
        </div>

        <div className="cb-import-list">
          {importOptionsLoading ? (
            <WorkspaceSkeletonRows rows={3} />
          ) : importOptionsError ? (
            <WorkspaceErrorCallout
              message={importOptionsError}
              onRetry={() => void loadImportableReports()}
            />
          ) : filteredImportOptions.length === 0 ? (
            <div className="cb-history-empty">
              <ChatCircleDots size={24} weight="regular" aria-hidden="true" />
              <span>
                Chưa có báo cáo hoàn tất nào trong phân hệ{" "}
                <strong>{MODULE_LABELS[importTab]}</strong>.
              </span>
              <button
                type="button"
                className="ws-btn ws-btn-secondary ws-btn-sm"
                onClick={() => {
                  setImportDialogOpen(false);
                  onNavigate(
                    importTab === "real-estate"
                      ? "/real-estate"
                      : importTab === "fraud"
                        ? "/fraud-detection"
                        : "/venture-advisor"
                  );
                }}
              >
                <span>Đi tới phân hệ này</span>
              </button>
            </div>
          ) : (
            filteredImportOptions.map((opt) => {
              const isLoading = importingId === opt.id;
              return (
                <div key={opt.id} className="cb-import-row">
                  <div className="cb-import-row-info">
                    <strong>{opt.title}</strong>
                    <span>
                      {opt.preview} · {formatVietnamDateTime(opt.updatedAt)}
                    </span>
                  </div>
                  <button
                    type="button"
                    className="ws-btn ws-btn-primary ws-btn-sm"
                    disabled={Boolean(importingId)}
                    onClick={() => void handleSelectImportReport(opt)}
                  >
                    <span>{isLoading ? "Đang nhập..." : "Chọn báo cáo"}</span>
                  </button>
                </div>
              );
            })
          )}
        </div>
      </WorkspaceDialog>
    </WorkspaceShell>
  );
}
