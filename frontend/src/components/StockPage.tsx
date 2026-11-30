import { useCallback, useEffect, useMemo, useRef, useState, type ComponentProps } from "react";
import { ArrowRight, ChartLineUp, MagnifyingGlass, Newspaper } from "@phosphor-icons/react";
import {
  analyzeStock, getStockChart, getStockNews, getStockUniverse,
  type StockAnalysis, type StockListing, type StockNews,
} from "../api/market";
import { MarketDigest } from "./MarketDigest";
import { MarketStatus } from "./MarketStatus";
import { StockPriceChart } from "./StockPriceChart";
import { WorkspaceShell } from "./WorkspaceShell";
import { marketDate, marketNumber, useMarketData, useMarketTitle, type MarketData } from "./marketView";
import "./MarketPage.css";

type PageProps = Pick<ComponentProps<typeof WorkspaceShell>,
  "session" | "onNavigate" | "onOpenAuth" | "onOpenCashflow" | "onLogout">;

function StockChartPanel({ stock }: { stock: StockListing }) {
  const loadChart = useCallback((signal: AbortSignal) => getStockChart(stock.symbol, signal), [stock.symbol]);
  const chart = useMarketData(loadChart);

  return (
    <section className="market-panel" aria-labelledby="stock-chart-heading">
      <header className="market-panel-header">
        <div className="market-panel-title">
          <ChartLineUp size={24} aria-hidden="true" />
          <div>
            <h2 id="stock-chart-heading">{stock.symbol} · {stock.exchange}</h2>
            <p>{stock.company_name} · {stock.sector}</p>
          </div>
        </div>
        {chart.result.status === "ready" && (
          <span className="market-source">
            {chart.result.data.source === "market" ? "Dữ liệu phiên giao dịch" : "Dữ liệu lưu gần nhất"}
            {" · "}{marketDate(chart.result.data.as_of_date)}
          </span>
        )}
      </header>
      {chart.result.status === "ready" && chart.result.data.chart_series.length > 0 ? (
        <StockPriceChart series={chart.result.data.chart_series} />
      ) : (
        <MarketStatus result={chart.result} loading="Đang tải lịch sử giá…" onRetry={chart.retry} />
      )}
    </section>
  );
}

function StockResults({ stock, report, news }: {
  stock: StockListing;
  report: MarketData<StockAnalysis>;
  news: MarketData<StockNews>;
}) {
  return (
    <div className="market-report-grid">
      <section className="market-panel" aria-labelledby="stock-report-heading">
        <header className="market-panel-header">
          <div>
            <h2 id="stock-report-heading">Phân tích {stock.symbol}</h2>
            {report.result.status === "ready" && (
              <p>Dữ liệu phân tích đến {marketDate(report.result.data.as_of_date)}</p>
            )}
          </div>
        </header>
        {report.result.status === "ready" ? (
          <>
            <dl className="market-metrics">
              <div>
                <dt>Sức khỏe doanh nghiệp</dt>
                <dd>{marketNumber(report.result.data.fundamental_scorecard.overall_score, "/100")}</dd>
                <span>{report.result.data.fundamental_scorecard.rating_vi}</span>
                <p className="market-muted">Điểm tổng hợp từ báo cáo tài chính. Điểm cao hơn thể hiện nền tảng doanh nghiệp tốt hơn theo bộ tiêu chí.</p>
              </div>
              <div>
                <dt>Mức dao động giá — quy đổi theo năm</dt>
                <dd>{marketNumber(report.result.data.quant_metrics.annualized_volatility_pct, "%")}</dd>
                <p className="market-muted">Tính từ những lần giá lên xuống đã xảy ra, quy đổi về một năm để so sánh. Số lớn hơn thể hiện giá dao động mạnh hơn.</p>
              </div>
              <div>
                <dt>Mức giảm lớn nhất từ đỉnh trong 1 năm</dt>
                <dd>{marketNumber(report.result.data.quant_metrics.max_drawdown_1y_pct == null ? null : Math.abs(report.result.data.quant_metrics.max_drawdown_1y_pct), "%")}</dd>
                <p className="market-muted">Mức giảm sâu nhất từ một đỉnh giá xuống đáy sau đó trong dữ liệu một năm.</p>
              </div>
            </dl>
            <h3>Cảnh báo rủi ro</h3>
            {report.result.data.risk_flags.length > 0 ? (
              <ul className="market-risk-list">
                {report.result.data.risk_flags.map((flag) => (
                  <li key={flag.rule_id}>
                    <strong>{flag.title}</strong>
                    <details><summary>Xem số liệu dẫn đến cảnh báo</summary><p>{flag.detail}</p></details>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="market-muted">Bộ quy tắc chưa ghi nhận cảnh báo trong dữ liệu phân tích.</p>
            )}
          </>
        ) : <MarketStatus result={report.result} loading="Đang chạy phân tích…" onRetry={report.retry} />}
      </section>

      <section className="market-panel" aria-labelledby="stock-news-heading">
        <header className="market-panel-header">
          <div className="market-panel-title">
            <Newspaper size={23} aria-hidden="true" />
            <div>
              <h2 id="stock-news-heading">Bản tin {stock.symbol}</h2>
              <p>
                {news.result.status === "ready"
                  ? `Tổng hợp từ web · ${marketDate(news.result.data.date)}`
                  : "Tổng hợp từ web theo ngày"}
              </p>
            </div>
          </div>
        </header>
        {news.result.status === "ready"
          ? <MarketDigest text={news.result.data.stock_info} />
          : <MarketStatus result={news.result} loading="Đang lấy bản tin hôm nay…" onRetry={news.retry} />}
      </section>
    </div>
  );
}

export function StockPage(props: PageProps) {
  useMarketTitle("Phân tích cổ phiếu");
  const universe = useMarketData(getStockUniverse);
  const [filter, setFilter] = useState("");
  const [selectedSymbol, setSelectedSymbol] = useState("FPT");
  const [query, setQuery] = useState<{ stock: StockListing } | null>(null);
  const picker = useRef<HTMLDetailsElement>(null);
  const results = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (query) results.current?.focus();
  }, [query]);
  const stocks = universe.result.status === "ready" ? universe.result.data.items : [];
  const stock = stocks.find((item) => item.symbol === selectedSymbol) ?? stocks[0];
  const loadReport = useMemo(() => query && ((signal: AbortSignal) => analyzeStock(query.stock.symbol, signal)), [query]);
  const loadNews = useMemo(() => query && ((signal: AbortSignal) => getStockNews(query.stock, signal)), [query]);
  const report = useMarketData(loadReport);
  const news = useMarketData(loadNews);
  const queried = query !== null && query.stock.symbol === stock?.symbol;
  const querying = queried && (report.result.status === "loading" || news.result.status === "loading");
  const term = filter.trim().toLocaleLowerCase("vi");
  const matches = stocks.filter((item) =>
    item.symbol.toLowerCase().includes(term) || item.company_name.toLocaleLowerCase("vi").includes(term)
  );

  const selectStock = (item: StockListing) => {
    if (item.symbol !== stock?.symbol) setQuery(null);
    setSelectedSymbol(item.symbol);
  };

  const confirmStock = (item: StockListing) => {
    selectStock(item);
    setFilter("");
    if (picker.current) {
      picker.current.open = false;
      picker.current.querySelector("summary")?.focus();
    }
  };

  return (
    <WorkspaceShell
      {...props}
      activeNav="stocks"
      title="Phân tích cổ phiếu"
      subtitle="Chọn một mã để xem biểu đồ. Bấm Xem phân tích để đọc đánh giá doanh nghiệp và bản tin theo mã."
    >
      <div className="market-page market-stack">
        <section className="market-panel market-search-panel" aria-labelledby="stock-search-heading">
          <h2 id="stock-search-heading">Chọn cổ phiếu</h2>
          {stock && (
            <div className="market-stock-controls">
              <details className="market-stock-picker" ref={picker}>
                <summary>
                  <strong>Danh sách {stocks.length} mã cổ phiếu</strong>
                  <span>Đang xem {stock.symbol} · {stock.exchange}</span>
                </summary>
                <div className="market-search-field">
                  <MagnifyingGlass size={20} aria-hidden="true" />
                  <input type="search" aria-label="Tìm theo mã hoặc tên công ty" value={filter}
                    placeholder="Tìm theo mã hoặc tên công ty"
                    onChange={(event) => {
                      const value = event.target.value;
                      setFilter(value);
                      const exact = stocks.find((item) => item.symbol === value.trim().toUpperCase());
                      if (exact) selectStock(exact);
                    }}
                    onKeyDown={(event) => {
                      if (event.key === "Enter" && matches.length === 1) {
                        event.preventDefault();
                        confirmStock(matches[0]);
                      }
                    }} />
                </div>
                <p className="market-muted" role="status">
                  {matches.length ? `Hiển thị ${matches.length} trên ${stocks.length} mã` : "Không tìm thấy mã hoặc tên công ty phù hợp."}
                </p>
                {matches.length > 0 && (
                  <ul className="market-stock-list">
                    {matches.map((item) => (
                      <li key={item.symbol}>
                        <button type="button" aria-pressed={item.symbol === stock.symbol} onClick={() => confirmStock(item)}>
                          <strong>{item.symbol}</strong><span>{item.company_name}</span><small>{item.exchange}</small>
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
              </details>
              <button className="market-primary" type="button" disabled={querying} onClick={() => setQuery({ stock })}>
                {querying ? "Đang phân tích…" : "Xem phân tích"} <ArrowRight size={17} aria-hidden="true" />
              </button>
            </div>
          )}
          <MarketStatus result={universe.result} loading="Đang tải danh sách VN50…" onRetry={universe.retry} />
          {universe.result.status === "ready" && !stock && <p className="market-muted">Danh sách cổ phiếu hiện chưa có dữ liệu.</p>}
        </section>
        {stock && <StockChartPanel key={stock.symbol} stock={stock} />}
        {stock && queried && <div ref={results} tabIndex={-1} role="region" aria-label={`Kết quả phân tích ${stock.symbol}`} className="market-results"><StockResults stock={stock} report={report} news={news} /></div>}
      </div>
    </WorkspaceShell>
  );
}
