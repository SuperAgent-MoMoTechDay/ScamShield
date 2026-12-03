import { useEffect, useState } from 'react';
import {
  ArrowSquareOut,
  CheckCircle,
  Copy,
  LinkSimple,
  Lock,
  PencilSimple,
  Plus,
  Trash,
  X,
} from '@phosphor-icons/react';
import { keyV2, type CallV2, type PageV2, type RecordV2 } from '../../api/ventureV2';
import { localDateTime, money, useAction } from './shared';
import { StatusBadge } from '../workspace/StatusBadge';

export function OfferFields({
  value,
  onChange,
}: {
  value: RecordV2;
  onChange: (next: RecordV2) => void;
}) {
  const items: RecordV2[] = value.items || [];

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
      <label className="ws-field">
        <span className="ws-label">Tiêu đề biểu mẫu</span>
        <input
          className="ws-input"
          value={value.title || ''}
          onChange={(e) => onChange({ ...value, title: e.target.value })}
        />
      </label>

      <label className="ws-field">
        <span className="ws-label">Mô tả sản phẩm / điều kiện giao nhận</span>
        <textarea
          className="ws-textarea"
          style={{ minHeight: '96px' }}
          value={value.description || ''}
          onChange={(e) => onChange({ ...value, description: e.target.value })}
        />
      </label>

      <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
        <span className="ws-label">Danh sách sản phẩm / gói dịch vụ</span>
        {items.map((item, index) => (
          <div className="va-form-grid-3" key={index} style={{ alignItems: 'end' }}>
            <label className="ws-field">
              <span className="ws-field-hint">Tên mẫu #{index + 1}</span>
              <input
                className="ws-input"
                value={item.name}
                placeholder="VD: Suất cơm trưa đặt trước"
                onChange={(e) =>
                  onChange({
                    ...value,
                    items: items.map((row, n) =>
                      n === index ? { ...row, name: e.target.value } : row
                    ),
                  })
                }
              />
            </label>

            <label className="ws-field">
              <span className="ws-field-hint">Đơn giá (VNĐ)</span>
              <input
                className="ws-input"
                type="number"
                min="0"
                step="1"
                placeholder="Nhập giá nguyên"
                value={item.unit_price_vnd ?? ''}
                onChange={(e) =>
                  onChange({
                    ...value,
                    items: items.map((row, n) =>
                      n === index
                        ? {
                            ...row,
                            unit_price_vnd:
                              e.target.value === '' ? null : Math.round(Number(e.target.value)),
                          }
                        : row
                    ),
                  })
                }
              />
            </label>

            <button
              type="button"
              className="ws-btn ws-btn-danger-outline ws-btn-sm"
              disabled={items.length <= 1}
              onClick={() =>
                onChange({
                  ...value,
                  items: items.filter((_, n) => n !== index),
                })
              }
            >
              <Trash size={14} weight="regular" aria-hidden="true" />
              <span>Bỏ mẫu</span>
            </button>
          </div>
        ))}
        <div>
          <button
            type="button"
            className="ws-btn ws-btn-secondary ws-btn-sm"
            onClick={() =>
              onChange({
                ...value,
                items: [...items, { name: '', quantity: 1, unit_price_vnd: null }],
              })
            }
          >
            <Plus size={14} weight="bold" aria-hidden="true" />
            <span>Thêm mẫu sản phẩm / dịch vụ</span>
          </button>
        </div>
      </div>

      <div className="va-form-grid">
        <label className="ws-field">
          <span className="ws-label">Cách nhận hàng (mỗi dòng một lựa chọn)</span>
          <textarea
            className="ws-textarea"
            style={{ minHeight: '92px' }}
            value={(value.delivery_options || ['Thỏa thuận sau']).join('\n')}
            onChange={(e) =>
              onChange({
                ...value,
                delivery_options: e.target.value.split('\n').map((s) => s.trim()).filter(Boolean),
              })
            }
          />
        </label>

        <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
          <label className="ws-field">
            <span className="ws-label">Thời điểm hết hạn (không bắt buộc)</span>
            <input
              className="ws-input"
              type="datetime-local"
              value={localDateTime(value.expires_at)}
              onChange={(e) =>
                onChange({
                  ...value,
                  expires_at: e.target.value ? new Date(e.target.value).toISOString() : null,
                })
              }
            />
          </label>

          <label className="va-check-row">
            <input
              type="checkbox"
              checked={value.require_contact !== false}
              onChange={(e) => onChange({ ...value, require_contact: e.target.checked })}
            />
            <span>Yêu cầu khách để lại thông tin liên hệ để xác nhận đơn</span>
          </label>
        </div>
      </div>
    </div>
  );
}

function buildInitialDraft(suggestion: RecordV2 | undefined, experiment: RecordV2): RecordV2 {
  const items = suggestion?.items?.length
    ? suggestion.items.map((i: RecordV2) => ({
        name: i.name || '',
        quantity: typeof i.quantity === 'number' && i.quantity >= 1 ? Math.round(i.quantity) : 1,
        unit_price_vnd: i.unit_price_vnd ?? null,
      }))
    : [{ name: 'Sản phẩm / dịch vụ', quantity: 1, unit_price_vnd: null }];
  const delivery =
    Array.isArray(suggestion?.delivery_options) && suggestion.delivery_options.length > 0
      ? suggestion.delivery_options
      : ['Thỏa thuận sau'];
  return {
    title: suggestion?.title || 'Đăng ký đặt hàng',
    description: suggestion?.description || experiment.offer || '',
    items,
    delivery_options: delivery,
    require_contact: suggestion?.require_contact !== false,
    expires_at: suggestion?.expires_at || null,
  };
}

export function OrderFormEditor({
  call,
  projectBase,
  experiment,
  suggestion,
}: {
  call: CallV2;
  projectBase: string;
  experiment: RecordV2;
  suggestion: RecordV2;
}) {
  const [forms, setForms] = useState<RecordV2[]>([]);
  const [editing, setEditing] = useState<RecordV2 | null>(null);
  const [draft, setDraft] = useState<RecordV2>(() => buildInitialDraft(suggestion, experiment));
  const [link, setLink] = useState('');
  const [copied, setCopied] = useState(false);
  const action = useAction();

  const suggestionKey = JSON.stringify(suggestion || {});
  useEffect(() => {
    if (!editing) {
      setDraft(buildInitialDraft(suggestion, experiment));
    }
  }, [suggestionKey, experiment.id]);

  const load = async () =>
    setForms(
      (await call<PageV2>(`${projectBase}/order-forms`)).items.filter(
        (f) => f.experiment_id === experiment.id
      )
    );

  useEffect(() => {
    void action.run(load);
  }, [experiment.id]);

  const valid = Boolean(
    draft.title?.trim() &&
      Array.isArray(draft.delivery_options) &&
      draft.delivery_options.length > 0 &&
      Array.isArray(draft.items) &&
      draft.items.length > 0 &&
      draft.items.every(
        (i: RecordV2) =>
          i.name?.trim() &&
          typeof i.unit_price_vnd === 'number' &&
          Number.isInteger(i.unit_price_vnd) &&
          i.unit_price_vnd >= 0
      )
  );

  return (
    <div className="va-panel">
      <div className="va-panel-head">
        <div>
          <h3>{editing ? `Chỉnh sửa biểu mẫu: ${editing.title}` : 'Biểu mẫu nhận đơn công khai'}</h3>
          <p className="va-panel-sub">
            Soạn đề nghị bán, xem trước rồi chủ động mở liên kết gửi khách. Biểu mẫu chỉ nhận yêu cầu đặt hàng; bạn xác nhận thanh toán riêng.
          </p>
        </div>
        {editing && (
          <button
            type="button"
            className="ws-btn ws-btn-ghost ws-btn-sm"
            onClick={() => {
              setEditing(null);
              setDraft(buildInitialDraft(suggestion, experiment));
            }}
          >
            <X size={15} weight="bold" aria-hidden="true" />
            <span>Hủy chỉnh sửa</span>
          </button>
        )}
      </div>

      <OfferFields value={draft} onChange={setDraft} />

      <details className="va-details-card">
        <summary>Xem trước biểu mẫu khách hàng sẽ thấy</summary>
        <div className="va-details-body">
          <strong>{draft.title || 'Chưa có tiêu đề'}</strong>
          <p className="va-section-note">{draft.description || 'Chưa có mô tả'}</p>
          <div className="va-list-stack">
            {(draft.items || []).map((i: RecordV2, n: number) => (
              <div className="va-list-row" key={n}>
                <span>{i.name || `Mẫu #${n + 1}`}</span>
                <strong className="ws-num">{money(i.unit_price_vnd)}</strong>
              </div>
            ))}
          </div>
          <span className="ws-field-hint">
            Khách chọn số lượng, cách nhận ({(draft.delivery_options || []).join(', ')}) và để lại liên hệ.
          </span>
        </div>
      </details>

      <div className="va-actions-row">
        <button
          type="button"
          className="ws-btn ws-btn-primary"
          disabled={action.busy || !valid}
          onClick={() =>
            void action.run(async () => {
              const body = {
                ...draft,
                experiment_id: experiment.id,
                items: draft.items.map((i: RecordV2) => ({
                  name: i.name.trim(),
                  quantity: 1,
                  unit_price_vnd: Math.round(Number(i.unit_price_vnd)),
                })),
              };
              await call(
                `${projectBase}/order-forms${editing ? '/' + editing.id : ''}`,
                editing ? { ...body, expected_version: editing.version } : body,
                editing ? 'PATCH' : 'POST',
                keyV2()
              );
              setEditing(null);
              await load();
            })
          }
        >
          {editing ? 'Lưu chỉnh sửa biểu mẫu' : 'Lưu bản nháp biểu mẫu'}
        </button>
        {!valid && (
          <span className="ws-field-hint">
            Điền đầy đủ tiêu đề, tên mẫu, đơn giá nguyên (≥ 0 VNĐ) và ít nhất 1 cách nhận hàng.
          </span>
        )}
      </div>

      {action.status}

      {link && (
        <div className="ws-callout is-positive" role="status">
          <CheckCircle size={18} weight="fill" aria-hidden="true" />
          <div className="ws-callout-body">
            <strong>Liên kết nhận đơn đang mở</strong>
            <div className="va-link-copy-row" style={{ marginTop: '6px' }}>
              <input className="ws-input" readOnly value={link} aria-label="Liên kết nhận đơn" />
              <button
                type="button"
                className="ws-btn ws-btn-secondary ws-btn-sm"
                onClick={() =>
                  void action.run(async () => {
                    await navigator.clipboard.writeText(link);
                    setCopied(true);
                    window.setTimeout(() => setCopied(false), 2000);
                  })
                }
              >
                <Copy size={14} weight="regular" aria-hidden="true" />
                <span>{copied ? 'Đã sao chép' : 'Sao chép'}</span>
              </button>
              <a
                href={link}
                target="_blank"
                rel="noopener noreferrer"
                className="ws-btn ws-btn-primary ws-btn-sm"
              >
                <span>Mở trang khách</span>
                <ArrowSquareOut size={14} weight="bold" aria-hidden="true" />
              </a>
            </div>
            <span className="ws-field-hint">
              Hãy sao chép và lưu lại liên kết này. Mở lại biểu mẫu sẽ tạo liên kết mới và thu hồi liên kết cũ.
            </span>
          </div>
        </div>
      )}

      {forms.length > 0 && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
          <span className="ws-label">Biểu mẫu đã lưu ({forms.length})</span>
          <div className="va-list-stack">
            {forms.map((f) => (
              <div className="va-list-row" key={f.id}>
                <div className="va-list-row-copy">
                  <strong>{f.title}</strong>
                  <div style={{ display: 'flex', gap: '8px', alignItems: 'center', marginTop: '2px' }}>
                    <StatusBadge
                      tone={f.status === 'open' ? 'positive' : f.status === 'closed' ? 'neutral' : 'warning'}
                    >
                      {f.status === 'open'
                        ? 'Đang nhận yêu cầu'
                        : f.status === 'closed'
                          ? 'Đã đóng'
                          : 'Bản nháp'}
                    </StatusBadge>
                    <small>Phiên bản chào bán v{f.offer_version}</small>
                  </div>
                </div>

                <div className="va-actions-row">
                  {f.status !== 'open' && (
                    <>
                      <button
                        type="button"
                        className="ws-btn ws-btn-secondary ws-btn-sm"
                        disabled={action.busy}
                        onClick={() => {
                          setEditing(f);
                          setDraft(
                            Object.fromEntries(
                              [
                                'title',
                                'description',
                                'items',
                                'delivery_options',
                                'require_contact',
                                'expires_at',
                              ].map((k) => [k, f[k]])
                            )
                          );
                        }}
                      >
                        <PencilSimple size={14} weight="regular" aria-hidden="true" />
                        <span>Chỉnh</span>
                      </button>
                      <button
                        type="button"
                        className="ws-btn ws-btn-primary ws-btn-sm"
                        disabled={action.busy}
                        onClick={() =>
                          void action.run(async () => {
                            const result = await call(
                              `${projectBase}/order-forms/${f.id}/publish`,
                              {},
                              'POST'
                            );
                            setLink(window.location.origin + result.path);
                            await load();
                          })
                        }
                      >
                        <LinkSimple size={14} weight="bold" aria-hidden="true" />
                        <span>Mở liên kết</span>
                      </button>
                    </>
                  )}
                  {f.status === 'open' && (
                    <button
                      type="button"
                      className="ws-btn ws-btn-danger-outline ws-btn-sm"
                      disabled={action.busy}
                      onClick={() =>
                        void action.run(async () => {
                          await call(`${projectBase}/order-forms/${f.id}/close`, {}, 'POST');
                          setLink('');
                          await load();
                        })
                      }
                    >
                      <Lock size={14} weight="regular" aria-hidden="true" />
                      <span>Đóng & thu hồi link</span>
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
