import { ArrowSquareOut, CaretDown, FilePdf } from "@phosphor-icons/react";
import type { StockAnalysis } from "../../api/market";

interface StockFilingsSectionProps {
  analysis: StockAnalysis;
}

export function StockFilingsSection({ analysis }: StockFilingsSectionProps) {
  const filings = analysis.official_filings;

  return (
    <section className="market-panel ax-filings-panel" aria-labelledby="stk-filings-heading">
      <details key={analysis.symbol} className="ax-filings-details">
        <summary className="ax-filings-summary">
          <div className="ax-filings-summary-left">
            <FilePdf size={20} aria-hidden="true" className="stk-filing-icon" />
            <div>
              <h2 id="stk-filings-heading" className="ax-section-title">
                Báo cáo tài chính ({analysis.symbol})
              </h2>
              <p className="ax-meta-text ax-filings-subtitle">
                {filings.length > 0
                  ? `${filings.length} tài liệu gốc để tự đối chiếu${
                      analysis.latest_period ? ` · Kỳ gần nhất ${analysis.latest_period}` : ""
                    }`
                  : "Chưa có liên kết báo cáo tài chính gốc cho mã này"}
              </p>
            </div>
          </div>

          <span className="ax-filings-toggle">
            <span className="ax-filings-label-closed">Mở xem</span>
            <span className="ax-filings-label-open">Thu gọn</span>
            <CaretDown size={16} aria-hidden="true" className="ax-filings-caret" />
          </span>
        </summary>

        <div className="ax-filings-body">
          {filings.length === 0 ? (
            <p className="market-muted">Chưa có liên kết báo cáo tài chính gốc cho mã này.</p>
          ) : (
            <ul className="ax-row-list">
              {filings.map((filing, index) => {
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
        </div>
      </details>
    </section>
  );
}
