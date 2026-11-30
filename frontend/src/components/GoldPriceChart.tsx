import { useState } from "react";
import type { GoldHistory } from "../api/market";
import { marketDate, marketNumber } from "./marketView";

export function GoldPriceChart({ data }: { data: GoldHistory }) {
  const [inspection, setInspection] = useState<number | null>(null);
  const points = data.points;
  const first = points[0];
  const latest = points[points.length - 1];
  const selected = points[inspection ?? points.length - 1];
  const change = latest.sell - first.sell;
  const direction = change > 0 ? "Tăng" : change < 0 ? "Giảm" : "Không đổi";
  const low = Math.min(...points.map((point) => point.buy));
  const high = Math.max(...points.map((point) => point.sell));
  const padding = Math.max((high - low) * .12, 1);
  const start = Date.parse(first.date);
  const elapsed = Math.max(Date.parse(latest.date) - start, 1);
  const x = (day: string) => (Date.parse(day) - start) / elapsed * 800;
  const y = (price: number) => (high + padding - price) / (high - low + 2 * padding) * 220;
  const path = (field: "buy" | "sell") => points.map((point, index) =>
    `${index ? "L" : "M"}${x(point.date)},${y(point[field])}`).join(" ");
  return (
    <>
      <dl className="market-metrics">
        <div><dt>Tiệm mua vào</dt><dd>{marketNumber(latest.buy, " đồng")}</dd><span>Số tiền bạn nhận khi bán 1 lượng.</span></div>
        <div><dt>Tiệm bán ra</dt><dd>{marketNumber(latest.sell, " đồng")}</dd><span>Số tiền bạn trả khi mua 1 lượng.</span></div>
        <div><dt>Chênh lệch mua–bán</dt><dd>{marketNumber(latest.sell - latest.buy, " đồng")}</dd><span>Mức chênh cho 1 lượng ở báo giá mới nhất.</span></div>
        <div><dt>Giá bán ra {direction.toLowerCase()} trong thời gian có dữ liệu</dt><dd>{marketNumber(Math.abs(change), " đồng")}</dd><span>{direction} {marketNumber(Math.abs(change / first.sell * 100), "%")} so với {marketDate(first.date)}.</span></div>
      </dl>
      <p className="market-muted">Báo giá gần nhất {new Date(latest.quoted_at).toLocaleString("vi-VN", { timeZone: "Asia/Ho_Chi_Minh" })} · Đơn vị trên biểu đồ là triệu đồng/lượng.</p>
      <div className="market-chart-legend">
        <span className="market-gold-buy">━━ Mua vào — bạn bán vàng</span>
        <span className="market-gold-sell">┄┄ Bán ra — bạn mua vàng</span>
      </div>
      <div className="market-plot">
        <div className="market-chart-axis" aria-hidden="true">
          {[high + padding, (high + low) / 2, low - padding].map((value) => <span key={value}>{marketNumber(value / 1_000_000)}</span>)}
        </div>
        <svg viewBox="0 0 800 220" preserveAspectRatio="none" role="img"
          aria-label={`Biểu đồ giá mua vào và bán ra ${data.name} từ ${marketDate(first.date)} đến ${marketDate(latest.date)}, triệu đồng mỗi lượng`}>
          {[0, 110, 220].map((height) => <line key={height} x1="0" x2="800" y1={height} y2={height} className="market-gridline" />)}
          <path d={path("buy")} className="market-gold-buy" fill="none" stroke="currentColor" strokeWidth="2" vectorEffect="non-scaling-stroke" />
          <path d={path("sell")} className="market-gold-sell" fill="none" stroke="currentColor" strokeWidth="2" strokeDasharray="7 4" vectorEffect="non-scaling-stroke" />
          <line x1={x(selected.date)} x2={x(selected.date)} y1="0" y2="220" className="market-marker" />
        </svg>
        <span />
        <div className="market-chart-dates"><span>{marketDate(first.date)}</span><span>{marketDate(latest.date)}</span></div>
      </div>
      <label className="market-inspector">
        <span>Xem giá từng ngày</span>
        <input type="range" min={0} max={points.length - 1} value={inspection ?? points.length - 1}
          aria-valuetext={`${marketDate(selected.date)}, mua vào ${marketNumber(selected.buy)} đồng, bán ra ${marketNumber(selected.sell)} đồng mỗi lượng`}
          onChange={(event) => setInspection(Number(event.target.value))} />
      </label>
      <p className="market-muted" aria-live="polite">
        {marketDate(selected.date)} · Mua vào {marketNumber(selected.buy, " đồng")} · Bán ra {marketNumber(selected.sell, " đồng")}/lượng
      </p>
      <p className="market-muted">Có báo giá của {points.length} ngày từ {marketDate(first.date)} đến {marketDate(latest.date)}.
        {data.missing_days > 0 && " Đường nối đi qua những ngày thiếu báo giá, mức thay đổi được tính giữa ngày đầu và cuối có dữ liệu."}
        {data.failed_days > 0 && ` Có ${data.failed_days} ngày chưa tải được từ nguồn.`}
      </p>
      <p className="market-muted">Nguồn <a href={data.source_url} target="_blank" rel="noreferrer">{data.source}</a> · Báo giá tại TP.HCM.</p>
    </>
  );
}
