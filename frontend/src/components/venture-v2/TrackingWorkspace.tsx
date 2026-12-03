import { useEffect, useState } from 'react';
import {
  DownloadSimple,
  Eye,
  Plus,
  Sparkle,
  WarningCircle,
} from '@phosphor-icons/react';
import { keyV2, type PageV2, type RecordV2 } from '../../api/ventureV2';
import {
  blockers,
  executionStatusLabels,
  kindLabels,
  money,
  orderStatusLabels,
  paymentStatusLabels,
  useAction,
  type ToolProps,
} from './shared';
import { ResultImport } from './ResultImport';
import { PlanChangeReview } from './PlanChangeReview';
import { StatusBadge } from '../workspace/StatusBadge';

export function TrackingWorkspace(
  props: ToolProps & {
    notePreview: RecordV2 | null;
    refreshKey: number;
    onNewProject: () => void;
    onExport: (kind: 'costs' | 'results' | 'orders') => Promise<void>;
  }
) {
  const {
    call,
    base,
    experiment,
    plan,
    onReload,
    onJob,
    notePreview,
    refreshKey,
    onNewProject,
    onExport,
  } = props;

  const [tasks, setTasks] = useState<RecordV2[]>([]);
  const [observations, setObservations] = useState<RecordV2[]>([]);
  const [orders, setOrders] = useState<RecordV2[]>([]);
  const [reviews, setReviews] = useState<RecordV2[]>([]);
  const [totals, setTotals] = useState<RecordV2 | null>(null);
  const [checkins, setCheckins] = useState<RecordV2[]>([]);

  const [status, setStatus] = useState('not_started');
  const [codes, setCodes] = useState<string[]>([]);
  const [notes, setNotes] = useState('');
  const [hours, setHours] = useState(String(experiment.time_cap));

  const [addingTask, setAddingTask] = useState(false);
  const [newTaskTitle, setNewTaskTitle] = useState('');
  const [newTaskMinutes, setNewTaskMinutes] = useState('30');

  const [manualOrder, setManualOrder] = useState(false);
  const [orderName, setOrderName] = useState('');
  const [orderPrice, setOrderPrice] = useState('');
  const [orderQuantity, setOrderQuantity] = useState('1');
  const [orderContact, setOrderContact] = useState('');
  const [orderRef, setOrderRef] = useState('');

  const [orderEdits, setOrderEdits] = useState<Record<string, RecordV2>>({});
  const [contacts, setContacts] = useState<Record<string, RecordV2>>({});
  const [correction, setCorrection] = useState<RecordV2 | null>(null);
  const [correctedValue, setCorrectedValue] = useState('');
  const [cursor, setCursor] = useState<string | null>(null);
  const action = useAction();

  async function load() {
    const [t, o, ord, r, c, m] = await Promise.all([
      call<PageV2>(`${base}/tasks?limit=100`),
      call<PageV2>(`${base}/observations?limit=100`),
      call<PageV2>(`${base}/orders?limit=100`),
      call<PageV2>(`${base}/reviews?limit=30`),
      call<PageV2>(`${base}/checkins?limit=30`),
      call(`${base}/metrics`),
    ]);
    setTasks(t.items);
    setObservations(o.items);
    setCursor(o.next_cursor || null);
    setOrders(ord.items);
    setReviews(r.items);
    setCheckins(c.items);
    setTotals(m);
  }

  useEffect(() => {
    void action.run(load);
  }, [base, refreshKey, experiment.active_plan_version]);

  useEffect(() => {
    setHours(String(experiment.time_cap));
  }, [experiment.time_cap]);

  async function reload() {
    await onReload();
    await load();
  }

  async function ensurePlan() {
    if (plan || experiment.active_plan_version > 0) return;
    await call(
      `${base}/plans`,
      {
        expected_version: 0,
        change_reason: 'Ghi mục tiêu phép thử đã thực hiện bên ngoài',
        artifacts: {
          sales_copy: experiment.offer || '',
          order_form: {},
          costs: { unit: 'đơn', period: 'week', reserve_vnd: 0, cash_events: [] },
          metrics: experiment.metric_definitions?.length
            ? experiment.metric_definitions
            : ['Ghi riêng tiếp cận, hỏi thêm, đặt hàng và thanh toán theo kỳ'],
          tasks: [
            {
              title: 'Ghi kết quả và điều kiện đã thử',
              estimated_minutes: 0,
              status: 'todo',
              due_at: null,
              blocker: null,
              evidence_refs: [],
              depends_on: [],
            },
          ],
        },
      },
      'POST'
    );
    await onReload();
  }

  const activeTasks = tasks.filter(
    (t) => !t.plan_version_id || t.plan_version_id === experiment.active_plan_id
  );

  return (
    <section style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
      {/* Header & Quick Jump */}
      <div className="va-panel">
        <div className="va-panel-head">
          <div>
            <h2>Trợ lý Theo dõi kết quả & Điều chỉnh kế hoạch</h2>
            <p className="va-panel-sub">{experiment.hypothesis}</p>
          </div>
          <div className="va-actions-row">
            <button
              type="button"
              className="ws-btn ws-btn-secondary ws-btn-sm"
              onClick={() =>
                document.getElementById('va-results-panel')?.scrollIntoView({ behavior: 'smooth' })
              }
            >
              Ghi kết quả
            </button>
            <button
              type="button"
              className="ws-btn ws-btn-primary ws-btn-sm"
              onClick={() =>
                document.getElementById('va-checkin-panel')?.scrollIntoView({ behavior: 'smooth' })
              }
            >
              <WarningCircle size={15} weight="bold" aria-hidden="true" />
              <span>Tôi đang vướng / Đánh giá</span>
            </button>
          </div>
        </div>

        {/* Active Tasks */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
          <div className="va-actions-row" style={{ justifyContent: 'space-between' }}>
            <h3 className="va-sub-heading">Việc cần làm hiện tại ({activeTasks.length})</h3>
            <button
              type="button"
              className="ws-btn ws-btn-secondary ws-btn-sm"
              onClick={() => setAddingTask(!addingTask)}
            >
              <Plus size={14} weight="bold" aria-hidden="true" />
              <span>{addingTask ? 'Đóng' : 'Thêm việc lẻ'}</span>
            </button>
          </div>

          {addingTask && (
            <form
              className="va-form-grid"
              style={{ alignItems: 'end' }}
              onSubmit={(e) => {
                e.preventDefault();
                void action.run(async () => {
                  await call(
                    `${base}/tasks`,
                    {
                      title: newTaskTitle.trim(),
                      estimated_minutes: Math.max(0, Math.round(Number(newTaskMinutes) || 0)),
                      status: 'todo',
                      due_at: null,
                      blocker: null,
                      evidence_refs: [],
                      depends_on: [],
                    },
                    'POST'
                  );
                  setNewTaskTitle('');
                  setAddingTask(false);
                  await load();
                });
              }}
            >
              <label className="ws-field">
                <span className="ws-label">Tên việc cần làm</span>
                <input
                  className="ws-input"
                  required
                  placeholder="VD: Gọi hỏi giá sỉ lô thử 10 cái"
                  value={newTaskTitle}
                  onChange={(e) => setNewTaskTitle(e.target.value)}
                />
              </label>
              <div className="va-actions-row">
                <label className="ws-field" style={{ width: '120px' }}>
                  <span className="ws-label">Số phút</span>
                  <input
                    className="ws-input"
                    type="number"
                    min="0"
                    step="5"
                    value={newTaskMinutes}
                    onChange={(e) => setNewTaskMinutes(e.target.value)}
                  />
                </label>
                <button type="submit" className="ws-btn ws-btn-primary ws-btn-sm" disabled={action.busy}>
                  Thêm
                </button>
              </div>
            </form>
          )}

          {activeTasks.length === 0 ? (
            <p className="va-section-note">
              Chưa có việc nào. Bạn có thể thêm việc lẻ ở trên hoặc ghi thẳng kết quả đã thử bên ngoài ngay bên dưới.
            </p>
          ) : (
            <div className="va-list-stack">
              {activeTasks.map((t) => (
                <div className="va-list-row" key={t.id}>
                  <div className="va-list-row-copy">
                    <strong>{t.title}</strong>
                    <span>
                      {t.estimated_minutes} phút ·{' '}
                      {t.due_at ? new Date(t.due_at).toLocaleString('vi-VN') : 'Chưa đặt hạn'}
                      {t.blocker ? ` · Vướng: ${t.blocker}` : ''}
                    </span>
                  </div>
                  <select
                    className="ws-select"
                    style={{ width: '160px' }}
                    aria-label={`Trạng thái việc ${t.title}`}
                    value={t.status}
                    disabled={action.busy}
                    onChange={(e) =>
                      void action.run(async () => {
                        const {
                          id: _,
                          version,
                          created_at: _c,
                          updated_at: _u,
                          experiment_id: _e,
                          plan_version_id: _p,
                          ...fields
                        } = t;
                        await call(
                          `${base}/tasks/${t.id}`,
                          { ...fields, status: e.target.value, expected_version: version },
                          'PATCH'
                        );
                        await load();
                      })
                    }
                  >
                    <option value="todo">Cần làm</option>
                    <option value="doing">Đang làm</option>
                    <option value="done">Hoàn thành</option>
                    <option value="blocked">Đang vướng</option>
                  </select>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Result Import (Manual / Notes / CSV-XLSX) */}
      <div id="va-results-panel">
        <ResultImport
          call={call}
          base={base}
          onJob={onJob}
          onReload={reload}
          notePreview={notePreview}
        />
      </div>

      {/* Recorded Metrics & Observations */}
      {totals && (
        <section className="va-panel">
          <div className="va-panel-head">
            <div>
              <h3>Tổng hợp bằng chứng đã ghi nhận</h3>
              <p className="va-panel-sub">
                Đơn đặt hàng thực tế và các chỉ số tiếp cận/phản hồi được tách riêng để tránh đếm trùng.
              </p>
            </div>
            <div className="va-actions-row">
              {(
                [
                  ['costs', 'Chi phí CSV', !plan && experiment.active_plan_version === 0],
                  ['results', 'Kết quả CSV', false],
                  ['orders', 'Đơn hàng CSV', false],
                ] as const
              ).map(([type, label, disabled]) => (
                <button
                  type="button"
                  key={type}
                  className="ws-btn ws-btn-secondary ws-btn-sm"
                  disabled={action.busy || disabled}
                  title={disabled ? 'Cần lưu kế hoạch trước khi xuất bảng chi phí' : undefined}
                  onClick={() => void action.run(() => onExport(type))}
                >
                  <DownloadSimple size={14} weight="bold" aria-hidden="true" />
                  <span>{label}</span>
                </button>
              ))}
            </div>
          </div>

          <dl className="va-kpi-grid-4">
            <div className="va-kpi-tile">
              <dt>Yêu cầu đặt hàng</dt>
              <dd>{totals.order_count}</dd>
            </div>
            <div className="va-kpi-tile">
              <dt>Đơn đã xác nhận / giao</dt>
              <dd>{totals.confirmed_orders}</dd>
            </div>
            <div className="va-kpi-tile is-highlight">
              <dt>Tiền thực nhận</dt>
              <dd>{money(totals.amount_received_vnd)}</dd>
            </div>
            <div className="va-kpi-tile">
              <dt>Tiền đã hoàn</dt>
              <dd>{money(totals.refund_vnd)}</dd>
            </div>
          </dl>

          {Object.keys(totals.observation_totals || {}).length > 0 && (
            <div className="va-list-stack">
              {Object.entries(totals.observation_totals).map(([key, val]) => {
                const [kind, unit, period, cohort] = key.split('|');
                return (
                  <div className="va-list-row" key={key}>
                    <strong>{kindLabels[kind] || kind}</strong>
                    <span className="ws-num">
                      <strong>
                        {String(val)} {unit}
                      </strong>{' '}
                      · Kỳ {period} · {cohort === 'unknown' ? 'Chưa rõ nhóm' : cohort}
                    </span>
                  </div>
                );
              })}
            </div>
          )}

          <details className="va-details-card">
            <summary>Giới hạn tổng hợp & quy tắc không đếm trùng</summary>
            <div className="va-details-body">
              <ul className="va-bullet-list">
                {(totals.limitations || []).map((l: string) => (
                  <li key={l}>{l}</li>
                ))}
              </ul>
            </div>
          </details>

          <details className="va-details-card">
            <summary>Dữ liệu gốc & sửa có lịch sử ({observations.length} dòng)</summary>
            <div className="va-details-body">
              {observations.length === 0 ? (
                <p className="va-section-note">Chưa có dòng dữ liệu nào được ghi nhận.</p>
              ) : (
                <div className="va-list-stack">
                  {observations.map((o) => (
                    <div className="va-list-row" key={o.id}>
                      <div className="va-list-row-copy">
                        <strong>
                          {kindLabels[o.kind] || o.kind} · {o.value} {o.unit} · {o.period}
                        </strong>
                        <small>
                          ID: {o.id}
                          {o.superseded_by ? ' · Đã có bản sửa mới hơn' : ''}
                        </small>
                      </div>
                      {!o.superseded_by && (
                        <button
                          type="button"
                          className="ws-btn ws-btn-secondary ws-btn-sm"
                          onClick={() => {
                            setCorrection(o);
                            setCorrectedValue(String(o.value));
                          }}
                        >
                          Sửa số liệu
                        </button>
                      )}
                    </div>
                  ))}
                </div>
              )}

              {cursor && (
                <div>
                  <button
                    type="button"
                    className="ws-btn ws-btn-secondary ws-btn-sm"
                    onClick={() =>
                      void action.run(async () => {
                        const next = await call<PageV2>(
                          `${base}/observations?limit=100&cursor=${encodeURIComponent(cursor)}`
                        );
                        setObservations((prev) => [...prev, ...next.items]);
                        setCursor(next.next_cursor || null);
                      })
                    }
                  >
                    Tải thêm dữ liệu
                  </button>
                </div>
              )}

              {correction && (
                <form
                  className="va-panel"
                  style={{ backgroundColor: 'var(--ws-surface-subtle)' }}
                  onSubmit={(e) => {
                    e.preventDefault();
                    void action.run(async () => {
                      const fields = Object.fromEntries(
                        [
                          'kind',
                          'unit',
                          'period',
                          'source_type',
                          'source_ref',
                          'customer_ref',
                          'cohort',
                          'notes',
                        ].map((k) => [k, correction[k]])
                      );
                      await call(
                        `${base}/observations/${correction.id}/corrections`,
                        { ...fields, value: Number(correctedValue) },
                        'POST',
                        keyV2()
                      );
                      setCorrection(null);
                      await load();
                    });
                  }}
                >
                  <label className="ws-field" style={{ maxWidth: '280px' }}>
                    <span className="ws-label">
                      Giá trị sửa cho dòng {correction.id.slice(0, 10)} ({correction.unit})
                    </span>
                    <input
                      className="ws-input"
                      type="number"
                      min="0"
                      step="any"
                      required
                      value={correctedValue}
                      onChange={(e) => setCorrectedValue(e.target.value)}
                    />
                  </label>
                  <div className="va-actions-row">
                    <button type="submit" className="ws-btn ws-btn-primary ws-btn-sm" disabled={action.busy}>
                      Lưu bản sửa có lịch sử
                    </button>
                    <button
                      type="button"
                      className="ws-btn ws-btn-ghost ws-btn-sm"
                      onClick={() => setCorrection(null)}
                    >
                      Hủy
                    </button>
                  </div>
                </form>
              )}
            </div>
          </details>
        </section>
      )}

      {/* Orders & Payment Confirmation */}
      <section className="va-panel">
        <div className="va-panel-head">
          <div>
            <h3>Đơn hàng & xác nhận thanh toán ({orders.length})</h3>
            <p className="va-panel-sub">
              Đơn từ biểu mẫu công khai và đơn nhập tay đều bắt đầu ở trạng thái chờ xác nhận.
            </p>
          </div>
          <button
            type="button"
            className="ws-btn ws-btn-secondary ws-btn-sm"
            onClick={() => setManualOrder(!manualOrder)}
          >
            <Plus size={14} weight="bold" aria-hidden="true" />
            <span>{manualOrder ? 'Đóng form nhập đơn' : 'Nhập đơn bên ngoài'}</span>
          </button>
        </div>

        {manualOrder && (
          <form
            style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}
            onSubmit={(e) => {
              e.preventDefault();
              void action.run(async () => {
                await call(
                  `${base}/orders`,
                  {
                    items: [
                      {
                        name: orderName.trim(),
                        quantity: Math.max(1, Math.round(Number(orderQuantity) || 1)),
                        unit_price_vnd: Math.max(0, Math.round(Number(orderPrice) || 0)),
                      },
                    ],
                    contact: orderContact.trim(),
                    delivery: '',
                    source_ref: orderRef.trim(),
                  },
                  'POST',
                  keyV2()
                );
                setManualOrder(false);
                setOrderName('');
                setOrderPrice('');
                setOrderQuantity('1');
                setOrderContact('');
                setOrderRef('');
                await load();
              });
            }}
          >
            <div className="va-form-grid-3">
              <label className="ws-field">
                <span className="ws-label">Sản phẩm / gói</span>
                <input
                  className="ws-input"
                  required
                  value={orderName}
                  onChange={(e) => setOrderName(e.target.value)}
                />
              </label>
              <label className="ws-field">
                <span className="ws-label">Số lượng</span>
                <input
                  className="ws-input"
                  required
                  type="number"
                  min="1"
                  max="1000"
                  step="1"
                  value={orderQuantity}
                  onChange={(e) => setOrderQuantity(e.target.value)}
                />
              </label>
              <label className="ws-field">
                <span className="ws-label">Đơn giá (VNĐ)</span>
                <input
                  className="ws-input"
                  required
                  type="number"
                  min="0"
                  step="1"
                  value={orderPrice}
                  onChange={(e) => setOrderPrice(e.target.value)}
                />
              </label>
              <label className="ws-field">
                <span className="ws-label">Mã đơn nguồn (duy nhất)</span>
                <input
                  className="ws-input"
                  required
                  placeholder="VD: zalo-001"
                  value={orderRef}
                  onChange={(e) => setOrderRef(e.target.value)}
                />
              </label>
              <label className="ws-field">
                <span className="ws-label">Liên hệ khách (lưu tách khỏi AI)</span>
                <input
                  className="ws-input"
                  value={orderContact}
                  onChange={(e) => setOrderContact(e.target.value)}
                />
              </label>
            </div>
            <div>
              <button type="submit" className="ws-btn ws-btn-primary ws-btn-sm" disabled={action.busy}>
                Lưu yêu cầu đặt hàng
              </button>
            </div>
          </form>
        )}

        {orders.length === 0 ? (
          <p className="va-section-note">Chưa có đơn hàng nào được ghi nhận cho phép thử này.</p>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
            {orders.map((o) => {
              const draft = orderEdits[o.id] || o;
              const stMeta = orderStatusLabels[o.status] || { label: o.status, tone: 'neutral' as const };
              const payMeta = paymentStatusLabels[o.payment_status] || {
                label: o.payment_status,
                tone: 'neutral' as const,
              };
              return (
                <details className="va-details-card" key={o.id}>
                  <summary>
                    <span>
                      {o.items.map((i: RecordV2) => `${i.name} × ${i.quantity}`).join(', ')} ·{' '}
                      <strong className="ws-num">{money(o.total_vnd)}</strong>
                    </span>
                    <div className="va-actions-row">
                      <StatusBadge tone={stMeta.tone}>{stMeta.label}</StatusBadge>
                      <StatusBadge tone={payMeta.tone}>{payMeta.label}</StatusBadge>
                    </div>
                  </summary>
                  <div className="va-details-body">
                    <p className="va-section-note">
                      Thực nhận: <strong className="ws-num">{money(o.amount_received_vnd)}</strong> ·
                      Đã hoàn: <strong className="ws-num">{money(o.refund_vnd)}</strong>
                    </p>
                    <div className="va-form-grid-3">
                      <label className="ws-field">
                        <span className="ws-label">Trạng thái đơn</span>
                        <select
                          className="ws-select"
                          value={draft.status}
                          onChange={(e) =>
                            setOrderEdits({
                              ...orderEdits,
                              [o.id]: { ...draft, status: e.target.value },
                            })
                          }
                        >
                          <option value="pending">Chờ xác nhận</option>
                          <option value="confirmed">Đã xác nhận</option>
                          <option value="fulfilled">Đã giao xong</option>
                          <option value="cancelled">Đã hủy</option>
                        </select>
                      </label>

                      <label className="ws-field">
                        <span className="ws-label">Tổng tiền thực nhận (VNĐ)</span>
                        <input
                          className="ws-input"
                          type="number"
                          min="0"
                          step="1"
                          value={draft.amount_received_vnd}
                          onChange={(e) =>
                            setOrderEdits({
                              ...orderEdits,
                              [o.id]: {
                                ...draft,
                                amount_received_vnd: Math.max(0, Math.round(Number(e.target.value) || 0)),
                              },
                            })
                          }
                        />
                      </label>

                      <label className="ws-field">
                        <span className="ws-label">Tổng tiền đã hoàn (VNĐ)</span>
                        <input
                          className="ws-input"
                          type="number"
                          min="0"
                          step="1"
                          value={draft.refund_vnd}
                          onChange={(e) =>
                            setOrderEdits({
                              ...orderEdits,
                              [o.id]: {
                                ...draft,
                                refund_vnd: Math.max(0, Math.round(Number(e.target.value) || 0)),
                              },
                            })
                          }
                        />
                      </label>
                    </div>

                    <div className="va-actions-row">
                      <button
                        type="button"
                        className="ws-btn ws-btn-primary ws-btn-sm"
                        disabled={action.busy}
                        onClick={() =>
                          void action.run(async () => {
                            await call(
                              `${base}/orders/${o.id}`,
                              {
                                expected_version: o.version,
                                status: draft.status,
                                amount_received_vnd: draft.amount_received_vnd,
                                refund_vnd: draft.refund_vnd,
                              },
                              'PATCH'
                            );
                            setOrderEdits((prev) => {
                              const next = { ...prev };
                              delete next[o.id];
                              return next;
                            });
                            await load();
                          })
                        }
                      >
                        Lưu xác nhận
                      </button>

                      <button
                        type="button"
                        className="ws-btn ws-btn-secondary ws-btn-sm"
                        onClick={() =>
                          void action.run(async () => {
                            const contactData = await call(`${base}/orders/${o.id}/contact`);
                            setContacts((prev) => ({ ...prev, [o.id]: contactData }));
                          })
                        }
                      >
                        <Eye size={14} weight="regular" aria-hidden="true" />
                        <span>Xem thông tin liên hệ</span>
                      </button>
                    </div>

                    {contacts[o.id] && (
                      <div className="ws-callout">
                        <div className="ws-callout-body">
                          <strong>Liên hệ khách hàng</strong>
                          <span>
                            {contacts[o.id].contact || 'Chưa có liên hệ'}
                            {contacts[o.id].delivery ? ` · Giao nhận: ${contacts[o.id].delivery}` : ''}
                          </span>
                        </div>
                      </div>
                    )}
                  </div>
                </details>
              );
            })}
          </div>
        )}
      </section>

      {/* Progress Check-In & AI Review Request */}
      <section id="va-checkin-panel" className="va-panel">
        <div className="va-panel-head">
          <div>
            <h3>Cập nhật tiến độ & nhờ trợ lý đánh giá</h3>
            <p className="va-panel-sub">
              Khai báo thực tế đã làm hay đang vướng để nhận phân tích dựa trên bằng chứng và đề xuất chỉnh kế hoạch.
            </p>
          </div>
        </div>

        <form
          style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}
          onSubmit={(e) => {
            e.preventDefault();
            void action.run(async () => {
              await ensurePlan();
              const obsIds = observations
                .filter((o) => !o.superseded_by)
                .map((o) => o.id)
                .slice(0, 300);
              const check = await call(
                `${base}/checkins`,
                {
                  execution_status: status,
                  blocker_codes: codes,
                  notes,
                  available_hours: Number(hours),
                  observation_ids: obsIds,
                },
                'POST',
                keyV2()
              );
              onJob(await call(`${base}/reviews`, { checkin_id: check.id }, 'POST', keyV2()));
              await load();
            });
          }}
        >
          <div className="va-form-grid">
            <label className="ws-field">
              <span className="ws-label">Tình hình thực hiện</span>
              <select
                className="ws-select"
                value={status}
                onChange={(e) => setStatus(e.target.value)}
              >
                <option value="not_started">Chưa bắt đầu thực hiện</option>
                <option value="in_progress">Đang làm</option>
                <option value="has_results">Đã có kết quả thực tế</option>
              </select>
            </label>

            <label className="ws-field">
              <span className="ws-label">Quỹ giờ thực tế tuần này</span>
              <input
                className="ws-input"
                type="number"
                min="0"
                max="168"
                step="0.5"
                value={hours}
                onChange={(e) => setHours(e.target.value)}
              />
            </label>
          </div>

          <fieldset className="va-fieldset">
            <legend>Bạn đang gặp vướng mắc nào? (nếu có)</legend>
            {Object.entries(blockers).map(([key, label]) => (
              <label className="va-check-row" key={key}>
                <input
                  type="checkbox"
                  checked={codes.includes(key)}
                  onChange={(e) =>
                    setCodes(
                      e.target.checked ? [...codes, key] : codes.filter((c) => c !== key)
                    )
                  }
                />
                <span>{label}</span>
              </label>
            ))}
          </fieldset>

          <label className="ws-field">
            <span className="ws-label">Điều đã thử, điều chưa làm và ghi chú</span>
            <textarea
              className="ws-textarea"
              rows={4}
              style={{ minHeight: '110px' }}
              placeholder="Mô tả ngắn điều bạn gặp phải khi tiếp cận khách, nhập hàng hoặc lịch học tuần này..."
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
            />
          </label>

          <div>
            <button type="submit" className="ws-btn ws-btn-primary" disabled={action.busy}>
              <Sparkle size={16} weight="fill" aria-hidden="true" />
              <span>Lưu cập nhật & nhờ trợ lý đánh giá</span>
            </button>
          </div>
        </form>

        {checkins.length > 0 && (
          <details className="va-details-card">
            <summary>Lịch sử cập nhật tiến độ ({checkins.length})</summary>
            <div className="va-details-body">
              <div className="va-list-stack">
                {checkins.map((c) => (
                  <div className="va-list-row" key={c.id}>
                    <div className="va-list-row-copy">
                      <strong>{executionStatusLabels[c.execution_status] || c.execution_status}</strong>
                      <span>
                        {new Date(c.created_at).toLocaleString('vi-VN')}
                        {c.notes ? ` · ${c.notes}` : ''}
                      </span>
                    </div>
                    <span className="ws-num" style={{ fontSize: '13px', color: 'var(--ws-muted)' }}>
                      {c.available_hours} giờ
                    </span>
                  </div>
                ))}
              </div>
            </div>
          </details>
        )}
      </section>

      {/* AI Reviews & Plan Diff Proposals */}
      {reviews.map((r) => (
        <PlanChangeReview
          key={r.id}
          review={r}
          plan={plan}
          experiment={experiment}
          call={call}
          base={base}
          version={experiment.active_plan_version}
          onReload={reload}
          onNewProject={onNewProject}
        />
      ))}

      {action.status}
    </section>
  );
}
