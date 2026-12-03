import { useEffect, useState } from 'react';
import {
  ArrowRight,
  CheckCircle,
  GitBranch,
  PencilSimple,
  WarningCircle,
} from '@phosphor-icons/react';
import type { CallV2, RecordV2 } from '../../api/ventureV2';
import { costLabels, hypothesisLabels, money, useAction } from './shared';
import { CostWorksheet } from './CostWorksheet';
import { OfferFields } from './OrderFormEditor';
import { StatusBadge } from '../workspace/StatusBadge';

const fieldNames: Record<string, string> = {
  sales_copy: 'Bài chào bán',
  costs: 'Bảng chi phí',
  tasks: 'Danh sách việc cần làm',
  metrics: 'Chỉ số đo lường',
  order_form: 'Biểu mẫu đặt hàng',
};

function buildProposalDraft(review: RecordV2, plan: RecordV2 | null, experiment: RecordV2): RecordV2 {
  const base: RecordV2 = plan?.artifacts
    ? structuredClone(plan.artifacts)
    : {
        sales_copy: experiment.offer || '',
        order_form: {
          title: 'Đăng ký đặt hàng',
          description: experiment.offer || '',
          items: [],
          delivery_options: ['Thỏa thuận sau'],
          require_contact: true,
          expires_at: null,
        },
        costs: { unit: 'đơn', period: 'week', reserve_vnd: 0, cash_events: [] },
        metrics: experiment.metric_definitions?.length
          ? experiment.metric_definitions
          : ['Ghi riêng tiếp cận, đặt hàng và thanh toán'],
        tasks: review.next_steps || [],
      };

  const hasTaskChange = (review.proposed_changes || []).some((c: RecordV2) => c.field === 'tasks');
  for (const ch of review.proposed_changes || []) {
    base[ch.field] = structuredClone(ch.value);
  }
  if (!hasTaskChange && Array.isArray(review.next_steps) && review.next_steps.length > 0) {
    base.tasks = structuredClone(review.next_steps);
  }
  return base;
}

function BusinessValue({ field, value }: { field: string; value: any }) {
  if (field === 'sales_copy') {
    return <p style={{ margin: 0, whiteSpace: 'pre-line' }}>{value || 'Chưa có nội dung'}</p>;
  }
  if (field === 'metrics') {
    return (
      <ul style={{ margin: 0, paddingLeft: '18px' }}>
        {(value || []).map((v: string, i: number) => (
          <li key={i}>{v}</li>
        ))}
      </ul>
    );
  }
  if (field === 'tasks') {
    return (
      <ul style={{ margin: 0, paddingLeft: '18px' }}>
        {(value || []).map((v: RecordV2, i: number) => (
          <li key={i}>
            {v.title} · <span className="ws-num">{v.estimated_minutes} phút</span>
          </li>
        ))}
      </ul>
    );
  }
  if (field === 'order_form') {
    return (
      <div style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
        <strong>{value?.title || 'Chưa có tiêu đề'}</strong>
        {value?.description && <p style={{ margin: 0 }}>{value.description}</p>}
        {value?.items?.map((v: RecordV2, i: number) => (
          <span key={i}>
            {v.name} · <strong className="ws-num">{money(v.unit_price_vnd)}</strong>
          </span>
        ))}
      </div>
    );
  }
  return (
    <dl style={{ margin: 0, display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '6px 12px' }}>
      {Object.entries(costLabels).map(([key, title]) => (
        <div key={key}>
          <dt style={{ fontSize: '12px', color: 'var(--ws-muted)' }}>{title}</dt>
          <dd style={{ margin: 0, fontWeight: 600 }} className="ws-num">
            {key.endsWith('_vnd') ? money(value?.[key]) : value?.[key] ?? 'Chưa rõ'}
          </dd>
        </div>
      ))}
    </dl>
  );
}

export function PlanChangeReview({
  review,
  plan,
  experiment,
  call,
  base,
  version,
  onReload,
  onNewProject,
}: {
  review: RecordV2;
  plan: RecordV2 | null;
  experiment: RecordV2;
  call: CallV2;
  base: string;
  version: number;
  onReload: () => Promise<void>;
  onNewProject: () => void;
}) {
  const [edit, setEdit] = useState(false);
  const [draft, setDraft] = useState<RecordV2>(() => buildProposalDraft(review, plan, experiment));
  const action = useAction();

  useEffect(() => {
    if (!edit) {
      setDraft(buildProposalDraft(review, plan, experiment));
    }
  }, [review.id, plan?.id, experiment.version, edit]);

  const stalePlan = review.based_on_plan_version !== version;
  const staleExperiment =
    review.based_on_experiment_version !== undefined &&
    review.based_on_experiment_version !== null &&
    review.based_on_experiment_version !== experiment.version;
  const stale = stalePlan || staleExperiment;
  const decided = review.status !== 'proposed';
  const assessment = hypothesisLabels[review.hypothesis_assessment] || {
    label: review.hypothesis_assessment,
    tone: 'neutral' as const,
  };

  const change = (field: string, value: unknown) =>
    setDraft((prev) => ({ ...prev, [field]: value }));

  return (
    <article className="va-review-card">
      <div className="va-panel-head">
        <div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
            <h3>Đánh giá từ Trợ lý & đề xuất điều chỉnh</h3>
            <StatusBadge tone={assessment.tone}>{assessment.label}</StatusBadge>
            {decided && (
              <StatusBadge tone={review.status === 'applied' ? 'positive' : 'neutral'}>
                {review.status === 'applied' ? 'Đã áp dụng' : 'Đã giữ kế hoạch cũ'}
              </StatusBadge>
            )}
          </div>
          <p className="va-panel-sub">
            Mốc bằng chứng: {new Date(review.evidence_cutoff).toLocaleString('vi-VN')} · Dựa trên kế hoạch v{review.based_on_plan_version}
          </p>
        </div>
      </div>

      <p className="va-research-summary">{review.goal_comparison}</p>

      {review.observations.length > 0 && (
        <div className="va-block">
          <h4 className="va-sub-heading">Quan sát thực tế (có dẫn chứng)</h4>
          <ul className="va-bullet-list">
            {review.observations.map((c: RecordV2, i: number) => (
              <li key={i}>
                {c.text}{' '}
                <small style={{ color: 'var(--ws-muted)' }}>({c.evidence_refs.join(', ')})</small>
              </li>
            ))}
          </ul>
        </div>
      )}

      {review.interpretations.length > 0 && (
        <div className="va-block">
          <h4 className="va-sub-heading">Diễn giải & giả định</h4>
          <ul className="va-bullet-list">
            {review.interpretations.map((c: RecordV2, i: number) => (
              <li key={i}>
                {c.text}{' '}
                {c.evidence_refs.length > 0 && (
                  <small style={{ color: 'var(--ws-muted)' }}>({c.evidence_refs.join(', ')})</small>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}

      {review.proposed_changes.length > 0 && (
        <div className="va-block">
          <h4 className="va-sub-heading">
            Thay đổi đề xuất ({review.proposed_changes.length} hạng mục)
          </h4>
          {review.proposed_changes.map((c: RecordV2, i: number) => (
            <details className="va-details-card" key={`${c.field}-${i}`} open={i === 0}>
              <summary>
                <span>
                  {fieldNames[c.field] || c.field} — {c.reason}
                </span>
              </summary>
              <div className="va-details-body">
                <div className="va-diff-grid">
                  <div className="va-diff-box">
                    <strong>Hiện tại</strong>
                    <BusinessValue field={c.field} value={plan?.artifacts?.[c.field]} />
                  </div>
                  <div className="va-diff-box is-proposed">
                    <strong>Đề xuất mới</strong>
                    <BusinessValue field={c.field} value={c.value} />
                  </div>
                </div>
                <p className="va-section-note">
                  <strong>Đánh đổi:</strong> {c.tradeoff}
                </p>
                {c.evidence_refs.length > 0 && (
                  <span className="ws-field-hint">
                    Bằng chứng dẫn chiếu: {c.evidence_refs.join(', ')}
                  </span>
                )}
              </div>
            </details>
          ))}
        </div>
      )}

      <div className="va-block">
        <h4 className="va-sub-heading">Bước tiếp theo đề xuất</h4>
        <ul className="va-bullet-list">
          {review.next_steps.map((t: RecordV2, i: number) => (
            <li key={i}>
              <strong>{t.title}</strong> · <span className="ws-num">{t.estimated_minutes} phút</span>
              {t.due_at ? ` · Hạn ${new Date(t.due_at).toLocaleDateString('vi-VN')}` : ''}
            </li>
          ))}
        </ul>
      </div>

      <div className="va-block">
        <h4 className="va-sub-heading">Giới hạn của kết luận</h4>
        <ul className="va-bullet-list">
          {review.limitations.map((s: string, i: number) => (
            <li key={i}>{s}</li>
          ))}
        </ul>
      </div>

      {review.blocker_codes?.includes('changed_idea') ? (
        <div className="ws-callout is-accent">
          <GitBranch size={18} weight="bold" color="var(--ws-accent)" aria-hidden="true" />
          <div className="ws-callout-body">
            <strong>Ý tưởng mới cần tách sang dự án riêng</strong>
            <span>
              Lịch sử giả thuyết và kết quả cũ sẽ được giữ nguyên vẹn để đối chiếu.
            </span>
            <div className="ws-callout-actions">
              <button
                type="button"
                className="ws-btn ws-btn-primary ws-btn-sm"
                onClick={onNewProject}
              >
                <span>Tạo dự án cho ý tưởng mới</span>
                <ArrowRight size={14} weight="bold" aria-hidden="true" />
              </button>
            </div>
          </div>
        </div>
      ) : (
        <>
          {stale && !decided && (
            <div className="ws-callout is-warning" role="status">
              <WarningCircle size={18} weight="fill" aria-hidden="true" />
              <div className="ws-callout-body">
                <span>
                  Đề xuất này dựa trên phiên bản kế hoạch hoặc mục tiêu cũ. Hãy tạo đánh giá mới để tránh ghi đè dữ liệu hiện tại.
                </span>
              </div>
            </div>
          )}

          {edit && (
            <section className="va-panel" style={{ backgroundColor: 'var(--ws-surface-subtle)' }}>
              <h4 className="va-sub-heading">Chỉnh đề xuất trước khi áp dụng</h4>
              {(review.proposed_changes || []).map((c: RecordV2, idx: number) => (
                <div key={`${c.field}-${idx}`}>
                  {c.field === 'sales_copy' && (
                    <label className="ws-field">
                      <span className="ws-label">Bài chào bán</span>
                      <textarea
                        className="ws-textarea"
                        rows={6}
                        value={draft.sales_copy || ''}
                        onChange={(e) => change('sales_copy', e.target.value)}
                      />
                    </label>
                  )}
                  {c.field === 'costs' && (
                    <CostWorksheet
                      value={draft.costs || {}}
                      onChange={(v) => change('costs', v)}
                      call={call}
                      base={base}
                    />
                  )}
                  {c.field === 'order_form' && (
                    <OfferFields
                      value={draft.order_form || {}}
                      onChange={(v) => change('order_form', v)}
                    />
                  )}
                  {c.field === 'metrics' && (
                    <label className="ws-field">
                      <span className="ws-label">Chỉ số (mỗi dòng một mục)</span>
                      <textarea
                        className="ws-textarea"
                        style={{ minHeight: '100px' }}
                        value={(draft.metrics || []).join('\n')}
                        onChange={(e) =>
                          change('metrics', e.target.value.split('\n').filter(Boolean))
                        }
                      />
                    </label>
                  )}
                </div>
              ))}

              {Array.isArray(draft.tasks) && draft.tasks.length > 0 && (
                <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
                  <span className="ws-label">
                    Danh sách việc sẽ áp dụng (giới hạn {review.available_hours_cap ?? experiment.time_cap} giờ)
                  </span>
                  {draft.tasks.map((t: RecordV2, i: number) => (
                    <div className="va-form-grid" key={i}>
                      <label className="ws-field">
                        <span className="ws-field-hint">Việc #{i + 1}</span>
                        <input
                          className="ws-input"
                          value={t.title}
                          onChange={(e) =>
                            change(
                              'tasks',
                              draft.tasks.map((row: RecordV2, n: number) =>
                                n === i ? { ...row, title: e.target.value } : row
                              )
                            )
                          }
                        />
                      </label>
                      <label className="ws-field">
                        <span className="ws-field-hint">Thời gian ước tính (phút)</span>
                        <input
                          className="ws-input"
                          type="number"
                          min="0"
                          step="5"
                          value={t.estimated_minutes}
                          onChange={(e) =>
                            change(
                              'tasks',
                              draft.tasks.map((row: RecordV2, n: number) =>
                                n === i
                                  ? { ...row, estimated_minutes: Math.max(0, Math.round(Number(e.target.value) || 0)) }
                                  : row
                              )
                            )
                          }
                        />
                      </label>
                    </div>
                  ))}
                </div>
              )}
            </section>
          )}

          <div className="va-actions-row">
            <button
              type="button"
              className="ws-btn ws-btn-primary"
              disabled={action.busy || stale || decided}
              onClick={() =>
                void action.run(async () => {
                  await call(
                    `${base}/reviews/${review.id}/apply`,
                    {
                      expected_version: version,
                      ...(edit ? { artifacts: draft } : {}),
                    },
                    'POST'
                  );
                  setEdit(false);
                  await onReload();
                })
              }
            >
              <CheckCircle size={15} weight="fill" aria-hidden="true" />
              <span>
                {review.status === 'applied' ? 'Đã áp dụng phiên bản mới' : 'Áp dụng phiên bản mới'}
              </span>
            </button>

            <button
              type="button"
              className="ws-btn ws-btn-secondary"
              disabled={stale || decided}
              onClick={() => setEdit(!edit)}
            >
              <PencilSimple size={15} weight="regular" aria-hidden="true" />
              <span>{edit ? 'Đóng khung chỉnh' : 'Chỉnh trước khi áp dụng'}</span>
            </button>

            <button
              type="button"
              className="ws-btn ws-btn-ghost"
              disabled={action.busy || decided}
              onClick={() =>
                void action.run(async () => {
                  await call(
                    `${base}/reviews/${review.id}/keep`,
                    { expected_version: version },
                    'POST'
                  );
                  await onReload();
                })
              }
            >
              {review.status === 'kept' ? 'Đã giữ kế hoạch hiện tại' : 'Giữ kế hoạch cũ'}
            </button>
          </div>
        </>
      )}

      {action.status}
    </article>
  );
}
