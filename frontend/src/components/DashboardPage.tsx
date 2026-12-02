import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  ArrowRight,
  ArrowsClockwise,
  Buildings,
  CheckCircle,
  ChartLineUp,
  Coins,
  FileMagnifyingGlass,
  Lightbulb,
  MagnifyingGlass,
  Plus,
  Wallet,
  WarningCircle,
  WarningOctagon,
  X,
} from "@phosphor-icons/react";
import type { AuthSession } from "../api/auth";
import { listFraudConversations } from "../api/fraud";
import { listRealEstateConversations } from "../api/realEstate";
import { listVentureConversations } from "../api/venture";
import type { AuthMode } from "./AuthView";
import { formatVnd } from "../data/content";
import { computeCashflowSummary } from "../utils/cashflow";
import {
  describeHistoryError,
  formatDecimalVi,
  formatVietnamDateTime,
} from "../utils/formatters";
import {
  buildCaseUrl,
  type WorkspaceModuleKey,
} from "../utils/workspaceRouting";
import { WorkspaceShell, type CommandCaseItem } from "./WorkspaceShell";
import { CaseList, type CaseRowItem } from "./workspace/CaseList";
import { StatusBadge } from "./workspace/StatusBadge";
import { WorkspaceDialog } from "./workspace/WorkspaceDialog";
import {
  WorkspaceEmptyState,
  WorkspaceErrorCallout,
  WorkspaceSkeletonRows,
} from "./workspace/AsyncState";
import "./DashboardPage.css";

interface DashboardPageProps {
  session: AuthSession | null;
  onNavigate: (path: string) => void;
  onOpenAuth: (mode?: AuthMode) => void;
  onOpenCashflow: () => void;
  onLogout: () => void;
}

type ModuleFilter = "all" | WorkspaceModuleKey;

interface SourceSliceState {
  items: CaseRowItem[];
  loading: boolean;
  error: string | null;
}

const INITIAL_SLICE: SourceSliceState = {
  items: [],
  loading: false,
  error: null,
};

const SOURCE_LABELS: Record<WorkspaceModuleKey, string> = {
  fraud: "Kiểm tra hợp đồng",
  "real-estate": "Thẩm định BĐS",
  venture: "Tư vấn khởi nghiệp",
};

const CREATE_OPTIONS: Array<{
  id: WorkspaceModuleKey;
  title: string;
  shortDescription: string;
  description: string;
  path: string;
  icon: typeof FileMagnifyingGlass;
}> = [
  {
    id: "fraud",
    title: "Kiểm tra hợp đồng",
    shortDescription: "Rà soát điều khoản và rủi ro",
    description:
      "Tải tệp hoặc dán nội dung hợp đồng đầu tư, lao động, thuê nhà để rà soát điều khoản rủi ro.",
    path: "/fraud-detection",
    icon: FileMagnifyingGlass,
  },
  {
    id: "real-estate",
    title: "Thẩm định BĐS",
    shortDescription: "Đọc hồ sơ và đối chiếu pháp lý",
    description:
      "Đọc sổ đỏ, hợp đồng đặt cọc, kiểm tra 5 nhóm pháp lý và đối chiếu nguồn quy hoạch.",
    path: "/real-estate",
    icon: Buildings,
  },
  {
    id: "venture",
    title: "Tư vấn khởi nghiệp",
    shortDescription: "Đánh giá ý tưởng và phương án vốn",
    description:
      "Kiểm tra giả định vốn, thời gian, kịch bản mô phỏng và kế hoạch kiểm chứng phương án.",
    path: "/venture-advisor",
    icon: Lightbulb,
  },
];

export function DashboardPage({
  session,
  onNavigate,
  onOpenAuth,
  onOpenCashflow,
  onLogout,
}: DashboardPageProps) {
  const [moduleFilter, setModuleFilter] = useState<ModuleFilter>("all");
  const [searchQuery, setSearchQuery] = useState("");
  const [createDialogOpen, setCreateDialogOpen] = useState(false);

  const [fraudSlice, setFraudSlice] = useState<SourceSliceState>(INITIAL_SLICE);
  const [estateSlice, setEstateSlice] = useState<SourceSliceState>(INITIAL_SLICE);
  const [ventureSlice, setVentureSlice] = useState<SourceSliceState>(INITIAL_SLICE);

  // Optional trial cashflow sandbox (only shown when explicitly opened by user)
  const [sandboxOpen, setSandboxOpen] = useState(false);
  const [simLiquidityM, setSimLiquidityM] = useState(200);
  const [simEssentialM, setSimEssentialM] = useState(15);

  const abortControllersRef = useRef<Record<WorkspaceModuleKey, AbortController | null>>({
    fraud: null,
    "real-estate": null,
    venture: null,
  });

  useEffect(() => {
    document.title = "Tổng quan - ScamShield";
    return () => {
      document.title =
        "ScamShield - Nền tảng Financial Intelligence, Chống Lừa Đảo & Hỗ Trợ Quyết Định Tài Chính Cá Nhân";
    };
  }, []);

  const sessionToken = session?.idToken ?? null;
  const sessionUid = session?.uid ?? null;

  const fetchSource = useCallback(
    async (source: WorkspaceModuleKey, token: string) => {
      abortControllersRef.current[source]?.abort();
      const controller = new AbortController();
      abortControllersRef.current[source] = controller;

      const setSlice =
        source === "fraud"
          ? setFraudSlice
          : source === "real-estate"
            ? setEstateSlice
            : setVentureSlice;

      setSlice((prev) => ({ ...prev, loading: true, error: null }));

      try {
        if (source === "fraud") {
          const res = await listFraudConversations(token, {
            limit: 4,
            signal: controller.signal,
          });
          if (controller.signal.aborted) return;
          const mapped: CaseRowItem[] = res.items.map((conv) => {
            const analysisId =
              conv.active_analysis_id || conv.latest_analysis_id || null;
            const rawTime = conv.updated_at || conv.created_at;
            return {
              id: `fraud-${conv.id}`,
              module: "fraud",
              conversationId: conv.id,
              analysisId,
              title: conv.title,
              preview: conv.last_message_preview || "",
              updatedAtLabel: formatVietnamDateTime(rawTime),
              sortTime: Date.parse(rawTime) || 0,
              hasSavedReport: Boolean(analysisId),
              archived: conv.archived,
              targetUrl: buildCaseUrl("fraud", {
                conversationId: conv.id,
                analysisId,
              }),
            };
          });
          setSlice({ items: mapped, loading: false, error: null });
          return;
        }

        if (source === "real-estate") {
          const res = await listRealEstateConversations(token, {
            limit: 4,
            signal: controller.signal,
          });
          if (controller.signal.aborted) return;
          const mapped: CaseRowItem[] = res.items.map((conv) => {
            const analysisId =
              conv.active_analysis_id || conv.latest_analysis_id || null;
            const rawTime = conv.updated_at || conv.created_at;
            return {
              id: `real-estate-${conv.id}`,
              module: "real-estate",
              conversationId: conv.id,
              analysisId,
              title: conv.title,
              preview: conv.last_message_preview || "",
              updatedAtLabel: formatVietnamDateTime(rawTime),
              sortTime: Date.parse(rawTime) || 0,
              hasSavedReport: Boolean(analysisId),
              archived: conv.archived,
              targetUrl: buildCaseUrl("real-estate", {
                conversationId: conv.id,
                analysisId,
              }),
            };
          });
          setSlice({ items: mapped, loading: false, error: null });
          return;
        }

        const res = await listVentureConversations(token, {
          limit: 4,
          signal: controller.signal,
        });
        if (controller.signal.aborted) return;
        const mapped: CaseRowItem[] = res.items.map((conv) => {
          const analysisId =
            conv.active_analysis_id || conv.latest_analysis_id || null;
          const rawTime = conv.updated_at || conv.created_at;
          return {
            id: `venture-${conv.id}`,
            module: "venture",
            conversationId: conv.id,
            analysisId,
            title: conv.title,
            preview: conv.last_message_preview || "",
            updatedAtLabel: formatVietnamDateTime(rawTime),
            sortTime: Date.parse(rawTime) || 0,
            hasSavedReport: Boolean(analysisId),
            archived: conv.archived,
            targetUrl: buildCaseUrl("venture", {
              conversationId: conv.id,
              analysisId,
            }),
          };
        });
        setSlice({ items: mapped, loading: false, error: null });
      } catch (err) {
        if (
          controller.signal.aborted ||
          (err instanceof DOMException && err.name === "AbortError")
        ) {
          return;
        }
        setSlice((prev) => ({
          ...prev,
          loading: false,
          error: describeHistoryError(
            err,
            `Chưa tải được lịch sử ${SOURCE_LABELS[source].toLowerCase()}.`
          ),
        }));
      }
    },
    []
  );

  const loadAllSources = useCallback(
    (token: string) => {
      void fetchSource("fraud", token);
      void fetchSource("real-estate", token);
      void fetchSource("venture", token);
    },
    [fetchSource]
  );

  useEffect(() => {
    const controllers = abortControllersRef.current;
    if (!sessionToken || !sessionUid) {
      controllers.fraud?.abort();
      controllers["real-estate"]?.abort();
      controllers.venture?.abort();
      setFraudSlice(INITIAL_SLICE);
      setEstateSlice(INITIAL_SLICE);
      setVentureSlice(INITIAL_SLICE);
      return;
    }

    loadAllSources(sessionToken);

    return () => {
      controllers.fraud?.abort();
      controllers["real-estate"]?.abort();
      controllers.venture?.abort();
    };
  }, [sessionToken, sessionUid, loadAllSources]);

  const mergedCases = useMemo(() => {
    const combined = [
      ...fraudSlice.items,
      ...estateSlice.items,
      ...ventureSlice.items,
    ];
    combined.sort((a, b) => b.sortTime - a.sortTime);
    return combined;
  }, [fraudSlice.items, estateSlice.items, ventureSlice.items]);

  const filteredCases = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return mergedCases.filter((item) => {
      if (moduleFilter !== "all" && item.module !== moduleFilter) return false;
      if (!q) return true;
      return (
        item.title.toLowerCase().includes(q) ||
        item.preview.toLowerCase().includes(q) ||
        SOURCE_LABELS[item.module].toLowerCase().includes(q)
      );
    });
  }, [mergedCases, moduleFilter, searchQuery]);

  const anyLoading =
    fraudSlice.loading || estateSlice.loading || ventureSlice.loading;

  const failedSources = useMemo(() => {
    const list: Array<{ key: WorkspaceModuleKey; label: string; error: string }> =
      [];
    if (fraudSlice.error) {
      list.push({ key: "fraud", label: SOURCE_LABELS.fraud, error: fraudSlice.error });
    }
    if (estateSlice.error) {
      list.push({
        key: "real-estate",
        label: SOURCE_LABELS["real-estate"],
        error: estateSlice.error,
      });
    }
    if (ventureSlice.error) {
      list.push({
        key: "venture",
        label: SOURCE_LABELS.venture,
        error: ventureSlice.error,
      });
    }
    return list;
  }, [fraudSlice.error, estateSlice.error, ventureSlice.error]);

  const allSourcesFailed =
    Boolean(session) &&
    !anyLoading &&
    failedSources.length === 3 &&
    mergedCases.length === 0;

  const cashflow = session?.account.PersonalCashflow ?? null;
  const summary = useMemo(
    () => (cashflow ? computeCashflowSummary(cashflow) : null),
    [cashflow]
  );

  const sandboxEstimate = useMemo(() => {
    const liquidity = simLiquidityM * 1_000_000;
    const essential = simEssentialM * 1_000_000;
    const requiredReserve = essential * 6;
    const suggestedMax = Math.max(0, liquidity - requiredReserve);
    const runwayMonths = essential > 0 ? liquidity / essential : 0;
    return {
      liquidity,
      essential,
      requiredReserve,
      suggestedMax,
      runwayMonths,
      isAboveMin: liquidity >= requiredReserve,
    };
  }, [simLiquidityM, simEssentialM]);

  const commandCases = useMemo<CommandCaseItem[]>(
    () =>
      mergedCases.map((item) => ({
        id: item.id,
        label: item.title,
        hint: `${SOURCE_LABELS[item.module]} · ${item.updatedAtLabel}`,
        onSelect: () => onNavigate(item.targetUrl),
      })),
    [mergedCases, onNavigate]
  );

  const hasActiveFilter = moduleFilter !== "all" || searchQuery.trim().length > 0;

  return (
    <WorkspaceShell
      activeNav="overview"
      title="Tổng quan"
      subtitle={session ? `Xin chào ${session.account.Name}. Hôm nay bạn muốn kiểm tra điều gì?` : "Chọn công cụ kiểm tra và bắt đầu đánh giá rủi ro của bạn."}
      session={session}
      onNavigate={onNavigate}
      onOpenAuth={onOpenAuth}
      onOpenCashflow={onOpenCashflow}
      onLogout={onLogout}
      loadedCasesForSearch={commandCases}
      topbarActions={
        <>
          <button
            type="button"
            className="ws-btn ws-btn-primary"
            onClick={() => setCreateDialogOpen(true)}
          >
            <Plus size={16} weight="bold" aria-hidden="true" />
            <span>Tạo hồ sơ kiểm tra</span>
          </button>
        </>
      }
    >
      {session && (
        <nav className="ws-dash-shortcuts" aria-label="Bắt đầu kiểm tra">
          {CREATE_OPTIONS.map((option) => {
            const Icon = option.icon;
            return (
              <button
                key={option.id}
                type="button"
                className="ws-dash-shortcut"
                onClick={() => onNavigate(option.path)}
              >
                <span className="ws-dash-shortcut-icon"><Icon size={24} aria-hidden="true" /></span>
                <span className="ws-dash-shortcut-copy">
                  <strong>{option.title}</strong>
                  <span>{option.shortDescription}</span>
                </span>
                <ArrowRight size={17} aria-hidden="true" />
              </button>
            );
          })}
        </nav>
      )}
      <div className="ws-dash-grid">
        {/* Primary Column: Open Task List (Guest) or Recent Cases (Authed) */}
        <section
          className="ws-dash-primary"
          aria-labelledby="dash-cases-heading"
        >
          {!session ? (
            <>
              <div className="ws-dash-section-head">
                <div>
                  <h2 id="dash-cases-heading" className="ws-section-title">
                    Chọn tác vụ kiểm tra
                  </h2>
                  <p className="ws-section-sub">
                    Kiểm tra trực tiếp ngay bây giờ, hoặc{" "}
                    <button
                      type="button"
                      className="ws-inline-link"
                      onClick={() => onOpenAuth("login")}
                    >
                      đăng nhập
                    </button>{" "}
                    để lưu lịch sử hồ sơ theo tài khoản.
                  </p>
                </div>
              </div>

              <ul className="ws-dash-task-list">
                {CREATE_OPTIONS.map((opt) => {
                  const Icon = opt.icon;
                  return (
                    <li key={opt.id} className="ws-dash-task-row">
                      <button
                        type="button"
                        className="ws-dash-task-btn"
                        onClick={() => onNavigate(opt.path)}
                      >
                        <span className="ws-dash-task-icon" aria-hidden="true">
                          <Icon size={20} weight="regular" />
                        </span>
                        <span className="ws-dash-task-title">{opt.title}</span>
                        <span className="ws-dash-task-desc">
                          {opt.description}
                        </span>
                        <span className="ws-dash-task-arrow" aria-hidden="true">
                          <ArrowRight size={16} weight="regular" />
                        </span>
                      </button>
                    </li>
                  );
                })}
              </ul>
            </>
          ) : (
            <>
              <div className="ws-dash-section-head">
                <div>
                  <h2 id="dash-cases-heading" className="ws-section-title">
                    Hồ sơ cập nhật gần đây
                  </h2>
                </div>

                <button
                  type="button"
                  className="ws-btn ws-btn-ghost ws-btn-sm"
                  disabled={anyLoading}
                  onClick={() => {
                    if (sessionToken) loadAllSources(sessionToken);
                  }}
                >
                  <ArrowsClockwise size={15} weight="regular" aria-hidden="true" />
                  <span>{anyLoading ? "Đang tải..." : "Làm mới"}</span>
                </button>
              </div>

              {/* Filter Tabs & Search */}
              <div className="ws-dash-toolbar">
                <div
                  className="ws-dash-tabs"
                  role="tablist"
                  aria-label="Lọc theo phân hệ"
                >
                  {(
                    [
                      { id: "all", label: "Tất cả" },
                      { id: "fraud", label: "Hợp đồng" },
                      { id: "real-estate", label: "BĐS" },
                      { id: "venture", label: "Khởi nghiệp" },
                    ] as const
                  ).map((tab) => (
                    <button
                      key={tab.id}
                      type="button"
                      role="tab"
                      aria-selected={moduleFilter === tab.id}
                      className={`ws-dash-tab ${
                        moduleFilter === tab.id ? "is-active" : ""
                      }`}
                      onClick={() => setModuleFilter(tab.id)}
                    >
                      {tab.label}
                    </button>
                  ))}
                </div>

                <div className="ws-dash-search-wrap">
                  <MagnifyingGlass size={15} weight="regular" aria-hidden="true" />
                  <label htmlFor="dash-local-search" className="ws-sr-only">
                    Tìm trong hồ sơ gần đây
                  </label>
                  <input
                    id="dash-local-search"
                    type="search"
                    className="ws-dash-search-input"
                    placeholder="Tìm hồ sơ..."
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                  />
                </div>
              </div>

              {/* Partial Source Failure Banner */}
              {failedSources.length > 0 && !allSourcesFailed && (
                <div className="ws-dash-partial-errors" role="alert">
                  {failedSources.map((src) => (
                    <div key={src.key} className="ws-dash-partial-row">
                      <span
                        style={{
                          display: "inline-flex",
                          alignItems: "center",
                          gap: "8px",
                        }}
                      >
                        <WarningCircle size={16} weight="fill" aria-hidden="true" />
                        <span>
                          <strong>{src.label}:</strong> {src.error}
                        </span>
                      </span>
                      <button
                        type="button"
                        className="ws-btn ws-btn-secondary ws-btn-sm"
                        onClick={() => {
                          if (sessionToken) void fetchSource(src.key, sessionToken);
                        }}
                      >
                        Thử lại
                      </button>
                    </div>
                  ))}
                </div>
              )}

              {/* Body States */}
              {anyLoading && mergedCases.length === 0 ? (
                <WorkspaceSkeletonRows rows={5} />
              ) : allSourcesFailed ? (
                <WorkspaceErrorCallout
                  title="Chưa tải được lịch sử."
                  message="Cả ba nguồn lịch sử (Hợp đồng, BĐS, Khởi nghiệp) đều gặp lỗi kết nối hoặc hết hạn phiên. Vui lòng thử lại."
                  onRetry={() => {
                    if (sessionToken) loadAllSources(sessionToken);
                  }}
                />
              ) : mergedCases.length === 0 ? (
                <WorkspaceEmptyState
                  title="Bạn chưa có hồ sơ đã lưu."
                  description="Các lần kiểm tra của bạn sẽ xuất hiện ở đây. Bắt đầu một hồ sơ để lưu kết quả và xem lại khi cần."
                  action={
                    <button
                      type="button"
                      className="ws-btn ws-btn-primary"
                      onClick={() => setCreateDialogOpen(true)}
                    >
                      <Plus size={16} weight="bold" aria-hidden="true" />
                      <span>Tạo hồ sơ đầu tiên</span>
                    </button>
                  }
                />
              ) : filteredCases.length === 0 ? (
                <WorkspaceEmptyState
                  title="Không tìm thấy hồ sơ phù hợp."
                  description="Thử xóa bộ lọc hoặc từ khóa đang nhập để xem lại các hồ sơ cập nhật gần đây."
                  action={
                    hasActiveFilter ? (
                      <button
                        type="button"
                        className="ws-btn ws-btn-secondary ws-btn-sm"
                        onClick={() => {
                          setModuleFilter("all");
                          setSearchQuery("");
                        }}
                      >
                        Xóa bộ lọc
                      </button>
                    ) : undefined
                  }
                />
              ) : (
                <>
                  <CaseList
                    items={filteredCases}
                    onOpenCase={(item) => onNavigate(item.targetUrl)}
                  />
                  <p className="ws-dash-scope-note">
                    Hiển thị {filteredCases.length} hồ sơ cập nhật gần đây. Mở
                    từng phân hệ để xem đầy đủ lịch sử.
                  </p>
                </>
              )}
            </>
          )}
          <section aria-labelledby="dash-market-heading" className="ws-dash-market">
            <h2 id="dash-market-heading" className="ws-section-title">Khám phá thị trường</h2>
            <ul className="ws-dash-task-list">
              {[
                { path: "/stock", title: "Phân tích cổ phiếu", description: "Chọn trong 50 mã để xem biểu đồ, đánh giá doanh nghiệp và bản tin.", icon: ChartLineUp },
                { path: "/gold", title: "Thị trường vàng", description: "So sánh giá mua, bán và xem vàng tăng giảm trong từng khoảng thời gian.", icon: Coins },
              ].map(({ path, title, description, icon: Icon }) => (
                <li key={path} className="ws-dash-task-row">
                  <button type="button" className="ws-dash-task-btn" onClick={() => onNavigate(path)}>
                    <span className="ws-dash-task-icon" aria-hidden="true"><Icon size={20} /></span>
                    <span className="ws-dash-task-title">{title}</span>
                    <span className="ws-dash-task-desc">{description}</span>
                    <span className="ws-dash-task-arrow" aria-hidden="true"><ArrowRight size={16} /></span>
                  </button>
                </li>
              ))}
            </ul>
          </section>
        </section>

        {/* Secondary Cashflow Rail (292px) */}
        <aside className="ws-dash-rail" aria-labelledby="dash-cashflow-heading">
          <div className="ws-rail-panel">
            <div className="ws-rail-head">
              <h2 id="dash-cashflow-heading" className="ws-section-title">
                Dòng tiền cá nhân
              </h2>
            </div>

            {!session ? (
              <>
                <p className="ws-section-sub" style={{ margin: 0 }}>
                  Lưu 6 chỉ số dòng tiền sau khi đăng nhập để đối chiếu quỹ dự
                  phòng 6 tháng khi kiểm tra hợp đồng, BĐS hoặc khởi nghiệp.
                </p>
                <div className="ws-rail-actions">
                  <button
                    type="button"
                    className="ws-btn ws-btn-secondary ws-btn-sm"
                    onClick={() => setSandboxOpen((prev) => !prev)}
                  >
                    {sandboxOpen ? "Ẩn bản ước tính thử" : "Mở ước tính thử"}
                  </button>
                </div>
              </>
            ) : !summary ? (
              <>
                <p className="ws-section-sub" style={{ margin: 0 }}>
                  Thêm thông tin tài chính để xem tiền dư hàng tháng, quỹ dự phòng và khả năng đầu tư.
                </p>
                <div className="ws-rail-actions">
                  <button
                    type="button"
                    className="ws-btn ws-btn-secondary ws-btn-sm"
                    onClick={onOpenCashflow}
                  >
                    <Wallet size={15} weight="regular" aria-hidden="true" />
                    <span>Thiết lập thông tin tài chính</span>
                  </button>
                </div>
              </>
            ) : (
              <>
                <div className="ws-rail-hero">
                  <span className="ws-rail-hero-label">
                    Quỹ dự phòng sau đầu tư
                  </span>
                  <span className="ws-rail-hero-value">
                    {formatDecimalVi(summary.emergencyRunwayMonths)} tháng
                  </span>

                  {summary.status === "within_reserve_limit" ? (
                    <span className="ws-rail-status is-positive">
                      <CheckCircle size={15} weight="fill" aria-hidden="true" />
                      <span>Trong ngưỡng dự phòng 6 tháng</span>
                    </span>
                  ) : summary.status === "insufficient_liquidity" ? (
                    <span className="ws-rail-status is-danger">
                      <WarningOctagon
                        size={15}
                        weight="fill"
                        aria-hidden="true"
                      />
                      <span>Khoản đầu tư vượt thanh khoản sẵn có</span>
                    </span>
                  ) : (
                    <span className="ws-rail-status is-warning">
                      <WarningCircle
                        size={15}
                        weight="fill"
                        aria-hidden="true"
                      />
                      <span>Dưới mốc dự phòng 6 tháng</span>
                    </span>
                  )}
                </div>

                <dl className="ws-rail-dl">
                  <div className="ws-rail-dl-row">
                    <dt>Hạn mức đầu tư gợi ý</dt>
                    <dd>{formatVnd(summary.suggestedMaxInvestment)}</dd>
                  </div>
                  <div className="ws-rail-dl-row">
                    <dt>Tiền dư hàng tháng</dt>
                    <dd
                      className={
                        summary.monthlySurplus >= 0 ? "" : "is-danger"
                      }
                    >
                      {formatVnd(summary.monthlySurplus)}
                    </dd>
                  </div>
                  <div className="ws-rail-dl-row">
                    <dt>Trả nợ / thu nhập</dt>
                    <dd
                      className={
                        summary.debtToIncomePct > 35 ? "is-warning" : ""
                      }
                    >
                      {formatDecimalVi(summary.debtToIncomePct)}%
                    </dd>
                  </div>
                  <div className="ws-rail-dl-row">
                    <dt>Tiền dư khi thu nhập giảm</dt>
                    <dd
                      className={
                        summary.stressedMonthlySurplus >= 0 ? "" : "is-danger"
                      }
                    >
                      {formatVnd(summary.stressedMonthlySurplus)}
                    </dd>
                  </div>
                </dl>

                <p className="ws-field-hint">Tỷ lệ trả nợ tính trên thu nhập hàng tháng. Kịch bản giả định thu nhập giảm 20%, chi tiêu tăng 10%.</p>
                <div className="ws-rail-actions">
                  <button
                    type="button"
                    className="ws-btn ws-btn-secondary ws-btn-sm"
                    onClick={onOpenCashflow}
                  >
                    <span>Cập nhật thông tin tài chính</span>
                  </button>
                </div>
              </>
            )}
          </div>

          {/* Explicit opt-in sandbox for guests (clearly marked unsaved) */}
          {!session && sandboxOpen && (
            <div className="ws-rail-panel">
              <div className="ws-rail-head">
                <h3 className="wa-rail-title">Ước tính quy tắc 6 tháng</h3>
                <StatusBadge tone="warning">Bản thử — chưa lưu</StatusBadge>
              </div>

              <div className="ws-field">
                <label htmlFor="dash-sim-liq" className="ws-label">
                  Thanh khoản sẵn có:{" "}
                  <strong className="ws-num">{simLiquidityM} triệu ₫</strong>
                </label>
                <input
                  id="dash-sim-liq"
                  type="range"
                  min={20}
                  max={1000}
                  step={10}
                  value={simLiquidityM}
                  onChange={(e) => setSimLiquidityM(Number(e.target.value))}
                />
              </div>

              <div className="ws-field">
                <label htmlFor="dash-sim-ess" className="ws-label">
                  Chi thiết yếu + trả nợ / tháng:{" "}
                  <strong className="ws-num">{simEssentialM} triệu ₫</strong>
                </label>
                <input
                  id="dash-sim-ess"
                  type="range"
                  min={5}
                  max={100}
                  step={1}
                  value={simEssentialM}
                  onChange={(e) => setSimEssentialM(Number(e.target.value))}
                />
              </div>

              <dl className="ws-rail-dl">
                <div className="ws-rail-dl-row">
                  <dt>Quỹ dự phòng 6 tháng cần giữ</dt>
                  <dd>{formatVnd(sandboxEstimate.requiredReserve)}</dd>
                </div>
                <div className="ws-rail-dl-row">
                  <dt>Hạn mức giải ngân thử</dt>
                  <dd
                    className={
                      sandboxEstimate.isAboveMin ? "is-positive" : "is-warning"
                    }
                  >
                    {formatVnd(sandboxEstimate.suggestedMax)}
                  </dd>
                </div>
              </dl>
            </div>
          )}
        </aside>
      </div>

      {/* Create Case Dialog (3 real workspace modules) */}
      <WorkspaceDialog
        open={createDialogOpen}
        onClose={() => setCreateDialogOpen(false)}
        labelledBy="dash-create-dialog-title"
        panelClassName="ws-create-dialog"
      >
        <div className="ws-create-dialog-head">
          <h2 id="dash-create-dialog-title">Tạo hồ sơ kiểm tra mới</h2>
          <button
            type="button"
            className="ws-btn-icon"
            aria-label="Đóng hộp thoại tạo hồ sơ"
            onClick={() => setCreateDialogOpen(false)}
          >
            <X size={18} weight="regular" aria-hidden="true" />
          </button>
        </div>

        <ul className="ws-dash-task-list">
          {CREATE_OPTIONS.map((opt) => {
            const Icon = opt.icon;
            return (
              <li key={opt.id} className="ws-dash-task-row">
                <button
                  type="button"
                  className="ws-dash-task-btn"
                  onClick={() => {
                    setCreateDialogOpen(false);
                    onNavigate(opt.path);
                  }}
                >
                  <span className="ws-dash-task-icon" aria-hidden="true">
                    <Icon size={20} weight="regular" />
                  </span>
                  <span className="ws-dash-task-title">{opt.title}</span>
                  <span className="ws-dash-task-desc">{opt.description}</span>
                  <span className="ws-dash-task-arrow" aria-hidden="true">
                    <ArrowRight size={16} weight="regular" />
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
      </WorkspaceDialog>
    </WorkspaceShell>
  );
}
