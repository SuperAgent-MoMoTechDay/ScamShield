import { useEffect, useState } from 'react';
import { Calculator, Plus, Trash } from '@phosphor-icons/react';
import { keyV2, type CallV2, type RecordV2 } from '../../api/ventureV2';
import { localDateTime, money, useAction } from './shared';

const unitCostFields: Array<[string, string]> = [
  ['price_vnd', 'Giá bán / đơn (VNĐ)'],
  ['unit_cost_vnd', 'Giá vốn / đơn (VNĐ)'],
  ['packaging_vnd', 'Đóng gói / đơn (VNĐ)'],
  ['fees_vnd', 'Phí thanh toán, sàn / đơn (VNĐ)'],
  ['shipping_vnd', 'Trợ giá giao hàng / đơn (VNĐ)'],
  ['acquisition_vnd', 'Tìm khách / đơn (VNĐ)'],
  ['loss_vnd', 'Hao hụt, hoàn / đơn (VNĐ)'],
];

const periodAndHoursFields: Array<[string, string, boolean]> = [
  ['fixed_cost_vnd', 'Chi cố định / kỳ (VNĐ)', false],
  ['income_target_vnd', 'Thu nhập mục tiêu / kỳ (VNĐ)', false],
  ['reserve_vnd', 'Dự phòng kinh doanh (VNĐ)', false],
  ['weekly_hours', 'Giờ làm mỗi tuần', true],
  ['acquisition_hours', 'Giờ tìm khách / tuần', true],
  ['preparation_hours', 'Giờ chuẩn bị cố định / tuần', true],
  ['hours_per_unit', 'Giờ phục vụ một đơn (> 0)', true],
];

export function CostWorksheet({
  value,
  onChange,
  call,
  base,
}: {
  value: RecordV2;
  onChange: (value: RecordV2) => void;
  call: CallV2;
  base: string;
}) {
  const [result, setResult] = useState<RecordV2 | null>(null);
  const action = useAction();

  useEffect(() => setResult(null), [value]);

  const updateNumeric = (key: string, raw: string, isFloat: boolean) => {
    if (raw === '') {
      // reserve_vnd is non-nullable integer (defaults to 0); other fields allow null when unknown.
      onChange({ ...value, [key]: key === 'reserve_vnd' ? 0 : null });
      return;
    }
    const parsed = Number(raw);
    if (!Number.isFinite(parsed) || parsed < 0) return;
    if (key === 'hours_per_unit' && parsed === 0) {
      onChange({ ...value, [key]: null });
      return;
    }
    onChange({
      ...value,
      [key]: isFloat ? parsed : Math.round(parsed),
    });
  };

  const payloadForServer = () => ({
    ...value,
    unit: (value.unit || '').trim() || 'đơn',
    period: value.period || 'week',
    reserve_vnd: typeof value.reserve_vnd === 'number' && Number.isFinite(value.reserve_vnd)
      ? Math.max(0, Math.round(value.reserve_vnd))
      : 0,
    hours_per_unit:
      typeof value.hours_per_unit === 'number' && value.hours_per_unit > 0
        ? value.hours_per_unit
        : null,
  });

  return (
    <div className="va-panel">
      <div className="va-panel-head">
        <div>
          <h3>Bảng tính chi phí & công suất</h3>
          <p className="va-panel-sub">
            Để trống các khoản chưa biết. Chỉ nhập 0 khi bạn đã xác nhận không phát sinh khoản chi đó.
          </p>
        </div>
        <button
          type="button"
          className="ws-btn ws-btn-secondary ws-btn-sm"
          disabled={action.busy}
          onClick={() =>
            void action.run(async () =>
              setResult(await call(`${base}/cost-preview`, payloadForServer(), 'POST'))
            )
          }
        >
          <Calculator size={16} weight="regular" aria-hidden="true" />
          <span>{action.busy ? 'Đang tính...' : 'Tính thử chi phí'}</span>
        </button>
      </div>

      <div className="va-form-grid">
        <label className="ws-field">
          <span className="ws-label">Đơn vị bán</span>
          <input
            className="ws-input"
            placeholder="VD: đơn, ly, buổi, gói"
            value={value.unit ?? ''}
            onChange={(e) => onChange({ ...value, unit: e.target.value })}
          />
        </label>

        <label className="ws-field">
          <span className="ws-label">Kỳ tính</span>
          <select
            className="ws-select"
            value={value.period || 'week'}
            onChange={(e) => onChange({ ...value, period: e.target.value })}
          >
            <option value="week">Theo tuần</option>
            <option value="month">Theo tháng</option>
          </select>
        </label>
      </div>

      <div className="va-form-grid-3">
        {unitCostFields.map(([key, title]) => (
          <label className="ws-field" key={key}>
            <span className="ws-label">{title}</span>
            <input
              className="ws-input"
              type="number"
              min="0"
              step="1"
              placeholder="Chưa rõ"
              value={value[key] ?? ''}
              onChange={(e) => updateNumeric(key, e.target.value, false)}
            />
          </label>
        ))}

        {periodAndHoursFields.map(([key, title, isFloat]) => (
          <label className="ws-field" key={key}>
            <span className="ws-label">{title}</span>
            <input
              className="ws-input"
              type="number"
              min={key === 'hours_per_unit' ? '0.05' : '0'}
              step={isFloat ? '0.1' : '1'}
              placeholder={key === 'reserve_vnd' ? '0' : 'Chưa rõ'}
              value={value[key] ?? ''}
              onChange={(e) => updateNumeric(key, e.target.value, isFloat)}
            />
          </label>
        ))}
      </div>

      <details className="va-details-card">
        <summary>
          Lịch tiền thực thu / thực chi ({(value.cash_events || []).length} khoản)
        </summary>
        <div className="va-details-body">
          <p className="va-section-note">
            Nhập số âm cho khoản chi ra (nhập hàng, cọc, đóng gói), số dương cho tiền thực thu. Không trừ giá vốn lần hai nếu đã ghi chi nhập hàng trước đó.
          </p>
          {(value.cash_events || []).map((event: RecordV2, i: number) => (
            <div className="va-form-grid-3" key={event.id || i} style={{ alignItems: 'end' }}>
              <label className="ws-field">
                <span className="ws-label">Thời điểm</span>
                <input
                  className="ws-input"
                  type="datetime-local"
                  value={localDateTime(event.at)}
                  onChange={(e) => {
                    const rows = [...value.cash_events];
                    rows[i] = {
                      ...event,
                      at: e.target.value ? new Date(e.target.value).toISOString() : '',
                    };
                    onChange({ ...value, cash_events: rows });
                  }}
                />
              </label>

              <label className="ws-field">
                <span className="ws-label">Số tiền (VNĐ)</span>
                <input
                  className="ws-input"
                  type="number"
                  step="1"
                  value={event.amount_vnd}
                  onChange={(e) => {
                    const rows = [...value.cash_events];
                    rows[i] = { ...event, amount_vnd: Math.round(Number(e.target.value) || 0) };
                    onChange({ ...value, cash_events: rows });
                  }}
                />
              </label>

              <button
                type="button"
                className="ws-btn ws-btn-danger-outline ws-btn-sm"
                onClick={() =>
                  onChange({
                    ...value,
                    cash_events: value.cash_events.filter((_: unknown, n: number) => n !== i),
                  })
                }
              >
                <Trash size={14} weight="regular" aria-hidden="true" />
                <span>Xóa dòng</span>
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
                  cash_events: [
                    ...(value.cash_events || []),
                    { id: keyV2(), at: new Date().toISOString(), amount_vnd: 0 },
                  ],
                })
              }
            >
              <Plus size={14} weight="bold" aria-hidden="true" />
              <span>Thêm khoản thu / chi</span>
            </button>
          </div>
        </div>
      </details>

      {action.status}

      {result && (
        <div aria-live="polite" style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
          <dl className="va-kpi-grid-6">
            {[
              ['Biến phí / đơn', money(result.variable_cost_vnd), false],
              ['Biên đóng góp / đơn', money(result.contribution_vnd), true],
              ['Đơn hòa vốn', result.break_even_units ?? 'Chưa rõ', false],
              ['Đơn đạt mục tiêu', result.target_units ?? 'Chưa rõ', false],
              ['Công suất / tuần', result.weekly_capacity ?? 'Chưa rõ', false],
              ['Vốn cần chuẩn bị', money(result.capital_required_vnd), true],
            ].map(([k, v, hi]) => (
              <div className={`va-kpi-tile ${hi ? 'is-highlight' : ''}`} key={String(k)}>
                <dt>{k}</dt>
                <dd>{String(v)}</dd>
              </div>
            ))}
          </dl>
          {result.limitations.length > 0 && (
            <div className="ws-callout">
              <div className="ws-callout-body">
                {result.limitations.map((s: string) => (
                  <span key={s}>{s}</span>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
