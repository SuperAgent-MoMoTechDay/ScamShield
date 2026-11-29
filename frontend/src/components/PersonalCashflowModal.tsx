import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import {
  ArrowLeft,
  ArrowRight,
  Check,
  CheckCircle,
  CloudCheck,
  FloppyDisk,
  SignOut,
  Sparkle,
  Trash,
  Wallet,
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
  getUserInitials,
  parseVndInput,
} from "../utils/cashflow";

interface PersonalCashflowModalProps {
  session: AuthSession;
  onClose: () => void;
  onSessionUpdate: (nextSession: AuthSession, notice?: string) => void;
  onSessionExpired: () => void;
  onLogout: () => void;
}

type CashflowFieldKey = keyof PersonalCashflowPayload;

type CashflowFormState = Record<CashflowFieldKey, string>;

interface CashflowFieldConfig {
  key: CashflowFieldKey;
  label: string;
  hint: string;
  placeholder: string;
}

const CASHFLOW_FIELD_CONFIG: CashflowFieldConfig[] = [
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
  {
    key: "non_essential",
    label: "Chi không thiết yếu / tháng",
    hint: "Giải trí, mua sắm, du lịch, ăn ngoài",
    placeholder: "4.500.000",
  },
  {
    key: "repay",
    label: "Trả nợ hàng tháng",
    hint: "Trả góp, vay ngân hàng, nghĩa vụ nợ định kỳ",
    placeholder: "3.500.000",
  },
  {
    key: "liquidity",
    label: "Thanh khoản sẵn có",
    hint: "Tiền mặt, tài khoản ngân hàng, sổ tiết kiệm dễ rút",
    placeholder: "126.000.000",
  },
  {
    key: "invest",
    label: "Khoản dự định đầu tư",
    hint: "Số tiền dự kiến đặt cọc hoặc xuống tiền",
    placeholder: "15.000.000",
  },
];

const FIELD_BY_KEY: Record<CashflowFieldKey, CashflowFieldConfig> =
  CASHFLOW_FIELD_CONFIG.reduce(
    (acc, field) => {
      acc[field.key] = field;
      return acc;
    },
    {} as Record<CashflowFieldKey, CashflowFieldConfig>
  );

interface OnboardingStepConfig {
  id: string;
  shortLabel: string;
  title: string;
  subtitle: string;
  fields: [CashflowFieldKey, CashflowFieldKey];
}

const ONBOARDING_STEPS: OnboardingStepConfig[] = [
  {
    id: "income-essential",
    shortLabel: "Thu nhập & Thiết yếu",
    title: "Thu nhập và chi tiêu thiết yếu",
    subtitle:
      "Xác định nguồn tiền vào đều đặn và mức chi phí sinh hoạt tối thiểu mỗi tháng.",
    fields: ["income", "essential_spending"],
  },
  {
    id: "discretionary-debt",
    shortLabel: "Chi linh hoạt & Trả nợ",
    title: "Chi không thiết yếu và nghĩa vụ nợ",
    subtitle:
      "Hoàn thiện bức tranh dòng tiền ra hàng tháng để đo thặng dư thực tế và tỷ lệ nợ (DTI).",
    fields: ["non_essential", "repay"],
  },
  {
    id: "liquidity-invest",
    shortLabel: "Thanh khoản & Đầu tư",
    title: "Thanh khoản sẵn có và khoản dự định đầu tư",
    subtitle:
      "Kiểm tra sức chịu tải quỹ dự phòng 6 tháng trước khi cam kết xuống tiền.",
    fields: ["liquidity", "invest"],
  },
];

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

function validateFields(
  form: CashflowFormState,
  keys: CashflowFieldKey[]
): { error: string | null; values: Partial<PersonalCashflowPayload> } {
  const values: Partial<PersonalCashflowPayload> = {};
  for (const key of keys) {
    const field = FIELD_BY_KEY[key];
    const parsed = parseVndInput(form[key]);
    if (parsed === null) {
      return { error: `Vui lòng nhập "${field.label}".`, values };
    }
    if (Number.isNaN(parsed) || parsed < 0) {
      return {
        error: `"${field.label}" phải là số hợp lệ không âm.`,
        values,
      };
    }
    values[key] = parsed;
  }
  return { error: null, values };
}

function isStepComplete(
  form: CashflowFormState,
  step: OnboardingStepConfig
): boolean {
  return step.fields.every((key) => {
    const parsed = parseVndInput(form[key]);
    return parsed !== null && !Number.isNaN(parsed) && parsed >= 0;
  });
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
  const [currentStep, setCurrentStep] = useState(0);
  const [hasEdited, setHasEdited] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [saving, setSaving] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);

  const closeBtnRef = useRef<HTMLButtonElement | null>(null);
  const firstStepInputRef = useRef<HTMLInputElement | null>(null);
  const didMountStepFocusRef = useRef(false);
  const hasEditedRef = useRef(false);
  hasEditedRef.current = hasEdited;

  const hasSavedCashflow = Boolean(session.account.PersonalCashflow);
  const isOnboardingMode = !hasSavedCashflow;
  const activeStep = ONBOARDING_STEPS[currentStep] ?? ONBOARDING_STEPS[0];
  const isLastStep = currentStep === ONBOARDING_STEPS.length - 1;

  useEffect(() => {
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    closeBtnRef.current?.focus();

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !saving && !deleting) {
        onClose();
      }
    };

    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.body.style.overflow = prevOverflow;
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [onClose, saving, deleting]);

  // Focus first field of the new step when navigating inside multi-step onboarding
  useEffect(() => {
    if (!isOnboardingMode) return;
    if (!didMountStepFocusRef.current) {
      didMountStepFocusRef.current = true;
      return;
    }
    firstStepInputRef.current?.focus();
  }, [currentStep, isOnboardingMode]);

  // Quietly sync latest PersonalCashflow from Firebase when modal opens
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
    // Sync once when the modal mounts
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const parsedPreview = useMemo(() => {
    const values: Partial<PersonalCashflowPayload> = {};
    for (const field of CASHFLOW_FIELD_CONFIG) {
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
      CASHFLOW_FIELD_CONFIG.filter((field) => {
        const parsed = parseVndInput(form[field.key]);
        return parsed !== null && !Number.isNaN(parsed) && parsed >= 0;
      }).length,
    [form]
  );

  const handleFieldChange = (key: CashflowFieldKey, rawValue: string) => {
    setHasEdited(true);
    setErrorMessage(null);
    setSuccessMessage(null);
    setConfirmDelete(false);
    setForm((prev) => ({
      ...prev,
      [key]: formatRawDigits(rawValue),
    }));
  };

  const handleFillSample = () => {
    setHasEdited(true);
    setErrorMessage(null);
    setSuccessMessage(null);
    setConfirmDelete(false);
    setForm(toFormState(SAMPLE_CASHFLOW));
    if (isOnboardingMode) {
      setCurrentStep(ONBOARDING_STEPS.length - 1);
    }
  };

  const handlePrevStep = () => {
    setErrorMessage(null);
    setSuccessMessage(null);
    setCurrentStep((prev) => Math.max(0, prev - 1));
  };

  const handleNextStep = () => {
    setErrorMessage(null);
    setSuccessMessage(null);
    const { error } = validateFields(form, activeStep.fields);
    if (error) {
      setErrorMessage(error);
      return;
    }
    setCurrentStep((prev) => Math.min(ONBOARDING_STEPS.length - 1, prev + 1));
  };

  const handleSelectStep = (targetIndex: number) => {
    if (saving || deleting || targetIndex === currentStep) return;
    setErrorMessage(null);
    setSuccessMessage(null);

    if (targetIndex < currentStep) {
      setCurrentStep(targetIndex);
      return;
    }

    // Validate all intermediate steps before jumping forward
    for (let idx = 0; idx < targetIndex; idx += 1) {
      const { error } = validateFields(form, ONBOARDING_STEPS[idx].fields);
      if (error) {
        setCurrentStep(idx);
        setErrorMessage(error);
        return;
      }
    }
    setCurrentStep(targetIndex);
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();

    if (isOnboardingMode && !isLastStep) {
      handleNextStep();
      return;
    }

    setErrorMessage(null);
    setSuccessMessage(null);

    const allKeys = CASHFLOW_FIELD_CONFIG.map((field) => field.key);
    const { error, values } = validateFields(form, allKeys);
    if (error) {
      if (isOnboardingMode) {
        const invalidStepIdx = ONBOARDING_STEPS.findIndex(
          (step) => validateFields(form, step.fields).error !== null
        );
        if (invalidStepIdx !== -1) {
          setCurrentStep(invalidStepIdx);
        }
      }
      setErrorMessage(error);
      return;
    }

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
      setForm(toFormState(profile.account.PersonalCashflow));
      setSuccessMessage("Đã lưu thông tin tài chính cá nhân lên hệ thống.");
      onSessionUpdate(
        nextSession,
        "Đã cập nhật thông tin tài chính cá nhân lên hệ thống."
      );
    } catch (err) {
      if (err instanceof AuthApiError) {
        if (err.status === 401) {
          onSessionExpired();
          return;
        }
        setErrorMessage(err.message);
      } else {
        setErrorMessage(
          "Không thể lưu thông tin tài chính lúc này. Vui lòng thử lại."
        );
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
      setCurrentStep(0);
      setForm(toFormState(null));
      setSuccessMessage("Đã xóa hồ sơ dòng tiền cá nhân khỏi hệ thống.");
      onSessionUpdate(
        nextSession,
        "Đã xóa hồ sơ dòng tiền cá nhân của bạn."
      );
    } catch (err) {
      if (err instanceof AuthApiError) {
        if (err.status === 401) {
          onSessionExpired();
          return;
        }
        setErrorMessage(err.message);
      } else {
        setErrorMessage("Không thể xóa hồ sơ dòng tiền. Vui lòng thử lại.");
      }
    } finally {
      setDeleting(false);
    }
  };

  const initials = getUserInitials(session.account.Name);
  const visibleFields: CashflowFieldConfig[] = isOnboardingMode
    ? activeStep.fields.map((key) => FIELD_BY_KEY[key])
    : CASHFLOW_FIELD_CONFIG;

  return (
    <div
      className="cashflow-modal-backdrop"
      role="presentation"
      onClick={(e) => {
        if (e.target === e.currentTarget && !saving && !deleting) {
          onClose();
        }
      }}
    >
      <div
        className="cashflow-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="cashflow-modal-title"
      >
        <div className="cashflow-modal-header">
          <div className="cashflow-modal-user">
            <span className="user-avatar user-avatar-lg" aria-hidden="true">
              {initials}
            </span>
            <div className="cashflow-modal-user-meta">
              <div className="cashflow-modal-user-row">
                <strong className="cashflow-modal-user-name">
                  {session.account.Name}
                </strong>
                <span
                  className={`cashflow-sync-badge ${
                    hasSavedCashflow ? "is-saved" : "is-empty"
                  }`}
                >
                  <CloudCheck size={14} weight="bold" aria-hidden="true" />
                  <span>
                    {syncing
                      ? "Đang đồng bộ..."
                      : hasSavedCashflow
                        ? "Đã lưu trên hệ thống"
                        : "Chưa lưu dòng tiền"}
                  </span>
                </span>
              </div>
              <span className="cashflow-modal-user-email">
                {session.account.Email}
              </span>
            </div>
          </div>

          <div className="cashflow-modal-header-actions">
            <button
              type="button"
              className="cashflow-logout-btn"
              onClick={onLogout}
              disabled={saving || deleting}
            >
              <SignOut size={16} weight="bold" aria-hidden="true" />
              <span>Đăng xuất</span>
            </button>
            <button
              ref={closeBtnRef}
              type="button"
              className="cashflow-close-btn"
              aria-label="Đóng cửa sổ tài chính cá nhân"
              onClick={onClose}
              disabled={saving || deleting}
            >
              <X size={20} weight="bold" aria-hidden="true" />
            </button>
          </div>
        </div>

        <div className="cashflow-modal-body">
          <div className="cashflow-form-col">
            <div className="cashflow-form-head">
              <div>
                <div className="cashflow-kicker">
                  <Wallet size={15} weight="fill" aria-hidden="true" />
                  <span>Personal Cashflow</span>
                </div>
                <h2 id="cashflow-modal-title" className="cashflow-modal-title">
                  {isOnboardingMode
                    ? "Thiết lập hồ sơ dòng tiền"
                    : "Thông tin tài chính cá nhân"}
                </h2>
                <p className="cashflow-modal-sub">
                  {isOnboardingMode
                    ? "Hoàn thành nhanh trong 3 bước (VNĐ) để đo sức chịu tải dòng tiền và lưu vào tài khoản."
                    : "Chỉnh sửa nhanh 6 chỉ số dòng tiền (VNĐ) đã lưu trên hệ thống."}
                </p>
              </div>
              <button
                type="button"
                className="cashflow-sample-btn"
                onClick={handleFillSample}
                disabled={saving || deleting}
              >
                <Sparkle size={15} weight="fill" aria-hidden="true" />
                <span>Điền mẫu</span>
              </button>
            </div>

            {isOnboardingMode && (
              <nav
                className="cashflow-stepper"
                aria-label="Tiến trình thiết lập hồ sơ tài chính"
              >
                <ol className="cashflow-stepper-list">
                  {ONBOARDING_STEPS.map((step, index) => {
                    const isActive = index === currentStep;
                    const isCompleted =
                      index < currentStep ||
                      (!isActive && isStepComplete(form, step));
                    return (
                      <li
                        key={step.id}
                        className={`cashflow-step-item ${
                          isActive
                            ? "is-active"
                            : isCompleted
                              ? "is-completed"
                              : ""
                        }`}
                      >
                        <button
                          type="button"
                          className="cashflow-step-trigger"
                          aria-current={isActive ? "step" : undefined}
                          onClick={() => handleSelectStep(index)}
                          disabled={saving || deleting}
                        >
                          <span className="cashflow-step-bar" aria-hidden="true" />
                          <span className="cashflow-step-meta">
                            <span className="cashflow-step-num" aria-hidden="true">
                              {isCompleted && !isActive ? (
                                <Check size={11} weight="bold" />
                              ) : (
                                index + 1
                              )}
                            </span>
                            <span className="cashflow-step-label">
                              {step.shortLabel}
                            </span>
                          </span>
                        </button>
                      </li>
                    );
                  })}
                </ol>
              </nav>
            )}

            {errorMessage && (
              <div className="auth-alert" role="alert">
                <WarningCircle size={19} weight="fill" aria-hidden="true" />
                <span>{errorMessage}</span>
              </div>
            )}

            {successMessage && (
              <div className="cashflow-success-alert" role="status">
                <CheckCircle size={19} weight="fill" aria-hidden="true" />
                <span>{successMessage}</span>
              </div>
            )}

            <form
              className="cashflow-modal-form"
              onSubmit={handleSubmit}
              noValidate
            >
              {isOnboardingMode && (
                <div className="cashflow-step-header">
                  <span className="cashflow-step-counter">
                    Bước {currentStep + 1} / {ONBOARDING_STEPS.length}
                  </span>
                  <h3 className="cashflow-step-title">{activeStep.title}</h3>
                  <p className="cashflow-step-sub">{activeStep.subtitle}</p>
                </div>
              )}

              <div
                key={isOnboardingMode ? activeStep.id : "quick-edit"}
                className={
                  isOnboardingMode
                    ? "cashflow-step-fields scenario-transition"
                    : "cashflow-fields-grid"
                }
              >
                {visibleFields.map((field, index) => (
                  <div key={field.key} className="cashflow-field">
                    <label
                      htmlFor={`modal-cf-${field.key}`}
                      className="cashflow-field-label"
                    >
                      {field.label}
                    </label>
                    <div className="cashflow-input-wrap">
                      <input
                        ref={
                          isOnboardingMode && index === 0
                            ? firstStepInputRef
                            : undefined
                        }
                        id={`modal-cf-${field.key}`}
                        name={field.key}
                        type="text"
                        inputMode="numeric"
                        autoComplete="off"
                        className="auth-input cashflow-input"
                        placeholder={field.placeholder}
                        value={form[field.key]}
                        onChange={(e) =>
                          handleFieldChange(field.key, e.target.value)
                        }
                        disabled={saving || deleting}
                      />
                      <span className="cashflow-currency-tag" aria-hidden="true">
                        ₫
                      </span>
                    </div>
                    <span className="cashflow-field-hint">{field.hint}</span>
                  </div>
                ))}
              </div>

              {isOnboardingMode ? (
                <div className="cashflow-step-actions">
                  {currentStep > 0 && (
                    <button
                      type="button"
                      className="btn btn-secondary cashflow-back-btn"
                      onClick={handlePrevStep}
                      disabled={saving || deleting}
                    >
                      <ArrowLeft size={16} weight="bold" aria-hidden="true" />
                      <span>Quay lại</span>
                    </button>
                  )}

                  {!isLastStep ? (
                    <button
                      type="button"
                      className="btn btn-primary cashflow-next-btn"
                      onClick={handleNextStep}
                      disabled={saving || deleting}
                    >
                      <span>Tiếp tục</span>
                      <ArrowRight size={16} weight="bold" aria-hidden="true" />
                    </button>
                  ) : (
                    <button
                      type="submit"
                      className="btn btn-primary cashflow-save-btn"
                      disabled={saving || deleting}
                    >
                      <FloppyDisk size={18} weight="bold" aria-hidden="true" />
                      <span>
                        {saving
                          ? "Đang lưu lên hệ thống..."
                          : "Lưu thông tin tài chính"}
                      </span>
                    </button>
                  )}
                </div>
              ) : (
                <div className="cashflow-form-actions">
                  <button
                    type="submit"
                    className="btn btn-primary cashflow-save-btn"
                    disabled={saving || deleting}
                  >
                    <FloppyDisk size={18} weight="bold" aria-hidden="true" />
                    <span>
                      {saving
                        ? "Đang lưu lên hệ thống..."
                        : "Lưu thông tin tài chính"}
                    </span>
                  </button>

                  {hasSavedCashflow && !confirmDelete && (
                    <button
                      type="button"
                      className="btn btn-secondary cashflow-delete-trigger"
                      onClick={() => setConfirmDelete(true)}
                      disabled={saving || deleting}
                    >
                      <Trash size={17} weight="bold" aria-hidden="true" />
                      <span>Xóa hồ sơ</span>
                    </button>
                  )}

                  {hasSavedCashflow && confirmDelete && (
                    <div className="cashflow-delete-confirm">
                      <button
                        type="button"
                        className="btn cashflow-delete-confirm-btn"
                        onClick={handleDeleteCashflow}
                        disabled={deleting}
                      >
                        {deleting ? "Đang xóa..." : "Xác nhận xóa"}
                      </button>
                      <button
                        type="button"
                        className="btn btn-secondary btn-sm"
                        onClick={() => setConfirmDelete(false)}
                        disabled={deleting}
                      >
                        Hủy
                      </button>
                    </div>
                  )}
                </div>
              )}
            </form>
          </div>

          <aside
            className="cashflow-preview-col"
            aria-label="Xem trước phân tích dòng tiền"
          >
            <h3 className="cashflow-preview-title">
              Ước tính sức chịu tải dòng tiền
            </h3>

            {parsedPreview ? (
              <>
                <div
                  className={`cashflow-preview-status ${
                    parsedPreview.status === "within_reserve_limit"
                      ? "is-safe"
                      : "is-caution"
                  }`}
                >
                  {parsedPreview.status === "within_reserve_limit" ? (
                    <CheckCircle size={18} weight="fill" aria-hidden="true" />
                  ) : (
                    <WarningOctagon size={18} weight="fill" aria-hidden="true" />
                  )}
                  <span>
                    {parsedPreview.status === "within_reserve_limit"
                      ? "Trong ngưỡng dự phòng an toàn"
                      : parsedPreview.status === "insufficient_liquidity"
                        ? "Khoản đầu tư vượt thanh khoản sẵn có"
                        : "Dưới mốc dự phòng tối thiểu 6 tháng"}
                  </span>
                </div>

                <dl className="cashflow-preview-metrics">
                  <div className="cashflow-preview-row">
                    <dt>Thặng dư hàng tháng</dt>
                    <dd
                      className={
                        parsedPreview.monthlySurplus >= 0
                          ? "is-positive"
                          : "is-warn"
                      }
                    >
                      {formatVnd(parsedPreview.monthlySurplus)}
                    </dd>
                  </div>
                  <div className="cashflow-preview-row">
                    <dt>Tỷ lệ trả nợ / thu nhập (DTI)</dt>
                    <dd>
                      {parsedPreview.debtToIncomePct
                        .toFixed(1)
                        .replace(".", ",")}
                      %
                    </dd>
                  </div>
                  <div className="cashflow-preview-row">
                    <dt>Thanh khoản còn lại</dt>
                    <dd
                      className={
                        parsedPreview.remainingLiquidity >=
                        parsedPreview.requiredReserve
                          ? "is-positive"
                          : "is-warn"
                      }
                    >
                      {formatVnd(parsedPreview.remainingLiquidity)}
                    </dd>
                  </div>
                  <div className="cashflow-preview-row">
                    <dt>Quỹ dự phòng sau đầu tư</dt>
                    <dd
                      className={
                        parsedPreview.emergencyRunwayMonths >= 6
                          ? "is-positive"
                          : "is-warn"
                      }
                    >
                      {parsedPreview.emergencyRunwayMonths
                        .toFixed(1)
                        .replace(".", ",")}{" "}
                      tháng
                    </dd>
                  </div>
                  <div className="cashflow-preview-row">
                    <dt>Đầu tư gợi ý tối đa (giữ 6 tháng)</dt>
                    <dd>{formatVnd(parsedPreview.suggestedMaxInvestment)}</dd>
                  </div>
                </dl>

                <div className="cashflow-preview-meter">
                  <div className="cashflow-preview-meter-label">
                    <span>Thanh khoản giữ lại</span>
                    <strong>
                      {Math.round(parsedPreview.remainingLiquidityPct)}%
                    </strong>
                  </div>
                  <div className="budget-meter-track">
                    <div
                      className={`budget-meter-fill ${
                        parsedPreview.status === "within_reserve_limit"
                          ? "is-safe"
                          : "is-caution"
                      }`}
                      style={{
                        width: `${Math.round(parsedPreview.remainingLiquidityPct)}%`,
                      }}
                    />
                  </div>
                </div>
              </>
            ) : (
              <div className="cashflow-preview-pending">
                <div className="cashflow-preview-empty">
                  <div className="cashflow-preview-progress">
                    <span>Tiến độ dữ liệu</span>
                    <strong>
                      {filledFieldCount} / {CASHFLOW_FIELD_CONFIG.length} chỉ số
                    </strong>
                  </div>
                  <p>
                    Hoàn tất đủ 6 chỉ số (với thu nhập, thanh khoản và chi thiết
                    yếu + trả nợ lớn hơn 0) để hiển thị kết luận đánh giá sức
                    chịu tải và hạn mức đầu tư gợi ý.
                  </p>
                </div>

                <ul
                  className="cashflow-preview-checklist"
                  aria-label="Trạng thái dữ liệu đã nhập"
                >
                  {ONBOARDING_STEPS.map((step, index) => {
                    const done = isStepComplete(form, step);
                    const isCurrent = isOnboardingMode && index === currentStep;
                    return (
                      <li
                        key={step.id}
                        className={`cashflow-checklist-item ${
                          done ? "is-done" : isCurrent ? "is-current" : ""
                        }`}
                      >
                        <span
                          className="cashflow-checklist-dot"
                          aria-hidden="true"
                        >
                          {done ? <Check size={12} weight="bold" /> : index + 1}
                        </span>
                        <div className="cashflow-checklist-copy">
                          <strong>{step.shortLabel}</strong>
                          <span>
                            {done
                              ? step.fields
                                  .map((k) => {
                                    const val = parseVndInput(form[k]);
                                    return val !== null ? formatVnd(val) : "—";
                                  })
                                  .join(" · ")
                              : isCurrent
                                ? "Đang nhập"
                                : "Chưa nhập"}
                          </span>
                        </div>
                      </li>
                    );
                  })}
                </ul>
              </div>
            )}

            <p className="cashflow-preview-footnote">
              Dữ liệu được lưu riêng theo tài khoản của bạn trên hệ thống và tự
              động áp dụng khi kiểm tra độ phù hợp đầu tư.
            </p>
          </aside>
        </div>
      </div>
    </div>
  );
}
