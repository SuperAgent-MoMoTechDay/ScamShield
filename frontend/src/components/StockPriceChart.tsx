import { useState } from "react";
import type { StockBar } from "../api/market";
import { marketDate, marketNumber } from "./marketView";

const RANGES = [
  { days: 30, label: "1 tháng" }, { days: 90, label: "3 tháng" },
  { days: 180, label: "6 tháng" }, { days: 365, label: "1 năm" },
];
const PLOT_WIDTH = 800;
const PLOT_HEIGHT = 220;

export function StockPriceChart({ series }: { series: StockBar[] }) {
  const [range, setRange] = useState(30);
  const [inspection, setInspection] = useState<number | null>(null);
  const cutoff = Date.parse(series[series.length - 1].date) - range * 86400000;
  const points = series.filter((point) => Date.parse(point.date) >= cutoff);
  const low = Math.min(...points.map((point) => point.close));
  const high = Math.max(...points.map((point) => point.close));
  const padding = Math.max((high - low) * 0.12, high * 0.005, 1);
  const min = low - padding;
  const max = high + padding;
  const x = (index: number) => (index * PLOT_WIDTH) / Math.max(points.length - 1, 1);
  const y = (price: number) => ((max - price) * PLOT_HEIGHT) / (max - min);
  const path = points.map((point, index) => `${index === 0 ? "M" : "L"}${x(index)},${y(point.close)}`).join(" ");
  const last = points.length - 1;
  const activeIndex = inspection ?? last;
  const activeBar = points[activeIndex];
  const ticks = [max, (max + min) / 2, min];
  const change = points[last].close - points[0].close;
  const direction = change > 0 ? "Tăng" : change < 0 ? "Giảm" : "Không đổi";

  return (
    <>
      <div className="market-chart-controls">
        <dl className="market-chart-price">
          <dt>Giá cuối phiên · {marketDate(activeBar.date)}</dt>
          <dd>{marketNumber(activeBar.close, " đồng/cổ phiếu")}</dd>
        </dl>
        <div className="market-ranges" aria-label="Thời gian xem giá cổ phiếu" role="group">
          {RANGES.map((period) => (
            <button
              type="button"
              key={period.days}
              aria-pressed={period.days === range}
              onClick={() => {
                setRange(period.days);
                setInspection(null);
              }}
            >
              {period.label}
            </button>
          ))}
        </div>
      </div>
      <p className="market-trend">
        {direction} {marketNumber(Math.abs(change), " đồng/cổ phiếu")} ({marketNumber(Math.abs(change / points[0].close * 100), "%")})
        {" "}từ {marketDate(points[0].date)} đến {marketDate(points[last].date)}.
      </p>
      <p className="market-muted">Giá cuối mỗi phiên giao dịch · Trục giá tính bằng nghìn đồng/cổ phiếu.</p>
      <div className="market-plot">
        <div className="market-chart-axis" aria-hidden="true">
          {ticks.map((tick) => <span key={tick}>{marketNumber(tick / 1000)}</span>)}
        </div>
        <svg
          viewBox={`0 0 ${PLOT_WIDTH} ${PLOT_HEIGHT}`}
          preserveAspectRatio="none"
          role="img"
          aria-label={`Biểu đồ giá cuối phiên, nghìn đồng mỗi cổ phiếu, từ ${marketDate(points[0].date)} đến ${marketDate(points[last].date)}`}
        >
          <defs>
            <linearGradient id="market-price-fill" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="currentColor" stopOpacity=".17" />
              <stop offset="100%" stopColor="currentColor" stopOpacity=".015" />
            </linearGradient>
          </defs>
          {[0, PLOT_HEIGHT / 2, PLOT_HEIGHT].map((height) => (
            <line key={height} x1="0" x2={PLOT_WIDTH} y1={height} y2={height} className="market-gridline" />
          ))}
          <path d={`${path} L${x(last)},${PLOT_HEIGHT} L0,${PLOT_HEIGHT} Z`} fill="url(#market-price-fill)" />
          <path d={path} fill="none" stroke="currentColor" strokeWidth="2.4" vectorEffect="non-scaling-stroke" />
          <line
            x1={x(activeIndex)} x2={x(activeIndex)}
            y1={y(activeBar.close)} y2={PLOT_HEIGHT}
            className="market-marker"
          />
        </svg>
        <span />
        <div className="market-chart-dates" aria-hidden="true">
          <span>{marketDate(points[0].date)}</span>
          <span>{marketDate(points[last].date)}</span>
        </div>
      </div>
      {points.length > 1 && (
        <label className="market-inspector">
          <span>Xem giá theo phiên</span>
          <input
            type="range"
            min={0}
            max={last}
            value={activeIndex}
            aria-valuetext={`${marketDate(activeBar.date)}, ${marketNumber(activeBar.close, " đồng")}`}
            onChange={(event) => setInspection(Number(event.target.value))}
          />
        </label>
      )}
      <p className="market-muted">Biểu đồ dùng {points.length} phiên có dữ liệu. Các ngày nghỉ giao dịch được bỏ qua.</p>
    </>
  );
}
