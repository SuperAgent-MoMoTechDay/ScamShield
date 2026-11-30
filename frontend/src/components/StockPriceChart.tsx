import { useState } from "react";
import type { StockBar } from "../api/market";
import { marketDate, marketNumber } from "./marketView";

const RANGES = [20, 60, 120];
const PLOT_WIDTH = 800;
const PLOT_HEIGHT = 220;

export function StockPriceChart({ series }: { series: StockBar[] }) {
  const [range, setRange] = useState(60);
  const [inspection, setInspection] = useState<number | null>(null);
  const points = series.slice(-range);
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

  return (
    <>
      <div className="market-chart-controls">
        <dl className="market-chart-price">
          <dt>Giá đóng cửa · {marketDate(activeBar.date)}</dt>
          <dd>{marketNumber(activeBar.close, " ₫")}</dd>
        </dl>
        <div className="market-ranges" aria-label="Số phiên trên biểu đồ" role="group">
          {RANGES.map((period) => (
            <button
              type="button"
              key={period}
              aria-pressed={period === range}
              onClick={() => {
                setRange(period);
                setInspection(null);
              }}
            >
              {period} phiên
            </button>
          ))}
        </div>
      </div>
      <div className="market-plot">
        <div className="market-chart-axis" aria-hidden="true">
          {ticks.map((tick) => <span key={tick}>{marketNumber(tick / 1000)}k</span>)}
        </div>
        <svg
          viewBox={`0 0 ${PLOT_WIDTH} ${PLOT_HEIGHT}`}
          preserveAspectRatio="none"
          role="img"
          aria-label={`Biểu đồ giá đóng cửa theo VND từ ${marketDate(points[0].date)} đến ${marketDate(points[last].date)}`}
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
    </>
  );
}
