import type { MarketResult } from "./marketView";

export function MarketStatus({
  result,
  loading,
  onRetry,
}: {
  result: MarketResult<unknown>;
  loading: string;
  onRetry?: () => void;
}) {
  if (result.status === "ready") return null;
  if (result.status === "loading") {
    return <p className="market-status" role="status">{loading}</p>;
  }
  return (
    <div className="market-status market-status-error">
      <p role="alert">{result.message}</p>
      {onRetry && <button className="market-secondary" type="button" onClick={onRetry}>Thử lại</button>}
    </div>
  );
}
