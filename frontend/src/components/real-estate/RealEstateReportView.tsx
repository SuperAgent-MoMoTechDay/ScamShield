import { useEffect, useMemo, useState } from "react";
import {
  ArrowSquareOut,
  CaretDown,
  CaretUp,
  CheckCircle,
  CheckSquare,
  GlobeHemisphereEast,
  Info,
  MinusCircle,
  Question,
  Square,
  Wallet,
  Warning,
  WarningCircle,
} from "@phosphor-icons/react";
import type { RealEstateReport } from "../../api/realEstate";
import { formatVnd } from "../../data/content";
import type { ComputedCashflowSummary } from "../../utils/cashflow";
import {
  formatDecimalVi,
  getHostname,
  isOfficialDomain,
  safeUrl,
} from "../../utils/formatters";
import { ReportSummary } from "../reports/ReportSummary";
import { FindingList } from "../reports/FindingList";
import type { ReportFindingItem } from "../reports/EvidencePanel";
import { StatusBadge, type BadgeTone } from "../workspace/StatusBadge";

interface RealEstateReportViewProps {
  report: RealEstateReport;
  docTypeLabel: string;
  cashflowSummary: ComputedCashflowSummary | null;
  checkedItems: Record<string, boolean>;
  onToggleChecklist: (item: string) => void;
  onOpenCashflow: () => void;
  formatFieldLabel: (key: string) => string;
}

const VERDICT_META: Record<
  string,
  { tone: BadgeTone; badge: string; headline: string; summary: string }
> = {
  SAFE: {
    tone: "positive",
    badge: "Chưa phát hiện rủi ro nổi bật",
    headline: "Chưa phát hiện rủi ro nổi bật trong nội dung hồ sơ đã đọc",
    summary:
      "Bộ quy tắc kiểm tra không ghi nhận vi phạm trọng yếu từ dữ liệu hiện có. Vẫn cần hoàn tất xác minh thực tế 5 hạng mục pháp lý trước khi đặt cọc.",
  },
  MEDIUM: {
    tone: "warning",
    badge: "Cần kiểm tra bổ sung",
    headline: "Hồ sơ có điểm thiếu thông tin hoặc cần làm rõ trước khi đặt cọc",
    summary:
      "Ghi nhận các dữ kiện chưa đầy đủ hoặc điều khoản cần bổ sung. Đối chiếu bản gốc sổ và pháp lý tại cơ quan địa phương trước khi ký.",
  },
  HIGH: {
    tone: "danger",
    badge: "Rủi ro cao",
    headline: "Phát hiện nhiều dấu hiệu rủi ro cao trên hồ sơ bất động sản",
    summary:
      "Hồ sơ có điều khoản bất lợi hoặc mâu thuẫn pháp lý đáng lo ngại. Không nên đặt cọc khi chưa xác minh độc lập.",
  },
  CRITICAL: {
    tone: "danger",
    badge: "Rủi ro nghiêm trọng",
    headline: "Cảnh báo nghiêm trọng: nên tạm dừng giao dịch để kiểm chứng",
    summary:
      "Xuất hiện mâu thuẫn cốt lõi hoặc cảnh báo lừa đảo nghiêm trọng. Khuyến nghị tạm dừng chuyển tiền và kiểm tra tại cơ quan chức năng.",
  },
};

const SEVERITY_MAP: Record<string, { label: string; tone: BadgeTone; rank: number }> = {
  critical: { label: "Nghiêm trọng", tone: "danger", rank: 0 },
  high: { label: "Cao", tone: "danger", rank: 1 },
  medium: { label: "Cần lưu ý", tone: "warning", rank: 2 },
  low: { label: "Lưu ý", tone: "neutral", rank: 3 },
};

const LEGAL_ROWS = [
  {
    key: "ownership_verified" as const,
    label: "Chủ sử dụng / Quyền sở hữu",
    actionByStatus: {
      verified: "Đối chiếu bản gốc GCN và CCCD của tất cả đồng sở hữu tại phòng công chứng.",
      warning: "Làm rõ ngay mâu thuẫn tên chủ sở hữu hoặc quyền đại diện ký kết trước khi đặt cọc.",
      unknown: "Yêu cầu cung cấp bản sao rõ nét toàn bộ trang GCN và kiểm tra đồng sở hữu.",
      not_checked: "Kiểm tra trực tiếp bản gốc GCN và tình trạng hôn nhân / đồng sở hữu.",
    },
  },
  {
    key: "mortgage_status" as const,
    label: "Tình trạng thế chấp",
    actionByStatus: {
      verified: "Kiểm tra lại trang 3–4 của bản gốc GCN ngày ký công chứng để chắc chắn chưa phát sinh thế chấp mới.",
      warning: "Xác nhận ngân hàng nhận thế chấp, số dư nợ và văn bản đồng ý giải chấp trước khi chuyển tiền.",
      unknown: "Yêu cầu bổ sung trang biến động GCN hoặc tra cứu đăng ký giao dịch bảo đảm.",
      not_checked: "Tra cứu tình trạng thế chấp tại Văn phòng Đăng ký đất đai hoặc phòng công chứng.",
    },
  },
  {
    key: "dispute_status" as const,
    label: "Tình trạng tranh chấp / kê biên",
    actionByStatus: {
      verified: "Vẫn nên kiểm tra hệ thống ngăn chặn giao dịch tại tổ chức công chứng khi ký.",
      warning: "Tạm dừng đặt cọc và kiểm tra văn bản ngăn chặn, khiếu nại hoặc kê biên thi hành án.",
      unknown: "Hỏi xác nhận tại UBND cấp xã/phường và phòng công chứng địa phương.",
      not_checked: "Kiểm tra thông tin ngăn chặn giao dịch tại phòng công chứng và thực địa xung quanh.",
    },
  },
  {
    key: "planning_status" as const,
    label: "Quy hoạch thửa đất",
    actionByStatus: {
      verified: "Đối chiếu lại ranh giới thực tế và chỉ giới đường đỏ theo số tờ, số thửa.",
      warning: "Kiểm tra nguy cơ dính quy hoạch treo, thu hồi đất hoặc hành lang an toàn tại phòng TN&MT.",
      unknown: "Nộp phiếu xin cung cấp thông tin quy hoạch chính thức tại cơ quan địa phương.",
      not_checked: "Tra cứu quy hoạch chính thức theo số tờ, số thửa tại UBND quận/huyện hoặc cổng quy hoạch tỉnh.",
    },
  },
  {
    key: "transfer_eligibility" as const,
    label: "Điều kiện chuyển nhượng",
    actionByStatus: {
      verified: "Xác nhận thời hạn sử dụng đất và nghĩa vụ tài chính còn lại trước khi công chứng.",
      warning: "Không đặt cọc nếu đất đang hạn chế chuyển nhượng, chưa đủ điều kiện tách thửa hoặc hết thời hạn.",
      unknown: "Kiểm tra điều kiện tách thửa, hạn mức đất ở và nghĩa vụ thuế phí của thửa đất.",
      not_checked: "Xác nhận điều kiện chuyển nhượng trực tiếp với công chứng viên trước khi ký đặt cọc.",
    },
  },
];

const PLANNING_STATUS_META: Record<
  string,
  { label: string; tone: BadgeTone; detail: string }
> = {
  decision_reference_matched: {
    label: "Khớp tham chiếu quyết định",
    tone: "positive",
    detail:
      "Tìm thấy nguồn công khai khớp số quyết định, ngày ban hành hoặc tên dự án ghi trong hồ sơ. Vẫn cần kiểm tra ranh giới áp dụng cho đúng số tờ/số thửa.",
  },
  sources_found: {
    label: "Tìm thấy nguồn",
    tone: "accent",
    detail:
      "Đã tìm thấy nguồn quy hoạch công khai liên quan để bạn tự đối chiếu. Việc tìm thấy nguồn tham khảo KHÔNG đồng nghĩa thửa đất đã được xác minh pháp lý hay không dính quy hoạch.",
  },
  no_sources: {
    label: "Không có nguồn",
    tone: "warning",
    detail:
      "Chưa tìm thấy nguồn quy hoạch phù hợp trên web. Cần xin cung cấp thông tin quy hoạch trực tiếp tại cơ quan chức năng địa phương.",
  },
  unavailable: {
    label: "Không truy cập được",
    tone: "warning",
    detail:
      "Dịch vụ tra cứu quy hoạch trực tuyến tạm thời gián đoạn. Kết quả đọc hồ sơ và kiểm tra quy tắc bên trên vẫn giữ nguyên.",
  },
  missing_location: {
    label: "Thiếu vị trí",
    tone: "neutral",
    detail:
      "Hồ sơ chưa có đủ địa chỉ thửa đất hoặc tham chiếu quyết định để thực hiện tra cứu quy hoạch.",
  },
  disabled: {
    label: "Chưa bật tra cứu",
    tone: "neutral",
    detail:
      "Tùy chọn tra cứu quy hoạch công khai đang tắt cho lượt thẩm định này.",
  },
};

const COMPANY_EXISTS_MAP: Record<string, { label: string; tone: BadgeTone }> = {
  active: { label: "Đang hoạt động", tone: "positive" },
  inactive: { label: "Ngừng hoạt động / Giải thể", tone: "danger" },
  mismatch: { label: "Sai lệch MST & Tên DN", tone: "danger" },
  not_found: { label: "Không tìm thấy công khai", tone: "warning" },
  unknown: { label: "Chưa xác định", tone: "neutral" },
};

function renderLegalStatusBadge(status: string) {
  if (status === "verified") {
    return (
      <StatusBadge
        tone="positive"
        icon={<CheckCircle size={13} weight="fill" aria-hidden="true" />}
      >
        Ghi nhận đạt trong hồ sơ
      </StatusBadge>
    );
  }
  if (status === "warning") {
    return (
      <StatusBadge
        tone="danger"
        icon={<Warning size={13} weight="fill" aria-hidden="true" />}
      >
        Có cảnh báo
      </StatusBadge>
    );
  }
  if (status === "unknown") {
    return (
      <StatusBadge
        tone="warning"
        icon={<Question size={13} weight="fill" aria-hidden="true" />}
      >
        Chưa rõ / thiếu thông tin
      </StatusBadge>
    );
  }
  return (
    <StatusBadge
      tone="neutral"
      icon={<MinusCircle size={13} weight="regular" aria-hidden="true" />}
    >
      Chưa kiểm tra thực tế
    </StatusBadge>
  );
}

function formatNum(value: number | null | undefined, suffix = ""): string | null {
  if (typeof value !== "number" || !Number.isFinite(value)) return null;
  return `${value.toLocaleString("vi-VN", { maximumFractionDigits: 2 })}${suffix}`;
}

export function RealEstateReportView({
  report,
  docTypeLabel,
  cashflowSummary,
  checkedItems,
  onToggleChecklist,
  onOpenCashflow,
  formatFieldLabel,
}: RealEstateReportViewProps) {
  const [showCoordinates, setShowCoordinates] = useState(false);

  const verdictMeta = VERDICT_META[report.risk.verdict] ?? {
    tone: "warning" as BadgeTone,
    badge: report.risk.verdict,
    headline: "Đã hoàn tất rà soát hồ sơ bất động sản",
    summary: "Xem các hạng mục pháp lý, nguồn quy hoạch và điểm cần xác minh bên dưới.",
  };

  const planningMeta = PLANNING_STATUS_META[report.planning.status] ?? {
    label: report.planning.status,
    tone: "neutral" as BadgeTone,
    detail: "Trạng thái tra cứu quy hoạch chưa xác định.",
  };

  const ruleFindings = useMemo<ReportFindingItem[]>(() => {
    const sorted = [...(report.risk.triggered_rules ?? [])].sort(
      (a, b) =>
        (SEVERITY_MAP[a.severity]?.rank ?? 9) -
        (SEVERITY_MAP[b.severity]?.rank ?? 9)
    );
    return sorted.map((rule, idx) => {
      const sev = SEVERITY_MAP[rule.severity] ?? {
        label: rule.severity,
        tone: "neutral" as BadgeTone,
        rank: 9,
      };
      return {
        id: `re-rule-${rule.rule_id}-${idx}`,
        origin: "rule",
        severityLabel: sev.label,
        severityTone: sev.tone,
        title: rule.title,
        detail: rule.detail,
        ruleId: rule.rule_id,
        evidenceFields: rule.evidence_fields ?? [],
        verificationItem: rule.verification_item ?? null,
        countedInScore: true,
      };
    });
  }, [report.risk.triggered_rules]);

  const llmFindings = useMemo<ReportFindingItem[]>(() => {
    return (report.risk.llm_risk_findings ?? []).map((item, idx) => {
      const sev = SEVERITY_MAP[item.severity] ?? {
        label: item.severity,
        tone: "neutral" as BadgeTone,
        rank: 9,
      };
      return {
        id: `re-llm-${idx}-${item.category}`,
        origin: "llm",
        severityLabel: sev.label,
        severityTone: sev.tone,
        title: item.category || `Nhận xét hồ sơ #${idx + 1}`,
        detail: item.description,
        category: item.category,
        evidenceQuote: item.evidence_text ?? null,
        sourcePage: item.source_page ?? null,
        requiresVerification: item.requires_verification,
        countedInScore: item.counted_in_score,
      };
    });
  }, [report.risk.llm_risk_findings]);

  const allFindings = useMemo(
    () => [...ruleFindings, ...llmFindings],
    [ruleFindings, llmFindings]
  );

  const [selectedFindingId, setSelectedFindingId] = useState<string | null>(
    () => allFindings[0]?.id ?? null
  );

  useEffect(() => {
    setSelectedFindingId(allFindings[0]?.id ?? null);
  }, [report, allFindings]);

  const prop = report.document.property_info;
  const legal = report.document.legal_info;
  const invest = report.document.investment_info;
  const missingInfo = report.document.missing_information ?? [];
  const companyVerification = report.risk.company_verification ?? null;

  const depositRatioPct =
    invest.asking_price_vnd &&
    invest.asking_price_vnd > 0 &&
    invest.deposit_vnd !== null
      ? (invest.deposit_vnd / invest.asking_price_vnd) * 100
      : null;

  const completedChecklistCount = report.verification_checklist.filter(
    (item) => checkedItems[item]
  ).length;

  const coords = Array.isArray(prop.coordinates_vn2000)
    ? prop.coordinates_vn2000
    : [];

  return (
    <div className="wa-report">
      {/* 1. Summary & Property / Transaction Overview */}
      <ReportSummary
        verdictLabel={verdictMeta.badge}
        verdictTone={verdictMeta.tone}
        headline={verdictMeta.headline}
        summary={verdictMeta.summary}
        score={report.risk.risk_score}
        scoreLabel="Điểm rủi ro"
        scoreScaleHint="Theo quy tắc hiện hành (không phải tỷ lệ %)"
        metaBadges={[
          { label: docTypeLabel, tone: "neutral" },
          { label: `${report.page_count} trang đã đọc`, tone: "neutral" },
          { label: planningMeta.label, tone: planningMeta.tone },
        ]}
        stats={[
          { label: "Quy tắc kích hoạt", value: String(ruleFindings.length) },
          { label: "Nhận xét AI", value: String(llmFindings.length) },
          { label: "Thông tin thiếu", value: String(missingInfo.length) },
          {
            label: "Checklist xác minh",
            value: `${completedChecklistCount}/${report.verification_checklist.length}`,
          },
        ]}
      />

      <section className="wa-section" aria-labelledby="re-summary-data-heading">
        <h2 id="re-summary-data-heading" className="ws-section-heading">
          1. Tóm tắt tài sản và giao dịch
        </h2>

        <div className="ws-surface">
          <div className="ws-surface-head">
            <h3 className="ws-section-title">Thông tin thửa đất &amp; tài sản</h3>
            {coords.length > 0 && (
              <button
                type="button"
                className="ws-btn ws-btn-ghost ws-btn-sm"
                aria-expanded={showCoordinates}
                onClick={() => setShowCoordinates((prev) => !prev)}
              >
                <span>Tọa độ VN2000 ({coords.length} đỉnh)</span>
                {showCoordinates ? (
                  <CaretUp size={14} weight="bold" aria-hidden="true" />
                ) : (
                  <CaretDown size={14} weight="bold" aria-hidden="true" />
                )}
              </button>
            )}
          </div>

          <dl className="wa-dl-grid">
            <div className="wa-dl-row">
              <dt>Loại tài liệu</dt>
              <dd>{docTypeLabel}</dd>
            </div>
            <div className="wa-dl-row">
              <dt>Loại bất động sản</dt>
              <dd className={prop.property_type ? "" : "is-missing"}>
                {prop.property_type ?? "Chưa thể hiện trong hồ sơ"}
              </dd>
            </div>
            <div className="wa-dl-row">
              <dt>Địa chỉ thửa đất</dt>
              <dd className={prop.address ? "" : "is-missing"}>
                {prop.address ?? "Chưa thể hiện trong hồ sơ"}
              </dd>
            </div>
            <div className="wa-dl-row">
              <dt>Số thửa / Số tờ bản đồ</dt>
              <dd
                className={
                  prop.parcel_number || prop.map_sheet_number ? "ws-num" : "is-missing"
                }
              >
                {prop.parcel_number || prop.map_sheet_number
                  ? `Thửa ${prop.parcel_number ?? "—"} · Tờ ${prop.map_sheet_number ?? "—"}`
                  : "Chưa thể hiện trong hồ sơ"}
              </dd>
            </div>
            <div className="wa-dl-row">
              <dt>Tổng diện tích / Đất ở</dt>
              <dd className={prop.area_m2 !== null ? "ws-num" : "is-missing"}>
                {prop.area_m2 !== null
                  ? `${formatNum(prop.area_m2, " m²")}${
                      prop.residential_area_m2 !== null
                        ? ` (đất ở: ${formatNum(prop.residential_area_m2, " m²")})`
                        : ""
                    }`
                  : "Chưa thể hiện trong hồ sơ"}
              </dd>
            </div>
            <div className="wa-dl-row">
              <dt>Mục đích &amp; thời hạn sử dụng</dt>
              <dd
                className={
                  prop.land_use_type || prop.land_use_expiry ? "" : "is-missing"
                }
              >
                {prop.land_use_type || prop.land_use_expiry
                  ? `${prop.land_use_type ?? "Chưa rõ mục đích"}${
                      prop.land_use_expiry ? ` · ${prop.land_use_expiry}` : ""
                    }`
                  : "Chưa thể hiện trong hồ sơ"}
              </dd>
            </div>
            <div className="wa-dl-row">
              <dt>Giá chuyển nhượng / chào bán</dt>
              <dd
                className={
                  invest.asking_price_vnd !== null ? "ws-num" : "is-missing"
                }
              >
                {invest.asking_price_vnd !== null
                  ? formatVnd(invest.asking_price_vnd)
                  : "Chưa thể hiện trong hồ sơ"}
              </dd>
            </div>
            <div className="wa-dl-row">
              <dt>Tiền đặt cọc</dt>
              <dd
                className={
                  invest.deposit_vnd === null
                    ? "is-missing"
                    : depositRatioPct !== null && depositRatioPct > 30
                      ? "ws-num is-danger"
                      : "ws-num"
                }
              >
                {invest.deposit_vnd !== null
                  ? `${formatVnd(invest.deposit_vnd)}${
                      depositRatioPct !== null
                        ? ` (${formatDecimalVi(depositRatioPct)}% giá bán)`
                        : ""
                    }`
                  : "Chưa thể hiện trong hồ sơ"}
              </dd>
            </div>
            <div className="wa-dl-row">
              <dt>Hạn thanh toán / Hạn công chứng</dt>
              <dd
                className={
                  invest.payment_deadline || invest.notarization_deadline
                    ? ""
                    : "is-missing"
                }
              >
                {invest.payment_deadline || invest.notarization_deadline
                  ? `Thanh toán: ${invest.payment_deadline ?? "—"} · Công chứng: ${
                      invest.notarization_deadline ?? "—"
                    }`
                  : "Chưa thể hiện trong hồ sơ"}
              </dd>
            </div>
            <div className="wa-dl-row">
              <dt>Điều khoản phạt cọc</dt>
              <dd className={invest.penalty_terms ? "" : "is-missing"}>
                {invest.penalty_terms ?? "Chưa thể hiện trong hồ sơ"}
              </dd>
            </div>
          </dl>

          {showCoordinates && coords.length > 0 && (
            <div
              className="ws-surface-pad"
              style={{ borderTop: "1px solid var(--ws-line)" }}
            >
              <span className="ws-label" style={{ display: "block", marginBottom: "8px" }}>
                Danh sách tọa độ VN2000 đọc được từ hồ sơ
              </span>
              <div className="wa-table-scroll">
                <table className="wa-table">
                  <thead>
                    <tr>
                      <th>Đỉnh</th>
                      <th className="is-num">X (m)</th>
                      <th className="is-num">Y (m)</th>
                    </tr>
                  </thead>
                  <tbody>
                    {coords.map((pt, idx) => (
                      <tr key={idx}>
                        <td>#{idx + 1}</td>
                        <td className="is-num">{String(pt[0] ?? "—")}</td>
                        <td className="is-num">{String(pt[1] ?? "—")}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>

        {/* Deposit vs Personal Cashflow Check */}
        {(invest.deposit_vnd !== null || invest.asking_price_vnd !== null) && (
          <div className="ws-surface ws-surface-pad">
            <div className="wa-section-head" style={{ marginBottom: "12px" }}>
              <h3 className="ws-section-title">Đối chiếu dòng tiền cá nhân</h3>
              <button
                type="button"
                className="ws-btn ws-btn-secondary ws-btn-sm"
                onClick={onOpenCashflow}
              >
                <Wallet size={15} weight="regular" aria-hidden="true" />
                <span>
                  {cashflowSummary ? "Cập nhật dòng tiền" : "Thiết lập dòng tiền"}
                </span>
              </button>
            </div>

            {cashflowSummary ? (
              <dl className="wa-dl-grid">
                <div className="wa-dl-row">
                  <dt>Hạn mức đầu tư gợi ý (giữ 6 tháng dự phòng)</dt>
                  <dd className="ws-num">
                    {formatVnd(cashflowSummary.suggestedMaxInvestment)}
                  </dd>
                </div>
                <div className="wa-dl-row">
                  <dt>So sánh với khoản đặt cọc / giao dịch</dt>
                  <dd
                    className={
                      (invest.deposit_vnd ?? invest.asking_price_vnd ?? 0) <=
                      cashflowSummary.suggestedMaxInvestment
                        ? "is-positive"
                        : "is-danger"
                    }
                  >
                    {(invest.deposit_vnd ?? invest.asking_price_vnd ?? 0) <=
                    cashflowSummary.suggestedMaxInvestment
                      ? "Trong hạn mức gợi ý theo hồ sơ dòng tiền đã lưu"
                      : `Vượt hạn mức gợi ý ${formatVnd(
                          (invest.deposit_vnd ?? invest.asking_price_vnd ?? 0) -
                            cashflowSummary.suggestedMaxInvestment
                        )}`}
                  </dd>
                </div>
              </dl>
            ) : (
              <p className="ws-section-sub" style={{ margin: 0 }}>
                Chưa có hồ sơ dòng tiền cá nhân để so sánh với khoản đặt cọc.
              </p>
            )}
          </div>
        )}
      </section>

      {/* 2. Points to Resolve & Evidence */}
      <section className="wa-section" aria-labelledby="re-findings-heading">
        <div className="wa-section-head">
          <div>
            <h2 id="re-findings-heading" className="ws-section-heading">
              2. Điểm cần xử lý trước bước tiếp theo
            </h2>
            <p className="ws-section-sub">
              Chọn từng mục để xem trích đoạn nguyên văn, vị trí trang và hành động cần xác minh.
            </p>
          </div>
        </div>

        <FindingList
          ruleFindings={ruleFindings}
          llmFindings={llmFindings}
          selectedId={selectedFindingId}
          onSelect={setSelectedFindingId}
          documentLabel={docTypeLabel}
          formatFieldLabel={formatFieldLabel}
        />
      </section>

      {/* 3. Five-Row Legal Matrix (RealEstateLegalInfo) */}
      <section className="wa-section" aria-labelledby="re-legal-heading">
        <div>
          <h2 id="re-legal-heading" className="ws-section-heading">
            3. Bảng 5 nhóm pháp lý cốt lõi
          </h2>
          <p className="ws-section-sub">
            Phân biệt rõ trạng thái đọc được từ hồ sơ với mục chưa rõ hoặc chưa kiểm tra thực tế.
          </p>
        </div>

        <div className="wa-table-scroll">
          <table className="wa-table">
            <thead>
              <tr>
                <th>Nhóm pháp lý</th>
                <th>Trạng thái</th>
                <th>Thông tin ghi nhận</th>
                <th>Hành động phù hợp</th>
              </tr>
            </thead>
            <tbody>
              {LEGAL_ROWS.map((row) => {
                const rawStatus = String(legal[row.key] ?? "not_checked");
                const statusKey =
                  rawStatus === "verified" ||
                  rawStatus === "warning" ||
                  rawStatus === "unknown" ||
                  rawStatus === "not_checked"
                    ? rawStatus
                    : "not_checked";
                const contextNote =
                  row.key === "ownership_verified"
                    ? legal.owner_name
                      ? `${legal.owner_name}${
                          legal.ownership_type ? ` (${legal.ownership_type})` : ""
                        }`
                      : "Chưa thấy tên chủ sở hữu trong tài liệu"
                    : row.key === "planning_status" &&
                        report.document.planning_reference?.decision_number
                      ? `QĐ ${report.document.planning_reference.decision_number}${
                          report.document.planning_reference.project_name
                            ? ` · ${report.document.planning_reference.project_name}`
                            : ""
                        }`
                      : statusKey === "verified"
                        ? "Có thông tin xác nhận trong văn bản tải lên"
                        : statusKey === "warning"
                          ? "Có dấu hiệu cảnh báo trong nội dung hồ sơ"
                          : statusKey === "unknown"
                            ? "Hồ sơ thiếu dữ kiện hoặc có điểm chưa rõ"
                            : "Không thể tự xác minh chỉ từ bản chụp hồ sơ";

                return (
                  <tr key={row.key}>
                    <td>
                      <strong>{row.label}</strong>
                    </td>
                    <td>{renderLegalStatusBadge(statusKey)}</td>
                    <td>{contextNote}</td>
                    <td>{row.actionByStatus[statusKey]}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>

      {/* 4. Planning Sources & Company Verification */}
      <section className="wa-section" aria-labelledby="re-planning-heading">
        <div className="wa-section-head">
          <h2 id="re-planning-heading" className="ws-section-heading">
            4. Nguồn quy hoạch và dữ kiện đối chiếu
          </h2>
          <StatusBadge
            tone={planningMeta.tone}
            icon={<GlobeHemisphereEast size={13} weight="regular" aria-hidden="true" />}
          >
            {planningMeta.label}
          </StatusBadge>
        </div>

        <div className="ws-surface">
          <div className="ws-surface-pad">
            <div
              className={`ws-callout ${
                planningMeta.tone === "warning"
                  ? "is-warning"
                  : planningMeta.tone === "positive"
                    ? "is-positive"
                    : planningMeta.tone === "accent"
                      ? "is-accent"
                      : ""
              }`}
            >
              <Info size={18} weight="fill" aria-hidden="true" />
              <div className="ws-callout-body">
                <strong>{planningMeta.label}</strong>
                <span>{planningMeta.detail}</span>
              </div>
            </div>

            {report.document.planning_reference &&
              (report.document.planning_reference.decision_number ||
                report.document.planning_reference.project_name ||
                report.document.planning_reference.issue_date) && (
                <dl className="wa-dl-grid" style={{ marginTop: "16px" }}>
                  <div className="wa-dl-row">
                    <dt>Số quyết định ghi trong hồ sơ</dt>
                    <dd>
                      {report.document.planning_reference.decision_number || "—"}
                    </dd>
                  </div>
                  <div className="wa-dl-row">
                    <dt>Ngày ban hành / Tên dự án</dt>
                    <dd>
                      {[
                        report.document.planning_reference.issue_date,
                        report.document.planning_reference.project_name,
                      ]
                        .filter(Boolean)
                        .join(" · ") || "—"}
                    </dd>
                  </div>
                </dl>
              )}
          </div>

          {report.planning.sources.length > 0 && (
            <ul
              className="wa-source-list"
              style={{ borderTop: "1px solid var(--ws-line)" }}
            >
              {report.planning.sources.map((src, idx) => {
                const href = safeUrl(src.url);
                const official = isOfficialDomain(src.url);
                return (
                  <li key={`${src.url}-${idx}`} className="wa-source-item">
                    <div
                      style={{
                        display: "flex",
                        alignItems: "center",
                        gap: "8px",
                        flexWrap: "wrap",
                      }}
                    >
                      {href ? (
                        <a
                          href={href}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="wa-source-link"
                        >
                          <span>{src.title || getHostname(src.url)}</span>
                          <ArrowSquareOut size={14} weight="regular" aria-hidden="true" />
                        </a>
                      ) : (
                        <strong>{src.title || src.url}</strong>
                      )}
                      {official && (
                        <StatusBadge tone="accent">Tên miền cơ quan nhà nước</StatusBadge>
                      )}
                      {src.decision_reference_matched && (
                        <StatusBadge tone="positive">Khớp tham chiếu QĐ</StatusBadge>
                      )}
                    </div>
                    {src.snippet && (
                      <p className="wa-message-body">{src.snippet}</p>
                    )}
                    <span className="ws-field-hint">{getHostname(src.url)}</span>
                  </li>
                );
              })}
            </ul>
          )}
        </div>

        {/* Optional Company Verification for project documents / corporate sellers */}
        {companyVerification && (
          <div className="ws-surface ws-surface-pad">
            <h3 className="ws-section-title" style={{ marginBottom: "12px" }}>
              Đối chiếu doanh nghiệp / chủ đầu tư
            </h3>
            <dl className="wa-dl-grid">
              <div className="wa-dl-row">
                <dt>Tên doanh nghiệp</dt>
                <dd className={companyVerification.company_name ? "" : "is-missing"}>
                  {companyVerification.company_name ?? "Chưa xác định"}
                </dd>
              </div>
              <div className="wa-dl-row">
                <dt>Mã số thuế</dt>
                <dd className={companyVerification.tax_id ? "ws-num" : "is-missing"}>
                  {companyVerification.tax_id ?? "Không ghi nhận"}
                </dd>
              </div>
              <div className="wa-dl-row">
                <dt>Trạng thái doanh nghiệp</dt>
                <dd>
                  {(() => {
                    const st = companyVerification.exists_status ?? "unknown";
                    const meta = COMPANY_EXISTS_MAP[st] ?? {
                      label: st,
                      tone: "neutral" as BadgeTone,
                    };
                    return <StatusBadge tone={meta.tone}>{meta.label}</StatusBadge>;
                  })()}
                </dd>
              </div>
              <div className="wa-dl-row">
                <dt>Tóm tắt đối chiếu</dt>
                <dd>{companyVerification.summary || "Không có nhận xét bổ sung"}</dd>
              </div>
            </dl>
          </div>
        )}
      </section>

      {/* 5. Verification Checklist & Missing Information */}
      <section className="wa-section" aria-labelledby="re-checklist-heading">
        <div className="wa-section-head">
          <div>
            <h2 id="re-checklist-heading" className="ws-section-heading">
              5. Checklist xác minh trước khi đặt cọc
            </h2>
            <p className="ws-section-sub">
              Đánh dấu cục bộ để theo dõi việc kiểm tra thực địa; không tự động thay đổi điểm rủi ro.
            </p>
          </div>
          <span className="ws-field-hint ws-num">
            {completedChecklistCount} / {report.verification_checklist.length} mục
          </span>
        </div>

        {missingInfo.length > 0 && (
          <div className="ws-callout is-warning">
            <WarningCircle size={18} weight="fill" aria-hidden="true" />
            <div className="ws-callout-body">
              <strong>Thông tin còn thiếu trong hồ sơ ({missingInfo.length}):</strong>
              <span>{missingInfo.map(formatFieldLabel).join(" · ")}</span>
            </div>
          </div>
        )}

        <div className="ws-surface">
          {report.verification_checklist.length === 0 ? (
            <div className="ws-surface-pad">
              <p className="ws-section-sub" style={{ margin: 0 }}>
                Không có mục checklist bổ sung trong báo cáo này.
              </p>
            </div>
          ) : (
            <ul className="wa-checklist">
              {report.verification_checklist.map((item) => {
                const checked = Boolean(checkedItems[item]);
                return (
                  <li key={item} className="wa-checklist-item">
                    <button
                      type="button"
                      role="checkbox"
                      aria-checked={checked}
                      className={`wa-checklist-btn ${checked ? "is-checked" : ""}`}
                      onClick={() => onToggleChecklist(item)}
                    >
                      {checked ? (
                        <CheckSquare size={19} weight="fill" aria-hidden="true" />
                      ) : (
                        <Square size={19} weight="regular" aria-hidden="true" />
                      )}
                      <span>{item}</span>
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      </section>
    </div>
  );
}
