import { useEffect, useRef, useState, type FormEvent } from "react";
import {
  ArrowLeft,
  CaretDown,
  CaretUp,
  Eye,
  EyeSlash,
  WarningCircle,
} from "@phosphor-icons/react";
import {
  AuthApiError,
  loginAccount,
  registerAccount,
  type AuthSession,
  type PersonalCashflowPayload,
} from "../api/auth";
import mascotLogo from "../assets/mascot.png";
import "../styles/workspace-tokens.css";
import "../styles/workspace-components.css";
import "../styles/workspace-auth.css";

export type AuthMode = "login" | "register";

interface AuthViewProps {
  mode: AuthMode;
  returnLabel?: string;
  onModeChange: (mode: AuthMode) => void;
  onBack: () => void;
  onAuthenticated: (session: AuthSession, mode: AuthMode) => void;
}

interface CashflowFormState {
  income: string;
  essential_spending: string;
  non_essential: string;
  repay: string;
  liquidity: string;
  invest: string;
}

type FieldErrorMap = Partial<
  Record<"name" | "email" | "password" | "confirmPassword" | keyof CashflowFormState, string>
>;

const EMPTY_CASHFLOW: CashflowFormState = {
  income: "",
  essential_spending: "",
  non_essential: "",
  repay: "",
  liquidity: "",
  invest: "",
};

const CASHFLOW_FIELDS: Array<{
  key: keyof CashflowFormState;
  label: string;
  placeholder: string;
}> = [
  { key: "income", label: "Thu nhập tháng (₫)", placeholder: "25000000" },
  { key: "essential_spending", label: "Chi thiết yếu (₫)", placeholder: "10000000" },
  { key: "non_essential", label: "Chi linh hoạt (₫)", placeholder: "4500000" },
  { key: "repay", label: "Trả nợ hàng tháng (₫)", placeholder: "3500000" },
  { key: "liquidity", label: "Thanh khoản sẵn có (₫)", placeholder: "126000000" },
  { key: "invest", label: "Khoản dự định đầu tư (₫)", placeholder: "15000000" },
];

export function AuthView({
  mode,
  returnLabel = "Quay lại",
  onModeChange,
  onBack,
  onAuthenticated,
}: AuthViewProps) {
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [includeCashflow, setIncludeCashflow] = useState(false);
  const [cashflow, setCashflow] = useState<CashflowFormState>(EMPTY_CASHFLOW);
  const [submitting, setSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<FieldErrorMap>({});

  const nameRef = useRef<HTMLInputElement | null>(null);
  const emailRef = useRef<HTMLInputElement | null>(null);
  const passwordRef = useRef<HTMLInputElement | null>(null);
  const confirmRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    window.scrollTo({ top: 0, behavior: "auto" });
  }, []);

  const handleSwitchMode = (nextMode: AuthMode) => {
    if (nextMode === mode) return;
    setErrorMessage(null);
    setFieldErrors({});
    setPassword("");
    setConfirmPassword("");
    onModeChange(nextMode);
  };

  const clearFieldError = (key: keyof FieldErrorMap) => {
    setFieldErrors((prev) => {
      if (!prev[key]) return prev;
      const next = { ...prev };
      delete next[key];
      return next;
    });
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setErrorMessage(null);

    const nextErrors: FieldErrorMap = {};
    const trimmedEmail = email.trim();

    if (mode === "register" && !name.trim()) {
      nextErrors.name = "Vui lòng nhập họ và tên.";
    }

    if (!trimmedEmail || !trimmedEmail.includes("@")) {
      nextErrors.email = "Vui lòng nhập địa chỉ email hợp lệ.";
    }

    if (!password) {
      nextErrors.password = "Vui lòng nhập mật khẩu.";
    } else if (mode === "register" && password.length < 6) {
      nextErrors.password = "Mật khẩu cần có tối thiểu 6 ký tự.";
    }

    if (mode === "register" && password !== confirmPassword) {
      nextErrors.confirmPassword = "Mật khẩu xác nhận chưa khớp.";
    }

    let parsedCashflow: PersonalCashflowPayload | null = null;
    if (mode === "register" && includeCashflow) {
      const parsed: Partial<PersonalCashflowPayload> = {};
      for (const field of CASHFLOW_FIELDS) {
        const raw = cashflow[field.key].trim().replace(/[.,\s]/g, "");
        if (!raw) {
          nextErrors[field.key] = `Thiếu giá trị cho "${field.label}".`;
          continue;
        }
        const num = Number(raw);
        if (!Number.isFinite(num) || num < 0) {
          nextErrors[field.key] = "Giá trị cần là số hợp lệ không âm.";
          continue;
        }
        parsed[field.key] = num;
      }
      if (Object.keys(nextErrors).length === 0) {
        parsedCashflow = parsed as PersonalCashflowPayload;
      }
    }

    if (Object.keys(nextErrors).length > 0) {
      setFieldErrors(nextErrors);
      setErrorMessage("Vui lòng kiểm tra lại các trường được đánh dấu bên dưới.");

      // Focus the first invalid field for keyboard & screen reader accessibility
      if (nextErrors.name) {
        nameRef.current?.focus();
      } else if (nextErrors.email) {
        emailRef.current?.focus();
      } else if (nextErrors.password) {
        passwordRef.current?.focus();
      } else if (nextErrors.confirmPassword) {
        confirmRef.current?.focus();
      } else {
        const firstCfKey = CASHFLOW_FIELDS.find((f) => nextErrors[f.key])?.key;
        if (firstCfKey) {
          document.getElementById(`auth-cf-${firstCfKey}`)?.focus();
        }
      }
      return;
    }

    setFieldErrors({});
    setSubmitting(true);

    try {
      const session =
        mode === "login"
          ? await loginAccount({ email: trimmedEmail, password })
          : await registerAccount({
              name: name.trim(),
              email: trimmedEmail,
              password,
              personal_cashflow: parsedCashflow,
            });

      onAuthenticated(session, mode);
    } catch (err) {
      if (err instanceof AuthApiError) {
        setErrorMessage(err.message);
      } else {
        setErrorMessage("Đã xảy ra lỗi không mong muốn. Vui lòng thử lại.");
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="workspace-theme wauth-page">
      <header className="wauth-topbar">
        <button
          type="button"
          className="ws-btn ws-btn-ghost ws-btn-sm"
          onClick={onBack}
        >
          <ArrowLeft size={16} weight="bold" aria-hidden="true" />
          <span>{returnLabel}</span>
        </button>

        <button
          type="button"
          className="ws-brand-btn"
          onClick={onBack}
          aria-label="ScamShield"
        >
          <img
            src={mascotLogo}
            alt=""
            aria-hidden="true"
            className="ws-brand-logo"
          />
          <span className="ws-brand-wordmark">
            Scam<span>Shield</span>
          </span>
        </button>
      </header>

      <main id="main-content" className="wauth-main">
        <section className="wauth-card" aria-labelledby="auth-form-heading">
          <div className="wauth-tabs" role="tablist" aria-label="Chọn hình thức xác thực">
            <button
              type="button"
              role="tab"
              id="tab-login"
              aria-selected={mode === "login"}
              className={`wauth-tab ${mode === "login" ? "is-active" : ""}`}
              onClick={() => handleSwitchMode("login")}
            >
              Đăng nhập
            </button>
            <button
              type="button"
              role="tab"
              id="tab-register"
              aria-selected={mode === "register"}
              className={`wauth-tab ${mode === "register" ? "is-active" : ""}`}
              onClick={() => handleSwitchMode("register")}
            >
              Đăng ký
            </button>
          </div>

          <div className="wauth-head">
            <h1 id="auth-form-heading" className="wauth-title">
              {mode === "login" ? "Đăng nhập ScamShield" : "Tạo tài khoản ScamShield"}
            </h1>
            <p className="wauth-sub">
              {mode === "login"
                ? "Đăng nhập để mở lại hồ sơ đã lưu và đồng bộ dòng tiền cá nhân."
                : "Mở tài khoản để lưu lịch sử kiểm tra hợp đồng, thẩm định BĐS và phương án khởi nghiệp."}
            </p>
          </div>

          {errorMessage && (
            <div className="ws-callout is-danger" role="alert">
              <WarningCircle size={19} weight="fill" aria-hidden="true" />
              <span>{errorMessage}</span>
            </div>
          )}

          <form className="wauth-form" onSubmit={handleSubmit} noValidate>
            {mode === "register" && (
              <div className="ws-field">
                <label htmlFor="auth-name" className="ws-label">
                  Họ và tên
                </label>
                <input
                  ref={nameRef}
                  id="auth-name"
                  name="name"
                  type="text"
                  autoComplete="name"
                  required
                  aria-invalid={Boolean(fieldErrors.name)}
                  aria-describedby={fieldErrors.name ? "auth-name-err" : undefined}
                  className="ws-input"
                  placeholder="Nguyễn Văn A"
                  value={name}
                  onChange={(e) => {
                    setName(e.target.value);
                    clearFieldError("name");
                  }}
                />
                {fieldErrors.name && (
                  <span id="auth-name-err" className="ws-field-error">
                    {fieldErrors.name}
                  </span>
                )}
              </div>
            )}

            <div className="ws-field">
              <label htmlFor="auth-email" className="ws-label">
                Email
              </label>
              <input
                ref={emailRef}
                id="auth-email"
                name="email"
                type="email"
                autoComplete="email"
                required
                aria-invalid={Boolean(fieldErrors.email)}
                aria-describedby={fieldErrors.email ? "auth-email-err" : undefined}
                className="ws-input"
                placeholder="ban@example.com"
                value={email}
                onChange={(e) => {
                  setEmail(e.target.value);
                  clearFieldError("email");
                }}
              />
              {fieldErrors.email && (
                <span id="auth-email-err" className="ws-field-error">
                  {fieldErrors.email}
                </span>
              )}
            </div>

            <div className="ws-field">
              <label htmlFor="auth-password" className="ws-label">
                Mật khẩu
              </label>
              <div className="wauth-password-wrap">
                <input
                  ref={passwordRef}
                  id="auth-password"
                  name="password"
                  type={showPassword ? "text" : "password"}
                  autoComplete={
                    mode === "login" ? "current-password" : "new-password"
                  }
                  required
                  minLength={mode === "register" ? 6 : 1}
                  aria-invalid={Boolean(fieldErrors.password)}
                  aria-describedby={
                    fieldErrors.password ? "auth-password-err" : undefined
                  }
                  className="ws-input"
                  placeholder={
                    mode === "login" ? "Nhập mật khẩu" : "Tối thiểu 6 ký tự"
                  }
                  value={password}
                  onChange={(e) => {
                    setPassword(e.target.value);
                    clearFieldError("password");
                  }}
                />
                <button
                  type="button"
                  className="wauth-password-toggle"
                  aria-label={showPassword ? "Ẩn mật khẩu" : "Hiện mật khẩu"}
                  onClick={() => setShowPassword((prev) => !prev)}
                >
                  {showPassword ? (
                    <EyeSlash size={18} weight="regular" aria-hidden="true" />
                  ) : (
                    <Eye size={18} weight="regular" aria-hidden="true" />
                  )}
                </button>
              </div>
              {fieldErrors.password && (
                <span id="auth-password-err" className="ws-field-error">
                  {fieldErrors.password}
                </span>
              )}
            </div>

            {mode === "register" && (
              <>
                <div className="ws-field">
                  <label htmlFor="auth-confirm-password" className="ws-label">
                    Xác nhận mật khẩu
                  </label>
                  <input
                    ref={confirmRef}
                    id="auth-confirm-password"
                    name="confirmPassword"
                    type={showPassword ? "text" : "password"}
                    autoComplete="new-password"
                    required
                    aria-invalid={Boolean(fieldErrors.confirmPassword)}
                    aria-describedby={
                      fieldErrors.confirmPassword ? "auth-confirm-err" : undefined
                    }
                    className="ws-input"
                    placeholder="Nhập lại mật khẩu"
                    value={confirmPassword}
                    onChange={(e) => {
                      setConfirmPassword(e.target.value);
                      clearFieldError("confirmPassword");
                    }}
                  />
                  {fieldErrors.confirmPassword && (
                    <span id="auth-confirm-err" className="ws-field-error">
                      {fieldErrors.confirmPassword}
                    </span>
                  )}
                </div>

                <div className="wauth-cashflow-disclosure">
                  <button
                    type="button"
                    className="ws-disclosure-btn"
                    aria-expanded={includeCashflow}
                    onClick={() => setIncludeCashflow((prev) => !prev)}
                  >
                    <span>Nhập nhanh 6 chỉ số dòng tiền (không bắt buộc)</span>
                    {includeCashflow ? (
                      <CaretUp size={15} weight="bold" aria-hidden="true" />
                    ) : (
                      <CaretDown size={15} weight="bold" aria-hidden="true" />
                    )}
                  </button>

                  {includeCashflow && (
                    <div className="wauth-cashflow-grid">
                      {CASHFLOW_FIELDS.map((field) => (
                        <div key={field.key} className="ws-field">
                          <label
                            htmlFor={`auth-cf-${field.key}`}
                            className="ws-label"
                            style={{ fontSize: "13px" }}
                          >
                            {field.label}
                          </label>
                          <input
                            id={`auth-cf-${field.key}`}
                            type="text"
                            inputMode="numeric"
                            aria-invalid={Boolean(fieldErrors[field.key])}
                            className="ws-input ws-num"
                            placeholder={field.placeholder}
                            value={cashflow[field.key]}
                            onChange={(e) => {
                              setCashflow((prev) => ({
                                ...prev,
                                [field.key]: e.target.value,
                              }));
                              clearFieldError(field.key);
                            }}
                          />
                          {fieldErrors[field.key] && (
                            <span className="ws-field-error">
                              {fieldErrors[field.key]}
                            </span>
                          )}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </>
            )}

            <button
              type="submit"
              className="ws-btn ws-btn-primary ws-btn-full"
              disabled={submitting}
              style={{ marginTop: "4px" }}
            >
              {submitting
                ? mode === "login"
                  ? "Đang đăng nhập..."
                  : "Đang tạo tài khoản..."
                : mode === "login"
                  ? "Đăng nhập"
                  : "Tạo tài khoản"}
            </button>
          </form>
        </section>
      </main>
    </div>
  );
}
