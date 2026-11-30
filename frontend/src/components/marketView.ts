import { useEffect, useState } from "react";

export function useMarketTitle(title: string) {
  useEffect(() => {
    const previous = document.title;
    document.title = `${title} · ScamShield`;
    return () => { document.title = previous; };
  }, [title]);
}

export type MarketResult<T> =
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "ready"; data: T };

export interface MarketData<T> {
  result: MarketResult<T>;
  retry: () => void;
}

export function useMarketData<T>(request: ((signal: AbortSignal) => Promise<T>) | null): MarketData<T> {
  const [attempt, setAttempt] = useState(0);
  const [completed, setCompleted] = useState<{
    request: typeof request;
    attempt: number;
    result: MarketResult<T>;
  } | null>(null);

  useEffect(() => {
    if (!request) return;
    const controller = new AbortController();
    const complete = (result: MarketResult<T>) => {
      if (!controller.signal.aborted) setCompleted({ request, attempt, result });
    };
    request(controller.signal).then(
      (data) => complete({ status: "ready", data }),
      (error: unknown) => complete({ status: "error", message: marketError(error) }),
    );
    return () => controller.abort();
  }, [request, attempt]);

  const result: MarketResult<T> = completed?.request === request && completed.attempt === attempt
    ? completed.result
    : { status: "loading" };
  return { result, retry: () => setAttempt((current) => current + 1) };
}

export function marketError(error: unknown) {
  return error instanceof Error ? error.message : "Đã xảy ra lỗi. Vui lòng thử lại.";
}

const numberFormat = new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 2 });
const dateFormat = new Intl.DateTimeFormat("vi-VN", {
  timeZone: "Asia/Ho_Chi_Minh",
  dateStyle: "medium",
});

export function marketNumber(value: number | null | undefined, unit = "") {
  return value == null || !Number.isFinite(value) ? "—" : `${numberFormat.format(value)}${unit}`;
}

export function marketDate(day: string) {
  return dateFormat.format(new Date(`${day}T00:00:00+07:00`));
}
