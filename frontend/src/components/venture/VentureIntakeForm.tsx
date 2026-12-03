import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type FormEvent,
  type KeyboardEvent,
} from "react";
import {
  ArrowLeft,
  ArrowRight,
  BookOpenText,
  CaretDown,
  CaretUp,
  Check,
  KeyReturn,
  Sparkle,
  WarningCircle,
  X,
} from "@phosphor-icons/react";
import mascotLogo from "../../assets/mascot.png";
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
  mode?: "v1" | "v2";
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

interface WizardStepMeta {
  id: string;
  shortLabel: string;
  title: string;
  subtitle: string;
}

const WIZARD_STEPS: readonly WizardStepMeta[] = [
  {
    id: "idea",
    shortLabel: "Ý tưởng",
    title: "Bạn dự định làm gì?",
    subtitle: "Kể ngắn gọn mô hình kinh doanh, kênh bán hoặc kèo góp vốn bạn đang cân nhắc.",
  },
  {
    id: "capital",
    shortLabel: "Số vốn",
    title: "Bạn định bỏ ra bao nhiêu vốn?",
    subtitle: "Tính gồm tiền nhập hàng, thiết bị, tiền cọc hoặc vốn góp ban đầu (nhập 0 nếu làm 0 đồng).",
  },
  {
    id: "hours",
    shortLabel: "Thời gian",
    title: "Mỗi tuần bạn dành được mấy tiếng?",
    subtitle: "Hệ thống dùng quỹ giờ này để tính lương quy đổi và so sánh với đi làm thêm.",
  },
  {
    id: "reserve",
    shortLabel: "Dự phòng",
    title: "Quỹ sinh hoạt cần giữ & số liệu thêm",
    subtitle: "Chọn số tháng tiền trọ/ăn ở cần giữ an toàn. Bạn cũng có thể nhập giá nhập, giá bán nếu đã biết.",
  },
  {
    id: "confirm",
    shortLabel: "Xác nhận",
    title: "Kiểm tra nhanh & bắt đầu phân tích",
    subtitle: "Xem lại các thông tin vừa nhập, chọn kiểm tra bổ sung rồi chạy 2.000 kịch bản mô phỏng.",
  },
] as const;

const TOTAL_STEPS = WIZARD_STEPS.length;

const CAPITAL_PRESETS = [
  { label: "0 ₫", value: "0" },
  { label: "2 triệu", value: "2.000.000" },
  { label: "5 triệu", value: "5.000.000" },
  { label: "10 triệu", value: "10.000.000" },
  { label: "20 triệu", value: "20.000.000" },
  { label: "50 triệu", value: "50.000.000" },
];

const HOURS_PRESETS = [
  { label: "5h", hours: 5, hint: "Cuối tuần" },
  { label: "10h", hours: 10, hint: "Nhẹ nhàng" },
  { label: "15h", hours: 15, hint: "Cân bằng" },
  { label: "20h", hours: 20, hint: "Tập trung" },
  { label: "30h", hours: 30, hint: "Cường độ cao" },
];

const RESERVE_PRESETS = [
  { label: "2 tháng", months: 2, tag: "Khuyên dùng" },
  { label: "3 tháng", months: 3, tag: "An toàn" },
  { label: "6 tháng", months: 6, tag: "Rất vững" },
];

function getHoursNote(hours: number): { label: string; isWarn: boolean } {
  if (hours <= 6) return { label: "Mức nhẹ, làm cuối tuần", isWarn: false };
  if (hours <= 16) return { label: "Cân bằng với lịch học/làm chính", isWarn: false };
  if (hours <= 25) return { label: "Cường độ khá cao", isWarn: false };
  return { label: "Nguy cơ quá tải lịch học và mùa thi", isWarn: true };
}

function parseCapitalDigits(raw: string): number {
  const digits = raw.replace(/[^\d]/g, "");
  return digits ? Number(digits) : 0;
}

export function VentureIntakeForm({
  mode = "v1",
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
  const [currentStep, setCurrentStep] = useState(0);
  const [furthestStep, setFurthestStep] = useState(hasReport ? TOTAL_STEPS - 1 : 0);
  const [stepHintError, setStepHintError] = useState<string | null>(null);
  const [sampleDialogOpen, setSampleDialogOpen] = useState(false);
  const [benchmarksOpen, setBenchmarksOpen] = useState(false);

  const formRef = useRef<HTMLFormElement | null>(null);
  const ideaTextareaRef = useRef<HTMLTextAreaElement | null>(null);
  const capitalInputRef = useRef<HTMLInputElement | null>(null);
  const hoursRangeRef = useRef<HTMLInputElement | null>(null);
  const reserveRangeRef = useRef<HTMLInputElement | null>(null);
  const reviewPanelRef = useRef<HTMLDivElement | null>(null);
  const allowSubmitRef = useRef(false);

  const hoursNote = getHoursNote(weeklyHours);
  const capitalNumeric = useMemo(() => parseCapitalDigits(capitalInput), [capitalInput]);
  const ideaValid = ideaText.trim().length >= MIN_VENTURE_IDEA_LENGTH;

  const filledOverridesCount = useMemo(() => {
    return [
      ovUnitCost,
      ovExpectedPrice,
      ovMonthlyUnits,
      ovDailyCustomers,
      ovFixedRent,
      ovCapex,
      ovPromisedPct,
    ].filter((val) => val.trim().length > 0).length;
  }, [
    ovUnitCost,
    ovExpectedPrice,
    ovMonthlyUnits,
    ovDailyCustomers,
    ovFixedRent,
    ovCapex,
    ovPromisedPct,
  ]);

  const archetypeKeys = Object.keys(benchmarksData?.by_archetype ?? {});
  const activeBenchmarkItems =
    benchmarksData?.by_archetype?.[selectedBenchArchetype] ?? [];

  const focusStepControl = useCallback((stepIndex: number) => {
    window.requestAnimationFrame(() => {
      if (stepIndex === 0) {
        const el = ideaTextareaRef.current;
        if (el) {
          el.focus({ preventScroll: true });
          const len = el.value.length;
          el.setSelectionRange(len, len);
        }
      } else if (stepIndex === 1) {
        const el = capitalInputRef.current;
        if (el) {
          el.focus({ preventScroll: true });
          const len = el.value.length;
          el.setSelectionRange(len, len);
        }
      } else if (stepIndex === 2) {
        hoursRangeRef.current?.focus({ preventScroll: true });
      } else if (stepIndex === 3) {
        reserveRangeRef.current?.focus({ preventScroll: true });
      } else if (stepIndex === 4) {
        reviewPanelRef.current?.focus({ preventScroll: true });
      }
    });
  }, []);

  useEffect(() => {
    if (!sampleDialogOpen && !benchmarksOpen && !busy) {
      focusStepControl(currentStep);
    }
  }, [currentStep, sampleDialogOpen, benchmarksOpen, busy, focusStepControl]);

  useEffect(() => {
    if (ideaValid && stepHintError) {
      setStepHintError(null);
    }
  }, [ideaValid, stepHintError]);

  const progressPct = Math.round(((currentStep + 1) / TOTAL_STEPS) * 100);
  const activeMeta =
    mode === "v2" && currentStep === 4
      ? {
          ...WIZARD_STEPS[currentStep],
          title: "Kiểm tra nhanh & bắt đầu Deep Research",
          subtitle:
            "Nghiên cứu thị trường có trích dẫn nguồn, tính chi phí thực tế và mở hai trợ lý triển khai.",
        }
      : WIZARD_STEPS[currentStep];

  const mascotSpeech = useMemo(() => {
    if (stepHintError) {
      return stepHintError;
    }
    if (currentStep === 0) {
      if (!ideaText.trim()) {
        return "Chào bạn! Kể cho mình nghe bạn định kinh doanh gì, bán ở đâu hoặc góp vốn vào kèo nào nhé. Xong thì nhấn Enter để đi tiếp!";
      }
      if (!ideaValid) {
        return "Mô tả thêm một chút nữa (ít nhất 5 ký tự) để mình hiểu đúng mô hình của bạn nhé.";
      }
      return "Nghe rõ ý tưởng rồi đấy! Bạn có thể bổ sung thêm giá nhập/giá bán hoặc nhấn Enter để sang bước chọn vốn.";
    }
    if (currentStep === 1) {
      if (capitalNumeric === 0) {
        return "Không cần vốn ban đầu (0 ₫) — rất hợp cho Affiliate hoặc làm dịch vụ. Nhấn Enter để sang bước thời gian nhé!";
      }
      return `Với mức vốn ${formatVnd(capitalNumeric)}, mình sẽ tính ngưỡng thử nghiệm an toàn để bạn không bị kẹt tiền. Nhấn Enter để tiếp tục!`;
    }
    if (currentStep === 2) {
      if (hoursNote.isWarn) {
        return `Chú ý nhẹ: ${weeklyHours} giờ/tuần dễ làm bạn quá tải lịch học và mùa thi đấy. Nếu vẫn giữ mức này, nhấn Enter để đi tiếp nhé.`;
      }
      if (mode === "v2") {
        return `Quỹ ${weeklyHours} giờ/tuần giúp giới hạn công suất tìm khách, chuẩn bị và phục vụ mỗi đơn trong lịch học của bạn.`;
      }
      return `Mức ${weeklyHours} giờ/tuần (${hoursNote.label.toLowerCase()}) giúp mình tính lương quy đổi theo giờ và so sánh với đi làm thêm.`;
    }
    if (currentStep === 3) {
      if (filledOverridesCount > 0) {
        return `Tuyệt vời! Bạn đã thêm ${filledOverridesCount} số liệu thực tế và giữ riêng ${minReserveMonths} tháng sinh hoạt. Nhấn Enter để xem tóm tắt nhé.`;
      }
      return `Giữ riêng ít nhất ${minReserveMonths} tháng tiền trọ và ăn ở là lá chắn quan trọng nhất. Nếu chưa có giá vốn cụ thể cứ để trống rồi nhấn Enter!`;
    }
    if (mode === "v2") {
      return "Đủ thông tin rồi! Bấm bắt đầu để hệ thống thực hiện Deep Research có nguồn. Sau khi có báo cáo, bạn có thể chọn một trong hai trợ lý để triển khai ngay.";
    }
    return "Đủ dữ liệu rồi! Kiểm tra nhanh tóm tắt bên dưới, chọn các mục kiểm tra bổ sung rồi nhấn Enter để mình chạy 2.000 kịch bản mô phỏng nhé.";
  }, [
    mode,
    stepHintError,
    currentStep,
    ideaText,
    ideaValid,
    capitalNumeric,
    hoursNote,
    weeklyHours,
    filledOverridesCount,
    minReserveMonths,
  ]);

  const canJumpToStep = (targetIndex: number): boolean => {
    if (targetIndex === currentStep) return true;
    if (targetIndex === 0) return true;
    if (!ideaValid) return false;
    return targetIndex <= furthestStep + 1 || hasReport;
  };

  const goToStep = (targetIndex: number) => {
    if (busy) return;
    if (targetIndex > 0 && !ideaValid) {
      setStepHintError("Hãy mô tả ý tưởng ít nhất 5 ký tự trước khi chuyển sang bước tiếp theo nhé.");
      focusStepControl(0);
      return;
    }
    const clamped = Math.max(0, Math.min(TOTAL_STEPS - 1, targetIndex));
    setStepHintError(null);
    setCurrentStep(clamped);
    setFurthestStep((prev) => Math.max(prev, clamped));
  };

  const handleNextStep = () => {
    if (busy) return;
    if (currentStep === 0 && !ideaValid) {
      setStepHintError("Hãy mô tả ý tưởng ít nhất 5 ký tự trước khi nhấn Enter sang bước tiếp theo nhé.");
      focusStepControl(0);
      return;
    }
    if (currentStep < TOTAL_STEPS - 1) {
      goToStep(currentStep + 1);
    }
  };

  const handlePrevStep = () => {
    if (busy || currentStep <= 0) return;
    setStepHintError(null);
    setCurrentStep((prev) => Math.max(0, prev - 1));
  };

  const triggerSubmitNow = () => {
    if (busy || !canSubmit) return;
    allowSubmitRef.current = true;
    formRef.current?.requestSubmit();
  };

  const handleFormSubmit = (event: FormEvent<HTMLFormElement>) => {
    if (currentStep < TOTAL_STEPS - 1 && !allowSubmitRef.current) {
      event.preventDefault();
      handleNextStep();
      return;
    }
    allowSubmitRef.current = false;
    onSubmit(event);
  };

  const handleWizardKeyDown = (event: KeyboardEvent<HTMLFormElement>) => {
    if (sampleDialogOpen || benchmarksOpen || busy) return;
    if (event.nativeEvent.isComposing || event.keyCode === 229) return;
    if (event.key !== "Enter") return;

    const target = event.target as HTMLElement | null;
    const tag = target?.tagName?.toUpperCase() ?? "";

    // Textarea: Enter advances step; Shift+Enter inserts a newline.
    if (tag === "TEXTAREA") {
      if (event.shiftKey) return;
      event.preventDefault();
      handleNextStep();
      return;
    }

    // Preserve native activation on explicit buttons and links.
    if (tag === "BUTTON" || tag === "A") {
      return;
    }

    event.preventDefault();
    if (currentStep < TOTAL_STEPS - 1) {
      handleNextStep();
    } else if (canSubmit) {
      triggerSubmitNow();
    }
  };

  return (
    <>
      <form
        ref={formRef}
        className="wa-venture-form va-wizard"
        onSubmit={handleFormSubmit}
        onKeyDown={handleWizardKeyDown}
        noValidate
      >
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
                Bạn đã chỉnh sửa ý tưởng hoặc giả định sau lần chạy gần nhất. Bấm{" "}
                {mode === "v2"
                  ? "“Nghiên cứu lại” để cập nhật báo cáo theo đầu vào mới."
                  : "“Chạy lại phương án” để cập nhật mô phỏng."}
              </span>
            </div>
          </div>
        )}

        <section className="va-wizard-card" aria-label="Nhập thông tin phương án theo từng bước">
          {/* Top Progress Bar + Step Milestones */}
          <header className="va-wizard-progress-head">
            <div className="va-wizard-progress-meta">
              <span className="va-wizard-step-pill ws-num">
                Bước {currentStep + 1} / {TOTAL_STEPS} · {activeMeta.shortLabel}
              </span>
              <span className="va-wizard-progress-pct ws-num" aria-live="polite">
                {progressPct}%
              </span>
            </div>

            <div
              className="va-wizard-progress-track"
              role="progressbar"
              aria-valuemin={1}
              aria-valuemax={TOTAL_STEPS}
              aria-valuenow={currentStep + 1}
              aria-label={`Tiến độ nhập thông tin: bước ${currentStep + 1} trên ${TOTAL_STEPS}`}
            >
              <div
                className="va-wizard-progress-fill"
                style={{ width: `${progressPct}%` }}
              />
            </div>

            <ol className="va-wizard-milestones" aria-label="Các bước nhập thông tin">
              {WIZARD_STEPS.map((step, index) => {
                const isDone = index < currentStep || (index === 0 && ideaValid && furthestStep > 0);
                const isCurrent = index === currentStep;
                const clickable = canJumpToStep(index) && !busy;
                return (
                  <li key={step.id} className="va-wizard-milestone-item">
                    <button
                      type="button"
                      className={`va-wizard-milestone-btn ${isCurrent ? "is-current" : ""} ${
                        isDone && !isCurrent ? "is-done" : ""
                      }`}
                      disabled={!clickable}
                      aria-current={isCurrent ? "step" : undefined}
                      onClick={() => goToStep(index)}
                    >
                      <span className="va-wizard-milestone-dot ws-num" aria-hidden="true">
                        {isDone && !isCurrent ? (
                          <Check size={12} weight="bold" />
                        ) : (
                          index + 1
                        )}
                      </span>
                      <span className="va-wizard-milestone-label">{step.shortLabel}</span>
                    </button>
                  </li>
                );
              })}
            </ol>
          </header>

          {/* Mascot Guided Prompt Stage */}
          <div className="va-wizard-mascot-stage" role="status" aria-live="polite">
            <div className="va-wizard-mascot-avatar-wrap" aria-hidden="true">
              <img
                src={mascotLogo}
                alt=""
                className="va-wizard-mascot-avatar"
              />
            </div>
            <div
              className={`va-wizard-mascot-bubble ${stepHintError ? "is-alert" : ""}`}
            >
              <span className="va-wizard-mascot-speaker">
                <span className="va-wizard-mascot-dot" aria-hidden="true" />
                <span>Trợ lý ScamShield</span>
              </span>
              <p key={`${currentStep}-${stepHintError ? "err" : "ok"}`} className="va-wizard-mascot-speech">
                {mascotSpeech}
              </p>
            </div>
          </div>

          {/* Active Step Panel */}
          <div key={activeMeta.id} className="va-wizard-step-body">
            <div className="va-wizard-step-heading">
              <h2>{activeMeta.title}</h2>
              <p>{activeMeta.subtitle}</p>
            </div>

            {/* STEP 1: IDEA */}
            {currentStep === 0 && (
              <div className="va-wizard-step-content">
                <div className="va-wizard-quick-tools">
                  <button
                    type="button"
                    className="ws-btn ws-btn-tertiary ws-btn-sm"
                    onClick={() => setSampleDialogOpen(true)}
                    disabled={busy}
                  >
                    <Sparkle size={15} weight="regular" aria-hidden="true" />
                    <span>Dùng ý tưởng mẫu</span>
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

                <div className="ws-field">
                  <label htmlFor="va-idea-textarea" className="ws-label">
                    Mô tả phương án kinh doanh hoặc khoản góp vốn
                  </label>
                  <textarea
                    ref={ideaTextareaRef}
                    aria-describedby="va-idea-help"
                    aria-invalid={Boolean(stepHintError)}
                    id="va-idea-textarea"
                    className="ws-textarea va-wizard-textarea"
                    rows={5}
                    maxLength={MAX_VENTURE_IDEA_LENGTH}
                    placeholder="VD: Mình định nhập áo thun Quảng Châu giá sỉ 75k bán TikTok Shop 149k, hoặc mở xe cà phê mang đi cổng trường..."
                    value={ideaText}
                    onChange={(e) => onChangeIdeaText(e.target.value)}
                    disabled={busy}
                  />
                  <div id="va-idea-help" className="va-wizard-field-foot">
                    <span className="ws-field-hint">
                      Nhấn <strong>Enter</strong> để sang bước tiếp theo · <strong>Shift + Enter</strong> để xuống dòng.
                    </span>
                    <span className="ws-field-hint ws-num">
                      {ideaText.length.toLocaleString("vi-VN")} /{" "}
                      {MAX_VENTURE_IDEA_LENGTH.toLocaleString("vi-VN")} ký tự
                    </span>
                  </div>
                </div>
              </div>
            )}

            {/* STEP 2: CAPITAL */}
            {currentStep === 1 && (
              <div className="va-wizard-step-content">
                <div className="ws-field">
                  <label htmlFor="va-capital-input" className="ws-label">
                    Số vốn dự định bỏ ra (₫)
                  </label>
                  <div className="ws-input-unit-wrap va-wizard-capital-wrap">
                    <input
                      ref={capitalInputRef}
                      id="va-capital-input"
                      type="text"
                      inputMode="numeric"
                      className="ws-input ws-num va-wizard-big-input"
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
                    Chọn nhanh mức vốn bên dưới hoặc gõ số tiền rồi nhấn <strong>Enter</strong>.
                  </span>
                </div>

                <div className="va-wizard-presets" role="group" aria-label="Mức vốn gợi ý">
                  {CAPITAL_PRESETS.map((preset) => {
                    const isActive = parseCapitalDigits(preset.value) === capitalNumeric;
                    return (
                      <button
                        key={preset.value}
                        type="button"
                        className={`va-wizard-preset-chip ws-num ${isActive ? "is-active" : ""}`}
                        onClick={() => {
                          onChangeCapitalInput(preset.value);
                          capitalInputRef.current?.focus({ preventScroll: true });
                        }}
                        disabled={busy}
                      >
                        {preset.label}
                      </button>
                    );
                  })}
                </div>
              </div>
            )}

            {/* STEP 3: WEEKLY HOURS */}
            {currentStep === 2 && (
              <div className="va-wizard-step-content">
                <div className="va-wizard-metric-focus">
                  <strong className={`ws-num ${hoursNote.isWarn ? "is-warn" : ""}`}>
                    {weeklyHours} giờ / tuần
                  </strong>
                  <span className={hoursNote.isWarn ? "is-warn" : ""}>
                    {hoursNote.label}
                  </span>
                </div>

                <div className="ws-field">
                  <label htmlFor="va-hours-range" className="ws-sr-only">
                    Thời gian vận hành mỗi tuần
                  </label>
                  <input
                    ref={hoursRangeRef}
                    id="va-hours-range"
                    type="range"
                    className="va-wizard-range"
                    min={1}
                    max={50}
                    step={1}
                    value={weeklyHours}
                    onChange={(e) => onChangeWeeklyHours(Number(e.target.value))}
                    disabled={busy}
                  />
                  <div className="va-wizard-range-scale ws-num">
                    <span>1 giờ</span>
                    <span>15 giờ</span>
                    <span>30 giờ</span>
                    <span>50 giờ</span>
                  </div>
                </div>

                <div className="va-wizard-presets" role="group" aria-label="Mức thời gian gợi ý">
                  {HOURS_PRESETS.map((preset) => {
                    const isActive = weeklyHours === preset.hours;
                    return (
                      <button
                        key={preset.hours}
                        type="button"
                        className={`va-wizard-preset-chip ${isActive ? "is-active" : ""}`}
                        onClick={() => {
                          onChangeWeeklyHours(preset.hours);
                          hoursRangeRef.current?.focus({ preventScroll: true });
                        }}
                        disabled={busy}
                      >
                        <strong className="ws-num">{preset.label}</strong>
                        <span>{preset.hint}</span>
                      </button>
                    );
                  })}
                </div>
              </div>
            )}

            {/* STEP 4: RESERVE MONTHS & OPTIONAL OVERRIDES */}
            {currentStep === 3 && (
              <div className="va-wizard-step-content">
                <div className="va-wizard-metric-focus">
                  <strong className="ws-num">{minReserveMonths} tháng sinh hoạt</strong>
                  <span>Tiền trọ, ăn uống luôn giữ riêng không đụng tới</span>
                </div>

                <div className="va-wizard-presets" role="group" aria-label="Số tháng dự phòng gợi ý">
                  {RESERVE_PRESETS.map((preset) => {
                    const isActive = minReserveMonths === preset.months;
                    return (
                      <button
                        key={preset.months}
                        type="button"
                        className={`va-wizard-preset-chip ${isActive ? "is-active" : ""}`}
                        onClick={() => {
                          onChangeMinReserveMonths(preset.months);
                          reserveRangeRef.current?.focus({ preventScroll: true });
                        }}
                        disabled={busy}
                      >
                        <strong className="ws-num">{preset.label}</strong>
                        <span>{preset.tag}</span>
                      </button>
                    );
                  })}
                </div>

                <div className="ws-field">
                  <label htmlFor="va-reserve-range" className="ws-sr-only">
                    Tiền sinh hoạt cần giữ lại theo số tháng
                  </label>
                  <input
                    ref={reserveRangeRef}
                    id="va-reserve-range"
                    type="range"
                    className="va-wizard-range"
                    min={1}
                    max={12}
                    step={1}
                    value={minReserveMonths}
                    onChange={(e) => onChangeMinReserveMonths(Number(e.target.value))}
                    disabled={busy}
                  />
                  <div className="va-wizard-range-scale ws-num">
                    <span>1 tháng</span>
                    <span>3 tháng</span>
                    <span>6 tháng</span>
                    <span>12 tháng</span>
                  </div>
                </div>

                {/* Progressive Disclosure: Optional Economic Overrides */}
                <div className="wa-disclosure va-wizard-disclosure">
                  <button
                    type="button"
                    className="wa-disclosure-trigger"
                    aria-expanded={advancedOpen}
                    onClick={onToggleAdvanced}
                  >
                    <span>
                      Thêm giá bán và chi phí thực tế (tùy chọn)
                      {filledOverridesCount > 0 ? ` · Đã nhập ${filledOverridesCount}` : ""}
                    </span>
                    {advancedOpen ? (
                      <CaretUp size={15} weight="bold" aria-hidden="true" />
                    ) : (
                      <CaretDown size={15} weight="bold" aria-hidden="true" />
                    )}
                  </button>
                  <p className="ws-field-hint" style={{ margin: "4px 0 0" }}>
                    Có thể bỏ qua để hệ thống tự ước tính theo chuẩn ngành.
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
                          Số khách / đơn mỗi ngày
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
              </div>
            )}

            {/* STEP 5: SUMMARY + EXTRA CHECKS + SUBMIT */}
            {currentStep === 4 && (
              <div
                ref={reviewPanelRef}
                tabIndex={-1}
                className="va-wizard-step-content va-wizard-review-panel"
              >
                <div className="va-wizard-summary-grid" aria-label="Tóm tắt thông tin đã nhập">
                  <button
                    type="button"
                    className="va-wizard-summary-item is-wide"
                    onClick={() => goToStep(0)}
                    disabled={busy}
                  >
                    <span>Ý tưởng · Bấm để sửa</span>
                    <strong>{ideaText.trim()}</strong>
                  </button>

                  <button
                    type="button"
                    className="va-wizard-summary-item"
                    onClick={() => goToStep(1)}
                    disabled={busy}
                  >
                    <span>Số vốn dự kiến</span>
                    <strong className="ws-num">
                      {capitalNumeric > 0 ? formatVnd(capitalNumeric) : "0 ₫ (Không bỏ vốn)"}
                    </strong>
                  </button>

                  <button
                    type="button"
                    className="va-wizard-summary-item"
                    onClick={() => goToStep(2)}
                    disabled={busy}
                  >
                    <span>Thời gian mỗi tuần</span>
                    <strong className="ws-num">{weeklyHours} giờ / tuần</strong>
                  </button>

                  <button
                    type="button"
                    className="va-wizard-summary-item"
                    onClick={() => goToStep(3)}
                    disabled={busy}
                  >
                    <span>Quỹ dự phòng & số liệu thêm</span>
                    <strong className="ws-num">
                      {minReserveMonths} tháng
                      {filledOverridesCount > 0 ? ` · +${filledOverridesCount} mục` : ""}
                    </strong>
                  </button>
                </div>

                <div className="wa-venture-options va-wizard-options">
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
                          ? mode === "v2" ? "Giữ khoản dự phòng sinh hoạt trước khi xác định vốn thử." : "Kiểm tra số tháng dự phòng còn lại nếu kịch bản lỗ xảy ra."
                          : "Đăng nhập để gắn tự động hồ sơ dòng tiền của bạn."}
                      </span>
                    </span>
                  </label>

                  {mode === "v2" ? (
                    <div className="ws-callout is-accent" style={{ marginTop: "4px" }}>
                      <div className="ws-callout-body">
                        <strong>Quy trình nghiên cứu chuyên sâu (Deep Research)</strong>
                        <span>
                          Hệ thống tự động tra cứu nguồn web, lập báo cáo 8 hạng mục và tính chi phí trong giới hạn vốn/giờ. Sau đó bạn chọn một trong hai trợ lý để kiểm tra nhu cầu hoặc theo dõi kết quả.
                        </span>
                      </div>
                    </div>
                  ) : <>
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
                      onChange={(e) => onChangeEnableMarketWebSearch(e.target.checked)}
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
                      onChange={(e) => onChangeAutoMemoAfterResult(e.target.checked)}
                      disabled={busy}
                    />
                    <span className="wa-option-copy">
                      <strong>Tự động tạo bản phản biện sau khi có số liệu</strong>
                      <span>Nếu tắt, bạn vẫn có thể bấm tạo riêng trong báo cáo.</span>
                    </span>
                  </label>
                  </>}
                </div>
              </div>
            )}
          </div>

          {/* Step Navigation Footer */}
          <footer className="va-wizard-footer">
            <div className="va-wizard-footer-left">
              {currentStep > 0 ? (
                <button
                  type="button"
                  className="ws-btn ws-btn-secondary ws-btn-sm"
                  onClick={handlePrevStep}
                  disabled={busy}
                >
                  <ArrowLeft size={15} weight="bold" aria-hidden="true" />
                  <span>Quay lại</span>
                </button>
              ) : hasReport ? (
                <button
                  type="button"
                  className="ws-btn ws-btn-ghost ws-btn-sm"
                  onClick={onCollapseIntake}
                  disabled={busy}
                >
                  Quay lại kết quả
                </button>
              ) : (
                <span className="va-wizard-enter-tip">
                  <KeyReturn size={15} weight="regular" aria-hidden="true" />
                  <span>
                    Nhấn <kbd>Enter</kbd> để sang bước tiếp theo
                  </span>
                </span>
              )}
            </div>

            <div className="va-wizard-footer-right">
              {hasReport && currentStep < TOTAL_STEPS - 1 && canSubmit && (
                <button
                  type="button"
                  className="ws-btn ws-btn-secondary ws-btn-sm"
                  onClick={triggerSubmitNow}
                  disabled={busy}
                >
                  Chạy lại ngay
                </button>
              )}

              {currentStep < TOTAL_STEPS - 1 ? (
                <button
                  type="button"
                  className="ws-btn ws-btn-primary"
                  onClick={handleNextStep}
                  disabled={busy || (currentStep === 0 && !ideaValid)}
                >
                  <span>Tiếp tục</span>
                  <kbd className="va-wizard-btn-kbd" aria-hidden="true">
                    Enter ↵
                  </kbd>
                  <ArrowRight size={15} weight="bold" aria-hidden="true" />
                </button>
              ) : (
                <button
                  type="submit"
                  className="ws-btn ws-btn-primary"
                  disabled={!canSubmit}
                  onClick={() => {
                    allowSubmitRef.current = true;
                  }}
                >
                  <span>
                    {busy
                      ? "Đang nghiên cứu..."
                      : hasReport
                        ? (mode === "v2" ? "Nghiên cứu lại" : "Chạy lại phương án")
                        : (mode === "v2" ? "Bắt đầu Deep Research" : "Phân tích phương án")}
                  </span>
                  {!busy && (
                    <kbd className="va-wizard-btn-kbd" aria-hidden="true">
                      Enter ↵
                    </kbd>
                  )}
                </button>
              )}
            </div>
          </footer>
        </section>
      </form>

      {/* Sample Ideas Picker Dialog */}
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
                  setStepHintError(null);
                  setFurthestStep((prev) => Math.max(prev, TOTAL_STEPS - 1));
                  setSampleDialogOpen(false);
                }}
              >
                <div className="ws-picker-copy">
                  <div
                    style={{
                      display: "flex",
                      alignItems: "center",
                      gap: "8px",
                      flexWrap: "wrap",
                    }}
                  >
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

        <div
          style={{
            padding: "12px 16px",
            overflowY: "auto",
            display: "flex",
            flexDirection: "column",
            gap: "12px",
          }}
        >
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

              <ul
                className="ws-picker-list"
                style={{
                  border: "1px solid var(--ws-line)",
                  borderRadius: "var(--ws-radius-control)",
                }}
              >
                {activeBenchmarkItems.map((item) => (
                  <li key={item.sub_category_id} className="ws-picker-row">
                    <button
                      type="button"
                      className="ws-picker-btn"
                      style={{ padding: "12px 14px" }}
                      onClick={() => {
                        onApplyBenchmark(selectedBenchArchetype, item);
                        setStepHintError(null);
                        setFurthestStep((prev) => Math.max(prev, TOTAL_STEPS - 1));
                        setBenchmarksOpen(false);
                      }}
                    >
                      <div className="ws-picker-copy">
                        <strong>{item.sub_category_label}</strong>
                        <span>
                          Vốn tối thiểu tham khảo:{" "}
                          {formatVnd(item.min_viable_capex_vnd)} · Mức cạnh tranh:{" "}
                          {item.crowding_score}/100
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
