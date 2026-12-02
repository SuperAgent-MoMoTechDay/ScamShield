import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type KeyboardEvent,
} from "react";
import {
  ArrowLeft,
  ArrowRight,
  ArrowsOutSimple,
  Buildings,
  ChartLineUp,
  ClockCounterClockwise,
  CloudCheck,
  Coins,
  FileMagnifyingGlass,
  FileText,
  FolderOpen,
  Lightbulb,
  LockSimple,
  PaperPlaneRight,
  Plus,
  SignIn,
  Stop,
  Wallet,
  X,
} from "@phosphor-icons/react";
import type { AuthSession } from "../../api/auth";
import {
  buildChatbotReportUrl,
  buildInlineReportMeta,
  CHATBOT_MODULE_LABELS,
  describeChatbotError,
  getChatbotConversation,
  importReportForChatbot,
  listChatbotConversations,
  listChatbotMessages,
  savePendingChatbotReport,
  sendChatMessageStream,
  type ActivePageReport,
  type ChatHistoryTurn,
  type ChatbotConversation,
  type ChatbotIntentType,
  type ChatbotModuleType,
  type ImportableFirebaseModule,
  type ModuleSuggestion,
  type ReportContextMeta,
} from "../../api/chatbot";
import { listFraudConversations } from "../../api/fraud";
import { listRealEstateConversations } from "../../api/realEstate";
import { listVentureConversations } from "../../api/venture";
import mascotLogo from "../../assets/mascot.png";
import { formatVietnamDateTime } from "../../utils/formatters";
import type { AuthMode } from "../AuthView";
import { RichMarkdown } from "./RichMarkdown";
import "./ChatbotWidget.css";

interface ChatbotWidgetProps {
  open: boolean;
  hidden?: boolean;
  quietLauncher?: boolean;
  onOpenChange: (nextOpen: boolean) => void;
  session: AuthSession | null;
  currentPath: string;
  activePageReport: ActivePageReport | null;
  attachRequestTick?: number;
  onNavigate: (path: string) => void;
  onOpenAuth: (mode?: AuthMode) => void;
  onOpenCashflow: () => void;
}

interface LockedSessionContext {
  path: string;
  module: ChatbotModuleType | null;
  label: string;
}

interface LocalMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  intent?: ChatbotIntentType;
  suggestedModules?: ModuleSuggestion[];
  followUpQuestions?: string[];
  isStreaming?: boolean;
}

interface AttachedReportState {
  meta: ReportContextMeta;
  report: Record<string, unknown>;
}

interface ImportableOption {
  id: string;
  module: ImportableFirebaseModule;
  conversationId: string;
  analysisId: string;
  title: string;
  preview: string;
  updatedAt: string;
}

type PopupViewMode = "chat" | "history" | "import";

const MAX_HISTORY_WINDOW = 10;

function moduleToPath(module: string | null | undefined, fallback = "/dashboard"): string {
  if (module === "real-estate") return "/real-estate";
  if (module === "fraud") return "/fraud-detection";
  if (module === "venture") return "/venture-advisor";
  if (module === "stock") return "/stock";
  if (module === "gold") return "/gold";
  return fallback;
}

function getPageModuleInfo(pathname: string): {
  path: string;
  module: ChatbotModuleType | null;
  label: string;
  starters: string[];
} {
  if (pathname === "/real-estate") {
    return {
      path: pathname,
      module: "real-estate",
      label: "Thẩm định BĐS",
      starters: [
        "Cần chuẩn bị giấy tờ gì để thẩm định sổ đỏ và hợp đồng đặt cọc?",
        "5 nhóm pháp lý bất động sản gồm những tiêu chí nào?",
        "Những dấu hiệu rủi ro thường gặp khi đặt cọc mua đất là gì?",
      ],
    };
  }
  if (pathname === "/fraud-detection") {
    return {
      path: pathname,
      module: "fraud",
      label: "Kiểm tra hợp đồng",
      starters: [
        "Hợp đồng lao động giữ CCCD hoặc thu phí nhận việc có dấu hiệu lừa đảo không?",
        "Những điều khoản nào trong hợp đồng thuê nhà cần đọc kỹ nhất?",
        "Làm sao xác minh công ty đối tác có uy tín trước khi góp vốn?",
      ],
    };
  }
  if (pathname === "/venture-advisor") {
    return {
      path: pathname,
      module: "venture",
      label: "Tư vấn khởi nghiệp",
      starters: [
        "Mình định mở xe cà phê mang đi vốn 15 triệu, cần kiểm chứng gì trước?",
        "Dấu hiệu nhận biết bẫy CTV làm nhiệm vụ / đa cấp là gì?",
        "Làm sao tính ngân sách thử nghiệm an toàn theo dòng tiền cá nhân?",
      ],
    };
  }
  if (pathname === "/stock") {
    return {
      path: pathname,
      module: "stock",
      label: "Phân tích cổ phiếu",
      starters: [
        "Với dòng tiền hiện tại của tôi, mức tiền dự định mua mã này có an toàn không?",
        "Tóm tắt dễ hiểu điểm mạnh, điểm yếu và rủi ro giá đáng chú ý nhất của mã đang xem?",
        "Nếu gặp tháng xấu nhất và thu nhập giảm cùng lúc thì quỹ dự phòng bị ảnh hưởng ra sao?",
      ],
    };
  }
  if (pathname === "/gold") {
    return {
      path: pathname,
      module: "gold",
      label: "Thị trường vàng",
      starters: [
        "Chênh lệch mua–bán vàng hiện tại ảnh hưởng thế nào nếu giữ ngắn hạn?",
        "Nên dành tối đa bao nhiêu phần trăm tiền nhàn rỗi để mua vàng?",
      ],
    };
  }
  return {
    path: pathname,
    module: null,
    label: pathname === "/dashboard" ? "Tổng quan" : "ScamShield",
    starters: [
      "Tôi muốn kiểm tra hợp đồng thuê nhà có điều khoản bất lợi không",
      "Tôi chuẩn bị đặt cọc mua đất, muốn thẩm định sổ đỏ và quy hoạch",
      "Mình định khởi nghiệp bán hàng nhỏ vốn 10 triệu, nên dùng phân hệ nào?",
    ],
  };
}

function moduleIcon(module: string) {
  if (module === "real-estate") return Buildings;
  if (module === "fraud") return FileMagnifyingGlass;
  if (module === "venture") return Lightbulb;
  if (module === "cashflow") return Wallet;
  if (module === "stock") return ChartLineUp;
  if (module === "gold") return Coins;
  return FileText;
}

export function ChatbotWidget({
  open,
  hidden = false,
  quietLauncher = false,
  onOpenChange,
  session,
  currentPath,
  activePageReport,
  attachRequestTick = 0,
  onNavigate,
  onOpenAuth,
  onOpenCashflow,
}: ChatbotWidgetProps) {
  const [viewMode, setViewMode] = useState<PopupViewMode>("chat");
  const [messages, setMessages] = useState<LocalMessage[]>([]);
  const [activeConversationId, setActiveConversationId] = useState<string | null>(
    null
  );
  const [lockedContext, setLockedContext] =
    useState<LockedSessionContext | null>(null);
  const [attachedReport, setAttachedReport] =
    useState<AttachedReportState | null>(null);
  const [detachedPageReportRef, setDetachedPageReportRef] = useState<
    Record<string, unknown> | null
  >(null);

  const [inputValue, setInputValue] = useState("");
  const [sending, setSending] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [syncNotice, setSyncNotice] = useState<string | null>(null);

  // History sub-view state
  const [conversations, setConversations] = useState<ChatbotConversation[]>([]);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [historyError, setHistoryError] = useState<string | null>(null);

  // Import sub-view state
  const [importTab, setImportTab] = useState<ImportableFirebaseModule>(
    currentPath === "/fraud-detection"
      ? "fraud"
      : currentPath === "/venture-advisor"
        ? "venture"
        : "real-estate"
  );
  const [importOptions, setImportOptions] = useState<ImportableOption[]>([]);
  const [importLoading, setImportLoading] = useState(false);
  const [importError, setImportError] = useState<string | null>(null);
  const [importingId, setImportingId] = useState<string | null>(null);

  const messagesEndRef = useRef<HTMLDivElement | null>(null);
  const bodyScrollRef = useRef<HTMLDivElement | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);
  const prevPageReportRef = useRef<Record<string, unknown> | null>(null);
  const lastHandledAttachTickRef = useRef<number>(attachRequestTick);
  const streamAbortRef = useRef<AbortController | null>(null);

  const pageInfo = useMemo(() => getPageModuleInfo(currentPath), [currentPath]);

  // Once the user starts asking or opens a saved thread, lock the session's
  // module & report context so switching workspace tabs never hijacks the chat.
  const isSessionLocked =
    messages.length > 0 || sending || activeConversationId !== null;

  const effectiveContext = useMemo<LockedSessionContext>(() => {
    if (isSessionLocked) {
      if (lockedContext) return lockedContext;
      if (attachedReport) {
        return {
          path: moduleToPath(attachedReport.meta.module, currentPath),
          module: attachedReport.meta.module,
          label: attachedReport.meta.module_label,
        };
      }
    }
    return {
      path: pageInfo.path,
      module: pageInfo.module,
      label: pageInfo.label,
    };
  }, [attachedReport, currentPath, isSessionLocked, lockedContext, pageInfo]);

  // Auto-attach active report from the current module page ONLY BEFORE a chat starts
  useEffect(() => {
    if (isSessionLocked) {
      return;
    }

    if (!activePageReport) {
      // If the currently attached report came from the page that was just closed/reset, detach cleanly
      if (
        prevPageReportRef.current &&
        attachedReport &&
        attachedReport.report === prevPageReportRef.current
      ) {
        setAttachedReport(null);
      }
      prevPageReportRef.current = null;
      return;
    }

    if (activePageReport.report !== prevPageReportRef.current) {
      prevPageReportRef.current = activePageReport.report;
      if (detachedPageReportRef !== activePageReport.report) {
        const meta = buildInlineReportMeta(
          activePageReport.module,
          activePageReport.title,
          activePageReport.report,
          activePageReport.conversationId,
          activePageReport.analysisId
        );
        setAttachedReport({ meta, report: activePageReport.report });
      }
      return;
    }

    if (
      attachedReport &&
      attachedReport.report === activePageReport.report &&
      (attachedReport.meta.conversation_id !==
        (activePageReport.conversationId ?? null) ||
        attachedReport.meta.analysis_id !==
          (activePageReport.analysisId ?? null) ||
        attachedReport.meta.title !== activePageReport.title)
    ) {
      const meta = buildInlineReportMeta(
        activePageReport.module,
        activePageReport.title,
        activePageReport.report,
        activePageReport.conversationId,
        activePageReport.analysisId
      );
      setAttachedReport({ meta, report: activePageReport.report });
    }
  }, [activePageReport, attachedReport, detachedPageReportRef, isSessionLocked]);

  // Explicit "Hỏi AI" click from a module page:
  // if a locked chat already exists for another report/module, open a fresh session
  // for the newly requested report (preserving the old thread in Firebase history).
  useEffect(() => {
    if (attachRequestTick <= lastHandledAttachTickRef.current) return;
    lastHandledAttachTickRef.current = attachRequestTick;

    setViewMode("chat");
    setErrorMsg(null);

    if (activePageReport) {
      const isDifferentReport = attachedReport?.report !== activePageReport.report;
      if (isSessionLocked && isDifferentReport) {
        setActiveConversationId(null);
        setMessages([]);
        setLockedContext(null);
        setSyncNotice("Đã mở phiên mới cho báo cáo vừa chọn");
      }
      setDetachedPageReportRef(null);
      prevPageReportRef.current = activePageReport.report;
      const meta = buildInlineReportMeta(
        activePageReport.module,
        activePageReport.title,
        activePageReport.report,
        activePageReport.conversationId,
        activePageReport.analysisId
      );
      setAttachedReport({ meta, report: activePageReport.report });
    }
  }, [attachRequestTick, activePageReport, attachedReport, isSessionLocked]);

  // Keep import tab aligned with current module page only when session is unlocked
  useEffect(() => {
    if (isSessionLocked) return;
    if (currentPath === "/real-estate") setImportTab("real-estate");
    else if (currentPath === "/fraud-detection") setImportTab("fraud");
    else if (currentPath === "/venture-advisor") setImportTab("venture");
  }, [currentPath, isSessionLocked]);

  useEffect(() => {
    return () => {
      streamAbortRef.current?.abort();
    };
  }, []);

  const lastMessageLength =
    messages.length > 0 ? messages[messages.length - 1].content.length : 0;

  useEffect(() => {
    if (!open || viewMode !== "chat") return;
    const container = bodyScrollRef.current;
    if (container) {
      const distanceFromBottom =
        container.scrollHeight - container.scrollTop - container.clientHeight;
      if (distanceFromBottom > 140 && sending) {
        return;
      }
    }
    window.requestAnimationFrame(() => {
      messagesEndRef.current?.scrollIntoView({
        behavior: sending ? "auto" : "smooth",
        block: "end",
      });
    });
  }, [open, viewMode, messages.length, lastMessageLength, sending]);

  useEffect(() => {
    if (open && viewMode === "chat") {
      const timer = window.setTimeout(() => textareaRef.current?.focus(), 80);
      return () => window.clearTimeout(timer);
    }
  }, [open, viewMode]);

  const loadHistory = useCallback(async () => {
    if (!session) return;
    setHistoryLoading(true);
    setHistoryError(null);
    try {
      const res = await listChatbotConversations(session.idToken, { limit: 25 });
      setConversations(res.items);
    } catch (err) {
      setHistoryError(
        describeChatbotError(err, "Không thể tải lịch sử trò chuyện từ Firebase.")
      );
    } finally {
      setHistoryLoading(false);
    }
  }, [session]);

  const loadImportableReports = useCallback(async () => {
    if (!session) return;
    setImportLoading(true);
    setImportError(null);
    try {
      const [reRes, fraudRes, ventureRes] = await Promise.allSettled([
        listRealEstateConversations(session.idToken, { limit: 15 }),
        listFraudConversations(session.idToken, { limit: 15 }),
        listVentureConversations(session.idToken, { limit: 15 }),
      ]);
      const rows: ImportableOption[] = [];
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
            preview: item.last_message_preview || "Báo cáo Thẩm định BĐS",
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
            preview: item.last_message_preview || "Báo cáo Kiểm tra hợp đồng",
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
            preview: item.last_message_preview || "Báo cáo Tư vấn khởi nghiệp",
            updatedAt: item.updated_at,
          });
        }
      }
      setImportOptions(rows);
    } catch (err) {
      setImportError(
        describeChatbotError(err, "Không thể tải danh sách báo cáo đã lưu.")
      );
    } finally {
      setImportLoading(false);
    }
  }, [session]);

  const handleOpenHistory = () => {
    if (viewMode === "history") {
      setViewMode("chat");
      return;
    }
    setViewMode("history");
    if (session) {
      void loadHistory();
    }
  };

  const handleOpenImport = () => {
    if (viewMode === "import") {
      setViewMode("chat");
      return;
    }
    setViewMode("import");
    if (session) {
      void loadImportableReports();
    }
  };

  const handleSelectConversation = async (convId: string) => {
    if (!session) return;
    setViewMode("chat");
    setErrorMsg(null);
    setActiveConversationId(convId);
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
        }))
      );
      if (conv.context_snapshot && conv.context_module) {
        const mod = conv.context_module as ChatbotModuleType;
        const meta = buildInlineReportMeta(
          mod,
          conv.context_title || conv.title,
          conv.context_snapshot,
          conv.context_conversation_id,
          conv.context_analysis_id
        );
        setAttachedReport({ meta, report: conv.context_snapshot });
        setLockedContext({
          path: moduleToPath(mod, "/chatbot"),
          module: mod,
          label: meta.module_label,
        });
      } else {
        setAttachedReport(null);
        const mod = (conv.context_module as ChatbotModuleType | null) ?? null;
        setLockedContext({
          path: moduleToPath(mod, "/chatbot"),
          module: mod,
          label: mod
            ? CHATBOT_MODULE_LABELS[mod] || "Lịch sử hội thoại"
            : "Lịch sử hội thoại",
        });
      }
    } catch (err) {
      setErrorMsg(describeChatbotError(err, "Không thể mở cuộc trò chuyện này."));
    }
  };

  const handleImportOption = async (opt: ImportableOption) => {
    if (!session) return;
    setImportingId(opt.id);
    setImportError(null);
    try {
      const res = await importReportForChatbot(
        {
          module: opt.module,
          conversation_id: opt.conversationId,
          analysis_id: opt.analysisId,
          title: opt.title,
          chatbot_conversation_id: activeConversationId ?? undefined,
        },
        session.idToken
      );
      setAttachedReport({ meta: res.report_meta, report: res.report });
      setLockedContext({
        path: moduleToPath(res.report_meta.module, currentPath),
        module: res.report_meta.module,
        label: res.report_meta.module_label,
      });
      setViewMode("chat");
    } catch (err) {
      setImportError(describeChatbotError(err, "Không thể nhập báo cáo này."));
    } finally {
      setImportingId(null);
    }
  };

  const handleReattachPageReport = () => {
    if (!activePageReport) return;
    setDetachedPageReportRef(null);
    prevPageReportRef.current = activePageReport.report;
    const meta = buildInlineReportMeta(
      activePageReport.module,
      activePageReport.title,
      activePageReport.report,
      activePageReport.conversationId,
      activePageReport.analysisId
    );
    setAttachedReport({ meta, report: activePageReport.report });
  };

  const handleDetachReport = () => {
    if (activePageReport && attachedReport?.report === activePageReport.report) {
      setDetachedPageReportRef(activePageReport.report);
    }
    setAttachedReport(null);
  };

  const handleStopStreaming = () => {
    streamAbortRef.current?.abort();
    streamAbortRef.current = null;
  };

  const handleNewChat = () => {
    streamAbortRef.current?.abort();
    streamAbortRef.current = null;
    setSending(false);
    setActiveConversationId(null);
    setMessages([]);
    setLockedContext(null);
    setDetachedPageReportRef(null);
    setErrorMsg(null);
    setSyncNotice(null);
    setViewMode("chat");

    // Re-sync cleanly to the tab/report currently visible on screen
    if (activePageReport) {
      prevPageReportRef.current = activePageReport.report;
      const meta = buildInlineReportMeta(
        activePageReport.module,
        activePageReport.title,
        activePageReport.report,
        activePageReport.conversationId,
        activePageReport.analysisId
      );
      setAttachedReport({ meta, report: activePageReport.report });
    } else {
      prevPageReportRef.current = null;
      setAttachedReport(null);
    }

    if (currentPath === "/real-estate") setImportTab("real-estate");
    else if (currentPath === "/fraud-detection") setImportTab("fraud");
    else if (currentPath === "/venture-advisor") setImportTab("venture");

    textareaRef.current?.focus();
  };

  const handleExpandFullPage = () => {
    if (attachedReport) {
      savePendingChatbotReport({
        module: attachedReport.meta.module,
        title: attachedReport.meta.title,
        conversationId: attachedReport.meta.conversation_id,
        analysisId: attachedReport.meta.analysis_id,
        report: attachedReport.report,
      });
    }
    onOpenChange(false);
    if (activeConversationId) {
      onNavigate(`/chatbot?conversation=${encodeURIComponent(activeConversationId)}`);
    } else if (
      attachedReport &&
      (attachedReport.meta.module === "real-estate" ||
        attachedReport.meta.module === "fraud" ||
        attachedReport.meta.module === "venture")
    ) {
      onNavigate(
        buildChatbotReportUrl({
          module: attachedReport.meta.module,
          conversationId: attachedReport.meta.conversation_id,
          analysisId: attachedReport.meta.analysis_id,
          title: attachedReport.meta.title,
        })
      );
    } else {
      onNavigate("/chatbot");
    }
  };

  const handleModuleSuggestionClick = (suggestion: ModuleSuggestion) => {
    if (suggestion.route === "action:cashflow") {
      onOpenCashflow();
      return;
    }
    onNavigate(suggestion.route);
  };

  const handleSend = useCallback(
    async (overrideText?: string) => {
      const text = (overrideText ?? inputValue).trim();
      if (!text || sending) return;

      // Pin the module/page position on the very first message of a session
      const pinnedContext: LockedSessionContext =
        lockedContext ??
        (attachedReport
          ? {
              path: moduleToPath(attachedReport.meta.module, currentPath),
              module: attachedReport.meta.module,
              label: attachedReport.meta.module_label,
            }
          : {
              path: pageInfo.path,
              module: pageInfo.module,
              label: pageInfo.label,
            });
      if (!lockedContext) {
        setLockedContext(pinnedContext);
      }

      const contextModuleToSend: ChatbotModuleType | null =
        attachedReport?.meta.module ?? pinnedContext.module ?? null;

      setErrorMsg(null);
      setSyncNotice(null);
      setViewMode("chat");
      if (!overrideText) {
        setInputValue("");
      }

      const historyWindow: ChatHistoryTurn[] = messages
        .filter((m) => !m.isStreaming && m.content.trim().length > 0)
        .slice(-MAX_HISTORY_WINDOW)
        .map((m) => ({ role: m.role, content: m.content }));

      const now = Date.now();
      const userMsg: LocalMessage = {
        id: `u-${now}`,
        role: "user",
        content: text,
      };
      const assistantId = `a-${now + 1}`;
      const placeholderAssistant: LocalMessage = {
        id: assistantId,
        role: "assistant",
        content: "",
        isStreaming: true,
      };
      setMessages((prev) => [...prev, userMsg, placeholderAssistant]);
      setSending(true);

      const controller = new AbortController();
      streamAbortRef.current = controller;

      let pendingChunk = "";
      let rafId: number | null = null;
      let streamedText = "";

      const flushPendingChunk = () => {
        rafId = null;
        if (!pendingChunk) return;
        const batch = pendingChunk;
        pendingChunk = "";
        setMessages((prev) =>
          prev.map((m) =>
            m.id === assistantId ? { ...m, content: m.content + batch } : m
          )
        );
      };

      try {
        const res = await sendChatMessageStream(
          {
            message: text,
            mode: attachedReport ? "report_qa" : "auto",
            context_module: contextModuleToSend,
            conversation_id: activeConversationId,
            conversation_title: attachedReport
              ? `Hỏi AI — ${attachedReport.meta.title}`.slice(0, 190)
              : undefined,
            history: historyWindow,
            report_context: attachedReport
              ? {
                  module: attachedReport.meta.module,
                  title: attachedReport.meta.title,
                  conversation_id: attachedReport.meta.conversation_id ?? null,
                  analysis_id: attachedReport.meta.analysis_id ?? null,
                  report: attachedReport.report,
                }
              : null,
            persist_to_firebase: Boolean(session),
          },
          session?.idToken ?? null,
          {
            onMeta: (meta) => {
              if (meta.conversation_id) {
                setActiveConversationId((prev) => prev ?? meta.conversation_id ?? null);
              }
            },
            onDelta: (delta) => {
              streamedText += delta;
              pendingChunk += delta;
              if (rafId === null) {
                rafId = window.requestAnimationFrame(flushPendingChunk);
              }
            },
          },
          controller.signal
        );

        if (rafId !== null) {
          window.cancelAnimationFrame(rafId);
          rafId = null;
        }
        pendingChunk = "";

        setMessages((prev) =>
          prev.map((m) =>
            m.id === assistantId
              ? {
                  ...m,
                  content: res.reply,
                  intent: res.intent,
                  suggestedModules: res.suggested_modules ?? [],
                  followUpQuestions: res.follow_up_questions ?? [],
                  isStreaming: false,
                }
              : m
          )
        );

        if (res.report_meta && attachedReport) {
          setAttachedReport({ meta: res.report_meta, report: attachedReport.report });
        }

        if (res.conversation_id) {
          setActiveConversationId(res.conversation_id);
          if (res.persistence_scheduled && session) {
            setSyncNotice("Đã lưu nền");
          }
        }
      } catch (err) {
        if (rafId !== null) {
          window.cancelAnimationFrame(rafId);
          rafId = null;
        }
        if (pendingChunk) {
          const remaining = pendingChunk;
          pendingChunk = "";
          setMessages((prev) =>
            prev.map((m) =>
              m.id === assistantId ? { ...m, content: m.content + remaining } : m
            )
          );
        }

        const isAborted =
          controller.signal.aborted ||
          (err instanceof DOMException && err.name === "AbortError");

        if (isAborted) {
          setMessages((prev) =>
            prev
              .map((m) =>
                m.id === assistantId ? { ...m, isStreaming: false } : m
              )
              .filter((m) => !(m.id === assistantId && !m.content.trim()))
          );
        } else {
          setMessages((prev) =>
            prev
              .map((m) =>
                m.id === assistantId ? { ...m, isStreaming: false } : m
              )
              .filter((m) => !(m.id === assistantId && !streamedText.trim() && !m.content.trim()))
          );
          setErrorMsg(
            describeChatbotError(
              err,
              "Không thể gửi câu hỏi lúc này. Vui lòng thử lại."
            )
          );
        }
      } finally {
        if (streamAbortRef.current === controller) {
          streamAbortRef.current = null;
        }
        setSending(false);
      }
    },
    [
      activeConversationId,
      attachedReport,
      currentPath,
      inputValue,
      lockedContext,
      messages,
      pageInfo.label,
      pageInfo.module,
      pageInfo.path,
      sending,
      session,
    ]
  );

  const handleKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      void handleSend();
    }
  };

  const filteredImportOptions = useMemo(
    () => importOptions.filter((opt) => opt.module === importTab),
    [importOptions, importTab]
  );

  const hasUnattachedPageReport = Boolean(
    !isSessionLocked &&
      activePageReport &&
      attachedReport?.report !== activePageReport.report
  );

  const isViewingDifferentTab = Boolean(
    isSessionLocked &&
      (effectiveContext.path !== currentPath ||
        (activePageReport && attachedReport?.report !== activePageReport.report))
  );

  return (
    <div
      className={`cbw-root${hidden ? " is-hidden" : ""}${quietLauncher ? " is-quiet" : ""}`}
      aria-live="polite"
      aria-hidden={hidden || undefined}
    >
      {!open ? (
        <div className="cbw-launcher-shell">
          {!quietLauncher && (
            <button
              type="button"
              className="cbw-launcher-pill"
              onClick={() => onOpenChange(true)}
              aria-label="Mở Trợ lý AI ScamShield"
            >
              <span className="cbw-launcher-pill-dot" aria-hidden="true" />
              <span>{isSessionLocked ? "Tiếp tục hỏi AI" : "Hỏi trợ lý AI"}</span>
            </button>
          )}

          <button
            type="button"
            className="cbw-launcher"
            onClick={() => onOpenChange(true)}
            aria-label="Mở Trợ lý AI ScamShield"
            title={
              isSessionLocked
                ? `Tiếp tục phiên hỏi đáp (${effectiveContext.label})`
                : "Hỏi AI"
            }
            aria-expanded={false}
            aria-haspopup="dialog"
          >
            {!quietLauncher && (
              <span className="cbw-launcher-ring" aria-hidden="true" />
            )}
            <span className="cbw-launcher-mascot-wrap" aria-hidden="true">
              <img
                src={mascotLogo}
                alt=""
                className="cbw-launcher-mascot"
              />
              <span className="cbw-online-dot" />
            </span>
          </button>
        </div>
      ) : (
        <section
          className="cbw-panel"
          role="dialog"
          aria-label="Trợ lý AI ScamShield"
        >
          {/* Header with Mascot */}
          <header className="cbw-header">
            <div className="cbw-header-brand">
              <span className="cbw-header-mascot-wrap" aria-hidden="true">
                <img
                  src={mascotLogo}
                  alt="ScamShield Mascot"
                  className="cbw-header-mascot"
                />
                <span className="cbw-online-dot" />
              </span>
              <div className="cbw-header-copy">
                <h2 className="cbw-header-title">Trợ lý AI ScamShield</h2>
                <span className="cbw-header-sub">
                  {isSessionLocked ? (
                    <span className="cbw-header-locked">
                      <LockSimple size={11} weight="bold" aria-hidden="true" />
                      <span>
                        {attachedReport
                          ? `Đã khóa · ${attachedReport.meta.module_label}`
                          : `Đã khóa · ${effectiveContext.label}`}
                      </span>
                    </span>
                  ) : attachedReport ? (
                    `Bám sát báo cáo · ${attachedReport.meta.module_label}`
                  ) : (
                    `Đang ở: ${pageInfo.label}`
                  )}
                </span>
              </div>
            </div>

            <div className="cbw-header-actions">
              <button
                type="button"
                className={`cbw-icon-btn ${viewMode === "history" ? "is-active" : ""}`}
                title="Lịch sử trò chuyện"
                aria-label="Lịch sử trò chuyện"
                onClick={handleOpenHistory}
              >
                <ClockCounterClockwise size={17} weight="regular" />
              </button>
              <button
                type="button"
                className={`cbw-icon-btn ${viewMode === "import" ? "is-active" : ""}`}
                title="Nhập báo cáo từ Firebase"
                aria-label="Nhập báo cáo từ Firebase"
                onClick={handleOpenImport}
              >
                <FolderOpen size={17} weight="regular" />
              </button>
              <button
                type="button"
                className="cbw-icon-btn"
                title="Cuộc trò chuyện mới"
                aria-label="Cuộc trò chuyện mới"
                onClick={handleNewChat}
              >
                <Plus size={17} weight="bold" />
              </button>
              <button
                type="button"
                className="cbw-icon-btn"
                title="Mở toàn màn hình (/chatbot)"
                aria-label="Mở toàn màn hình"
                onClick={handleExpandFullPage}
              >
                <ArrowsOutSimple size={16} weight="regular" />
              </button>
              <button
                type="button"
                className="cbw-icon-btn"
                title="Thu gọn"
                aria-label="Đóng khung trò chuyện"
                onClick={() => onOpenChange(false)}
              >
                <X size={17} weight="bold" />
              </button>
            </div>
          </header>

          {/* Module / Report Context Strip */}
          {viewMode === "chat" && (
            <>
              <div
                className={`cbw-context-strip ${attachedReport ? "is-report" : ""}${isSessionLocked ? " is-locked" : ""}`}
              >
                {attachedReport ? (
                  <>
                    <div className="cbw-context-copy">
                      <span className="cbw-context-label">
                        {isSessionLocked ? (
                          <LockSimple size={12} weight="bold" aria-hidden="true" />
                        ) : (
                          <FileText size={12} weight="bold" aria-hidden="true" />
                        )}
                        <span>
                          {attachedReport.meta.module_label}
                          {typeof attachedReport.meta.risk_score === "number"
                            ? ` · Rủi ro ${Math.round(attachedReport.meta.risk_score)}/100`
                            : ""}
                        </span>
                      </span>
                      <span
                        className="cbw-context-name"
                        title={attachedReport.meta.title}
                      >
                        {attachedReport.meta.title}
                      </span>
                    </div>
                    <div className="cbw-context-btns">
                      {isSessionLocked ? (
                        <span
                          className="cbw-lock-pill"
                          title="Phiên đang được khóa cố định theo báo cáo này. Nhấn + để mở cuộc trò chuyện mới."
                        >
                          Đang khóa
                        </span>
                      ) : (
                        <button
                          type="button"
                          className="cbw-icon-btn"
                          title="Gỡ báo cáo đang gắn"
                          aria-label="Gỡ báo cáo đang gắn"
                          onClick={handleDetachReport}
                        >
                          <X size={14} weight="bold" />
                        </button>
                      )}
                    </div>
                  </>
                ) : (
                  <>
                    <div className="cbw-context-copy">
                      <span className="cbw-context-hint">
                        {isSessionLocked
                          ? `Phiên đang khóa tại ${effectiveContext.label} — chuyển tab không đổi ngữ cảnh.`
                          : hasUnattachedPageReport
                            ? "Trang hiện tại có báo cáo sẵn sàng để hỏi AI."
                            : `Hỏi nhanh ngay tại ${pageInfo.label} hoặc nhập báo cáo đã lưu.`}
                      </span>
                    </div>
                    <div className="cbw-context-btns">
                      {isSessionLocked ? (
                        <span
                          className="cbw-lock-pill"
                          title="Phiên đang được khóa cố định theo phân hệ này. Nhấn + để mở cuộc trò chuyện mới."
                        >
                          Đang khóa
                        </span>
                      ) : hasUnattachedPageReport ? (
                        <button
                          type="button"
                          className="cbw-mini-btn is-primary"
                          onClick={handleReattachPageReport}
                        >
                          Gắn báo cáo này
                        </button>
                      ) : (
                        <button
                          type="button"
                          className="cbw-mini-btn"
                          onClick={handleOpenImport}
                        >
                          Nhập báo cáo
                        </button>
                      )}
                    </div>
                  </>
                )}
              </div>

              {isViewingDifferentTab && (
                <div className="cbw-drift-bar" role="status">
                  <span className="cbw-drift-text">
                    Đang xem <strong>{pageInfo.label}</strong> · Giữ nguyên phiên{" "}
                    <strong>{effectiveContext.label}</strong>
                  </span>
                  <button
                    type="button"
                    className="cbw-mini-btn"
                    onClick={handleNewChat}
                  >
                    Chat mới tại đây
                  </button>
                </div>
              )}
            </>
          )}

          {/* Body: Chat | History | Import */}
          <div className="cbw-body" ref={bodyScrollRef}>
            {viewMode === "history" ? (
              <>
                <div className="cbw-subview-head">
                  <strong>Lịch sử trò chuyện</strong>
                  <button
                    type="button"
                    className="cbw-mini-btn"
                    onClick={() => setViewMode("chat")}
                  >
                    <ArrowLeft size={12} style={{ marginRight: 4 }} />
                    Quay lại chat
                  </button>
                </div>

                {!session ? (
                  <div className="cbw-empty-note">
                    <span>Đăng nhập để xem lại lịch sử trò chuyện đã lưu trên Firebase.</span>
                    <button
                      type="button"
                      className="cbw-mini-btn is-primary"
                      onClick={() => {
                        onOpenChange(false);
                        onOpenAuth("login");
                      }}
                    >
                      <SignIn size={13} style={{ marginRight: 4, verticalAlign: -2 }} />
                      Đăng nhập
                    </button>
                  </div>
                ) : historyLoading ? (
                  <div className="cbw-empty-note">Đang tải lịch sử...</div>
                ) : historyError ? (
                  <div className="cbw-error-banner">
                    <span>{historyError}</span>
                    <button
                      type="button"
                      className="cbw-mini-btn"
                      onClick={() => void loadHistory()}
                    >
                      Thử lại
                    </button>
                  </div>
                ) : conversations.length === 0 ? (
                  <div className="cbw-empty-note">
                    Chưa có cuộc trò chuyện nào được lưu.
                  </div>
                ) : (
                  conversations.map((conv) => (
                    <button
                      key={conv.id}
                      type="button"
                      className={`cbw-list-item ${conv.id === activeConversationId ? "is-active" : ""}`}
                      onClick={() => void handleSelectConversation(conv.id)}
                    >
                      <strong>{conv.title}</strong>
                      <span>
                        {conv.last_message_preview || "Cuộc trò chuyện AI"} ·{" "}
                        {formatVietnamDateTime(conv.updated_at)}
                      </span>
                    </button>
                  ))
                )}
              </>
            ) : viewMode === "import" ? (
              <>
                <div className="cbw-subview-head">
                  <strong>Nhập báo cáo từ Firebase</strong>
                  <button
                    type="button"
                    className="cbw-mini-btn"
                    onClick={() => setViewMode("chat")}
                  >
                    <ArrowLeft size={12} style={{ marginRight: 4 }} />
                    Quay lại chat
                  </button>
                </div>

                {!session ? (
                  <div className="cbw-empty-note">
                    <span>Đăng nhập để tải báo cáo đã lưu từ BĐS, Hợp đồng hoặc Khởi nghiệp.</span>
                    <button
                      type="button"
                      className="cbw-mini-btn is-primary"
                      onClick={() => {
                        onOpenChange(false);
                        onOpenAuth("login");
                      }}
                    >
                      Đăng nhập
                    </button>
                  </div>
                ) : (
                  <>
                    <div className="cbw-tabs">
                      {(
                        [
                          { id: "real-estate", label: "BĐS" },
                          { id: "fraud", label: "Hợp đồng" },
                          { id: "venture", label: "Khởi nghiệp" },
                        ] as const
                      ).map((tab) => (
                        <button
                          key={tab.id}
                          type="button"
                          className={`cbw-mini-btn ${importTab === tab.id ? "is-primary" : ""}`}
                          onClick={() => setImportTab(tab.id)}
                        >
                          {tab.label}
                        </button>
                      ))}
                    </div>

                    {importLoading ? (
                      <div className="cbw-empty-note">Đang tải danh sách báo cáo...</div>
                    ) : importError ? (
                      <div className="cbw-error-banner">
                        <span>{importError}</span>
                      </div>
                    ) : filteredImportOptions.length === 0 ? (
                      <div className="cbw-empty-note">
                        Chưa có báo cáo đã lưu trong phân hệ{" "}
                        <strong>{CHATBOT_MODULE_LABELS[importTab]}</strong>.
                      </div>
                    ) : (
                      filteredImportOptions.map((opt) => (
                        <button
                          key={opt.id}
                          type="button"
                          className="cbw-list-item"
                          disabled={Boolean(importingId)}
                          onClick={() => void handleImportOption(opt)}
                        >
                          <strong>
                            {importingId === opt.id ? "Đang nhập..." : opt.title}
                          </strong>
                          <span>
                            {opt.preview} · {formatVietnamDateTime(opt.updatedAt)}
                          </span>
                        </button>
                      ))
                    )}
                  </>
                )}
              </>
            ) : messages.length === 0 ? (
              <div className="cbw-welcome">
                <div className="cbw-welcome-mascot-ring" aria-hidden="true">
                  <img
                    src={mascotLogo}
                    alt="ScamShield Mascot"
                    className="cbw-welcome-mascot"
                  />
                </div>
                <h3>
                  {attachedReport
                    ? `Hỏi mình về "${attachedReport.meta.title}"`
                    : `Xin chào! Mình là Trợ lý ScamShield`}
                </h3>
                <p>
                  {attachedReport
                    ? "Mình đã đọc xong báo cáo đang mở trên màn hình và sẽ trả lời chính xác theo dữ liệu trong báo cáo này."
                    : `Bạn đang ở mục ${pageInfo.label}. Hãy đặt câu hỏi để mình gợi ý đúng công cụ hoặc giải đáp báo cáo của bạn.`}
                </p>

                <div className="cbw-quick-list">
                  {(attachedReport
                    ? attachedReport.meta.starter_questions
                    : pageInfo.starters
                  ).map((question) => (
                    <button
                      key={question}
                      type="button"
                      className="cbw-quick-btn"
                      onClick={() => void handleSend(question)}
                    >
                      {question}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              <>
                {messages.map((msg) => (
                  <div
                    key={msg.id}
                    className={`cbw-msg-row ${msg.role === "user" ? "is-user" : "is-assistant"}`}
                  >
                    {msg.role === "assistant" && (
                      <span className="cbw-msg-mascot-wrap" aria-hidden="true">
                        <img
                          src={mascotLogo}
                          alt=""
                          className="cbw-msg-mascot"
                        />
                      </span>
                    )}

                    <div
                      className={`cbw-bubble${
                        msg.isStreaming && !msg.content ? " is-typing" : ""
                      }`}
                    >
                      {msg.role === "user" ? (
                        <span>{msg.content}</span>
                      ) : msg.isStreaming && !msg.content ? (
                        <div
                          className="cb-typing"
                          role="status"
                          aria-label="Trợ lý AI đang phân tích"
                        >
                          <span className="cb-typing-dots" aria-hidden="true">
                            <span />
                            <span />
                            <span />
                          </span>
                          <span className="cb-typing-label">Đang phân tích</span>
                        </div>
                      ) : (
                        <>
                          <RichMarkdown
                            content={msg.content}
                            onNavigate={onNavigate}
                          />
                          {msg.isStreaming && (
                            <span
                              className="cb-stream-cursor"
                              aria-label="Đang trả lời"
                            />
                          )}

                          {msg.suggestedModules &&
                            msg.suggestedModules.length > 0 && (
                              <div className="cbw-module-list">
                                {msg.suggestedModules.map((mod) => {
                                  const Icon = moduleIcon(mod.module);
                                  return (
                                    <div key={mod.module} className="cbw-module-card">
                                      <div className="cbw-module-card-top">
                                        <span className="cbw-module-card-title">
                                          <Icon size={15} weight="regular" />
                                          <span>{mod.short_label}</span>
                                        </span>
                                        <span className="cbw-module-card-conf">
                                          {Math.round(mod.confidence * 100)}%
                                        </span>
                                      </div>
                                      <p>{mod.description}</p>
                                      <div>
                                        <button
                                          type="button"
                                          className="cbw-mini-btn is-primary"
                                          onClick={() =>
                                            handleModuleSuggestionClick(mod)
                                          }
                                        >
                                          {mod.cta_label}{" "}
                                          <ArrowRight
                                            size={12}
                                            weight="bold"
                                            style={{ verticalAlign: -1 }}
                                          />
                                        </button>
                                      </div>
                                    </div>
                                  );
                                })}
                              </div>
                            )}

                          {msg.followUpQuestions &&
                            msg.followUpQuestions.length > 0 && (
                              <div className="cbw-followups">
                                {msg.followUpQuestions.map((q) => (
                                  <button
                                    key={q}
                                    type="button"
                                    className="cbw-chip"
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
                ))}
              </>
            )}

            {errorMsg && viewMode === "chat" && (
              <div className="cbw-error-banner" role="alert">
                <span>{errorMsg}</span>
                <button
                  type="button"
                  className="cbw-icon-btn"
                  aria-label="Đóng thông báo lỗi"
                  onClick={() => setErrorMsg(null)}
                >
                  <X size={13} weight="bold" />
                </button>
              </div>
            )}

            <div ref={messagesEndRef} />
          </div>

          {/* Composer */}
          {viewMode === "chat" && (
            <div className="cbw-composer-wrap">
              <div className="cbw-composer">
                <textarea
                  ref={textareaRef}
                  rows={1}
                  className="cbw-textarea"
                  value={inputValue}
                  onChange={(e) => setInputValue(e.target.value)}
                  onKeyDown={handleKeyDown}
                  placeholder={
                    attachedReport
                      ? "Hỏi về điều khoản, điểm rủi ro, checklist..."
                      : `Hỏi nhanh tại ${effectiveContext.label}...`
                  }
                  disabled={sending}
                  maxLength={4000}
                />
                {sending ? (
                  <button
                    type="button"
                    className="cbw-send-btn is-stop"
                    onClick={handleStopStreaming}
                    aria-label="Dừng trả lời"
                    title="Dừng trả lời"
                  >
                    <Stop size={14} weight="fill" />
                  </button>
                ) : (
                  <button
                    type="button"
                    className="cbw-send-btn"
                    disabled={!inputValue.trim()}
                    onClick={() => void handleSend()}
                    aria-label="Gửi câu hỏi"
                  >
                    <PaperPlaneRight size={15} weight="bold" />
                  </button>
                )}
              </div>
              <div className="cbw-foot">
                <span>
                  {attachedReport
                    ? "Bám sát báo cáo · Nhớ 10 tin nhắn"
                    : "Enter gửi · Shift+Enter xuống dòng"}
                </span>
                {syncNotice && (
                  <span className="cbw-sync">
                    <CloudCheck size={13} weight="bold" />
                    <span>{syncNotice}</span>
                  </span>
                )}
              </div>
            </div>
          )}
        </section>
      )}
    </div>
  );
}
