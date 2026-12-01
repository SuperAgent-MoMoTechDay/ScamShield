import { useMemo, useState } from "react";
import type { StockBar, StockQuantTrend } from "../api/market";
import { formatDecimalVi } from "../utils/formatters";
import { marketDate, marketNumber } from "./marketView";
import { HelpTip } from "./workspace/HelpTip";
import { RSI_ZONE_META, STOCK_HELP, TREND_META, formatSignedPct } from "./stock/stockLabels";

const RANGES = [
  { days: 30, label: "1 tháng" },
  { days: 90, label: "3 tháng" },
  { days: 180, label: "6 tháng" },
  { days: 365, label: "1 năm" },
];
const PLOT_WIDTH = 800;
const PLOT_HEIGHT = 220;

function computeSma(series: StockBar[], window: number): Array<number | null> {
  const result: Array<number | null> = new Array(series.length).fill(null);
  let runningSum = 0;
  for (let i = 0; i < series.length; i += 1) {
    runningSum += series[i].close;
    if (i >= window) {
      runningSum -= series[i - window].close;
    }
    if (i >= window - 1) {
      result[i] = runningSum / window;
    }
  }
  return result;
}

export function StockPriceChart({
  series,
  trend,
}: {
  series: StockBar[];
  trend?: StockQuantTrend | null;
}) {
  const [range, setRange] = useState(90);
  const [inspection, setInspection] = useState<number | null>(null);
  const [showMa20, setShowMa20] = useState(true);
  const [showMa50, setShowMa50] = useState(false);

  const { ma20Full, ma50Full } = useMemo(
    () => ({
      ma20Full: computeSma(series, 20),
      ma50Full: computeSma(series, 50),
    }),
    [series],
  );

  const cutoff = Date.parse(series[series.length - 1].date) - range * 86400000;
  const startIndex = Math.max(
    0,
    series.findIndex((point) => Date.parse(point.date) >= cutoff),
  );
  const points = series.slice(startIndex);
  const ma20Slice = ma20Full.slice(startIndex);
  const ma50Slice = ma50Full.slice(startIndex);

  const visibleValues: number[] = points.map((p) => p.close);
  if (showMa20) {
    for (const v of ma20Slice) if (v != null) visibleValues.push(v);
  }
  if (showMa50) {
    for (const v of ma50Slice) if (v != null) visibleValues.push(v);
  }

  const low = Math.min(...visibleValues);
  const high = Math.max(...visibleValues);
  const padding = Math.max((high - low) * 0.12, high * 0.005, 1);
  const min = low - padding;
  const max = high + padding;
  const x = (index: number) => (index * PLOT_WIDTH) / Math.max(points.length - 1, 1);
  const y = (price: number) => ((max - price) * PLOT_HEIGHT) / (max - min);
  const path = points
    .map((point, index) => `${index === 0 ? "M" : "L"}${x(index)},${y(point.close)}`)
    .join(" ");

  const buildOverlayPath = (values: Array<number | null>) => {
    const parts: string[] = [];
    let drawing = false;
    values.forEach((val, idx) => {
      if (val == null) {
        drawing = false;
        return;
      }
      parts.push(`${drawing ? "L" : "M"}${x(idx)},${y(val)}`);
      drawing = true;
    });
    return parts.join(" ");
  };

  const ma20Path = showMa20 ? buildOverlayPath(ma20Slice) : "";
  const ma50Path = showMa50 ? buildOverlayPath(ma50Slice) : "";

  const last = points.length - 1;
  const activeIndex = Math.min(inspection ?? last, last);
  const activeBar = points[activeIndex];
  const activeMa20 = ma20Slice[activeIndex];
  const activeMa50 = ma50Slice[activeIndex];
  const ticks = [max, (max + min) / 2, min];
  const change = points[last].close - points[0].close;
  const direction = change > 0 ? "Tăng" : change < 0 ? "Giảm" : "Không đổi";

  const trendMeta = trend?.trend_regime ? TREND_META[trend.trend_regime] : null;
  const rsiMeta = trend?.rsi_zone ? RSI_ZONE_META[trend.rsi_zone] : null;

  return (
    <>
      <div className="market-chart-controls">
        <dl className="market-chart-price">
          <dt>Giá cuối phiên · {marketDate(activeBar.date)}</dt>
          <dd>{marketNumber(activeBar.close, " đồng/cổ phiếu")}</dd>
        </dl>
        <div className="stk-chart-toolbar">
          <div className="ax-inline-label">
            <div className="market-ranges" aria-label="Đường giá trung bình" role="group">
              <button
                type="button"
                aria-pressed={showMa20}
                onClick={() => setShowMa20((prev) => !prev)}
              >
                TB 20 phiên
              </button>
              <button
                type="button"
                aria-pressed={showMa50}
                onClick={() => setShowMa50((prev) => !prev)}
              >
                TB 50 phiên
              </button>
            </div>
            <HelpTip
              label="Giải thích về đường giá trung bình 20 phiên và 50 phiên"
              content={STOCK_HELP.maOverlay}
            />
          </div>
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
      </div>

      {trend && (
        <div className="ax-chart-signals" aria-label="Tín hiệu xu hướng nhanh">
          {trendMeta && (
            <span className="ax-inline-label">
              <span className={`ax-dot is-${trendMeta.tone}`} aria-hidden="true" />
              <span>
                Xu hướng: <strong>{trendMeta.label}</strong>
              </span>
            </span>
          )}
          {trend.rsi_14 != null && (
            <>
              <span className="ax-sep" aria-hidden="true">·</span>
              <span className="ax-inline-label">
                <span>
                  Nhịp mua/bán (RSI):{" "}
                  <strong className="ws-num">{formatDecimalVi(trend.rsi_14)}</strong>
                  {rsiMeta ? ` (${rsiMeta.label})` : ""}
                </span>
                <HelpTip label="Giải thích về chỉ báo RSI" content={STOCK_HELP.rsi} />
              </span>
            </>
          )}
          {trend.ma200_vnd != null && (
            <>
              <span className="ax-sep" aria-hidden="true">·</span>
              <span>
                So với TB 1 năm: <strong className="ws-num">{formatSignedPct(trend.ma200_gap_pct)}</strong>
              </span>
            </>
          )}
        </div>
      )}

      <p className="market-trend">
        {direction} {marketNumber(Math.abs(change), " đồng/cổ phiếu")} (
        {marketNumber(Math.abs((change / points[0].close) * 100), "%")}) từ{" "}
        {marketDate(points[0].date)} đến {marketDate(points[last].date)}.
      </p>

      <div className="market-chart-legend">
        <span className="stk-legend-price">━━ Giá đóng cửa</span>
        {showMa20 && (
          <span className="stk-legend-ma20">
            ┄┄ TB 20 phiên{activeMa20 != null ? ` (${marketNumber(activeMa20, " ₫")})` : ""}
          </span>
        )}
        {showMa50 && (
          <span className="stk-legend-ma50">
            ┄┄ TB 50 phiên{activeMa50 != null ? ` (${marketNumber(activeMa50, " ₫")})` : ""}
          </span>
        )}
        <span className="market-muted" style={{ margin: 0 }}>
          Khối lượng phiên chọn: {activeBar.volume.toLocaleString("vi-VN")} cp · Trục giá: nghìn đồng/cp
        </span>
      </div>

      <div className="market-plot">
        <div className="market-chart-axis" aria-hidden="true">
          {ticks.map((tick) => (
            <span key={tick}>{marketNumber(tick / 1000)}</span>
          ))}
        </div>
        <svg
          viewBox={`0 0 ${PLOT_WIDTH} ${PLOT_HEIGHT}`}
          preserveAspectRatio="none"
          role="img"
          aria-label={`Biểu đồ giá cuối phiên, nghìn đồng mỗi cổ phiếu, từ ${marketDate(points[0].date)} đến ${marketDate(points[last].date)}`}
        >
          <defs>
            <linearGradient id="market-price-fill" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="currentColor" stopOpacity=".14" />
              <stop offset="100%" stopColor="currentColor" stopOpacity=".01" />
            </linearGradient>
          </defs>
          {[0, PLOT_HEIGHT / 2, PLOT_HEIGHT].map((height) => (
            <line key={height} x1="0" x2={PLOT_WIDTH} y1={height} y2={height} className="market-gridline" />
          ))}
          <path d={`${path} L${x(last)},${PLOT_HEIGHT} L0,${PLOT_HEIGHT} Z`} fill="url(#market-price-fill)" />
          <path d={path} fill="none" stroke="currentColor" strokeWidth="2.3" vectorEffect="non-scaling-stroke" />
          {ma20Path && (
            <path
              d={ma20Path}
              fill="none"
              className="stk-line-ma20"
              strokeWidth="1.6"
              strokeDasharray="6 4"
              vectorEffect="non-scaling-stroke"
            />
          )}
          {ma50Path && (
            <path
              d={ma50Path}
              fill="none"
              className="stk-line-ma50"
              strokeWidth="1.6"
              strokeDasharray="3 4"
              vectorEffect="non-scaling-stroke"
            />
          )}
          <line
            x1={x(activeIndex)}
            x2={x(activeIndex)}
            y1={y(activeBar.close)}
            y2={PLOT_HEIGHT}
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
          <span>Xem giá từng phiên</span>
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
      <p className="market-muted">
        Biểu đồ hiển thị {points.length} phiên có giao dịch (bỏ qua ngày nghỉ).
      </p>
    </>
  );
}
