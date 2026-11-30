import { useEffect, useRef, useState, type ComponentProps, type FormEvent } from "react";
import { ArrowRight, Calculator, Coins } from "@phosphor-icons/react";
import { analyzeGold, getGoldMarket, type GoldAnalysis, type GoldFeed } from "../api/market";
import { MarketDigest } from "./MarketDigest";
import { MarketStatus } from "./MarketStatus";
import { WorkspaceShell } from "./WorkspaceShell";
import { marketDate, marketError, marketNumber, useMarketData, useMarketTitle, type MarketResult } from "./marketView";
import "./MarketPage.css";

type PageProps = Pick<ComponentProps<typeof WorkspaceShell>,
  "session" | "onNavigate" | "onOpenAuth" | "onOpenCashflow" | "onLogout">;

const GOLD_TYPES = ["Vàng miếng SJC", "Vàng nhẫn 9999", "Loại vàng khác"];
const WEIGHT_UNITS = ["lượng", "chỉ", "gram"];
const AMOUNT_SCALES = [10_000, 100_000, 1_000_000];
const AMOUNT_ERROR = "Nhập số nguyên dương tối đa 14 chữ số, ví dụ 20.000.000 đồng.";

function parseInvestmentAmount(input: string): string | null {
  const trimmed = input.trim();
  if (!trimmed) return "";
  if (!/^(?:\d+|\d{1,3}(?:\.\d{3})+)$/.test(trimmed)) return null;
  const digits = trimmed.replace(/\./g, "").replace(/^0+/, "");
  return digits && digits.length <= 14 ? digits : null;
}

const RISK_METHODS: Record<string, string> = {
  garch_monte_carlo: "Mô phỏng GARCH / Monte Carlo",
  historical: "Ước tính từ dữ liệu lịch sử",
  unavailable: "Chưa đủ dữ liệu để ước tính VaR và CVaR",
};

function GoldReport({ data, horizon }: { data: GoldAnalysis; horizon: number }) {
  const { summary, series_metadata: feed, cash_stress: cashStress } = data;
  const priceUnit = ` ${feed.currency}/${feed.weight_unit}`;
  const ratio = (value: number | null) => marketNumber(value === null ? null : value * 100, "%");

  return (
    <div className="market-gold-report" role="region" aria-label="Kết quả định lượng">
      <h3>Kết quả định lượng</h3>
      <p className="market-muted">
        {feed.gold_type} · {feed.source} · {feed.observation_count} quan sát đến {marketDate(summary.as_of_date)}
      </p>
      <dl className="market-metrics">
        <div><dt>Giá mua vào</dt><dd>{marketNumber(summary.buy_price, priceUnit)}</dd></div>
        <div><dt>Giá bán ra</dt><dd>{marketNumber(summary.sell_price, priceUnit)}</dd></div>
        <div><dt>Chênh lệch mua–bán</dt><dd>{ratio(summary.spread_ratio)}</dd></div>
        <div><dt>Ngưỡng lỗ ở mức tin cậy 95% · {horizon} kỳ</dt><dd>{ratio(summary.selected_risk.var)}</dd></div>
        <div><dt>Lỗ trung bình trong 5% kịch bản xấu nhất</dt><dd>{ratio(summary.selected_risk.cvar)}</dd></div>
        {cashStress && (
          <div>
            <dt>Lỗ nếu bán ngay</dt>
            <dd>{marketNumber(cashStress.immediate_exit_loss, ` ${feed.currency}`)}</dd>
          </div>
        )}
      </dl>
      <p className="market-muted">{RISK_METHODS[summary.selected_risk.method]}</p>
    </div>
  );
}

function GoldQuantForm() {
  const [fileName, setFileName] = useState("");
  const [amountInput, setAmountInput] = useState("");
  const [amountError, setAmountError] = useState(false);
  const [result, setResult] = useState<MarketResult<{ data: GoldAnalysis; horizon: number }> | null>(null);
  const request = useRef<AbortController | null>(null);
  const amountField = useRef<HTMLInputElement>(null);
  const amount = parseInvestmentAmount(amountInput);
  const amountSuggestions = amount && /^\d{1,3}$/.test(amountInput.trim())
    ? AMOUNT_SCALES.map((scale) => Number(amount) * scale)
    : [];
  useEffect(() => () => request.current?.abort(), []);

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (request.current) return;
    if (amount === null) {
      setAmountError(true);
      setResult(null);
      amountField.current?.focus();
      return;
    }
    const form = new FormData(event.currentTarget);
    const file = form.get("quotes");
    if (!(file instanceof File) || file.size === 0 || file.size > 500_000) {
      setResult({ status: "error", message: "Chọn tệp CSV có dữ liệu và tối đa 500 KB." });
      return;
    }

    const feed: GoldFeed = {
      gold_type: String(form.get("gold_type")),
      market: "Việt Nam",
      source: "Tệp CSV tải lên",
      currency: "VND",
      weight_unit: String(form.get("weight_unit")),
    };
    const horizon = Number(form.get("horizon"));
    const controller = new AbortController();
    request.current = controller;
    setResult({ status: "loading" });
    try {
      const csv = await file.text();
      const data = await analyzeGold(feed, csv, horizon, amount, controller.signal);
      if (!controller.signal.aborted) setResult({ status: "ready", data: { data, horizon } });
    } catch (error) {
      if (!controller.signal.aborted) setResult({ status: "error", message: marketError(error) });
    } finally {
      request.current = null;
    }
  };

  return (
    <section className="market-panel market-quant-panel" id="gold-quant" aria-labelledby="gold-quant-heading">
      <header className="market-panel-header">
        <div className="market-panel-title">
          <Calculator size={24} aria-hidden="true" />
          <div>
            <h2 id="gold-quant-heading">Đo rủi ro theo lịch sử giá</h2>
            <p>Tính chênh lệch mua–bán và ước tính mức lỗ theo số kỳ quan sát.</p>
          </div>
        </div>
      </header>
      <form className="market-gold-form" onSubmit={submit}>
        <label className="market-full-field market-upload">
          <span>Tệp lịch sử giá (CSV)</span>
          <span className="market-upload-control"><strong>Chọn tệp CSV</strong><span>{fileName || "Chưa chọn tệp"}</span></span>
          <input name="quotes" type="file" aria-label="Chọn tệp lịch sử giá" accept=".csv,text/csv" aria-describedby="gold-csv-hint" onChange={(event) => setFileName(event.target.files?.[0]?.name ?? "")} />
        </label>
        <p className="market-full-field market-muted" id="gold-csv-hint">
          Cần ít nhất hai ngày giá, tối đa 500 KB. Ba cột gồm ngày (<code>date</code>, ví dụ 2026-11-29), giá mua vào (<code>buy_price</code>) và giá bán ra (<code>sell_price</code>).
          Giá trong tệp dùng đồng Việt Nam (VND), ví dụ 135 triệu đồng ghi là <code>135000000</code>.
        </p>
        <label>
          <span>Loại vàng trong tệp</span>
          <select name="gold_type" defaultValue={GOLD_TYPES[0]}>
            {GOLD_TYPES.map((type) => <option key={type}>{type}</option>)}
          </select>
        </label>
        <label>
          <span>Đơn vị tính giá trong tệp</span>
          <select name="weight_unit" defaultValue="lượng">
            {WEIGHT_UNITS.map((unit) => <option key={unit} value={unit}>Đồng/{unit}</option>)}
          </select>
        </label>
        <label>
          <span>Kỳ phân tích</span>
          <select name="horizon" defaultValue={21}>
            {[1, 5, 21, 63].map((count) => <option key={count} value={count}>{count} kỳ</option>)}
          </select>
        </label>
        <div className="market-amount-field">
          <label>
            <span>Số tiền dự kiến (đồng) · tùy chọn</span>
            <input
              ref={amountField}
              name="amount"
              type="text"
              inputMode="numeric"
              autoComplete="off"
              placeholder="Ví dụ 20.000.000"
              aria-describedby={amountError ? "gold-amount-error" : "gold-amount-hint"}
              aria-invalid={amountError || undefined}
              value={amountInput}
              onChange={(event) => {
                setAmountInput(event.target.value);
                setAmountError(false);
              }}
            />
          </label>
          <p id="gold-amount-hint">Nhập số tiền hoặc gõ vài chữ số để xem gợi ý. Có thể để trống.</p>
          {amountError && <p id="gold-amount-error" role="alert">{AMOUNT_ERROR}</p>}
          {amountSuggestions.length > 0 && (
            <div className="market-amount-suggestions" role="group" aria-label="Số tiền gợi ý">
              {amountSuggestions.map((suggestion) => (
                <button key={suggestion} className="market-secondary" type="button" onClick={() => {
                  setAmountInput(marketNumber(suggestion));
                  amountField.current?.focus();
                }}>
                  {marketNumber(suggestion, " đồng")}
                </button>
              ))}
            </div>
          )}
        </div>
        <button className="market-primary market-full-field" type="submit" disabled={result?.status === "loading"}>
          Phân tích tệp giá <ArrowRight size={17} aria-hidden="true" />
        </button>
      </form>
      {result?.status === "ready" && <GoldReport {...result.data} />}
      {result && <MarketStatus result={result} loading="Đang phân tích tệp giá…" />}
    </section>
  );
}

export function GoldPage(props: PageProps) {
  useMarketTitle("Thị trường vàng");
  const market = useMarketData(getGoldMarket);
  const [view, setView] = useState<"prices" | "file">(() => window.location.hash === "#gold-quant" ? "file" : "prices");

  return (
    <WorkspaceShell
      {...props}
      activeNav="gold"
      title="Thị trường vàng"
      subtitle="So sánh giá mua, bán trong nước và xem những tin có thể ảnh hưởng đến giá vàng."
    >
      <div className="market-page market-gold-view">
        <div className="market-view-switch" role="group" aria-label="Nội dung về vàng">
          <button aria-pressed={view === "prices"} onClick={() => setView("prices")}><Coins size={19} /> Bảng giá và bản tin</button>
          <button aria-pressed={view === "file"} onClick={() => setView("file")}><Calculator size={19} /> Phân tích tệp giá</button>
        </div>
        <section hidden={view !== "prices"} className="market-panel" aria-labelledby="gold-market-heading">
          <header className="market-panel-header">
            <div className="market-panel-title">
              <Coins size={24} aria-hidden="true" />
              <div>
                <h2 id="gold-market-heading">Bảng giá vàng trong nước</h2>
                <p>Bạn mua vàng thì xem cột <strong>Bán ra</strong>. Bạn bán vàng thì xem cột <strong>Mua vào</strong>.</p>
              </div>
            </div>
          </header>
          {market.result.status === "ready"
            ? <MarketDigest text={market.result.data.gold_info} foldNews />
            : <MarketStatus result={market.result} loading="Đang tải bản tin vàng…" onRetry={market.retry} />}
        </section>
        <div hidden={view !== "file"}><GoldQuantForm /></div>
      </div>
    </WorkspaceShell>
  );
}
