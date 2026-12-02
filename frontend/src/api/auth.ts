export interface PersonalCashflowPayload {
  income: number;
  essential_spending: number;
  non_essential: number;
  repay: number;
  liquidity: number;
  invest: number;
}

export interface AccountProfile {
  Name: string;
  Email: string;
  PersonalCashflow: PersonalCashflowPayload | null;
}

export interface AuthSession {
  uid: string;
  idToken: string;
  refreshToken: string;
  expiresIn: string;
  account: AccountProfile;
}

export interface UserProfileResponse {
  uid: string;
  account: AccountProfile;
}

export interface LoginPayload {
  email: string;
  password: string;
}

export interface RegisterPayload {
  name: string;
  email: string;
  password: string;
  personal_cashflow?: PersonalCashflowPayload | null;
}

export class AuthApiError extends Error {
  status: number;
  detail: string;

  constructor(message: string, status: number, detail: string) {
    super(message);
    this.name = "AuthApiError";
    this.status = status;
    this.detail = detail;
  }
}

const SESSION_STORAGE_KEY = "scamshield_auth_session";
const LEGACY_SESSION_STORAGE_KEY = "scamsheild_auth_session";

export function getApiBaseUrl(): string {
  const configured = import.meta.env.VITE_API_BASE_URL as string | undefined;
  return configured ? configured.replace(/\/+$/, "") : "";
}

function buildUrl(path: string): string {
  return `${getApiBaseUrl()}${path}`;
}

export function mapAuthErrorToVietnamese(
  status: number,
  detail: string
): string {
  const normalized = detail.trim();
  const code = normalized.split(":", 1)[0].trim().split(" ", 1)[0].trim();

  switch (code) {
    case "EMAIL_EXISTS":
    case "ALREADY_EXISTS":
      return "Email này đã được đăng ký. Vui lòng đăng nhập hoặc dùng email khác.";
    case "INVALID_LOGIN_CREDENTIALS":
    case "INVALID_PASSWORD":
    case "EMAIL_NOT_FOUND":
    case "USER_NOT_FOUND":
      return "Email hoặc mật khẩu chưa chính xác. Vui lòng kiểm tra lại.";
    case "INVALID_EMAIL":
      return "Địa chỉ email không đúng định dạng.";
    case "WEAK_PASSWORD":
      return "Mật khẩu quá yếu. Vui lòng dùng ít nhất 6 ký tự.";
    case "MISSING_EMAIL":
      return "Vui lòng nhập địa chỉ email.";
    case "MISSING_PASSWORD":
      return "Vui lòng nhập mật khẩu.";
    case "USER_DISABLED":
      return "Tài khoản này hiện đang bị tạm khóa.";
    case "PERMISSION_DENIED":
      return "Hệ thống từ chối quyền cập nhật dữ liệu. Vui lòng thử lại sau hoặc liên hệ quản trị viên.";
    case "TOO_MANY_ATTEMPTS_TRY_LATER":
    case "RESOURCE_EXHAUSTED":
      return "Bạn đã thử quá nhiều lần. Vui lòng đợi ít phút rồi thử lại.";
    case "UNAUTHENTICATED":
    case "INVALID_ID_TOKEN":
    case "INVALID_REFRESH_TOKEN":
    case "TOKEN_EXPIRED":
      return "Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.";
    case "INVALID_ARGUMENT":
    case "FAILED_PRECONDITION":
      return "Dữ liệu gửi lên hệ thống chưa hợp lệ. Vui lòng kiểm tra lại các trường đã nhập.";
    case "NOT_FOUND":
      return "Không tìm thấy hồ sơ tài khoản trên hệ thống.";
    default:
      break;
  }

  if (status === 422) {
    return "Thông tin nhập chưa hợp lệ. Vui lòng kiểm tra lại các trường bắt buộc.";
  }
  if (status === 401) {
    if (
      normalized.toLowerCase().includes("bearer") ||
      normalized.toLowerCase().includes("token") ||
      normalized.toLowerCase().includes("unauthenticated")
    ) {
      return "Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.";
    }
    return "Email hoặc mật khẩu chưa chính xác.";
  }
  if (status === 403) {
    return "Hệ thống từ chối quyền truy cập hoặc cập nhật dữ liệu. Vui lòng thử lại sau.";
  }
  if (status === 409) {
    return "Email này đã được đăng ký trước đó.";
  }
  if (status === 503) {
    return "Không thể kết nối tới hệ thống lúc này. Vui lòng thử lại sau.";
  }
  if (status === 502) {
    return "Hệ thống phản hồi lỗi không mong đợi. Vui lòng thử lại sau.";
  }
  if (status >= 500) {
    return "Máy chủ gặp sự cố khi xử lý yêu cầu. Vui lòng kiểm tra cấu hình backend.";
  }

  return normalized || "Không thể hoàn tất yêu cầu. Vui lòng thử lại.";
}

async function parseErrorDetail(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as {
      detail?: string | Array<{ msg?: string }>;
    };
    if (typeof body.detail === "string") {
      return body.detail;
    }
    if (Array.isArray(body.detail) && body.detail.length > 0) {
      return body.detail
        .map((item) => item.msg)
        .filter(Boolean)
        .join("; ");
    }
  } catch {
    // Ignore non-JSON error responses
  }
  return response.statusText || "Request failed";
}

export async function requestJson<T>(
  path: string,
  init: RequestInit
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(buildUrl(path), init);
  } catch (err) {
    if (
      init.signal?.aborted ||
      (err instanceof DOMException && err.name === "AbortError")
    ) {
      throw err;
    }
    throw new AuthApiError(
      "Không kết nối được tới máy chủ API. Hãy kiểm tra backend (port 8000) đã chạy chưa.",
      0,
      "NETWORK_ERROR"
    );
  }

  if (!response.ok) {
    const detail = await parseErrorDetail(response);
    throw new AuthApiError(
      mapAuthErrorToVietnamese(response.status, detail),
      response.status,
      detail
    );
  }

  return (await response.json()) as T;
}

export async function loginAccount(payload: LoginPayload): Promise<AuthSession> {
  return requestJson<AuthSession>("/api/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      email: payload.email.trim(),
      password: payload.password,
    }),
  });
}

export async function requestPasswordReset(email: string): Promise<{ message: string }> {
  return requestJson<{ message: string }>("/api/auth/forgot-password", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email: email.trim() }),
  });
}

export async function registerAccount(
  payload: RegisterPayload
): Promise<AuthSession> {
  const body: RegisterPayload = {
    name: payload.name.trim(),
    email: payload.email.trim(),
    password: payload.password,
  };
  if (payload.personal_cashflow !== undefined) {
    body.personal_cashflow = payload.personal_cashflow;
  }

  return requestJson<AuthSession>("/api/auth/register", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export async function refreshAuthSession(
  refreshToken: string
): Promise<AuthSession> {
  return requestJson<AuthSession>("/api/auth/refresh", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh_token: refreshToken.trim() }),
  });
}

export async function getCurrentUser(
  idToken: string
): Promise<UserProfileResponse> {
  return requestJson<UserProfileResponse>("/api/user/me", {
    method: "GET",
    headers: {
      Authorization: `Bearer ${idToken.trim()}`,
    },
  });
}

export function loadStoredSession(): AuthSession | null {
  try {
    const raw =
      window.localStorage.getItem(SESSION_STORAGE_KEY) ??
      window.localStorage.getItem(LEGACY_SESSION_STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Partial<AuthSession>;
    if (
      typeof parsed.uid === "string" &&
      typeof parsed.idToken === "string" &&
      typeof parsed.refreshToken === "string" &&
      parsed.account &&
      typeof parsed.account.Name === "string" &&
      typeof parsed.account.Email === "string"
    ) {
      return parsed as AuthSession;
    }
    return null;
  } catch {
    return null;
  }
}

export function saveStoredSession(session: AuthSession): void {
  try {
    window.localStorage.setItem(SESSION_STORAGE_KEY, JSON.stringify(session));
    window.localStorage.removeItem(LEGACY_SESSION_STORAGE_KEY);
  } catch {
    // Ignore storage quota / privacy mode errors
  }
}

export function clearStoredSession(): void {
  try {
    window.localStorage.removeItem(SESSION_STORAGE_KEY);
    window.localStorage.removeItem(LEGACY_SESSION_STORAGE_KEY);
  } catch {
    // Ignore storage errors
  }
}
