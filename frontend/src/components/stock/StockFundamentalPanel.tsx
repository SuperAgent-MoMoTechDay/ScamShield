import { ArrowSquareOut, FilePdf, Info } from "@phosphor-icons/react";
import type { StockAnalysis } from "../../api/market";
import { formatDecimalVi } from "../../utils/formatters";
import { HelpTip } from "../workspace/HelpTip";
import { type BadgeTone } from "../workspace/StatusBadge";
import { STOCK_HELP, getKeyRatioRows, getRegimeLabel } from "./stockLabels";

interface StockFundamentalPanelProps {
  analysis: StockAnalysis;
}

function pillarTone(score: number | null | undefined): BadgeTone {
  if (score == null) return "neutral";
  if (score >= 18) return "positive";
  if (score >= 12) return "accent";
  if (score >= 8) return "warning";
  return "danger";
}

export function StockFundamentalPanel({ analysis }: StockFundamentalPanelProps) {
  const sc = analysis.fundamental_scorecard;
  const ratios = getKeyRatioRows(analysis.accounting_regime, sc.key_ratios);
  const pillars = [
    {
      key: "valuation",
      label: "Định giá (rẻ hay đắt)",
      score: sc.valuation_score,
      help: STOCK_HELP.pillarValuation,
    },
    {
      key: "profitability",
      label: "Khả năng tạo lợi nhuận",
      score: sc.profitability_score,
      help: STOCK_HELP.pillarProfitability,
    },
    {
      key: "growth",
      label: "Đà tăng trưởng",
      score: sc.growth_score,
      help: STOCK_HELP.pillarGrowth,
    },
    {
      key: "safety",
      label: "Độ an toàn tài chính",
      score: sc.safety_score,
      help: STOCK_HELP.pillarSafety,
    },
  ];

  return (
    <div className="ax-sections">
      {/* Section 1: Score Overview + 4 Pillars */}
      <section className="ax-section" aria-labelledby="stk-fund-heading">
        <div className="ax-section-head">
          <div>
            <h3 id="stk-fund-heading" className="ax-section-title">
              Điểm sức khỏe tài chính:{" "}
              <span className="ws-num">
                {sc.overall_score != null ? `${formatDecimalVi(sc.overall_score)}/100` : "—"}
              </span>{" "}
              {sc.rating_vi ? `(${sc.rating_vi})` : ""}
            </h3>
            <p className="market-muted">
              Nhóm {getRegimeLabel(analysis.accounting_regime)}
              {analysis.latest_period ? ` · Số liệu báo cáo kỳ ${analysis.latest_period}` : ""}
            </p>
          </div>

          <div className="ax-rank-inline">
            <span>
              Xếp hạng VN50:{" "}
              <strong className="ws-num">{sc.rank_vn50 != null ? `#${sc.rank_vn50}/50` : "—"}</strong>
            </span>
            <span className="ax-sep" aria-hidden="true">·</span>
            <span>
              Trong ngành {analysis.sector}:{" "}
              <strong className="ws-num">
                {sc.rank_in_sector != null && sc.sector_size != null
                  ? `#${sc.rank_in_sector}/${sc.sector_size}`
                  : "—"}
              </strong>
            </span>
          </div>
        </div>

        <div className="ax-pillars-list">
          {pillars.map((pillar) => {
            const pct = pillar.score == null ? 0 : Math.max(0, Math.min(100, (pillar.score / 25) * 100));
            const tone = pillarTone(pillar.score);
            return (
              <div key={pillar.key} className="ax-pillar-row">
                <div className="stk-prob-row">
                  <span className="ax-inline-label">
                    <strong>{pillar.label}</strong>
                    <HelpTip label={`Giải thích về tiêu chí ${pillar.label}`} content={pillar.help} />
                  </span>
                  <span className="ws-num">
                    {pillar.score != null ? `${formatDecimalVi(pillar.score)} / 25` : "—"}
                  </span>
                </div>
                <div className="stk-meter-track" aria-hidden="true">
                  <div className={`stk-meter-fill is-${tone}`} style={{ width: `${pct}%` }} />
                </div>
              </div>
            );
          })}
        </div>

        {sc.guards_triggered.length > 0 && (
          <div className="ws-callout is-warning" role="note" style={{ marginTop: "14px" }}>
            <Info size={17} weight="fill" aria-hidden="true" />
            <div className="ws-callout-body">
              <strong>Lưu ý chấm điểm:</strong> {sc.guards_triggered.join(" · ")}
            </div>
          </div>
        )}
      </section>

      {/* Section 2: Key Ratios as Clean Divided Rows (Astryx Table/List pattern, no card soup) */}
      <section className="ax-section" aria-labelledby="stk-ratios-heading">
        <div className="ax-section-head">
          <h3 id="stk-ratios-heading" className="ax-section-title">
            Các chỉ số tài chính chính
          </h3>
          <span className="ax-meta-text">Di chuột hoặc bấm dấu (?) để xem giải thích từng chỉ số</span>
        </div>

        <div className="ax-ratio-rows">
          {ratios.map((row) => (
            <div key={row.key} className="ax-ratio-row">
              <span className="ax-inline-label">
                <span>{row.label}</span>
                <HelpTip label={`Giải thích về ${row.label}`} content={row.help} />
              </span>
              <strong className="ws-num">{row.value}</strong>
            </div>
          ))}
        </div>
      </section>

      {/* Section 3: Official Filings as Clean Divided List */}
      <section className="ax-section" aria-labelledby="stk-filings-heading">
        <h3 id="stk-filings-heading" className="ax-section-title">
          Báo cáo tài chính gốc để tự đối chiếu
        </h3>
        {analysis.official_filings.length === 0 ? (
          <p className="market-muted">Chưa có liên kết báo cáo tài chính gốc cho mã này.</p>
        ) : (
          <ul className="ax-row-list">
            {analysis.official_filings.map((filing, index) => {
              const tags = [
                filing.period,
                filing.is_audited ? "Đã kiểm toán" : null,
                filing.is_reviewed ? "Đã soát xét" : null,
                filing.is_standalone_only ? "BCTC công ty mẹ" : null,
                filing.has_restatement_or_adjustment ? "Có điều chỉnh số liệu" : null,
              ].filter(Boolean);

              return (
                <li key={`${filing.period ?? "f"}-${index}`} className="ax-filing-row">
                  <div className="ax-filing-left">
                    <FilePdf size={19} aria-hidden="true" className="stk-filing-icon" />
                    <div>
                      <strong>{filing.title}</strong>
                      {tags.length > 0 && (
                        <p className="ax-meta-text" style={{ marginTop: "2px" }}>
                          {tags.join(" · ")}
                        </p>
                      )}
                      {filing.note && <p className="market-muted">{filing.note}</p>}
                    </div>
                  </div>
                  {filing.source_url && (
                    <a
                      href={filing.source_url}
                      target="_blank"
                      rel="noreferrer"
                      className="ax-text-btn is-accent"
                    >
                      <span>Mở tệp PDF</span>
                      <ArrowSquareOut size={15} aria-hidden="true" />
                    </a>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </section>
    </div>
  );
}
