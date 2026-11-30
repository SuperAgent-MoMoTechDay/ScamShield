import { useEffect, useLayoutEffect, useRef, useState, type FormEvent } from "react";
import { ArrowLeft, Eye, EyeSlash, WarningCircle } from "@phosphor-icons/react";
import { AuthApiError, loginAccount, registerAccount, requestPasswordReset, type AuthSession } from "../api/auth";
import { AuthNetworkBackground } from "./AuthNetworkBackground";
import mascotLogo from "../assets/mascot.png";
import { WorkspaceDialog } from "./workspace/WorkspaceDialog";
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
type FieldName = "name" | "email" | "password" | "confirmPassword" | "terms";
type FieldErrors = Partial<Record<FieldName, string>>;

export function AuthView({ mode, returnLabel = "Quay lại", onModeChange, onBack, onAuthenticated }: AuthViewProps) {
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [agreedToTerms, setAgreedToTerms] = useState(false);
  const [termsOpen, setTermsOpen] = useState(false);
  const [resetOpen, setResetOpen] = useState(false);
  const [resetEmail, setResetEmail] = useState("");
  const [resetBusy, setResetBusy] = useState(false);
  const [resetMessage, setResetMessage] = useState<string | null>(null);
  const [resetError, setResetError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({});
  const slots = useRef<Partial<Record<AuthMode, HTMLElement>>>({});
  const seen = useRef<Partial<Record<AuthMode, DOMRect>> | null>(null);
  const previousMode = useRef(mode);

  useEffect(() => {
    window.scrollTo({ top: 0, behavior: "auto" });
    document.documentElement.classList.add("auth-screen-open");
    return () => document.documentElement.classList.remove("auth-screen-open");
  }, []);

  useLayoutEffect(() => {
    const front = slots.current[mode];
    const back = slots.current[mode === "login" ? "register" : "login"];
    if (!front || !back) return;
    const side = mode === "login" ? -1 : 1;
    const apply = () => {
      const scale = Math.min(.96, (front.offsetHeight - 24) / back.offsetHeight, (front.offsetWidth - 8) / back.offsetWidth);
      const shift = side * ((front.offsetWidth - back.offsetWidth * scale) / 2 + (window.innerWidth < 640 ? 10 : 26));
      back.style.transform = `translateX(${shift}px) scale(${scale})`;
    };
    front.style.transform = "none";
    apply();
    const animations: Animation[] = [];
    if (previousMode.current !== mode && !window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      const spread = Math.min(320, window.innerWidth * (window.innerWidth < 640 ? .34 : .3));
      const oldMode = previousMode.current;
      const newBox = front.getBoundingClientRect();
      const oldBox = seen.current?.[mode];
      const from = oldBox
        ? `translate(${oldBox.left + oldBox.width / 2 - newBox.left - newBox.width / 2}px, ${oldBox.top + oldBox.height / 2 - newBox.top - newBox.height / 2}px) scale(${oldBox.width / newBox.width})`
        : `translateX(${-side * 26}px) scale(.96)`;
      const options = { duration: 900, easing: "cubic-bezier(0.65, 0, 0.35, 1)" };
      animations.push(front.animate([
        { transform: from, opacity: .55, zIndex: 1 },
        { transform: `translateX(${-side * spread}px) scale(.97)`, opacity: 1, zIndex: 4, offset: .45 },
        { transform: "none", opacity: 1, zIndex: 4 },
      ], options));
      const oldFront = slots.current[oldMode];
      if (oldFront) {
        animations.push(oldFront.animate([
          { transform: "none", opacity: 1, zIndex: 3 },
          { transform: `translateX(${side * spread * .3}px) scale(.95)`, opacity: .6, zIndex: 3, offset: .45 },
          { transform: back.style.transform, opacity: .55, zIndex: 1 },
        ], options));
      }
    }
    if (previousMode.current !== mode) {
      const focusFirstField = () => front.querySelector<HTMLInputElement>("input")?.focus({ preventScroll: true });
      if (animations.length) {
        void animations[0].finished.then(focusFirstField).catch(() => {});
      } else {
        focusFirstField();
      }
    }
    previousMode.current = mode;
    seen.current = null;
    const observer = new ResizeObserver(apply);
    observer.observe(front);
    observer.observe(back);
    return () => {
      observer.disconnect();
      animations.forEach(animation => animation.cancel());
    };
  }, [mode]);

  const handleSwitchMode = (next: AuthMode) => {
    if (next === mode || submitting) return;
    seen.current = {
      login: slots.current.login?.getBoundingClientRect(),
      register: slots.current.register?.getBoundingClientRect(),
    };
    setErrorMessage(null);
    setFieldErrors({});
    setPassword("");
    setConfirmPassword("");
    setShowPassword(false);
    setAgreedToTerms(false);
    onModeChange(next);
  };

  const clearError = (field: FieldName) => {
    setFieldErrors(previous => ({ ...previous, [field]: undefined }));
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (submitting) return;
    const errors: FieldErrors = {};
    if (mode === "register" && !name.trim()) errors.name = "Vui lòng nhập họ và tên.";
    if (!email.trim() || !email.includes("@")) errors.email = "Vui lòng nhập email hợp lệ.";
    if (!password) errors.password = "Vui lòng nhập mật khẩu.";
    else if (mode === "register" && password.length < 6) errors.password = "Mật khẩu cần tối thiểu 6 ký tự.";
    if (mode === "register" && password !== confirmPassword) errors.confirmPassword = "Mật khẩu xác nhận chưa khớp.";
    if (mode === "register" && !agreedToTerms) errors.terms = "Vui lòng đồng ý với điều khoản sử dụng.";
    setFieldErrors(errors);
    setErrorMessage(null);
    if (Object.keys(errors).length) {
      const firstField = Object.keys(errors)[0];
      document.getElementById(`auth-${mode}-${firstField}`)?.focus();
      return;
    }
    setSubmitting(true);
    try {
      const session = mode === "login"
        ? await loginAccount({ email: email.trim(), password })
        : await registerAccount({ name: name.trim(), email: email.trim(), password, personal_cashflow: null });
      onAuthenticated(session, mode);
    } catch (error) {
      setErrorMessage(error instanceof AuthApiError ? error.message : "Chưa thể kết nối. Vui lòng thử lại.");
    } finally {
      setSubmitting(false);
    }
  };

  const handlePasswordReset = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (resetBusy) return;
    setResetError(null);
    const value = resetEmail.trim();
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value)) {
      setResetError("Vui lòng nhập địa chỉ email hợp lệ.");
      document.getElementById("auth-reset-email")?.focus();
      return;
    }
    setResetBusy(true);
    try {
      const result = await requestPasswordReset(value);
      setResetMessage(result.message);
    } catch (error) {
      setResetError(error instanceof AuthApiError ? error.message : "Chưa thể gửi email. Vui lòng thử lại.");
    } finally {
      setResetBusy(false);
    }
  };

  function renderField(formMode: AuthMode, field: Exclude<FieldName, "terms">, label: string, placeholder: string) {
    const id = `auth-${formMode}-${field}`;
    const isPassword = field === "password" || field === "confirmPassword";
    const values = { name, email, password, confirmPassword };
    const setters = { name: setName, email: setEmail, password: setPassword, confirmPassword: setConfirmPassword };
    const error = mode === formMode ? fieldErrors[field] : undefined;
    return (
      <div className={`wauth-field wauth-field-${field}`}>
        <div className="wauth-input-wrap">
          <input
            id={id}
            name={field}
            type={isPassword && !showPassword ? "password" : field === "email" ? "email" : "text"}
            autoComplete={isPassword ? formMode === "login" ? "current-password" : "new-password" : field}
            placeholder={placeholder}
            required
            disabled={submitting}
            aria-invalid={Boolean(error)}
            aria-describedby={error ? `${id}-error` : undefined}
            value={values[field]}
            onChange={event => { setters[field](event.target.value); clearError(field); }}
          />
          <label htmlFor={id}>{label} <span>*</span></label>
          {isPassword && (
            <button type="button" className="wauth-password-toggle" onClick={() => setShowPassword(previous => !previous)} aria-label={showPassword ? "Ẩn mật khẩu" : "Hiện mật khẩu"} aria-pressed={showPassword}>
              {showPassword ? <EyeSlash size={20} /> : <Eye size={20} />}
            </button>
          )}
        </div>
        {error && <span id={`${id}-error`} className="wauth-field-error">{error}</span>}
      </div>
    );
  }

  return (
    <div className={`workspace-theme wauth-page is-${mode}`}>
      <AuthNetworkBackground />
      <header className="wauth-topbar">
        <button type="button" className="ws-brand-btn" onClick={onBack} aria-label="ScamShield, về trang chủ">
          <img src={mascotLogo} alt="" className="ws-brand-logo" />
          <span className="ws-brand-wordmark">Scam<span>Shield</span></span>
        </button>
        <nav className="wauth-nav" aria-label="Tài khoản">
          <button type="button" className="wauth-home" onClick={onBack}><ArrowLeft size={16} />{returnLabel}</button>
          <div className="wauth-nav-modes">
            <span className="wauth-nav-indicator" aria-hidden="true" />
            <button type="button" aria-current={mode === "login" ? "page" : undefined} onClick={() => handleSwitchMode("login")} disabled={submitting}>Đăng nhập</button>
            <button type="button" aria-current={mode === "register" ? "page" : undefined} onClick={() => handleSwitchMode("register")} disabled={submitting}>Đăng ký</button>
          </div>
        </nav>
      </header>
      <main id="main-content" className="wauth-main">
        <div className="wauth-deck">
          {(["login", "register"] as const).map(formMode => {
            const active = mode === formMode;
            return (
              <section
                key={formMode}
                ref={element => { if (element) slots.current[formMode] = element; }}
                className={`wauth-slot ${active ? "is-front" : "is-back"} is-${formMode}-slot`}
                role={active ? undefined : "button"}
                tabIndex={active ? undefined : submitting ? -1 : 0}
                aria-label={active ? undefined : formMode === "login" ? "Chuyển sang đăng nhập" : "Chuyển sang đăng ký"}
                aria-labelledby={active ? `auth-${formMode}-heading` : undefined}
                onClick={active ? undefined : () => handleSwitchMode(formMode)}
                onKeyDown={active ? undefined : event => {
                  if (event.key === "Enter" || event.key === " ") { event.preventDefault(); handleSwitchMode(formMode); }
                }}
              >
                <div className="wauth-card" inert={!active} aria-hidden={!active}>
                  <div className="wauth-accent-band" aria-hidden="true" />
                  <div className="wauth-content">
                    <p className="wauth-eyebrow">{formMode === "login" ? "Chào mừng trở lại" : "Tạo tài khoản"}</p>
                    <h1 id={`auth-${formMode}-heading`}>{formMode === "login" ? "Đăng nhập" : "Đăng ký tài khoản"}</h1>
                    {formMode === "register" && <p className="wauth-sub">Lưu kết quả kiểm tra và xem lại hồ sơ khi cần.</p>}
                    <form className={`wauth-form wauth-${formMode}-form`} onSubmit={handleSubmit} noValidate>
                      {formMode === "register" && renderField(formMode, "name", "Họ và tên", "Nguyễn Văn An")}
                      {renderField(formMode, "email", "Email", "ten@gmail.com")}
                      {renderField(formMode, "password", "Mật khẩu", formMode === "login" ? "Nhập mật khẩu" : "Tối thiểu 6 ký tự")}
                      {formMode === "register" && renderField(formMode, "confirmPassword", "Xác nhận mật khẩu", "Nhập lại mật khẩu")}
                      {formMode === "register" && (
                        <div className="wauth-terms">
                          <div className="wauth-terms-row">
                            <input id="auth-register-terms" type="checkbox" aria-label="Tôi đồng ý với Điều khoản sử dụng" required checked={agreedToTerms} onChange={event => { setAgreedToTerms(event.target.checked); clearError("terms"); }} disabled={submitting} aria-invalid={Boolean(fieldErrors.terms)} aria-describedby={fieldErrors.terms ? "auth-terms-error" : undefined} />
                            <label htmlFor="auth-register-terms">Tôi đồng ý với</label>
                            <button type="button" onClick={() => setTermsOpen(true)}>Điều khoản sử dụng</button>
                          </div>
                          {fieldErrors.terms && <span className="wauth-field-error" id="auth-terms-error">{fieldErrors.terms}</span>}
                        </div>
                      )}
                      {active && errorMessage && <div className="wauth-alert" role="alert"><WarningCircle size={18} /><span>{errorMessage}</span></div>}
                      <div className="wauth-form-actions">
                        {formMode === "login" && <button type="button" className="wauth-text-link" disabled={submitting} onClick={() => {
                          setResetEmail(email);
                          setResetMessage(null);
                          setResetError(null);
                          setResetOpen(true);
                        }}>Quên mật khẩu?</button>}
                        {formMode === "register" && <button type="button" className="wauth-text-link" onClick={() => handleSwitchMode("login")} disabled={submitting}>Đã có tài khoản? Đăng nhập</button>}
                        <button type="submit" className="wauth-submit" disabled={submitting} aria-busy={submitting}>
                          {submitting ? "Đang xử lý…" : formMode === "login" ? "Đăng nhập" : "Đăng ký"}
                        </button>
                      </div>
                    </form>
                    {formMode === "login" && <p className="wauth-switch-copy">Chưa có tài khoản? <button type="button" onClick={() => handleSwitchMode("register")} disabled={submitting}>Đăng ký ngay</button></p>}
                  </div>
                </div>
              </section>
            );
          })}
        </div>
      </main>
      <WorkspaceDialog open={resetOpen} onClose={() => setResetOpen(false)} closeDisabled={resetBusy} labelledBy="auth-reset-heading" panelClassName="wauth-terms-dialog">
        <h2 id="auth-reset-heading">Quên mật khẩu?</h2>
        {resetMessage ? (
          <>
            <p role="status">{resetMessage}</p>
            <button type="button" className="wauth-submit" onClick={() => setResetOpen(false)}>Về đăng nhập</button>
          </>
        ) : (
          <>
            <p>Nhập email đã đăng ký. Bạn sẽ nhận được liên kết để đặt mật khẩu mới.</p>
            <form className="wauth-form" onSubmit={handlePasswordReset} noValidate>
              <div className="wauth-field">
                <div className="wauth-input-wrap">
                  <input id="auth-reset-email" type="email" autoComplete="email" placeholder="ten@gmail.com" required value={resetEmail} disabled={resetBusy} aria-invalid={Boolean(resetError)} aria-describedby={resetError ? "auth-reset-error" : undefined} onChange={event => { setResetEmail(event.target.value); setResetError(null); }} />
                  <label htmlFor="auth-reset-email">Email đã đăng ký</label>
                </div>
                {resetError && <p id="auth-reset-error" className="wauth-field-error" role="alert">{resetError}</p>}
              </div>
              <div className="wauth-form-actions">
                <button type="button" className="wauth-text-link" disabled={resetBusy} onClick={() => setResetOpen(false)}>Quay lại</button>
                <button type="submit" className="wauth-submit" disabled={resetBusy} aria-busy={resetBusy}>{resetBusy ? "Đang gửi…" : "Gửi liên kết"}</button>
              </div>
            </form>
          </>
        )}
      </WorkspaceDialog>
      <WorkspaceDialog open={termsOpen} onClose={() => setTermsOpen(false)} labelledBy="auth-terms-heading" panelClassName="wauth-terms-dialog">
        <h2 id="auth-terms-heading">Điều khoản sử dụng</h2>
        <div className="wauth-terms-content">
          <p>Chào mừng bạn đến với ScamShield. Khi tạo tài khoản và sử dụng dịch vụ, bạn xác nhận đã đọc, hiểu và đồng ý với các điều khoản dưới đây.</p>
          <h3>1. Tài khoản người dùng</h3>
          <p>Bạn phải cung cấp thông tin đăng ký trung thực, chính xác và cập nhật khi cần thiết. Mỗi người chỉ nên sử dụng một tài khoản cho mục đích cá nhân. Bạn chịu trách nhiệm bảo mật email, mật khẩu và mọi hoạt động phát sinh từ tài khoản của mình.</p>
          <h3>2. Mục đích sử dụng dịch vụ</h3>
          <p>ScamShield cung cấp công cụ hỗ trợ nhận diện dấu hiệu rủi ro trong hợp đồng, tin nhắn và tài liệu. Kết quả phân tích mang tính tham khảo, được tạo dựa trên thông tin bạn cung cấp và không thay thế tư vấn pháp lý, tài chính hoặc quyết định của cơ quan có thẩm quyền.</p>
          <h3>3. Hành vi bị cấm</h3>
          <p>Bạn không được sử dụng dịch vụ để thực hiện hành vi vi phạm pháp luật, giả mạo danh tính, xâm phạm quyền riêng tư, phát tán nội dung độc hại, can thiệp trái phép vào hệ thống hoặc cố gắng truy cập dữ liệu của người dùng khác.</p>
          <h3>4. Nội dung và dữ liệu</h3>
          <p>Bạn chịu trách nhiệm về tài liệu, hình ảnh và nội dung tải lên hệ thống, đồng thời phải bảo đảm mình có quyền sử dụng các nội dung đó. Không chia sẻ thông tin đăng nhập hoặc tài liệu chứa dữ liệu nhạy cảm cho người khác nếu chưa có sự đồng ý phù hợp.</p>
          <h3>5. Bảo mật và quyền riêng tư</h3>
          <p>ScamShield xử lý thông tin tài khoản và dữ liệu bạn cung cấp để vận hành, bảo mật và cải thiện dịch vụ theo Chính sách bảo mật. Chúng tôi áp dụng các biện pháp phù hợp để bảo vệ dữ liệu, nhưng không thể bảo đảm an toàn tuyệt đối trước mọi rủi ro trên môi trường mạng.</p>
          <h3>6. Tạm ngừng hoặc chấm dứt tài khoản</h3>
          <p>Chúng tôi có thể tạm ngừng hoặc chấm dứt quyền truy cập nếu tài khoản có dấu hiệu vi phạm điều khoản, gây ảnh hưởng đến hệ thống hoặc quyền lợi của người khác. Bạn có thể yêu cầu hỗ trợ khi cho rằng việc xử lý tài khoản chưa chính xác.</p>
          <h3>7. Thay đổi điều khoản</h3>
          <p>Điều khoản có thể được cập nhật để phù hợp với thay đổi của dịch vụ hoặc quy định pháp luật. Phiên bản mới sẽ được công bố trên hệ thống và có hiệu lực từ thời điểm được thông báo.</p>
          <p className="wauth-terms-note">Bằng việc chọn “Tôi đồng ý với Điều khoản sử dụng”, bạn xác nhận chấp thuận toàn bộ nội dung trên.</p>
        </div>
        <button type="button" className="ws-btn ws-btn-secondary" onClick={() => setTermsOpen(false)}>Đóng</button>
      </WorkspaceDialog>
    </div>
  );
}
