import { useState, type FormEvent } from "react";
import {
  BookOpenText,
  CaretDown,
  CaretUp,
  WarningCircle,
  X,
} from "@phosphor-icons/react";
import {
  MAX_VENTURE_IDEA_LENGTH,
  MIN_VENTURE_IDEA_LENGTH,
  type VentureBenchmarkItem,
  type VentureBenchmarksResponse,
} from "../../api/venture";
import { formatVnd } from "../../data/content";
import { WorkspaceDialog } from "../workspace/WorkspaceDialog";
import { StatusBadge } from "../workspace/StatusBadge";

export interface VentureSampleIdea {
  id: string;
  label: string;
  capitalVnd: number;
  weeklyHours: number;
  ideaText: string;
  isScamTest?: boolean;
}

interface VentureIntakeFormProps {
  sampleIdeas: VentureSampleIdea[];
  archetypeLabels: Record<string, string>;
  ideaText: string;
  onChangeIdeaText: (val: string) => void;
  capitalInput: string;
  onChangeCapitalInput: (val: string) => void;
  weeklyHours: number;
  onChangeWeeklyHours: (val: number) => void;
  minReserveMonths: number;
  onChangeMinReserveMonths: (val: number) => void;
  useSavedCashflow: boolean;
  onChangeUseSavedCashflow: (val: boolean) => void;
  includeWebSignals: boolean;
  onChangeIncludeWebSignals: (val: boolean) => void;
  enableMarketWebSearch: boolean;
  onChangeEnableMarketWebSearch: (val: boolean) => void;
  autoMemoAfterResult: boolean;
  onChangeAutoMemoAfterResult: (val: boolean) => void;
  advancedOpen: boolean;
  onToggleAdvanced: () => void;
  ovUnitCost: string;
  onChangeOvUnitCost: (val: string) => void;
  ovExpectedPrice: string;
  onChangeOvExpectedPrice: (val: string) => void;
  ovMonthlyUnits: string;
  onChangeOvMonthlyUnits: (val: string) => void;
  ovDailyCustomers: string;
  onChangeOvDailyCustomers: (val: string) => void;
  ovFixedRent: string;
  onChangeOvFixedRent: (val: string) => void;
  ovCapex: string;
  onChangeOvCapex: (val: string) => void;
  ovPromisedPct: string;
  onChangeOvPromisedPct: (val: string) => void;
  benchmarksData: VentureBenchmarksResponse | null;
  benchmarksLoading: boolean;
  benchmarksError: string | null;
  selectedBenchArchetype: string;
  onSelectBenchArchetype: (arch: string) => void;
  onApplySampleIdea: (sample: VentureSampleIdea) => void;
  onApplyBenchmark: (archetype: string, item: VentureBenchmarkItem) => void;
  hasSession: boolean;
  hasReport: boolean;
  isDirtyAfterReport: boolean;
  busy: boolean;
  canSubmit: boolean;
  error: string | null;
  onCollapseIntake: () => void;
  onSubmit: (event: FormEvent<HTMLFormElement>) => void;
}

function getHoursNote(hours: number): { label: string; isWarn: boolean } {
  if (hours <= 6) return { label: "Mức nhẹ, làm cuối tuần", isWarn: false };
  if (hours <= 16) return { label: "Cân bằng với lịch học/làm chính", isWarn: false };
  if (hours <= 25) return { label: "Cường độ khá cao", isWarn: false };
  return { label: "Nguy cơ quá tải thời gian", isWarn: true };
}

export function VentureIntakeForm({
  sampleIdeas,
  archetypeLabels,
  ideaText,
  onChangeIdeaText,
  capitalInput,
  onChangeCapitalInput,
  weeklyHours,
  onChangeWeeklyHours,
  minReserveMonths,
  onChangeMinReserveMonths,
  useSavedCashflow,
  onChangeUseSavedCashflow,
  includeWebSignals,
  onChangeIncludeWebSignals,
  enableMarketWebSearch,
  onChangeEnableMarketWebSearch,
  autoMemoAfterResult,
  onChangeAutoMemoAfterResult,
  advancedOpen,
  onToggleAdvanced,
  ovUnitCost,
  onChangeOvUnitCost,
  ovExpectedPrice,
  onChangeOvExpectedPrice,
  ovMonthlyUnits,
  onChangeOvMonthlyUnits,
  ovDailyCustomers,
  onChangeOvDailyCustomers,
  ovFixedRent,
  onChangeOvFixedRent,
  ovCapex,
  onChangeOvCapex,
  ovPromisedPct,
  onChangeOvPromisedPct,
  benchmarksData,
  benchmarksLoading,
  benchmarksError,
  selectedBenchArchetype,
  onSelectBenchArchetype,
  onApplySampleIdea,
  onApplyBenchmark,
  hasSession,
  hasReport,
  isDirtyAfterReport,
  busy,
  canSubmit,
  error,
  onCollapseIntake,
  onSubmit,
}: VentureIntakeFormProps) {
  const [sampleDialogOpen, setSampleDialogOpen] = useState(false);
  const [benchmarksOpen, setBenchmarksOpen] = useState(false);
  const hoursNote = getHoursNote(weeklyHours);

  const archetypeKeys = Object.keys(benchmarksData?.by_archetype ?? {});
  const activeBenchmarkItems =
    benchmarksData?.by_archetype?.[selectedBenchArchetype] ?? [];

  return (
    <>
      <form className="wa-venture-form" onSubmit={onSubmit} noValidate>
        {error && (
          <div className="ws-callout is-danger" role="alert">
            <WarningCircle size={19} weight="fill" aria-hidden="true" />
            <div className="ws-callout-body">
              <span>{error}</span>
            </div>
          </div>
        )}

        {hasReport && isDirtyAfterReport && (
          <div className="ws-callout is-warning">
            <WarningCircle size={18} weight="fill" aria-hidden="true" />
            <div className="ws-callout-body">
              <strong>Chưa chạy lại với thay đổi này.</strong>
              <span>
                Bạn đã chỉnh sửa ý tưởng hoặc giả định sau lần chạy gần nhất. Bấm
                “Chạy lại phương án” để cập nhật mô phỏng.
              </span>
            </div>
          </div>
        )}

        {/* 7 / 5 Desktop Split Grid: Idea on left, Capital/Time Assumptions on right */}
        <div className="wa-venture-grid">
          {/* Left 7 columns: Idea description + compact template menus */}
          <section className="wa-venture-col va-input-section" aria-labelledby="va-idea-heading">
            <header className="va-section-intro"><h2 id="va-idea-heading">Ý tưởng của bạn</h2><p>Bạn muốn kinh doanh gì, bán cho ai và bán ở đâu?</p></header>
            <div className="ws-field">
              <div
                style={{
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  gap: "8px",
                  flexWrap: "wrap",
                }}
              >
                <label htmlFor="va-idea-textarea" className="ws-label">
                  Mô tả phương án kinh doanh hoặc khoản góp vốn
                </label>
                <div style={{ display: "flex", gap: "6px", flexWrap: "wrap" }}>
                  <button
                    type="button"
                    className="ws-btn ws-btn-tertiary ws-btn-sm"
                    onClick={() => setSampleDialogOpen(true)}
                    disabled={busy}
                  >
                    Dùng ý tưởng mẫu
                  </button>
                  <button
                    type="button"
                    className="ws-btn ws-btn-secondary ws-btn-sm"
                    onClick={() => setBenchmarksOpen(true)}
                    disabled={busy}
                  >
                    <BookOpenText size={15} weight="regular" aria-hidden="true" />
                    <span>Chọn mẫu kinh doanh</span>
                  </button>
                </div>
              </div>

              <textarea
                aria-describedby="va-idea-help"
                id="va-idea-textarea"
                className="ws-textarea"
                rows={7}
                maxLength={MAX_VENTURE_IDEA_LENGTH}
                placeholder="Mô tả rõ bạn định bán gì, kênh bán, giá nhập/giá bán dự kiến, chi phí thuê mặt bằng/thiết bị hoặc cam kết lợi nhuận nếu có..."
                value={ideaText}
                onChange={(e) => onChangeIdeaText(e.target.value)}
                disabled={busy}
              />

              <div id="va-idea-help"
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  gap: "12px",
                  flexWrap: "wrap",
                }}
              >
                <span className="ws-field-hint">
                  Các mẫu giúp bạn điền nhanh. Bạn có thể sửa từng
                  số liệu theo thực tế của mình.
                </span>
                <span className="ws-field-hint ws-num">
                  {ideaText.length.toLocaleString("vi-VN")} /{" "}
                  {MAX_VENTURE_IDEA_LENGTH.toLocaleString("vi-VN")} ký tự
                </span>
              </div>
            </div>

            {/* Progressive Disclosure: Advanced Economic Overrides */}
            <div className="wa-disclosure">
              <button
                type="button"
                className="wa-disclosure-trigger"
                aria-expanded={advancedOpen}
                onClick={onToggleAdvanced}
              >
                <span>Thêm giá bán và chi phí (tùy chọn)</span>
                {advancedOpen ? (
                  <CaretUp size={15} weight="bold" aria-hidden="true" />
                ) : (
                  <CaretDown size={15} weight="bold" aria-hidden="true" />
                )}
              </button>
              <p className="ws-field-hint" style={{ margin: "4px 0 0" }}>
                Để trống để hệ thống ước tính từ mô tả và số liệu tham khảo.
                Nếu đã biết, hãy nhập số liệu thực tế của bạn.
              </p>

              {advancedOpen && (
                <div className="wa-reeval-grid" style={{ marginTop: "14px" }}>
                  <div className="ws-field">
                    <label htmlFor="va-ov-cost" className="ws-label">
                      Giá vốn / sản phẩm (₫)
                    </label>
                    <input
                      id="va-ov-cost"
                      type="text"
                      inputMode="numeric"
                      className="ws-input ws-num"
                      placeholder="VD: 75.000"
                      value={ovUnitCost}
                      onChange={(e) => onChangeOvUnitCost(e.target.value)}
                      disabled={busy}
                    />
                  </div>

                  <div className="ws-field">
                    <label htmlFor="va-ov-price" className="ws-label">
                      Giá bán dự kiến (₫)
                    </label>
                    <input
                      id="va-ov-price"
                      type="text"
                      inputMode="numeric"
                      className="ws-input ws-num"
                      placeholder="VD: 139.000"
                      value={ovExpectedPrice}
                      onChange={(e) => onChangeOvExpectedPrice(e.target.value)}
                      disabled={busy}
                    />
                  </div>

                  <div className="ws-field">
                    <label htmlFor="va-ov-units" className="ws-label">
                      Số đơn dự kiến mỗi tháng
                    </label>
                    <input
                      id="va-ov-units"
                      type="text"
                      inputMode="numeric"
                      className="ws-input ws-num"
                      placeholder="VD: 50"
                      value={ovMonthlyUnits}
                      onChange={(e) => onChangeOvMonthlyUnits(e.target.value)}
                      disabled={busy}
                    />
                  </div>

                  <div className="ws-field">
                    <label htmlFor="va-ov-cust" className="ws-label">
                      Số khách / đơn mỗi ngày (khách / ngày)
                    </label>
                    <input
                      id="va-ov-cust"
                      type="text"
                      inputMode="numeric"
                      className="ws-input ws-num"
                      placeholder="VD: 30"
                      value={ovDailyCustomers}
                      onChange={(e) => onChangeOvDailyCustomers(e.target.value)}
                      disabled={busy}
                    />
                  </div>

                  <div className="ws-field">
                    <label htmlFor="va-ov-rent" className="ws-label">
                      Thuê mặt bằng cố định (₫ / tháng)
                    </label>
                    <input
                      id="va-ov-rent"
                      type="text"
                      inputMode="numeric"
                      className="ws-input ws-num"
                      placeholder="VD: 1.500.000"
                      value={ovFixedRent}
                      onChange={(e) => onChangeOvFixedRent(e.target.value)}
                      disabled={busy}
                    />
                  </div>

                  <div className="ws-field">
                    <label htmlFor="va-ov-capex" className="ws-label">
                      Chi phí thiết bị / dụng cụ ban đầu (₫)
                    </label>
                    <input
                      id="va-ov-capex"
                      type="text"
                      inputMode="numeric"
                      className="ws-input ws-num"
                      placeholder="VD: 8.000.000"
                      value={ovCapex}
                      onChange={(e) => onChangeOvCapex(e.target.value)}
                      disabled={busy}
                    />
                  </div>

                  <div className="ws-field">
                    <label htmlFor="va-ov-promised" className="ws-label">
                      Lãi suất đối tác cam kết nếu có (% / tháng)
                    </label>
                    <input
                      id="va-ov-promised"
                      type="text"
                      inputMode="decimal"
                      className="ws-input ws-num"
                      placeholder="VD: 25"
                      value={ovPromisedPct}
                      onChange={(e) => onChangeOvPromisedPct(e.target.value)}
                      disabled={busy}
                    />
                  </div>
                </div>
              )}
            </div>
          </section>

          {/* Right 5 columns: Capital, Weekly Hours, Reserve & Options */}
          <section className="wa-venture-col va-input-section" aria-labelledby="va-resources-heading">
            <header className="va-section-intro"><h2 id="va-resources-heading">Vốn và thời gian</h2><p>Chọn mức bạn có thể dành cho ý tưởng này.</p></header>
            <div className="ws-field">
              <label htmlFor="va-capital-input" className="ws-label">
                Số vốn dự định bỏ ra (₫)
              </label>
              <div className="ws-input-unit-wrap">
                <input
                  id="va-capital-input"
                  type="text"
                  inputMode="numeric"
                  className="ws-input ws-num"
                  placeholder="10.000.000"
                  value={capitalInput}
                  onChange={(e) => onChangeCapitalInput(e.target.value)}
                  disabled={busy}
                />
                <span className="ws-input-unit" aria-hidden="true">
                  ₫
                </span>
              </div>
              <span className="ws-field-hint">
                Bao gồm tiền nhập hàng, thiết bị, đặt cọc hoặc vốn góp ban đầu.
              </span>
            </div>

            <div className="ws-field">
              <div
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "baseline",
                  gap: "8px",
                }}
              >
                <label htmlFor="va-hours-range" className="ws-label">
                  Thời gian vận hành mỗi tuần
                </label>
                <span
                  className="ws-num"
                  style={{ fontSize: "14px", fontWeight: 500, color: "var(--ws-ink)" }}
                >
                  {weeklyHours} giờ / tuần
                </span>
              </div>
              <input
                id="va-hours-range"
                type="range"
                min={1}
                max={50}
                step={1}
                value={weeklyHours}
                onChange={(e) => onChangeWeeklyHours(Number(e.target.value))}
                disabled={busy}
              />
              <span
                className="ws-field-hint"
                style={{
                  color: hoursNote.isWarn ? "var(--ws-warning)" : undefined,
                }}
              >
                {hoursNote.label}
              </span>
            </div>

            <div className="ws-field">
              <div
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "baseline",
                  gap: "8px",
                }}
              >
                <label htmlFor="va-reserve-range" className="ws-label">
                  Tiền sinh hoạt cần giữ lại cho
                </label>
                <span
                  className="ws-num"
                  style={{ fontSize: "14px", fontWeight: 500, color: "var(--ws-ink)" }}
                >
                  {minReserveMonths} tháng
                </span>
              </div>
              <input
                id="va-reserve-range"
                type="range"
                min={1}
                max={12}
                step={1}
                value={minReserveMonths}
                onChange={(e) =>
                  onChangeMinReserveMonths(Number(e.target.value))
                }
                disabled={busy}
              />
            </div>

          </section>

          <section className="va-input-section va-options-section" aria-labelledby="va-options-heading">
            <header className="va-section-intro"><h2 id="va-options-heading">Kiểm tra thêm</h2><p>Chọn những thông tin bạn muốn đưa vào phân tích.</p></header>
            <div className="wa-venture-options">
              <label className="wa-option-check">
                <input
                  type="checkbox"
                  checked={useSavedCashflow}
                  onChange={(e) => onChangeUseSavedCashflow(e.target.checked)}
                  disabled={busy || !hasSession}
                />
                <span className="wa-option-copy">
                  <strong>Đối chiếu hồ sơ dòng tiền đã lưu</strong>
                  <span>
                    {hasSession
                      ? "Kiểm tra số tháng dự phòng còn lại nếu kịch bản lỗ xảy ra."
                      : "Đăng nhập để gắn tự động hồ sơ dòng tiền của bạn."}
                  </span>
                </span>
              </label>

              <label className="wa-option-check">
                <input
                  type="checkbox"
                  checked={includeWebSignals}
                  onChange={(e) => onChangeIncludeWebSignals(e.target.checked)}
                  disabled={busy}
                />
                <span className="wa-option-copy">
                  <strong>Kiểm tra tín hiệu đối tác công khai</strong>
                  <span>Tra cứu pháp nhân nếu mô tả có tên đơn vị hợp tác.</span>
                </span>
              </label>

              <label className="wa-option-check">
                <input
                  type="checkbox"
                  checked={enableMarketWebSearch}
                  onChange={(e) =>
                    onChangeEnableMarketWebSearch(e.target.checked)
                  }
                  disabled={busy}
                />
                <span className="wa-option-copy">
                  <strong>Tìm thêm ghi chú thị trường trên web</strong>
                  <span>Có thể tăng thời gian phản hồi thêm vài giây.</span>
                </span>
              </label>

              <label className="wa-option-check">
                <input
                  type="checkbox"
                  checked={autoMemoAfterResult}
                  onChange={(e) =>
                    onChangeAutoMemoAfterResult(e.target.checked)
                  }
                  disabled={busy}
                />
                <span className="wa-option-copy">
                  <strong>Tự động tạo bản phản biện sau khi có số liệu</strong>
                  <span>
                    Nếu tắt, bạn vẫn có thể bấm tạo riêng bản phản biện trong báo cáo.
                  </span>
                </span>
              </label>
            </div>
          </section>
        </div>

        {!busy && !canSubmit && <p className="ws-field-hint" role="status">{ideaText.trim().length < MIN_VENTURE_IDEA_LENGTH ? "Hãy mô tả ý tưởng ít nhất 5 ký tự để bắt đầu." : "Hãy nhập số vốn hợp lệ để bắt đầu phân tích."}</p>}
        <div className="wa-form-footer">
          {hasReport ? (
            <button
              type="button"
              className="ws-btn ws-btn-ghost ws-btn-sm"
              onClick={onCollapseIntake}
              disabled={busy}
            >
              Quay lại kết quả
            </button>
          ) : (
            <span className="ws-field-hint">
              Kết quả sẽ cho biết rủi ro, mức vốn nên thử và việc cần kiểm tra tiếp.
            </span>
          )}

          <button
            type="submit"
            className="ws-btn ws-btn-primary"
            disabled={!canSubmit}
          >
            <span>
              {busy
                ? "Đang phân tích..."
                : hasReport
                  ? "Chạy lại phương án"
                  : "Phân tích phương án"}
            </span>
          </button>
        </div>
      </form>

      {/* Sample Ideas Picker Dialog (replaces multi-row chip clutter) */}
      <WorkspaceDialog
        open={sampleDialogOpen}
        onClose={() => setSampleDialogOpen(false)}
        labelledBy="va-sample-dialog-title"
        panelClassName="ws-picker-dialog"
      >
        <div className="ws-picker-dialog-head">
          <h2 id="va-sample-dialog-title">Dùng ý tưởng mẫu để điền nhanh</h2>
          <button
            type="button"
            className="ws-btn-icon"
            aria-label="Đóng danh sách ý tưởng mẫu"
            onClick={() => setSampleDialogOpen(false)}
          >
            <X size={18} weight="bold" aria-hidden="true" />
          </button>
        </div>

        <ul className="ws-picker-list">
          {sampleIdeas.map((sample) => (
            <li key={sample.id} className="ws-picker-row">
              <button
                type="button"
                className="ws-picker-btn"
                onClick={() => {
                  onApplySampleIdea(sample);
                  setSampleDialogOpen(false);
                }}
              >
                <div className="ws-picker-copy">
                  <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
                    <strong>{sample.label}</strong>
                    {sample.isScamTest && (
                      <StatusBadge tone="danger">Ví dụ có dấu hiệu lừa đảo</StatusBadge>
                    )}
                  </div>
                  <span>
                    Vốn {formatVnd(sample.capitalVnd)} · {sample.weeklyHours} giờ/tuần
                  </span>
                </div>
              </button>
            </li>
          ))}
        </ul>
      </WorkspaceDialog>

      {/* Tier 1 Benchmarks Explorer Dialog */}
      <WorkspaceDialog
        open={benchmarksOpen}
        onClose={() => setBenchmarksOpen(false)}
        labelledBy="va-bench-dialog-title"
        panelClassName="ws-picker-dialog"
      >
        <div className="ws-picker-dialog-head">
          <div>
            <h2 id="va-bench-dialog-title">Mẫu kinh doanh tham khảo</h2>
            <p className="ws-field-hint" style={{ margin: "2px 0 0" }}>
              Chọn một loại kinh doanh để điền nhanh vốn gợi ý và mô tả khởi điểm; bạn luôn có thể chỉnh sửa lại.
            </p>
          </div>
          <button
            type="button"
            className="ws-btn-icon"
            aria-label="Đóng danh mục chuẩn ngành"
            onClick={() => setBenchmarksOpen(false)}
          >
            <X size={18} weight="bold" aria-hidden="true" />
          </button>
        </div>

        <div style={{ padding: "12px 16px", overflowY: "auto", display: "flex", flexDirection: "column", gap: "12px" }}>
          {benchmarksLoading ? (
            <div style={{ display: "flex", alignItems: "center", gap: "10px", padding: "12px 0" }}>
              <span className="ws-spinner" aria-hidden="true" />
              <span className="ws-field-hint">Đang tải bộ chuẩn ngành...</span>
            </div>
          ) : benchmarksError || !benchmarksData ? (
            <div className="ws-callout is-warning">
              <WarningCircle size={18} weight="fill" aria-hidden="true" />
              <span>
                {benchmarksError ??
                  "Chưa tải được danh mục chuẩn ngành. Bạn vẫn có thể nhập mô tả trực tiếp và chạy phân tích."}
              </span>
            </div>
          ) : (
            <>
              <div className="wa-segmented" role="tablist" aria-label="Nhóm mô hình">
                {archetypeKeys.map((arch) => (
                  <button
                    key={arch}
                    type="button"
                    role="tab"
                    aria-selected={arch === selectedBenchArchetype}
                    className={`wa-seg-btn ${
                      arch === selectedBenchArchetype ? "is-active" : ""
                    }`}
                    onClick={() => onSelectBenchArchetype(arch)}
                  >
                    {archetypeLabels[arch] ?? arch}
                  </button>
                ))}
              </div>

              <ul className="ws-picker-list" style={{ border: "1px solid var(--ws-line)", borderRadius: "var(--ws-radius-control)" }}>
                {activeBenchmarkItems.map((item) => (
                  <li key={item.sub_category_id} className="ws-picker-row">
                    <button
                      type="button"
                      className="ws-picker-btn"
                      style={{ padding: "12px 14px" }}
                      onClick={() => {
                        onApplyBenchmark(selectedBenchArchetype, item);
                        setBenchmarksOpen(false);
                      }}
                    >
                      <div className="ws-picker-copy">
                        <strong>{item.sub_category_label}</strong>
                        <span>
                          Vốn tối thiểu tham khảo:{" "}
                          {formatVnd(item.min_viable_capex_vnd)} · Mức cạnh tranh:{" "}
                          {item.crowding_score}/10
                        </span>
                      </div>
                      <StatusBadge tone="neutral">Điền mẫu</StatusBadge>
                    </button>
                  </li>
                ))}
              </ul>
            </>
          )}
        </div>
      </WorkspaceDialog>
    </>
  );
}
