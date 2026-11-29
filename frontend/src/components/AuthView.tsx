import { useEffect, useState, type FormEvent } from "react";
import {
  ArrowLeft,
  CaretDown,
  CheckCircle,
  Eye,
  EyeSlash,
  ShieldCheck,
  WarningCircle,
} from "@phosphor-icons/react";
import {
  AuthApiError,
  loginAccount,
  registerAccount,
  type AuthSession,
  type PersonalCashflowPayload,
} from "../api/auth";

export type AuthMode = "login" | "register";

interface AuthViewProps {
  mode: AuthMode;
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
  {
    key: "essential_spending",
    label: "Chi thiết yếu (₫)",
    placeholder: "10000000",
  },
  {
    key: "non_essential",
    label: "Chi không thiết yếu (₫)",
    placeholder: "4500000",
  },
  { key: "repay", label: "Trả nợ hàng tháng (₫)", placeholder: "3500000" },
  {
    key: "liquidity",
    label: "Thanh khoản sẵn có (₫)",
    placeholder: "126000000",
  },
  {
    key: "invest",
    label: "Khoản dự định đầu tư (₫)",
    placeholder: "15000000",
  },
];

export function AuthView({
  mode,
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

  useEffect(() => {
    window.scrollTo({ top: 0, behavior: "auto" });
  }, []);

  const handleSwitchMode = (nextMode: AuthMode) => {
    if (nextMode === mode) return;
    setErrorMessage(null);
    setPassword("");
    setConfirmPassword("");
    onModeChange(nextMode);
  };

  const parseCashflow = (): PersonalCashflowPayload | null => {
    if (!includeCashflow) return null;

    const parsed: Partial<PersonalCashflowPayload> = {};
    for (const field of CASHFLOW_FIELDS) {
      const raw = cashflow[field.key].trim().replace(/[.,\s]/g, "");
      if (!raw) {
        throw new Error(
          `Vui lòng điền đủ 6 chỉ số dòng tiền (đang thiếu "${field.label}") hoặc tắt phần thiết lập nhanh.`
        );
      }
      const num = Number(raw);
      if (!Number.isFinite(num) || num < 0) {
        throw new Error(`Giá trị "${field.label}" phải là số hợp lệ không âm.`);
      }
      parsed[field.key] = num;
    }

    return parsed as PersonalCashflowPayload;
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setErrorMessage(null);

    const trimmedEmail = email.trim();
    if (!trimmedEmail || !trimmedEmail.includes("@")) {
      setErrorMessage("Vui lòng nhập địa chỉ email hợp lệ.");
      return;
    }

    if (!password) {
      setErrorMessage("Vui lòng nhập mật khẩu.");
      return;
    }

    if (mode === "register") {
      if (!name.trim()) {
        setErrorMessage("Vui lòng nhập họ và tên.");
        return;
      }
      if (password.length < 6) {
        setErrorMessage("Mật khẩu cần có tối thiểu 6 ký tự.");
        return;
      }
      if (password !== confirmPassword) {
        setErrorMessage("Mật khẩu xác nhận chưa khớp.");
        return;
      }
    }

    let parsedCashflow: PersonalCashflowPayload | null = null;
    if (mode === "register") {
      try {
        parsedCashflow = parseCashflow();
      } catch (err) {
        setErrorMessage(
          err instanceof Error ? err.message : "Dữ liệu dòng tiền chưa hợp lệ."
        );
        return;
      }
    }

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
    <div className="auth-page">
      <div className="auth-contours" aria-hidden="true">
        <span className="auth-contour auth-contour-1" />
        <span className="auth-contour auth-contour-2" />
        <span className="auth-contour auth-contour-3" />
      </div>

      <div className="container auth-shell">
        <div className="auth-topbar">
          <button
            type="button"
            className="auth-back-btn"
            onClick={onBack}
          >
            <ArrowLeft size={18} weight="bold" aria-hidden="true" />
            <span>Quay lại trang chủ</span>
          </button>

          <button
            type="button"
            className="wordmark auth-wordmark-btn"
            onClick={onBack}
            aria-label="ScamShield trang chủ"
          >
            <span className="wordmark-text">
              Scam<span className="wordmark-accent">Shield</span>
            </span>
          </button>
        </div>

        <main id="main-content" className="auth-card">
          <aside className="auth-brand-pane" aria-label="Giới thiệu tài khoản ScamShield">
            <div className="auth-brand-badge">
              <ShieldCheck size={16} weight="fill" aria-hidden="true" />
              <span>Tài khoản cá nhân ScamShield</span>
            </div>

            <h1 className="auth-brand-title">
              {mode === "login" ? (
                <>
                  Đầu tư có cơ sở.
                  <br />
                  <span className="auth-brand-accent">
                    Tài chính có phòng vệ.
                  </span>
                </>
              ) : (
                <>
                  Cá nhân hóa đầu tư.
                  <br />
                  <span className="auth-brand-accent">
                    Chủ động quản trị rủi ro.
                  </span>
                </>
              )}
            </h1>

            <p className="auth-brand-lead">
              Đồng bộ hồ sơ dòng tiền cá nhân theo tài khoản riêng để kết nối
              phân tích đầu tư vàng, cổ phiếu, bất động sản và kiểm soát ngưỡng
              an toàn tài chính.
            </p>

            <ul className="auth-highlights">
              <li>
                <CheckCircle size={18} weight="fill" aria-hidden="true" />
                <span>
                  Xác thực riêng qua Firebase Auth, mật khẩu không lưu vào hồ sơ
                  tài khoản.
                </span>
              </li>
              <li>
                <CheckCircle size={18} weight="fill" aria-hidden="true" />
                <span>
                  Mỗi người dùng chỉ truy cập và cập nhật dữ liệu dòng tiền của
                  chính mình.
                </span>
              </li>
              <li>
                <CheckCircle size={18} weight="fill" aria-hidden="true" />
                <span>
                  Có thể đăng ký nhanh trước và bổ sung 6 chỉ số dòng tiền sau.
                </span>
              </li>
            </ul>
          </aside>

          <section
            className="auth-form-pane"
            aria-labelledby="auth-form-heading"
          >
            <div className="auth-tabs" role="tablist" aria-label="Chọn hình thức xác thực">
              <button
                type="button"
                role="tab"
                id="tab-login"
                aria-selected={mode === "login"}
                className={`auth-tab ${mode === "login" ? "is-active" : ""}`}
                onClick={() => handleSwitchMode("login")}
              >
                Đăng nhập
              </button>
              <button
                type="button"
                role="tab"
                id="tab-register"
                aria-selected={mode === "register"}
                className={`auth-tab ${mode === "register" ? "is-active" : ""}`}
                onClick={() => handleSwitchMode("register")}
              >
                Đăng ký
              </button>
            </div>

            <div className="auth-form-head">
              <h2 id="auth-form-heading" className="auth-form-title">
                {mode === "login"
                  ? "Đăng nhập tài khoản"
                  : "Tạo tài khoản mới"}
              </h2>
              <p className="auth-form-sub">
                {mode === "login"
                  ? "Nhập email và mật khẩu đã đăng ký với ScamShield."
                  : "Điền thông tin cơ bản để mở hồ sơ cá nhân trên ScamShield."}
              </p>
            </div>

            {errorMessage && (
              <div className="auth-alert" role="alert">
                <WarningCircle size={20} weight="fill" aria-hidden="true" />
                <span>{errorMessage}</span>
              </div>
            )}

            <form className="auth-form" onSubmit={handleSubmit} noValidate>
              {mode === "register" && (
                <div className="auth-field">
                  <label htmlFor="auth-name" className="auth-label">
                    Họ và tên
                  </label>
                  <input
                    id="auth-name"
                    name="name"
                    type="text"
                    autoComplete="name"
                    required
                    className="auth-input"
                    placeholder="Nguyễn Văn A"
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    disabled={submitting}
                  />
                </div>
              )}

              <div className="auth-field">
                <label htmlFor="auth-email" className="auth-label">
                  Email
                </label>
                <input
                  id="auth-email"
                  name="email"
                  type="email"
                  autoComplete="email"
                  required
                  className="auth-input"
                  placeholder="ban@example.com"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  disabled={submitting}
                />
              </div>

              <div className="auth-field">
                <label htmlFor="auth-password" className="auth-label">
                  Mật khẩu
                </label>
                <div className="auth-password-wrap">
                  <input
                    id="auth-password"
                    name="password"
                    type={showPassword ? "text" : "password"}
                    autoComplete={
                      mode === "login" ? "current-password" : "new-password"
                    }
                    required
                    minLength={mode === "register" ? 6 : 1}
                    className="auth-input auth-input-password"
                    placeholder={
                      mode === "login"
                        ? "Nhập mật khẩu"
                        : "Tối thiểu 6 ký tự"
                    }
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    disabled={submitting}
                  />
                  <button
                    type="button"
                    className="auth-password-toggle"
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
              </div>

              {mode === "register" && (
                <>
                  <div className="auth-field">
                    <label htmlFor="auth-confirm-password" className="auth-label">
                      Xác nhận mật khẩu
                    </label>
                    <input
                      id="auth-confirm-password"
                      name="confirmPassword"
                      type={showPassword ? "text" : "password"}
                      autoComplete="new-password"
                      required
                      className="auth-input"
                      placeholder="Nhập lại mật khẩu"
                      value={confirmPassword}
                      onChange={(e) => setConfirmPassword(e.target.value)}
                      disabled={submitting}
                    />
                  </div>

                  <div className="auth-cashflow-optional">
                    <button
                      type="button"
                      className="auth-cashflow-toggle"
                      aria-expanded={includeCashflow}
                      onClick={() => setIncludeCashflow((prev) => !prev)}
                    >
                      <span>
                        Thiết lập nhanh 6 chỉ số dòng tiền (không bắt buộc)
                      </span>
                      <CaretDown
                        size={17}
                        weight="bold"
                        className={`auth-cashflow-caret ${
                          includeCashflow ? "is-open" : ""
                        }`}
                        aria-hidden="true"
                      />
                    </button>

                    {includeCashflow && (
                      <div className="auth-cashflow-grid">
                        {CASHFLOW_FIELDS.map((field) => (
                          <div key={field.key} className="auth-field">
                            <label
                              htmlFor={`auth-cf-${field.key}`}
                              className="auth-label auth-label-sm"
                            >
                              {field.label}
                            </label>
                            <input
                              id={`auth-cf-${field.key}`}
                              type="text"
                              inputMode="numeric"
                              className="auth-input auth-input-sm"
                              placeholder={field.placeholder}
                              value={cashflow[field.key]}
                              onChange={(e) =>
                                setCashflow((prev) => ({
                                  ...prev,
                                  [field.key]: e.target.value,
                                }))
                              }
                              disabled={submitting}
                            />
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </>
              )}

              <button
                type="submit"
                className="btn btn-primary btn-lg btn-full auth-submit-btn"
                disabled={submitting}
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

            <p className="auth-switch-note">
              {mode === "login" ? (
                <>
                  Chưa có tài khoản?{" "}
                  <button
                    type="button"
                    className="auth-inline-link"
                    onClick={() => handleSwitchMode("register")}
                  >
                    Đăng ký ngay
                  </button>
                </>
              ) : (
                <>
                  Đã có tài khoản?{" "}
                  <button
                    type="button"
                    className="auth-inline-link"
                    onClick={() => handleSwitchMode("login")}
                  >
                    Đăng nhập
                  </button>
                </>
              )}
            </p>
          </section>
        </main>
      </div>
    </div>
  );
}
