import {
  ArrowsClockwise,
  Info,
  Sparkle,
  WarningCircle,
} from "@phosphor-icons/react";
import type { StockAiMemo } from "../../api/market";
import { StatusBadge } from "../workspace/StatusBadge";
import { MEMO_STANCE_META } from "./stockLabels";

interface StockMemoPanelProps {
  symbol: string;
  memo: StockAiMemo | null;
  memoMeta: {
    cached: boolean;
    newsSource: string;
    elapsedMs: number;
  } | null;
  loading: boolean;
  error: string | null;
  isStale: boolean;
  onGenerate: () => void;
}

export function StockMemoPanel({
  symbol,
  memo,
  memoMeta,
  loading,
  error,
  isStale,
  onGenerate,
}: StockMemoPanelProps) {
  if (!memo) {
    return (
      <div className="ax-memo-prompt">
        <div className="ax-memo-prompt-copy">
          <h3 className="ax-section-title">Tóm tắt góc nhìn 2 chiều bằng AI cho {symbol}</h3>
          <p className="market-muted">
            AI sẽ đọc toàn bộ số liệu rủi ro giá, điểm sức khỏe tài chính, tình trạng dòng tiền của bạn và tin tức 14 ngày gần nhất để viết 3 điểm tích cực, 3 rủi ro cần lưu ý và các chỉ tiêu nên theo dõi ở quý tới.
          </p>
          <p className="ax-meta-text">
            Chỉ gọi AI khi bạn bấm nút để tiết kiệm lượt dùng · Tự lưu bộ nhớ tạm 30 phút nếu không đổi số tiền.
          </p>
        </div>

        {error && (
          <div className="ws-callout is-danger" role="alert">
            <WarningCircle size={18} weight="fill" aria-hidden="true" />
            <span>{error}</span>
          </div>
        )}

        <div>
          <button
            type="button"
            className="ws-btn ws-btn-primary"
            disabled={loading}
            onClick={onGenerate}
          >
            <Sparkle size={16} weight="fill" aria-hidden="true" />
            <span>{loading ? `Đang tổng hợp nhận định cho ${symbol}…` : `Tạo nhận định AI cho ${symbol}`}</span>
          </button>
        </div>
      </div>
    );
  }

  const stance = MEMO_STANCE_META[memo.stance_badge] ?? MEMO_STANCE_META.NEUTRAL;

  return (
    <div className="ax-sections">
      {isStale && (
        <div className="ws-callout is-warning" role="status">
          <Info size={17} weight="fill" aria-hidden="true" />
          <div className="stk-stale-row">
            <span>Số tiền mua hoặc dòng tiền vừa thay đổi. Bấm cập nhật nếu muốn AI viết lại nhận định theo mức mới.</span>
            <button
              type="button"
              className="ws-btn ws-btn-secondary ws-btn-sm"
              disabled={loading}
              onClick={onGenerate}
            >
              <ArrowsClockwise size={14} aria-hidden="true" />
              <span>{loading ? "Đang cập nhật…" : "Cập nhật nhận định"}</span>
            </button>
          </div>
        </div>
      )}

      {error && (
        <div className="ws-callout is-danger" role="alert">
          <WarningCircle size={17} weight="fill" aria-hidden="true" />
          <span>{error}</span>
        </div>
      )}

      <section className="ax-section">
        <div className="ax-section-head">
          <div>
            <div className="ax-verdict-meta">
              <StatusBadge tone={stance.tone}>{stance.label}</StatusBadge>
              <span className="ax-meta-text">
                Nhóm cổ phiếu: <strong>{memo.stock_archetype}</strong>
                {memoMeta?.cached ? " · Dùng lại bản đã tạo trong 30 phút" : ""}
              </span>
            </div>
            <p className="ax-memo-lead">{memo.summary}</p>
          </div>
          <button
            type="button"
            className="ax-text-btn"
            disabled={loading}
            onClick={onGenerate}
          >
            <ArrowsClockwise size={14} aria-hidden="true" />
            <span>{loading ? "Đang tạo…" : "Tạo lại"}</span>
          </button>
        </div>

        <div className="ax-two-col-open">
          <div className="ax-case-col is-bull">
            <h4>Điểm tích cực</h4>
            <ul>
              {memo.bull_case.map((point, index) => (
                <li key={index}>{point}</li>
              ))}
            </ul>
          </div>

          <div className="ax-case-col is-bear">
            <h4>Rủi ro cần lưu ý</h4>
            <ul>
              {memo.bear_case.map((point, index) => (
                <li key={index}>{point}</li>
              ))}
            </ul>
          </div>
        </div>
      </section>

      <section className="ax-section">
        <div className="ax-two-col-open">
          <div>
            <h4 className="ax-subsection-title">Mức độ phù hợp với ví tiền của bạn</h4>
            <p className="ax-body-copy">{memo.cashflow_fit_note}</p>
          </div>
          <div>
            <h4 className="ax-subsection-title">Phù hợp với kiểu nhà đầu tư nào</h4>
            <p className="ax-body-copy">{memo.suitable_investor_profile}</p>
          </div>
        </div>
      </section>

      <section className="ax-section">
        <h4 className="ax-subsection-title">Cần theo dõi gì ở quý tới</h4>
        <ul className="ax-plain-list">
          {memo.next_quarter_watchlist.map((item, index) => (
            <li key={index}>{item}</li>
          ))}
        </ul>
        <p className="stk-disclaimer">{memo.disclaimer}</p>
      </section>
    </div>
  );
}
