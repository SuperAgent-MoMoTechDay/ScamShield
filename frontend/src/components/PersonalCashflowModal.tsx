import {
  useEffect,
  useMemo,
  useRef,
  useState,
  type ChangeEvent,
  type FormEvent,
} from "react";
import {
  CheckCircle,
  CloudCheck,
  FloppyDisk,
  SignOut,
  Trash,
  WarningCircle,
  WarningOctagon,
  X,
} from "@phosphor-icons/react";
import {
  AuthApiError,
  type AuthSession,
  type PersonalCashflowPayload,
} from "../api/auth";
import {
  deleteUserCashflow,
  executeWithTokenRefresh,
  getUserCashflow,
  updateUserCashflow,
} from "../api/cashflow";
import { formatVnd } from "../data/content";
import {
  computeCashflowSummary,
  formatNumericInput,
  formatRawDigits,
  parseVndInput,
} from "../utils/cashflow";
import { formatDecimalVi } from "../utils/formatters";
import { StatusBadge } from "./workspace/StatusBadge";
import { WorkspaceDialog } from "./workspace/WorkspaceDialog";
import "../styles/workspace-tokens.css";
import "../styles/workspace-components.css";
import "../styles/workspace-cashflow.css";

interface PersonalCashflowModalProps {
  session: AuthSession;
  onClose: () => void;
  onSessionUpdate: (nextSession: AuthSession, notice?: string) => void;
  onSessionExpired: () => void;
  onLogout: () => void;
}

type CashflowFieldKey = keyof PersonalCashflowPayload;
type CashflowFormState = Record<CashflowFieldKey, string>;
type CashflowFieldErrors = Partial<Record<CashflowFieldKey, string>>;

interface CashflowFieldConfig {
  key: CashflowFieldKey;
  label: string;
  hint: string;
  placeholder: string;
}

const FIELD_GROUPS: Array<{
  id: string;
  title: string;
  fields: CashflowFieldConfig[];
}> = [
  {
    id: "income-essential",
    title: "1. Thu nhập và chi tiêu thiết yếu / tháng",
    fields: [
      {
        key: "income",
        label: "Thu nhập hàng tháng",
        hint: "Tổng lương, thưởng, thu nhập đều mỗi tháng",
        placeholder: "25.000.000",
      },
      {
        key: "essential_spending",
        label: "Chi tiêu thiết yếu / tháng",
        hint: "Nhà ở, ăn uống, điện nước, đi lại bắt buộc",
        placeholder: "10.000.000",
      },
    ],
  },
  {
    id: "discretionary-debt",
    title: "2. Chi linh hoạt và trả nợ / tháng",
    fields: [
      {
        key: "non_essential",
        label: "Chi không thiết yếu / tháng",
        hint: "Mua sắm, ăn ngoài, giải trí, du lịch",
        placeholder: "4.500.000",
      },
      {
        key: "repay",
        label: "Trả nợ hàng tháng",
        hint: "Trả góp, vay ngân hàng, nghĩa vụ nợ định kỳ",
        placeholder: "3.500.000",
      },
    ],
  },
  {
    id: "liquidity-invest",
    title: "3. Thanh khoản sẵn có và khoản dự định đầu tư",
    fields: [
      {
        key: "liquidity",
        label: "Thanh khoản sẵn có",
        hint: "Tiền mặt, tài khoản ngân hàng, tiết kiệm dễ rút",
        placeholder: "126.000.000",
      },
      {
        key: "invest",
        label: "Khoản dự định đầu tư",
        hint: "Số tiền dự kiến đặt cọc hoặc xuống tiền",
        placeholder: "15.000.000",
      },
    ],
  },
];

const ALL_FIELDS: CashflowFieldConfig[] = FIELD_GROUPS.flatMap((g) => g.fields);

const SAMPLE_CASHFLOW: PersonalCashflowPayload = {
  income: 25_000_000,
  essential_spending: 10_000_000,
  non_essential: 4_500_000,
  repay: 3_500_000,
  liquidity: 126_000_000,
  invest: 15_000_000,
};

function toFormState(cf: PersonalCashflowPayload | null): CashflowFormState {
  if (!cf) {
    return {
      income: "",
      essential_spending: "",
      non_essential: "",
      repay: "",
      liquidity: "",
      invest: "",
    };
  }
  return {
    income: formatNumericInput(cf.income),
    essential_spending: formatNumericInput(cf.essential_spending),
    non_essential: formatNumericInput(cf.non_essential),
    repay: formatNumericInput(cf.repay),
    liquidity: formatNumericInput(cf.liquidity),
    invest: formatNumericInput(cf.invest),
  };
}

export function PersonalCashflowModal({
  session,
  onClose,
  onSessionUpdate,
  onSessionExpired,
  onLogout,
}: PersonalCashflowModalProps) {
  const [form, setForm] = useState<CashflowFormState>(() =>
    toFormState(session.account.PersonalCashflow)
  );
  const [hasEdited, setHasEdited] = useState(false);
  const [usingTrialSample, setUsingTrialSample] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [saving, setSaving] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [confirmDiscardOpen, setConfirmDiscardOpen] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<CashflowFieldErrors>({});
  const [successMessage, setSuccessMessage] = useState<string | null>(null);

  const hasEditedRef = useRef(false);
  hasEditedRef.current = hasEdited;

  const hasSavedCashflow = Boolean(session.account.PersonalCashflow);

  // Sync latest saved PersonalCashflow from backend when modal mounts
  useEffect(() => {
    let cancelled = false;
    setSyncing(true);

    (async () => {
      try {
        const { data, session: activeSession } = await executeWithTokenRefresh(
          session,
          (token) => getUserCashflow(token)
        );
        if (cancelled) return;

        const updatedSession: AuthSession = {
          ...activeSession,
          uid: data.uid,
          account: {
            ...activeSession.account,
            PersonalCashflow: data.personal_cashflow,
          },
        };
        onSessionUpdate(updatedSession);

        if (!hasEditedRef.current) {
          setForm(toFormState(data.personal_cashflow));
        }
      } catch (err) {
        if (cancelled) return;
        if (err instanceof AuthApiError && err.status === 401) {
          onSessionExpired();
        }
      } finally {
        if (!cancelled) {
          setSyncing(false);
        }
      }
    })();

    return () => {
      cancelled = true;
    };
    // Sync once when modal opens
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const parsedPreview = useMemo(() => {
    const values: Partial<PersonalCashflowPayload> = {};
    for (const field of ALL_FIELDS) {
      const parsed = parseVndInput(form[field.key]);
      if (parsed === null || Number.isNaN(parsed)) {
        return null;
      }
      values[field.key] = parsed;
    }
    return computeCashflowSummary(values as PersonalCashflowPayload);
  }, [form]);

  const filledFieldCount = useMemo(
    () =>
      ALL_FIELDS.filter((field) => {
        const parsed = parseVndInput(form[field.key]);
        return parsed !== null && !Number.isNaN(parsed) && parsed >= 0;
      }).length,
    [form]
  );

  // Preserve caret position relative to digit count when formatting VND separators
  const handleFieldChange = (
    key: CashflowFieldKey,
    event: ChangeEvent<HTMLInputElement>
  ) => {
    const inputEl = event.target;
    const rawValue = inputEl.value;
    const selStart = inputEl.selectionStart ?? rawValue.length;
    const digitsBeforeCaret = rawValue
      .slice(0, selStart)
      .replace(/[^\d]/g, "").length;

    const formatted = formatRawDigits(rawValue);

    setHasEdited(true);
    setUsingTrialSample(false);
    setConfirmDiscardOpen(false);
    setErrorMessage(null);
    setSuccessMessage(null);
    setConfirmDelete(false);
    setFieldErrors((prev) => {
      if (!prev[key]) return prev;
      const next = { ...prev };
      delete next[key];
      return next;
    });
    setForm((prev) => ({
      ...prev,
      [key]: formatted,
    }));

    window.requestAnimationFrame(() => {
      if (document.activeElement !== inputEl) return;
      let digitSeen = 0;
      let nextPos = formatted.length;
      for (let i = 0; i < formatted.length; i += 1) {
        if (/\d/.test(formatted[i])) {
          digitSeen += 1;
        }
        if (digitSeen === digitsBeforeCaret) {
          nextPos = i + 1;
          break;
        }
      }
      if (digitsBeforeCaret === 0) nextPos = 0;
      inputEl.setSelectionRange(nextPos, nextPos);
    });
  };

  const handleFillSample = () => {
    setHasEdited(true);
    setUsingTrialSample(true);
    setConfirmDiscardOpen(false);
    setErrorMessage(null);
    setFieldErrors({});
    setSuccessMessage(null);
    setConfirmDelete(false);
    setForm(toFormState(SAMPLE_CASHFLOW));
  };

  const requestClose = () => {
    if (saving || deleting) return;
    if (hasEdited && !confirmDiscardOpen) {
      setConfirmDiscardOpen(true);
      return;
    }
    onClose();
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setErrorMessage(null);
    setSuccessMessage(null);

    const nextFieldErrors: CashflowFieldErrors = {};
    const values: Partial<PersonalCashflowPayload> = {};

    for (const field of ALL_FIELDS) {
      const parsed = parseVndInput(form[field.key]);
      if (parsed === null) {
        nextFieldErrors[field.key] = `Vui lòng nhập "${field.label}".`;
        continue;
      }
      if (Number.isNaN(parsed) || parsed < 0) {
        nextFieldErrors[field.key] = "Giá trị cần là số hợp lệ không âm.";
        continue;
      }
      values[field.key] = parsed;
    }

    if (Object.keys(nextFieldErrors).length > 0) {
      setFieldErrors(nextFieldErrors);
      setErrorMessage("Vui lòng hoàn chỉnh các chỉ số được đánh dấu.");
      const firstInvalid = ALL_FIELDS.find((f) => nextFieldErrors[f.key]);
      if (firstInvalid) {
        document.getElementById(`modal-cf-${firstInvalid.key}`)?.focus();
      }
      return;
    }

    setFieldErrors({});
    setSaving(true);
    try {
      const { data: profile, session: activeSession } =
        await executeWithTokenRefresh(session, (token) =>
          updateUserCashflow(token, values as PersonalCashflowPayload)
        );

      const nextSession: AuthSession = {
        ...activeSession,
        uid: profile.uid,
        account: profile.account,
      };
      setHasEdited(false);
      setUsingTrialSample(false);
      setConfirmDiscardOpen(false);
      setForm(toFormState(profile.account.PersonalCashflow));
      setSuccessMessage("Đã lưu hồ sơ dòng tiền vào tài khoản.");
      onSessionUpdate(nextSession, "Đã lưu hồ sơ dòng tiền cá nhân.");
    } catch (err) {
      if (err instanceof AuthApiError) {
        if (err.status === 401) {
          onSessionExpired();
          return;
        }
        setErrorMessage(err.message);
      } else {
        setErrorMessage("Chưa lưu được hồ sơ dòng tiền lúc này. Vui lòng thử lại.");
      }
    } finally {
      setSaving(false);
    }
  };

  const handleDeleteCashflow = async () => {
    setErrorMessage(null);
    setSuccessMessage(null);
    setDeleting(true);

    try {
      const { data: profile, session: activeSession } =
        await executeWithTokenRefresh(session, (token) =>
          deleteUserCashflow(token)
        );

      const nextSession: AuthSession = {
        ...activeSession,
        uid: profile.uid,
        account: profile.account,
      };
      setConfirmDelete(false);
      setHasEdited(false);
      setUsingTrialSample(false);
      setConfirmDiscardOpen(false);
      setForm(toFormState(null));
      setSuccessMessage("Đã xóa hồ sơ dòng tiền đã lưu.");
      onSessionUpdate(nextSession, "Đã xóa hồ sơ dòng tiền cá nhân.");
    } catch (err) {
      if (err instanceof AuthApiError) {
        if (err.status === 401) {
          onSessionExpired();
          return;
        }
        setErrorMessage(err.message);
      } else {
        setErrorMessage(
          "Không thể xóa hồ sơ dòng tiền lúc này. Bản đang lưu vẫn được giữ nguyên."
        );
      }
    } finally {
      setDeleting(false);
    }
  };

  const previewBadge = usingTrialSample
    ? { label: "Bản thử — chưa lưu", tone: "warning" as const }
    : hasEdited
      ? { label: "Theo số đang nhập", tone: "accent" as const }
      : hasSavedCashflow
        ? { label: "Đã lưu", tone: "neutral" as const }
        : { label: "Chưa lưu", tone: "neutral" as const };

  return (
    <WorkspaceDialog
      open
      onClose={requestClose}
      labelledBy="cashflow-modal-title"
      closeDisabled={saving || deleting}
      withThemeRoot
      panelClassName="wcf-dialog"
    >
      {/* Modal Header */}
      <div className="wcf-header">
        <div className="wcf-header-title-wrap">
          <div className="wcf-header-top-row">
            <h2 id="cashflow-modal-title" className="wcf-title">
              Hồ sơ dòng tiền cá nhân
            </h2>
            <StatusBadge
              tone={hasEdited ? "warning" : "neutral"}
              icon={<CloudCheck size={13} weight="regular" aria-hidden="true" />}
            >
              {syncing
                ? "Đang đồng bộ..."
                : usingTrialSample
                  ? "Bản thử — chưa lưu"
                  : hasEdited
                    ? "Có thay đổi chưa lưu"
                    : hasSavedCashflow
                      ? "Đã lưu"
                      : "Chưa có bản lưu"}
            </StatusBadge>
          </div>
          <p className="wcf-sub">
            {session.account.Name} ({session.account.Email}) · Đơn vị tính: VNĐ (₫)
          </p>
        </div>

        <div className="wcf-header-actions">
          <button
            type="button"
            className="ws-btn ws-btn-ghost ws-btn-sm"
            onClick={onLogout}
            disabled={saving || deleting}
          >
            <SignOut size={15} weight="regular" aria-hidden="true" />
            <span>Đăng xuất</span>
          </button>
          <button
            type="button"
            className="ws-btn-icon"
            aria-label="Đóng cửa sổ dòng tiền cá nhân"
            onClick={requestClose}
            disabled={saving || deleting}
          >
            <X size={19} weight="bold" aria-hidden="true" />
          </button>
        </div>
      </div>

      {/* Unsaved Changes Confirmation Strip */}
      {confirmDiscardOpen && (
        <div className="wcf-dirty-bar" role="alert">
          <span>
            Bạn đang có thay đổi chưa lưu trong hồ sơ dòng tiền.
          </span>
          <div style={{ display: "flex", gap: "8px" }}>
            <button
              type="button"
              className="ws-btn ws-btn-secondary ws-btn-sm"
              onClick={() => setConfirmDiscardOpen(false)}
            >
              Tiếp tục chỉnh sửa
            </button>
            <button
              type="button"
              className="ws-btn ws-btn-danger ws-btn-sm"
              onClick={onClose}
            >
              Bỏ thay đổi và đóng
            </button>
          </div>
        </div>
      )}

      {/* Two-Column Body: Form Left + Live Preview Right */}
      <div className="wcf-body">
        <div className="wcf-form-col">
          <div
            style={{
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              gap: "12px",
              flexWrap: "wrap",
            }}
          >
            <p className="ws-section-sub" style={{ margin: 0 }}>
              Nhập đủ 6 chỉ số để tính quỹ dự phòng 6 tháng, DTI và hạn mức đầu tư gợi ý.
            </p>
            <button
              type="button"
              className="ws-btn ws-btn-tertiary ws-btn-sm"
              onClick={handleFillSample}
              disabled={saving || deleting}
            >
              Dùng số liệu mẫu để thử
            </button>
          </div>

          {errorMessage && (
            <div className="ws-callout is-danger" role="alert">
              <WarningCircle size={18} weight="fill" aria-hidden="true" />
              <span>{errorMessage}</span>
            </div>
          )}

          {successMessage && (
            <div className="ws-callout is-positive" role="status">
              <CheckCircle size={18} weight="fill" aria-hidden="true" />
              <span>{successMessage}</span>
            </div>
          )}

          <form
            onSubmit={handleSubmit}
            noValidate
            style={{ display: "flex", flexDirection: "column", gap: "18px" }}
          >
            {FIELD_GROUPS.map((group) => (
              <div key={group.id} className="wcf-group">
                <h3 className="wcf-group-title">{group.title}</h3>
                <div className="wcf-group-fields">
                  {group.fields.map((field) => (
                    <div key={field.key} className="ws-field">
                      <label
                        htmlFor={`modal-cf-${field.key}`}
                        className="ws-label"
                      >
                        {field.label}
                      </label>
                      <div className="wcf-input-wrap">
                        <input
                          id={`modal-cf-${field.key}`}
                          name={field.key}
                          type="text"
                          inputMode="numeric"
                          autoComplete="off"
                          aria-invalid={Boolean(fieldErrors[field.key])}
                          aria-describedby={
                            fieldErrors[field.key]
                              ? `modal-cf-err-${field.key}`
                              : `modal-cf-hint-${field.key}`
                          }
                          className="ws-input"
                          placeholder={field.placeholder}
                          value={form[field.key]}
                          onChange={(e) => handleFieldChange(field.key, e)}
                          disabled={saving || deleting}
                        />
                        <span className="wcf-unit" aria-hidden="true">
                          ₫
                        </span>
                      </div>
                      {fieldErrors[field.key] ? (
                        <span
                          id={`modal-cf-err-${field.key}`}
                          className="ws-field-error"
                        >
                          {fieldErrors[field.key]}
                        </span>
                      ) : (
                        <span
                          id={`modal-cf-hint-${field.key}`}
                          className="ws-field-hint"
                        >
                          {field.hint}
                        </span>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            ))}

            <div className="wcf-actions-row">
              <div className="wcf-actions-left">
                <button
                  type="submit"
                  className="ws-btn ws-btn-primary"
                  disabled={saving || deleting}
                >
                  <FloppyDisk size={17} weight="regular" aria-hidden="true" />
                  <span>{saving ? "Đang lưu..." : "Lưu dòng tiền"}</span>
                </button>
              </div>

              <div className="wcf-actions-right">
                {hasSavedCashflow && !confirmDelete && (
                  <button
                    type="button"
                    className="ws-btn ws-btn-danger-outline ws-btn-sm"
                    onClick={() => setConfirmDelete(true)}
                    disabled={saving || deleting}
                  >
                    <Trash size={15} weight="regular" aria-hidden="true" />
                    <span>Xóa bản đã lưu</span>
                  </button>
                )}

                {hasSavedCashflow && confirmDelete && (
                  <>
                    <button
                      type="button"
                      className="ws-btn ws-btn-danger ws-btn-sm"
                      onClick={handleDeleteCashflow}
                      disabled={deleting}
                    >
                      {deleting ? "Đang xóa..." : "Xác nhận xóa"}
                    </button>
                    <button
                      type="button"
                      className="ws-btn ws-btn-secondary ws-btn-sm"
                      onClick={() => setConfirmDelete(false)}
                      disabled={deleting}
                    >
                      Hủy
                    </button>
                  </>
                )}
              </div>
            </div>
          </form>
        </div>

        {/* Live Calculation Summary Column */}
        <aside
          className="wcf-preview-col"
          aria-label="Tóm tắt sức chịu tải dòng tiền"
        >
          <div
            style={{
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              gap: "8px",
              flexWrap: "wrap",
            }}
          >
            <h3 className="ws-section-title">Tóm tắt sức chịu tải</h3>
            {(usingTrialSample || hasEdited) && (
              <StatusBadge tone={previewBadge.tone}>
                {previewBadge.label}
              </StatusBadge>
            )}
          </div>

          {parsedPreview ? (
            <>
              <div className="wcf-preview-hero">
                <span className="wcf-preview-hero-label">
                  Quỹ dự phòng sau đầu tư
                </span>
                <span className="wcf-preview-hero-value">
                  {formatDecimalVi(parsedPreview.emergencyRunwayMonths)} tháng
                </span>

                {parsedPreview.status === "within_reserve_limit" ? (
                  <span className="wcf-preview-status is-positive">
                    <CheckCircle size={15} weight="fill" aria-hidden="true" />
                    <span>Trong ngưỡng dự phòng 6 tháng</span>
                  </span>
                ) : parsedPreview.status === "insufficient_liquidity" ? (
                  <span className="wcf-preview-status is-danger">
                    <WarningOctagon size={15} weight="fill" aria-hidden="true" />
                    <span>Khoản đầu tư vượt thanh khoản sẵn có</span>
                  </span>
                ) : (
                  <span className="wcf-preview-status is-warning">
                    <WarningCircle size={15} weight="fill" aria-hidden="true" />
                    <span>Dưới mốc dự phòng tối thiểu 6 tháng</span>
                  </span>
                )}
              </div>

              <dl className="wcf-preview-dl">
                <div className="wcf-preview-row">
                  <dt>Đầu tư gợi ý tối đa (giữ 6 tháng)</dt>
                  <dd>{formatVnd(parsedPreview.suggestedMaxInvestment)}</dd>
                </div>
                <div className="wcf-preview-row">
                  <dt>Thặng dư hàng tháng</dt>
                  <dd
                    className={
                      parsedPreview.monthlySurplus >= 0 ? "" : "is-danger"
                    }
                  >
                    {formatVnd(parsedPreview.monthlySurplus)}
                  </dd>
                </div>
                <div className="wcf-preview-row">
                  <dt>Tỷ lệ trả nợ / thu nhập (DTI)</dt>
                  <dd
                    className={
                      parsedPreview.debtToIncomePct > 35 ? "is-warning" : ""
                    }
                  >
                    {formatDecimalVi(parsedPreview.debtToIncomePct)}%
                  </dd>
                </div>
                <div className="wcf-preview-row">
                  <dt>Thanh khoản còn lại sau đầu tư</dt>
                  <dd
                    className={
                      parsedPreview.remainingLiquidity >=
                      parsedPreview.requiredReserve
                        ? ""
                        : "is-warning"
                    }
                  >
                    {formatVnd(parsedPreview.remainingLiquidity)}
                  </dd>
                </div>
                <div className="wcf-preview-row">
                  <dt>Thặng dư khi thu nhập -20%, chi +10%</dt>
                  <dd
                    className={
                      parsedPreview.stressedMonthlySurplus >= 0
                        ? ""
                        : "is-danger"
                    }
                  >
                    {formatVnd(parsedPreview.stressedMonthlySurplus)}
                  </dd>
                </div>
              </dl>

              <div style={{ display: "flex", flexDirection: "column", gap: "6px" }}>
                <div
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    fontSize: "13px",
                  }}
                >
                  <span style={{ color: "var(--ws-muted)" }}>
                    Tỷ lệ thanh khoản giữ lại
                  </span>
                  <strong className="ws-num">
                    {Math.round(parsedPreview.remainingLiquidityPct)}%
                  </strong>
                </div>
                <div className="wcf-meter-track" aria-hidden="true">
                  <div
                    className={`wcf-meter-fill ${
                      parsedPreview.status === "within_reserve_limit"
                        ? ""
                        : parsedPreview.status === "insufficient_liquidity"
                          ? "is-danger"
                          : "is-warning"
                    }`}
                    style={{
                      width: `${Math.round(parsedPreview.remainingLiquidityPct)}%`,
                    }}
                  />
                </div>
              </div>
            </>
          ) : (
            <div className="ws-surface ws-surface-pad">
              <strong style={{ display: "block", fontSize: "14px", marginBottom: "6px" }}>
                Đã nhập {filledFieldCount} / {ALL_FIELDS.length} chỉ số
              </strong>
              <p className="ws-field-hint" style={{ margin: 0 }}>
                Nhập đủ 6 chỉ số (với thu nhập, thanh khoản và tổng chi thiết yếu
                + trả nợ lớn hơn 0) để hiển thị đánh giá sức chịu tải dòng tiền.
              </p>
            </div>
          )}

          <p className="ws-field-hint" style={{ margin: 0 }}>
            Cơ sở tính: quỹ dự phòng tối thiểu bằng 6 tháng (chi thiết yếu + trả
            nợ hàng tháng). Bản lưu chỉ cập nhật trên hệ thống sau khi bạn bấm
            “Lưu dòng tiền” và nhận xác nhận thành công.
          </p>
        </aside>
      </div>
    </WorkspaceDialog>
  );
}
