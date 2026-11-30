import { AuthApiError } from "../api/auth";
import { formatVnd } from "../data/content";

export function formatVietnamDateTime(iso: string | null | undefined): string {
  if (!iso) return "Chưa rõ thời gian";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString("vi-VN", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function formatDecimalVi(value: number, digits = 1): string {
  if (!Number.isFinite(value)) return "—";
  return value.toFixed(digits).replace(".", ",");
}

export function formatCompactVnd(value: number): string {
  if (!Number.isFinite(value)) return "—";
  const abs = Math.abs(value);
  const sign = value < 0 ? "-" : "";
  if (abs >= 1_000_000_000) {
    return `${sign}${formatDecimalVi(abs / 1_000_000_000, 2)} tỷ ₫`;
  }
  if (abs >= 1_000_000) {
    return `${sign}${Math.round(abs / 1_000_000).toLocaleString("vi-VN")} tr ₫`;
  }
  return formatVnd(value);
}

export function formatFileSize(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes < 0) return "0 B";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function safeUrl(value: string): string | undefined {
  try {
    const parsed = new URL(value);
    if (
      (parsed.protocol === "http:" || parsed.protocol === "https:") &&
      !parsed.username &&
      !parsed.password
    ) {
      return parsed.href;
    }
  } catch {
    return undefined;
  }
  return undefined;
}

export function getHostname(url: string): string {
  try {
    return new URL(url).hostname;
  } catch {
    return url;
  }
}

export function isOfficialDomain(url: string): boolean {
  const host = getHostname(url).toLowerCase();
  return (
    host === "chinhphu.vn" ||
    host.endsWith(".gov.vn") ||
    host.endsWith(".chinhphu.vn")
  );
}

export function describeHistoryError(err: unknown, fallback: string): string {
  if (err instanceof AuthApiError) {
    if (err.status === 401) {
      return "Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại để xem lịch sử.";
    }
    if (err.status === 403) {
      return "Tài khoản hiện không có quyền truy cập hồ sơ này.";
    }
    if (err.status === 404) {
      return "Không tìm thấy hồ sơ hoặc phiên bản báo cáo đã chọn (có thể đã bị xóa hoặc lưu trữ).";
    }
    if (err.status === 503) {
      return "Hệ thống lưu trữ lịch sử tạm thời gián đoạn. Vui lòng thử lại sau.";
    }
    return err.message || fallback;
  }
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}
