import { useCallback, useState, type ComponentProps } from "react";
import { Coins } from "@phosphor-icons/react";
import { getGoldHistory, getGoldMarket } from "../api/market";
import { GoldPriceChart } from "./GoldPriceChart";
import { MarketDigest } from "./MarketDigest";
import { MarketStatus } from "./MarketStatus";
import { WorkspaceShell } from "./WorkspaceShell";
import { useMarketData, useMarketTitle } from "./marketView";
import "./MarketPage.css";

type PageProps = Pick<ComponentProps<typeof WorkspaceShell>,
  "session" | "onNavigate" | "onOpenAuth" | "onOpenCashflow" | "onLogout">;

const PERIODS = [
  { days: 30, label: "1 tháng" },
  { days: 90, label: "3 tháng" },
  { days: 180, label: "6 tháng" },
  { days: 365, label: "1 năm" },
];

export function GoldPage(props: PageProps) {
  useMarketTitle("Thị trường vàng");
  const [product, setProduct] = useState("sjc");
  const [days, setDays] = useState(30);
  const loadHistory = useCallback((signal: AbortSignal) => getGoldHistory(product, days, signal), [product, days]);
  const history = useMarketData(loadHistory);
  const news = useMarketData(getGoldMarket);

  return (
    <WorkspaceShell {...props} activeNav="gold" title="Thị trường vàng"
      subtitle="Xem giá mua, bán và mức tăng giảm của vàng trong khoảng thời gian bạn chọn.">
      <div className="market-page market-gold-view">
        <section className="market-panel" aria-labelledby="gold-history-heading">
          <header className="market-panel-header">
            <div className="market-panel-title">
              <Coins size={24} aria-hidden="true" />
              <div><h2 id="gold-history-heading">Giá vàng và xu hướng</h2>
                <p>Chọn sản phẩm để xem lịch sử giá do PNJ công bố.</p></div>
            </div>
          </header>
          <div className="market-history-controls">
            <div className="market-product-field">
              <label htmlFor="gold-product">Loại vàng</label>
              <select id="gold-product" value={product} onChange={(event) => setProduct(event.target.value)}>
                <option value="sjc">Vàng miếng SJC</option>
                <option value="pnj-ring">Nhẫn trơn PNJ 9999</option>
              </select>
            </div>
            <div className="market-ranges" role="group" aria-label="Thời gian xem giá vàng">
              {PERIODS.map((period) => (
                <button key={period.days} type="button" aria-pressed={period.days === days}
                  onClick={() => setDays(period.days)}>{period.label}</button>
              ))}
            </div>
          </div>
          {history.result.status === "ready"
            ? <GoldPriceChart key={product + days} data={history.result.data} />
            : <MarketStatus result={history.result} loading="Đang tải lịch sử giá từ PNJ. Khoảng thời gian dài có thể cần thêm thời gian…" onRetry={history.retry} />}
        </section>
        <section className="market-panel" aria-labelledby="gold-news-heading">
          <header className="market-panel-header">
            <h2 id="gold-news-heading">Bản tin thị trường vàng</h2>
          </header>
          {news.result.status === "ready"
            ? <MarketDigest text={news.result.data.gold_info} foldNews />
            : <MarketStatus result={news.result} loading="Đang tải bản tin vàng…" onRetry={news.retry} />}
        </section>
      </div>
    </WorkspaceShell>
  );
}
