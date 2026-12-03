import {
  ArrowRight,
  ArrowSquareOut,
  ChartBar,
  CheckCircle,
  ClipboardText,
  Compass,
  Info,
  WarningCircle,
} from '@phosphor-icons/react';
import { basisMeta, costLabels, labels, money } from './shared';
import type { RecordV2, ReportV2, SourceV2 } from '../../api/ventureV2';
import { StatusBadge } from '../workspace/StatusBadge';

export function ResearchReport({
  report,
  sources,
  onChoose,
}: {
  report: ReportV2;
  sources: SourceV2[];
  onChoose: (view: 'validation' | 'tracking') => void;
}) {
  const insufficient = report.quality_status === 'insufficient_sources';
  const calc = report.calculation;

  return (
    <article className="va-research-article">
      {/* Decision Summary & Key Limits */}
      <header className="va-research-hero">
        <div className="va-summary-status-line">
          <StatusBadge
            tone={insufficient ? 'warning' : 'positive'}
            icon={
              insufficient ? (
                <WarningCircle size={14} weight="fill" aria-hidden="true" />
              ) : (
                <CheckCircle size={14} weight="fill" aria-hidden="true" />
              )
            }
          >
            {insufficient ? 'Cần xác minh thêm nguồn' : `Deep Research · ${sources.length} nguồn tham chiếu`}
          </StatusBadge>
          <span className="va-inline-meta ws-num">
            {new Date(report.created_at).toLocaleString('vi-VN')}
          </span>
        </div>

        <h2 className="va-summary-headline">{report.headline}</h2>
        <p className="va-summary-desc">{report.sections.first_customers?.summary}</p>

        {/* Core Decision KPI Strip matching /venture-advisor */}
        <div className="va-kpi-strip">
          <div className="va-kpi-cell is-primary-kpi">
            <span className="va-kpi-label">Giới hạn vốn thử nghiệm</span>
            <strong className="va-kpi-value ws-num">
              {money(report.constraints?.capital_cap_vnd)}
            </strong>
            <span className="va-kpi-sub">
              {report.constraints?.cashflow_known
                ? 'Đã trừ quỹ dự phòng sinh hoạt'
                : 'Theo vốn dự kiến bạn khai báo'}
            </span>
          </div>

          <div className="va-kpi-cell">
            <span className="va-kpi-label">Quỹ thời gian khả dụng</span>
            <strong className="va-kpi-value ws-num">
              {report.input_snapshot.weekly_hours} giờ / tuần
            </strong>
            <span className="va-kpi-sub">
              {calc.weekly_capacity !== null
                ? `Công suất ước tính: ${calc.weekly_capacity} ${calc.unit}/tuần`
                : 'Cần đo thêm thời gian mỗi đơn khi thử'}
            </span>
          </div>

          <div className="va-kpi-cell">
            <span className="va-kpi-label">Biên đóng góp / {calc.unit}</span>
            <strong
              className={`va-kpi-value ws-num ${
                calc.contribution_vnd === null
                  ? 'va-kpi-muted'
                  : calc.contribution_vnd <= 0
                    ? 'is-danger'
                    : 'is-positive'
              }`}
            >
              {calc.contribution_vnd === null ? 'Chưa đủ dữ liệu' : money(calc.contribution_vnd)}
            </strong>
            <span className="va-kpi-sub">
              {calc.break_even_units !== null
                ? `Hòa vốn: ${calc.break_even_units} ${calc.unit}/${calc.period === 'week' ? 'tuần' : 'tháng'}`
                : 'Cập nhật đủ biến phí ở bảng chi phí'}
            </span>
          </div>
        </div>

        {insufficient ? (
          <div className="ws-callout is-warning" role="status">
            <WarningCircle size={18} weight="fill" aria-hidden="true" />
            <div className="ws-callout-body">
              <strong>Chưa đủ nguồn đối chiếu trực tiếp</strong>
              <span>
                Báo cáo này chưa chứng minh đầy đủ giá/nhu cầu thị trường. Hãy kiểm chứng trực tiếp hoặc nghiên cứu lại trước khi chi tiền.
              </span>
            </div>
          </div>
        ) : (
          <div className="ws-callout is-accent" role="status">
            <Info size={18} weight="fill" aria-hidden="true" />
            <div className="ws-callout-body">
              <span>
                Nghiên cứu web là bằng chứng thứ cấp. Hãy đối chiếu các đường dẫn nguồn bên dưới trước khi cam kết chi phí, và chọn một trong hai trợ lý để kiểm chứng nhu cầu thực tế.
              </span>
            </div>
          </div>
        )}
      </header>

      {/* Primary 2-Assistant Selection Block */}
      <section className="va-assistants-block" aria-label="Chọn trợ lý triển khai">
        <div className="va-assistants-head">
          <p className="va-assistants-eyebrow">Bước tiếp theo sau Deep Research</p>
          <h3>Chọn một trong hai trợ lý để hành động ngay</h3>
          <p>
            Bạn có thể bắt đầu bằng việc chuẩn bị công cụ bán thử, hoặc vào thẳng không gian theo dõi nếu đã có dữ liệu khảo sát bên ngoài. Hai trợ lý dùng chung dữ liệu trên cùng dự án.
          </p>
        </div>

        <div className="va-assistant-grid">
          <div className="va-assistant-card">
            <div className="va-assistant-card-top">
              <span className="va-assistant-icon" aria-hidden="true">
                <ClipboardText size={20} weight="duotone" />
              </span>
              <h4>Trợ lý Kiểm tra nhu cầu khách hàng</h4>
              <p>
                Chuẩn bị trọn bộ công cụ chào bán và kiểm chứng sức mua trong đúng giới hạn vốn và quỹ giờ của bạn.
              </p>
              <ul className="va-assistant-features">
                <li>Bài chào bán</li>
                <li>Biểu mẫu đặt hàng công khai</li>
                <li>Bảng tính chi phí</li>
                <li>Chỉ số đo lường</li>
                <li>Danh sách việc cần làm</li>
              </ul>
            </div>
            <div>
              <button
                type="button"
                className="ws-btn ws-btn-primary ws-btn-full"
                onClick={() => onChoose('validation')}
              >
                <span>Mở Trợ lý Kiểm tra nhu cầu</span>
                <ArrowRight size={15} weight="bold" aria-hidden="true" />
              </button>
            </div>
          </div>

          <div className="va-assistant-card">
            <div className="va-assistant-card-top">
              <span className="va-assistant-icon" aria-hidden="true">
                <ChartBar size={20} weight="duotone" />
              </span>
              <h4>Trợ lý Theo dõi kết quả & Điều chỉnh kế hoạch</h4>
              <p>
                Ghi nhận phản hồi, đơn hàng, dòng tiền thực tế hoặc vướng mắc đang gặp phải để nhận đề xuất sửa kế hoạch có lý do.
              </p>
              <ul className="va-assistant-features">
                <li>Nhập tay / Dán ghi chú / CSV-XLSX</li>
                <li>Quản lý đơn & thanh toán</li>
                <li>Gỡ 5 nhóm vướng mắc</li>
                <li>So sánh & áp dụng kế hoạch mới</li>
              </ul>
            </div>
            <div>
              <button
                type="button"
                className="ws-btn ws-btn-secondary ws-btn-full"
                onClick={() => onChoose('tracking')}
              >
                <span>Mở Trợ lý Theo dõi & Điều chỉnh</span>
                <ArrowRight size={15} weight="bold" aria-hidden="true" />
              </button>
            </div>
          </div>
        </div>
      </section>

      {/* Quick Jump TOC */}
      <nav className="va-research-toc" aria-label="Mục lục 8 hạng mục nghiên cứu">
        {Object.entries(labels).map(([key, title], index) => (
          <a key={key} href={`#va-sec-${key}`} className="va-toc-chip">
            <span className="va-toc-num">{String(index + 1).padStart(2, '0')}</span>
            <span>{title}</span>
          </a>
        ))}
      </nav>

      {/* 8 Structured Deep Research Sections */}
      {Object.entries(labels).map(([key, title], index) => {
        const section = report.sections[key];
        if (!section) return null;
        return (
          <section id={`va-sec-${key}`} key={key} className="va-research-section">
            <div className="va-research-section-head">
              <span className="va-research-section-num">
                {String(index + 1).padStart(2, '0')}
              </span>
              <h3>{title}</h3>
            </div>

            <p className="va-research-summary">{section.summary}</p>

            {section.findings.length > 0 && (
              <dl className="va-findings-list">
                {section.findings.map((f: RecordV2, i: number) => {
                  const meta = basisMeta[f.basis] || { label: f.basis, tone: 'neutral' as const };
                  const displayVal =
                    f.value === null || f.value === undefined
                      ? 'Chưa rõ'
                      : f.unit
                        ? `${String(f.value)} ${f.unit}`
                        : String(f.value);
                  return (
                    <div className="va-finding-row" key={i}>
                      <dt>
                        <span>{f.label}</span>
                        <StatusBadge tone={meta.tone}>{meta.label}</StatusBadge>
                      </dt>
                      <dd>
                        <span
                          className={`va-finding-val ${
                            f.value === null || f.value === undefined ? 'is-unknown' : ''
                          }`}
                        >
                          {displayVal}
                        </span>
                        {f.limitation && <p className="va-finding-note">{f.limitation}</p>}
                        {Array.isArray(f.source_ids) && f.source_ids.length > 0 && (
                          <div className="va-citation-row">
                            {f.source_ids.map((id: string) => (
                              <a className="va-citation-chip" href={`#va-source-${id}`} key={id}>
                                [{id}]
                              </a>
                            ))}
                          </div>
                        )}
                      </dd>
                    </div>
                  );
                })}
              </dl>
            )}

            {section.unknowns.length > 0 && (
              <aside className="va-unknowns-box">
                <strong>Cần xác minh thêm trước khi bỏ vốn</strong>
                <ul>
                  {section.unknowns.map((s: string, i: number) => (
                    <li key={i}>{s}</li>
                  ))}
                </ul>
              </aside>
            )}
          </section>
        );
      })}

      {/* Deterministic Financial Calculation Summary */}
      <section className="va-research-section">
        <div className="va-research-section-head">
          <Compass size={18} weight="duotone" color="var(--ws-accent)" aria-hidden="true" />
          <h3>Chi phí và công suất hệ thống đã tính</h3>
        </div>

        <dl className="va-kpi-grid-6">
          {[
            ['Biến phí / đơn', money(calc.variable_cost_vnd), false],
            ['Biên đóng góp / đơn', money(calc.contribution_vnd), true],
            ['Đơn hòa vốn / kỳ', calc.break_even_units ?? 'Chưa rõ', false],
            ['Đơn đạt mục tiêu / kỳ', calc.target_units ?? 'Chưa rõ', false],
            ['Công suất / tuần', calc.weekly_capacity ?? 'Chưa rõ', false],
            ['Vốn cần chuẩn bị', money(calc.capital_required_vnd), true],
          ].map(([label, value, highlight]) => (
            <div
              className={`va-kpi-tile ${highlight ? 'is-highlight' : ''}`}
              key={String(label)}
            >
              <dt>{label}</dt>
              <dd>{String(value)}</dd>
            </div>
          ))}
        </dl>

        <p className="va-section-note">
          Đơn vị tính: <strong>{calc.unit}</strong> · Kỳ tính:{' '}
          <strong>{calc.period === 'week' ? 'Tuần' : 'Tháng'}</strong>.
        </p>

        {report.cost_provenance && Object.keys(report.cost_provenance).length > 0 && (
          <details className="va-details-card">
            <summary>
              Các đầu vào chi phí & công suất đang dùng để tính ({Object.keys(report.cost_provenance).length} mục)
            </summary>
            <div className="va-details-body">
              <dl className="va-findings-list">
                {Object.entries(report.cost_provenance as Record<string, RecordV2>).map(([key, item]) => {
                  const meta = basisMeta[item.basis] || { label: item.basis, tone: 'neutral' as const };
                  const displayVal =
                    item.value === null || item.value === undefined
                      ? 'Chưa rõ'
                      : key.endsWith('_vnd')
                        ? money(item.value)
                        : `${item.value}${item.unit ? ` ${item.unit}` : ''}`;
                  return (
                    <div className="va-finding-row" key={key}>
                      <dt>
                        <span>{costLabels[key] || item.label || key}</span>
                        <StatusBadge tone={meta.tone}>{meta.label}</StatusBadge>
                      </dt>
                      <dd>
                        <span className="va-finding-val">{displayVal}</span>
                        {item.limitation && <p className="va-finding-note">{item.limitation}</p>}
                      </dd>
                    </div>
                  );
                })}
              </dl>
            </div>
          </details>
        )}

        {calc.limitations.length > 0 && (
          <div className="ws-callout" role="note">
            <Info size={17} weight="regular" aria-hidden="true" />
            <div className="ws-callout-body">
              {calc.limitations.map((s: string) => (
                <span key={s}>{s}</span>
              ))}
            </div>
          </div>
        )}
      </section>

      {/* Assumptions & Missing Information */}
      {(report.assumptions.length > 0 || report.missing_information.length > 0) && (
        <section className="va-research-section">
          <div className="va-research-section-head">
            <h3>Giả định và thông tin còn thiếu</h3>
          </div>
          <ul className="va-bullet-list">
            {[...report.assumptions, ...report.missing_information].map((s: string, i: number) => (
              <li key={i}>{s}</li>
            ))}
          </ul>
        </section>
      )}

      {/* Citations & Source Catalog */}
      <section className="va-research-section">
        <div className="va-research-section-head">
          <h3>Nguồn tham chiếu của lần nghiên cứu ({sources.length})</h3>
        </div>
        {sources.length === 0 ? (
          <p className="va-section-note">
            Chưa ghi nhận nguồn web cụ thể cho lần nghiên cứu này. Bạn nên xác minh giá và nguồn cung thực tế trước khi chi tiền.
          </p>
        ) : (
          <ul className="va-sources-list">
            {sources.map((s) => (
              <li key={s.id} id={`va-source-${s.id}`} className="va-source-card">
                <a
                  href={s.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="va-source-link"
                >
                  <span>
                    [{s.id}] {s.title}
                  </span>
                  <ArrowSquareOut size={14} weight="bold" aria-hidden="true" />
                </a>
                <span className="va-source-meta">
                  {s.domain} · Truy cập {new Date(s.accessed_at).toLocaleDateString('vi-VN')}
                  {s.published_at ? ` · Công bố ${s.published_at}` : ' · Chưa rõ ngày công bố'}
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </article>
  );
}
