import { useEffect, useState } from 'react';
import {
  ArrowRight,
  Calculator,
  CheckCircle,
  Copy,
  FileText,
  ListChecks,
  Megaphone,
  Play,
  Plus,
  Sparkle,
  Storefront,
  Trash,
  WarningCircle,
} from '@phosphor-icons/react';
import { keyV2, type PageV2, type RecordV2 } from '../../api/ventureV2';
import { CostWorksheet } from './CostWorksheet';
import { OrderFormEditor } from './OrderFormEditor';
import { kindLabels, localDateTime, useAction, type ToolProps } from './shared';
import { StatusBadge } from '../workspace/StatusBadge';

const TOOL_TABS = [
  { id: 'sales_copy', label: 'Bài chào bán', icon: Megaphone },
  { id: 'order_form', label: 'Biểu mẫu đặt hàng', icon: Storefront },
  { id: 'costs', label: 'Bảng chi phí', icon: Calculator },
  { id: 'metrics', label: 'Chỉ số đo', icon: FileText },
  { id: 'tasks', label: 'Việc cần làm', icon: ListChecks },
] as const;

export function ValidationWorkspace(
  props: ToolProps & {
    projectBase: string;
    draft: RecordV2 | null;
    onTracking: () => void;
  }
) {
  const {
    call,
    base,
    experiment,
    plan,
    onReload,
    onJob,
    projectBase,
    draft: savedDraft,
    onTracking,
  } = props;

  const storageKey = `venture-plan-draft:${base}`;
  const [local] = useState<RecordV2 | null>(() => {
    try {
      return JSON.parse(localStorage.getItem(storageKey) || 'null');
    } catch {
      return null;
    }
  });

  const action = useAction();
  const [draft, setDraft] = useState<RecordV2 | null>(savedDraft);
  const [savedDrafts, setSavedDrafts] = useState<RecordV2[]>([]);
  const [editVersion, setEditVersion] = useState(
    local?.version ?? experiment.active_plan_version
  );
  const [tab, setTab] = useState<string>('sales_copy');
  const [artifacts, setArtifacts] = useState<RecordV2 | null>(
    local?.artifacts || plan?.artifacts || null
  );
  const [dirty, setDirty] = useState(Boolean(local));
  const [reason, setReason] = useState('Điều chỉnh bộ công cụ kiểm tra nhu cầu');
  const [copiedCopy, setCopiedCopy] = useState(false);

  useEffect(() => {
    void action.run(async () => {
      const page = await call<PageV2>(`${base}/kit-drafts`);
      setSavedDrafts(page.items);
      setDraft(savedDraft || page.items[0] || null);
    });
  }, [base, savedDraft?.id]);

  useEffect(() => {
    if (!dirty) {
      setArtifacts(plan?.artifacts || null);
      setEditVersion(experiment.active_plan_version);
    }
  }, [plan?.id, experiment.active_plan_version]);

  useEffect(() => {
    if (dirty && artifacts) {
      try {
        localStorage.setItem(
          storageKey,
          JSON.stringify({ version: editVersion, artifacts })
        );
      } catch {
        // Ignore storage quota errors
      }
    }
  }, [artifacts, dirty, editVersion, storageKey]);

  function change(value: RecordV2) {
    setArtifacts(value);
    setDirty(true);
  }

  const pendingMinutes = Array.isArray(artifacts?.tasks)
    ? artifacts.tasks.reduce(
        (sum: number, t: RecordV2) =>
          t.status === 'done' ? sum : sum + (Number(t.estimated_minutes) || 0),
        0
      )
    : 0;
  const maxMinutes = Math.round((Number(experiment.time_cap) || 0) * 60);
  const exceedsTimeCap = pendingMinutes > maxMinutes;

  const sanitizeForSave = (raw: RecordV2) => ({
    ...raw,
    costs: {
      ...(raw.costs || {}),
      unit: (raw.costs?.unit || '').trim() || 'đơn',
      period: raw.costs?.period || 'week',
      reserve_vnd:
        typeof raw.costs?.reserve_vnd === 'number' && Number.isFinite(raw.costs.reserve_vnd)
          ? Math.max(0, Math.round(raw.costs.reserve_vnd))
          : 0,
      hours_per_unit:
        typeof raw.costs?.hours_per_unit === 'number' && raw.costs.hours_per_unit > 0
          ? raw.costs.hours_per_unit
          : null,
    },
  });

  return (
    <section style={{ display: 'flex', flexDirection: 'column', gap: '18px' }}>
      <div className="va-panel">
        <div className="va-panel-head">
          <div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
              <h2>Trợ lý Kiểm tra nhu cầu khách hàng</h2>
              <StatusBadge tone={experiment.status === 'active' ? 'positive' : 'accent'}>
                {experiment.status === 'active'
                  ? 'Đang chạy phép thử'
                  : experiment.active_plan_version
                    ? `Kế hoạch v${experiment.active_plan_version}`
                    : 'Chưa có kế hoạch'}
              </StatusBadge>
            </div>
            <p className="va-panel-sub">{experiment.hypothesis}</p>
          </div>

          <button
            type="button"
            className="ws-btn ws-btn-primary ws-btn-sm"
            disabled={action.busy}
            onClick={() =>
              void action.run(async () =>
                onJob(await call(`${base}/kit`, {}, 'POST', keyV2()))
              )
            }
          >
            <Sparkle size={16} weight="fill" aria-hidden="true" />
            <span>Nhờ trợ lý chuẩn bị bộ công cụ</span>
          </button>
        </div>

        {savedDrafts.length > 0 && (
          <label className="ws-field" style={{ maxWidth: '420px' }}>
            <span className="ws-label">Bản đề xuất trợ lý đã tạo ({savedDrafts.length})</span>
            <select
              className="ws-select"
              value={draft?.id || ''}
              onChange={(e) =>
                setDraft(savedDrafts.find((d) => d.id === e.target.value) || null)
              }
            >
              {savedDrafts.map((d) => (
                <option key={d.id} value={d.id}>
                  {new Date(d.created_at).toLocaleString('vi-VN')} · Dựa trên v{d.based_on_plan_version}
                </option>
              ))}
            </select>
          </label>
        )}

        {dirty && editVersion !== experiment.active_plan_version && (
          <div className="ws-callout is-warning" role="status">
            <WarningCircle size={18} weight="fill" aria-hidden="true" />
            <div className="ws-callout-body">
              <strong>
                Bản nháp dựa trên v{editVersion}, kế hoạch hiện tại là v{experiment.active_plan_version}.
              </strong>
              <span>Nội dung bạn chỉnh vẫn được giữ trên thiết bị.</span>
              <div className="ws-callout-actions">
                <button
                  type="button"
                  className="ws-btn ws-btn-secondary ws-btn-sm"
                  onClick={() => {
                    setArtifacts(plan?.artifacts || null);
                    setEditVersion(experiment.active_plan_version);
                    setDirty(false);
                    localStorage.removeItem(storageKey);
                  }}
                >
                  Đọc lại phiên bản hiện tại
                </button>
              </div>
            </div>
          </div>
        )}

        {draft && (
          <aside className="ws-callout is-accent">
            <Sparkle size={18} weight="fill" color="var(--ws-accent)" aria-hidden="true" />
            <div className="ws-callout-body">
              <strong>Bộ công cụ gợi ý đã sẵn sàng để xem và chỉnh</strong>
              <span>{draft.rationale}</span>
              {dirty && (
                <span className="ws-field-hint">
                  Bản đang chỉnh trên màn hình có thay đổi chưa lưu; nạp đề xuất sẽ thay thế bản nháp hiện tại.
                </span>
              )}
              <div className="ws-callout-actions">
                <button
                  type="button"
                  className="ws-btn ws-btn-primary ws-btn-sm"
                  onClick={() => {
                    setArtifacts(draft.artifacts);
                    setEditVersion(experiment.active_plan_version);
                    setDirty(true);
                  }}
                >
                  Nạp đề xuất vào bản nháp
                </button>
              </div>
            </div>
          </aside>
        )}

        {!artifacts ? (
          <div className="ws-empty-state" style={{ padding: '20px 0 8px' }}>
            <h3>Chưa có bộ công cụ cho phép thử này</h3>
            <p>
              Bấm “Nhờ trợ lý chuẩn bị bộ công cụ” để sinh bài chào bán, biểu mẫu đặt hàng, bảng chi phí, chỉ số đo và danh sách việc cần làm. Nếu bạn đã thử bán bên ngoài, chuyển thẳng sang Trợ lý Theo dõi để ghi kết quả ngay.
            </p>
            <button
              type="button"
              className="ws-btn ws-btn-secondary ws-btn-sm"
              onClick={onTracking}
            >
              <span>Chuyển sang Trợ lý Theo dõi</span>
              <ArrowRight size={14} weight="bold" aria-hidden="true" />
            </button>
          </div>
        ) : (
          <>
            <nav className="va-sub-tabs" aria-label="Năm công cụ thử nhu cầu">
              {TOOL_TABS.map(({ id, label, icon: Icon }) => (
                <button
                  type="button"
                  key={id}
                  className={`va-sub-tab ${tab === id ? 'is-active' : ''}`}
                  aria-current={tab === id ? 'page' : undefined}
                  onClick={() => setTab(id)}
                >
                  <Icon size={16} weight={tab === id ? 'fill' : 'regular'} aria-hidden="true" />
                  <span>{label}</span>
                </button>
              ))}
            </nav>

            {tab === 'sales_copy' && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
                <label className="ws-field">
                  <span className="ws-label">Nội dung chào bán (bạn tự xem lại và đăng trên kênh đã chọn)</span>
                  <textarea
                    className="ws-textarea"
                    rows={10}
                    style={{ minHeight: '220px' }}
                    value={artifacts.sales_copy}
                    onChange={(e) => change({ ...artifacts, sales_copy: e.target.value })}
                  />
                </label>
                <div className="va-actions-row">
                  <button
                    type="button"
                    className="ws-btn ws-btn-secondary ws-btn-sm"
                    onClick={() =>
                      void action.run(async () => {
                        await navigator.clipboard.writeText(artifacts.sales_copy);
                        setCopiedCopy(true);
                        window.setTimeout(() => setCopiedCopy(false), 2000);
                      })
                    }
                  >
                    {copiedCopy ? (
                      <CheckCircle size={15} weight="fill" aria-hidden="true" />
                    ) : (
                      <Copy size={15} weight="regular" aria-hidden="true" />
                    )}
                    <span>{copiedCopy ? 'Đã sao chép bài chào bán' : 'Sao chép nội dung'}</span>
                  </button>
                </div>
              </div>
            )}

            {tab === 'order_form' && (
              <OrderFormEditor
                call={call}
                projectBase={projectBase}
                experiment={experiment}
                suggestion={artifacts.order_form}
              />
            )}

            {tab === 'costs' && (
              <CostWorksheet
                call={call}
                base={base}
                value={artifacts.costs}
                onChange={(costs) => change({ ...artifacts, costs })}
              />
            )}

            {tab === 'metrics' && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
                <p className="va-section-note">
                  Tách riêng từng mức bằng chứng: {Object.values(kindLabels).join(' · ')}.
                </p>
                <label className="ws-field">
                  <span className="ws-label">Định nghĩa chỉ số cần ghi (mỗi dòng một chỉ số)</span>
                  <textarea
                    className="ws-textarea"
                    rows={6}
                    value={(artifacts.metrics || []).join('\n')}
                    onChange={(e) =>
                      change({
                        ...artifacts,
                        metrics: e.target.value.split('\n').filter(Boolean),
                      })
                    }
                  />
                </label>
                <div>
                  <button
                    type="button"
                    className="ws-btn ws-btn-secondary ws-btn-sm"
                    onClick={onTracking}
                  >
                    <span>Ghi và xem kết quả ở Trợ lý Theo dõi</span>
                    <ArrowRight size={14} weight="bold" aria-hidden="true" />
                  </button>
                </div>
              </div>
            )}

            {tab === 'tasks' && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
                <div className="va-studio-meta-bar">
                  <span>
                    Tổng thời gian việc chưa hoàn thành:{' '}
                    <strong className="ws-num">{pendingMinutes} phút</strong> / giới hạn{' '}
                    <strong className="ws-num">{maxMinutes} phút</strong> ({experiment.time_cap} giờ)
                  </span>
                  {exceedsTimeCap && (
                    <StatusBadge tone="danger">Vượt quỹ giờ phép thử</StatusBadge>
                  )}
                </div>

                {(artifacts.tasks || []).map((t: RecordV2, i: number) => (
                  <div className="va-task-card" key={i}>
                    <label className="ws-field">
                      <span className="ws-label">Việc #{i + 1}</span>
                      <input
                        className="ws-input"
                        value={t.title}
                        onChange={(e) => {
                          const tasks = [...artifacts.tasks];
                          tasks[i] = { ...t, title: e.target.value };
                          change({ ...artifacts, tasks });
                        }}
                      />
                    </label>

                    <label className="ws-field">
                      <span className="ws-label">Số phút</span>
                      <input
                        className="ws-input"
                        type="number"
                        min="0"
                        step="5"
                        value={t.estimated_minutes}
                        onChange={(e) => {
                          const tasks = [...artifacts.tasks];
                          tasks[i] = {
                            ...t,
                            estimated_minutes: Math.max(0, Math.round(Number(e.target.value) || 0)),
                          };
                          change({ ...artifacts, tasks });
                        }}
                      />
                    </label>

                    <label className="ws-field">
                      <span className="ws-label">Hạn hoàn thành</span>
                      <input
                        className="ws-input"
                        type="datetime-local"
                        value={localDateTime(t.due_at)}
                        onChange={(e) => {
                          const tasks = [...artifacts.tasks];
                          tasks[i] = {
                            ...t,
                            due_at: e.target.value ? new Date(e.target.value).toISOString() : null,
                          };
                          change({ ...artifacts, tasks });
                        }}
                      />
                    </label>

                    <button
                      type="button"
                      className="ws-btn ws-btn-danger-outline ws-btn-sm"
                      disabled={artifacts.tasks.length <= 1}
                      aria-label={`Xóa việc ${i + 1}`}
                      onClick={() =>
                        change({
                          ...artifacts,
                          tasks: artifacts.tasks.filter((_: unknown, n: number) => n !== i),
                        })
                      }
                    >
                      <Trash size={14} weight="regular" aria-hidden="true" />
                    </button>
                  </div>
                ))}

                <div>
                  <button
                    type="button"
                    className="ws-btn ws-btn-secondary ws-btn-sm"
                    onClick={() =>
                      change({
                        ...artifacts,
                        tasks: [
                          ...artifacts.tasks,
                          {
                            title: 'Việc mới',
                            estimated_minutes: 30,
                            status: 'todo',
                            due_at: null,
                            blocker: null,
                            evidence_refs: [],
                            depends_on: [],
                          },
                        ],
                      })
                    }
                  >
                    <Plus size={14} weight="bold" aria-hidden="true" />
                    <span>Thêm việc cần làm</span>
                  </button>
                </div>
              </div>
            )}

            <div className="va-savebar">
              <label className="ws-field">
                <span className="ws-label">Lý do lưu phiên bản kế hoạch</span>
                <input
                  className="ws-input"
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                />
              </label>

              <StatusBadge tone={dirty ? 'warning' : 'neutral'}>
                {dirty ? 'Có thay đổi chưa lưu' : 'Đã khớp bản lưu'}
              </StatusBadge>

              <button
                type="button"
                className="ws-btn ws-btn-primary"
                disabled={
                  action.busy ||
                  !dirty ||
                  exceedsTimeCap ||
                  editVersion !== experiment.active_plan_version
                }
                onClick={() =>
                  void action.run(async () => {
                    await call(
                      `${base}/plans`,
                      {
                        expected_version: editVersion,
                        artifacts: sanitizeForSave(artifacts),
                        change_reason: reason.trim() || 'Cập nhật kế hoạch thử nhu cầu',
                      },
                      'POST'
                    );
                    localStorage.removeItem(storageKey);
                    setDirty(false);
                    await onReload();
                  })
                }
              >
                Lưu phiên bản kế hoạch
              </button>

              {plan && experiment.status === 'draft' && (
                <button
                  type="button"
                  className="ws-btn ws-btn-secondary"
                  disabled={dirty || action.busy}
                  onClick={() =>
                    void action.run(async () => {
                      await call(
                        base,
                        { expected_version: experiment.version, status: 'active' },
                        'PATCH'
                      );
                      await onReload();
                    })
                  }
                >
                  <Play size={15} weight="fill" aria-hidden="true" />
                  <span>Bắt đầu phép thử</span>
                </button>
              )}
            </div>
          </>
        )}

        {action.status}
      </div>
    </section>
  );
}
