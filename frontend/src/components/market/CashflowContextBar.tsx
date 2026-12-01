import { useEffect, useMemo, useState } from "react";
import { PencilSimple, SignIn, SlidersHorizontal, Wallet, WarningCircle } from "@phosphor-icons/react";
import type { AuthSession, PersonalCashflowPayload } from "../../api/auth";
import { formatVnd } from "../../data/content";
import {
  computeCashflowSummary,
  formatNumericInput,
  formatRawDigits,
  parseVndInput,
} from "../../utils/cashflow";
import { formatDecimalVi } from "../../utils/formatters";
import type { AuthMode } from "../AuthView";
import { HelpTip } from "../workspace/HelpTip";
import { STOCK_HELP } from "../stock/stockLabels";

export type CashflowMode = "saved" | "custom" | "none";

export interface CashflowStressParams {
  minimumReserveMonths: number;
  incomeDropPct: number;
  expenseIncreasePct: number;
}

export interface QuickAmountPreset {
  label: string;
  amount: number;
  hint?: string;
}

interface CashflowContextBarProps {
  session: AuthSession | null;
  cashflowMode: CashflowMode;
  onChangeCashflowMode: (mode: CashflowMode) => void;
  customCashflow: PersonalCashflowPayload | null;
  onChangeCustomCashflow: (next: PersonalCashflowPayload) => void;
  intendedAmount: number;
  onChangeIntendedAmount: (amount: number) => void;
  stressParams: CashflowStressParams;
  onChangeStressParams: (next: CashflowStressParams) => void;
  presets: QuickAmountPreset[];
  sliderMaxVnd?: number;
  assetLabel?: string;
  embedded?: boolean;
  onOpenCashflow: () => void;
  onOpenAuth: (mode?: AuthMode) => void;
}

const SAMPLE_CASHFLOW: PersonalCashflowPayload = {
  income: 30_000_000,
  essential_spending: 12_000_000,
  non_essential: 4_000_000,
  repay: 3_000_000,
  liquidity: 140_000_000,
  invest: 20_000_000,
};

const QUICK_FIELDS: Array<{
  key: keyof PersonalCashflowPayload;
  label: string;
  placeholder: string;
}> = [
  { key: "income", label: "Thu nhập / tháng", placeholder: "30.000.000" },
  { key: "essential_spending", label: "Chi thiết yếu / tháng", placeholder: "12.000.000" },
  { key: "non_essential", label: "Chi linh hoạt / tháng", placeholder: "4.000.000" },
  { key: "repay", label: "Trả nợ / tháng", placeholder: "3.000.000" },
  { key: "liquidity", label: "Tiền mặt / tiết kiệm sẵn có", placeholder: "140.000.000" },
];

export function CashflowContextBar({
  session,
  cashflowMode,
  onChangeCashflowMode,
  customCashflow,
  onChangeCustomCashflow,
  intendedAmount,
  onChangeIntendedAmount,
  stressParams,
  onChangeStressParams,
  presets,
  sliderMaxVnd,
  assetLabel = "cổ phiếu",
  embedded = false,
  onOpenCashflow,
  onOpenAuth,
}: CashflowContextBarProps) {
  const savedCashflow = session?.account.PersonalCashflow ?? null;
  const activeCashflow: PersonalCashflowPayload | null =
    cashflowMode === "saved"
      ? savedCashflow
      : cashflowMode === "custom"
        ? customCashflow
        : null;

  const [amountInput, setAmountInput] = useState(() => formatNumericInput(intendedAmount));
  const [customEditorOpen, setCustomEditorOpen] = useState(false);
  const [stressOpen, setStressOpen] = useState(false);
  const [draft, setDraft] = useState<Record<string, string>>(() => {
    const seed = customCashflow ?? savedCashflow ?? SAMPLE_CASHFLOW;
    return {
      income: formatNumericInput(seed.income),
      essential_spending: formatNumericInput(seed.essential_spending),
      non_essential: formatNumericInput(seed.non_essential),
      repay: formatNumericInput(seed.repay),
      liquidity: formatNumericInput(seed.liquidity),
    };
  });
  const [draftError, setDraftError] = useState<string | null>(null);

  useEffect(() => {
    const parsedCurrent = parseVndInput(amountInput);
    if (parsedCurrent !== Math.round(intendedAmount)) {
      setAmountInput(intendedAmount > 0 ? formatNumericInput(intendedAmount) : "0");
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [intendedAmount]);

  const summary = useMemo(() => {
    if (!activeCashflow) return null;
    return computeCashflowSummary(
      { ...activeCashflow, invest: intendedAmount },
      stressParams.minimumReserveMonths,
      stressParams.incomeDropPct,
      stressParams.expenseIncreasePct,
    );
  }, [activeCashflow, intendedAmount, stressParams]);

  const effectiveSliderMax = useMemo(() => {
    const candidates = [
      100_000_000,
      intendedAmount * 1.5,
      sliderMaxVnd ?? 0,
      activeCashflow ? activeCashflow.liquidity : 0,
      summary ? summary.suggestedMaxInvestment * 1.4 : 0,
    ];
    const maxVal = Math.max(...candidates);
    return Math.ceil(maxVal / 5_000_000) * 5_000_000;
  }, [activeCashflow, intendedAmount, sliderMaxVnd, summary]);

  const sliderStep = effectiveSliderMax >= 300_000_000 ? 2_000_000 : 1_000_000;

  const handleAmountTextChange = (raw: string) => {
    const formatted = formatRawDigits(raw);
    setAmountInput(formatted);
    const parsed = parseVndInput(formatted);
    if (parsed === null) {
      onChangeIntendedAmount(0);
    } else if (!Number.isNaN(parsed)) {
      onChangeIntendedAmount(parsed);
    }
  };

  const handleOpenCustomEditor = () => {
    const seed = customCashflow ?? savedCashflow ?? SAMPLE_CASHFLOW;
    setDraft({
      income: formatNumericInput(seed.income),
      essential_spending: formatNumericInput(seed.essential_spending),
      non_essential: formatNumericInput(seed.non_essential),
      repay: formatNumericInput(seed.repay),
      liquidity: formatNumericInput(seed.liquidity),
    });
    setDraftError(null);
    setStressOpen(false);
    setCustomEditorOpen(true);
  };

  const handleApplyCustom = () => {
    const parsed: Partial<PersonalCashflowPayload> = {};
    for (const field of QUICK_FIELDS) {
      const value = parseVndInput(draft[field.key] ?? "");
      if (value === null || Number.isNaN(value) || value < 0) {
        setDraftError(`Vui lòng nhập số hợp lệ cho "${field.label}".`);
        return;
      }
      parsed[field.key] = value;
    }
    setDraftError(null);
    onChangeCustomCashflow({
      income: parsed.income ?? 0,
      essential_spending: parsed.essential_spending ?? 0,
      non_essential: parsed.non_essential ?? 0,
      repay: parsed.repay ?? 0,
      liquidity: parsed.liquidity ?? 0,
      invest: intendedAmount,
    });
    onChangeCashflowMode("custom");
    setCustomEditorOpen(false);
  };

  const handleFillSample = () => {
    setDraft({
      income: formatNumericInput(SAMPLE_CASHFLOW.income),
      essential_spending: formatNumericInput(SAMPLE_CASHFLOW.essential_spending),
      non_essential: formatNumericInput(SAMPLE_CASHFLOW.non_essential),
      repay: formatNumericInput(SAMPLE_CASHFLOW.repay),
      liquidity: formatNumericInput(SAMPLE_CASHFLOW.liquidity),
    });
    setDraftError(null);
  };

  const Wrapper = embedded ? "div" : "section";

  return (
    <Wrapper
      className={embedded ? "ax-cashflow-embedded" : "market-panel ax-cashflow-standalone"}
      aria-label={`Số tiền dự định mua ${assetLabel} và dòng tiền cá nhân`}
    >
      {/* Row 1: Intended Amount Input + Interactive Slider */}
      <div className="mcf-amount-row">
        <label htmlFor="mcf-intended-amount" className="mcf-amount-label">
          <span>Số tiền dự định mua</span>
          <div className="mcf-input-wrap mcf-amount-input">
            <input
              id="mcf-intended-amount"
              type="text"
              inputMode="numeric"
              value={amountInput}
              onChange={(event) => handleAmountTextChange(event.target.value)}
              placeholder="20.000.000"
            />
            <span aria-hidden="true">₫</span>
          </div>
        </label>

        <div className="mcf-slider-wrap">
          <div className="mcf-slider-labels">
            <span>0 ₫</span>
            <span className="mcf-slider-hint">Kéo để xem quỹ dự phòng và mức tạm lỗ đổi theo số tiền</span>
            <span className="ws-num">{formatVnd(effectiveSliderMax)}</span>
          </div>
          <input
            type="range"
            aria-label={`Thanh trượt số tiền dự định mua ${assetLabel}`}
            min={0}
            max={effectiveSliderMax}
            step={sliderStep}
            value={Math.min(intendedAmount, effectiveSliderMax)}
            onChange={(event) => onChangeIntendedAmount(Number(event.target.value))}
          />
        </div>
      </div>

      {/* Row 2: Quick Presets */}
      {presets.length > 0 && (
        <div className="mcf-presets" role="group" aria-label="Chọn nhanh mức tiền">
          {presets.map((preset) => {
            const isSelected = Math.round(intendedAmount) === Math.round(preset.amount);
            return (
              <button
                key={preset.label}
                type="button"
                aria-pressed={isSelected}
                title={preset.hint}
                onClick={() => onChangeIntendedAmount(Math.round(preset.amount))}
              >
                <span>{preset.label}</span>
                <small className="ws-num">{formatVnd(preset.amount)}</small>
              </button>
            );
          })}
        </div>
      )}

      {/* Row 3: Compact Personal Cashflow Status Line (Astryx StatusDot + plain text, no box soup) */}
      <div className="ax-cf-line">
        <div className="ax-cf-status">
          <span
            className={`ax-dot ${
              activeCashflow ? (cashflowMode === "saved" ? "is-positive" : "is-accent") : "is-neutral"
            }`}
            aria-hidden="true"
          />
          {activeCashflow && summary ? (
            <span className="ax-cf-facts">
              <strong>
                {cashflowMode === "saved" ? "Hồ sơ dòng tiền đã lưu" : "Dòng tiền đang nhập thử"}
              </strong>
              <span className="ax-sep" aria-hidden="true">·</span>
              <span>
                Tiền mặt sẵn có <strong className="ws-num">{formatVnd(activeCashflow.liquidity)}</strong>
              </span>
              <span className="ax-sep" aria-hidden="true">·</span>
              <span>
                Vốn nhàn rỗi tối đa <strong className="ws-num">{formatVnd(summary.suggestedMaxInvestment)}</strong>
              </span>
              <span className="ax-sep" aria-hidden="true">·</span>
              <span className="ax-inline-label">
                Trả nợ/thu nhập{" "}
                <strong className={`ws-num ${summary.debtToIncomePct >= 40 ? "is-danger" : ""}`}>
                  {formatDecimalVi(summary.debtToIncomePct)}%
                </strong>
                <HelpTip label="Giải thích về tỷ lệ trả nợ trên thu nhập" content={STOCK_HELP.dti} />
              </span>
            </span>
          ) : (
            <span className="ax-cf-facts">
              <span>Chưa gắn dòng tiền cá nhân — kết nối để biết mức tiền an toàn và số tháng dự phòng còn lại.</span>
            </span>
          )}
        </div>

        <div className="ax-cf-links">
          {savedCashflow ? (
            <>
              {cashflowMode !== "saved" && (
                <button
                  type="button"
                  className="ax-text-btn"
                  onClick={() => {
                    onChangeCashflowMode("saved");
                    setCustomEditorOpen(false);
                  }}
                >
                  Dùng hồ sơ đã lưu
                </button>
              )}
              <button type="button" className="ax-text-btn" onClick={onOpenCashflow}>
                <PencilSimple size={14} aria-hidden="true" />
                <span>Sửa hồ sơ</span>
              </button>
            </>
          ) : session ? (
            <button type="button" className="ax-text-btn is-accent" onClick={onOpenCashflow}>
              <Wallet size={14} aria-hidden="true" />
              <span>Nhập hồ sơ dòng tiền</span>
            </button>
          ) : (
            <button type="button" className="ax-text-btn is-accent" onClick={() => onOpenAuth("login")}>
              <SignIn size={14} aria-hidden="true" />
              <span>Đăng nhập đồng bộ</span>
            </button>
          )}

          <button
            type="button"
            className="ax-text-btn"
            onClick={() => (customEditorOpen ? setCustomEditorOpen(false) : handleOpenCustomEditor())}
          >
            {customEditorOpen ? "Đóng nhập thử" : "Nhập thử nhanh"}
          </button>

          {activeCashflow && (
            <button
              type="button"
              className="ax-text-btn"
              onClick={() => {
                setCustomEditorOpen(false);
                setStressOpen((prev) => !prev);
              }}
            >
              <SlidersHorizontal size={14} aria-hidden="true" />
              <span>Giả định ({stressParams.minimumReserveMonths}T)</span>
            </button>
          )}

          {activeCashflow && (
            <button
              type="button"
              className="ax-text-btn is-muted"
              onClick={() => {
                onChangeCashflowMode("none");
                setCustomEditorOpen(false);
                setStressOpen(false);
              }}
            >
              Tắt
            </button>
          )}
        </div>
      </div>

      {/* On-demand Quick Inline Cashflow Form */}
      {customEditorOpen && (
        <div className="ax-drawer-strip">
          <div className="mcf-custom-head">
            <div>
              <strong>Nhập thử dòng tiền tại đây (không lưu lên máy chủ)</strong>
              <p className="market-muted">
                Dùng để kiểm tra nhanh quỹ dự phòng và sức chịu tải trước khi quyết định mua {assetLabel}.
              </p>
            </div>
            <button type="button" className="ax-text-btn is-accent" onClick={handleFillSample}>
              Điền số liệu mẫu
            </button>
          </div>
          {draftError && (
            <div className="ws-callout is-danger" role="alert">
              <WarningCircle size={16} weight="fill" aria-hidden="true" />
              <span>{draftError}</span>
            </div>
          )}
          <div className="mcf-custom-grid">
            {QUICK_FIELDS.map((field) => (
              <label key={field.key} className="mcf-field">
                <span>{field.label}</span>
                <div className="mcf-input-wrap">
                  <input
                    type="text"
                    inputMode="numeric"
                    value={draft[field.key] ?? ""}
                    placeholder={field.placeholder}
                    onChange={(event) =>
                      setDraft((prev) => ({
                        ...prev,
                        [field.key]: formatRawDigits(event.target.value),
                      }))
                    }
                  />
                  <span aria-hidden="true">₫</span>
                </div>
              </label>
            ))}
          </div>
          <div className="mcf-custom-actions">
            <button type="button" className="ws-btn ws-btn-primary ws-btn-sm" onClick={handleApplyCustom}>
              Áp dụng ngay
            </button>
            <button
              type="button"
              className="ws-btn ws-btn-secondary ws-btn-sm"
              onClick={() => setCustomEditorOpen(false)}
            >
              Hủy
            </button>
          </div>
        </div>
      )}

      {/* On-demand Stress Assumption Controls */}
      {stressOpen && activeCashflow && (
        <div className="ax-drawer-strip">
          <div className="ax-inline-label" style={{ marginBottom: "8px" }}>
            <strong>Tuỳ chỉnh giả định kiểm thử sức chịu tải</strong>
            <HelpTip label="Giải thích về kiểm thử sức chịu tải" content={STOCK_HELP.doubleShock} />
          </div>
          <div className="mcf-stress-grid">
            <label className="mcf-field">
              <span>Quỹ dự phòng tối thiểu (tháng)</span>
              <input
                type="number"
                min={0}
                max={36}
                step={1}
                value={stressParams.minimumReserveMonths}
                onChange={(event) =>
                  onChangeStressParams({
                    ...stressParams,
                    minimumReserveMonths: Math.max(0, Math.min(36, Math.round(Number(event.target.value) || 0))),
                  })
                }
              />
            </label>
            <label className="mcf-field">
              <span>Giả sử thu nhập giảm (%)</span>
              <input
                type="number"
                min={0}
                max={100}
                step={5}
                value={stressParams.incomeDropPct}
                onChange={(event) =>
                  onChangeStressParams({
                    ...stressParams,
                    incomeDropPct: Math.max(0, Math.min(100, Number(event.target.value) || 0)),
                  })
                }
              />
            </label>
            <label className="mcf-field">
              <span>Giả sử chi tiêu tăng (%)</span>
              <input
                type="number"
                min={0}
                max={100}
                step={5}
                value={stressParams.expenseIncreasePct}
                onChange={(event) =>
                  onChangeStressParams({
                    ...stressParams,
                    expenseIncreasePct: Math.max(0, Math.min(100, Number(event.target.value) || 0)),
                  })
                }
              />
            </label>
          </div>
        </div>
      )}
    </Wrapper>
  );
}
