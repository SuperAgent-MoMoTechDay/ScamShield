import { useEffect, useRef, useState } from 'react';
import { CheckCircle, ShieldCheck } from '@phosphor-icons/react';
import { keyV2, requestV2, type RecordV2 } from '../../api/ventureV2';
import { money, useAction } from './shared';
import '../../styles/workspace-tokens.css';
import '../../styles/workspace-components.css';
import './VentureAdvisorV2.css';

export function PublicOrderPage({ token }: { token: string }) {
  const [form, setForm] = useState<RecordV2 | null>(null);
  const [quantities, setQuantities] = useState<Record<string, number>>({});
  const [contact, setContact] = useState('');
  const [delivery, setDelivery] = useState('');
  const [website, setWebsite] = useState('');
  const [received, setReceived] = useState<RecordV2 | null>(null);
  const action = useAction();
  const key = useRef(keyV2());

  useEffect(() => {
    key.current = keyV2();
    setForm(null);
    setReceived(null);
    setQuantities({});
    void action.run(async () => {
      const result = await requestV2(`/public/order-forms/${token}`);
      setForm(result);
      setDelivery(result.delivery_options?.[0] || '');
    });
  }, [token]);

  const totalVnd = form
    ? form.items.reduce(
        (sum: number, item: RecordV2, idx: number) =>
          sum + (quantities[idx] || 0) * (Number(item.unit_price_vnd) || 0),
        0
      )
    : 0;
  const hasSelection = Object.values(quantities).some((q) => q > 0);

  return (
    <div className="workspace-theme va-public-shell">
      <main className="va-public-card" id="main-content">
        <a href="/" rel="noreferrer" className="va-public-brand">
          <ShieldCheck size={18} weight="fill" aria-hidden="true" />
          <span>ScamShield · Biểu mẫu đăng ký đặt hàng</span>
        </a>

        {action.busy && !form && (
          <p role="status" className="va-section-note">
            Đang mở biểu mẫu…
          </p>
        )}

        {action.status}

        {received ? (
          <section
            role="status"
            className="ws-callout is-positive"
            style={{ padding: '20px' }}
          >
            <CheckCircle size={22} weight="fill" aria-hidden="true" />
            <div className="ws-callout-body">
              <strong>Đã nhận yêu cầu đặt hàng</strong>
              <span>{received.message}</span>
              <span className="ws-num" style={{ marginTop: '4px' }}>
                Mã tham chiếu: <strong>{received.reference}</strong>
              </span>
            </div>
          </section>
        ) : (
          form && (
            <form
              style={{ display: 'flex', flexDirection: 'column', gap: '18px' }}
              onSubmit={(e) => {
                e.preventDefault();
                void action.run(async () => {
                  const cleanQuantities = Object.fromEntries(
                    Object.entries(quantities).map(([k, v]) => [k, Math.max(0, Math.floor(v || 0))])
                  );
                  setReceived(
                    await requestV2(
                      `/public/order-forms/${token}/orders`,
                      undefined,
                      {
                        quantities: cleanQuantities,
                        contact,
                        delivery,
                        website,
                      },
                      'POST',
                      key.current
                    )
                  );
                });
              }}
            >
              <div>
                <h1>{form.title}</h1>
                {form.description && (
                  <p className="va-panel-sub" style={{ marginTop: '8px', whiteSpace: 'pre-line' }}>
                    {form.description}
                  </p>
                )}
              </div>

              <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
                <span className="ws-label">Chọn số lượng sản phẩm / dịch vụ</span>
                {form.items.map((item: RecordV2, i: number) => (
                  <label className="va-public-item" key={i}>
                    <div className="va-list-row-copy">
                      <strong>{item.name}</strong>
                      <span className="ws-num">{money(item.unit_price_vnd)}</span>
                    </div>
                    <input
                      className="ws-input"
                      type="number"
                      min="0"
                      max="1000"
                      step="1"
                      aria-label={`Số lượng ${item.name}`}
                      value={quantities[i] || 0}
                      onChange={(e) =>
                        setQuantities({
                          ...quantities,
                          [i]: Math.max(0, Math.min(1000, Math.floor(Number(e.target.value) || 0))),
                        })
                      }
                    />
                  </label>
                ))}
              </div>

              {hasSelection && (
                <div className="va-public-total">
                  <span>Tạm tính</span>
                  <strong>{money(totalVnd)}</strong>
                </div>
              )}

              <label className="ws-field">
                <span className="ws-label">Cách nhận hàng</span>
                <select
                  className="ws-select"
                  value={delivery}
                  onChange={(e) => setDelivery(e.target.value)}
                >
                  {form.delivery_options.map((o: string) => (
                    <option key={o} value={o}>
                      {o}
                    </option>
                  ))}
                </select>
              </label>

              <label className="ws-field">
                <span className="ws-label">
                  Thông tin liên hệ {form.require_contact ? '(bắt buộc)' : '(không bắt buộc)'}
                </span>
                <input
                  className="ws-input"
                  required={form.require_contact}
                  maxLength={500}
                  placeholder="Số điện thoại, Zalo hoặc Facebook để chủ dự án xác nhận"
                  value={contact}
                  onChange={(e) => setContact(e.target.value)}
                />
              </label>

              <div className="v2-honeypot" aria-hidden="true">
                <label>
                  Website
                  <input
                    tabIndex={-1}
                    autoComplete="off"
                    value={website}
                    onChange={(e) => setWebsite(e.target.value)}
                  />
                </label>
              </div>

              <div className="ws-callout">
                <div className="ws-callout-body">
                  <span>
                    Thông tin liên hệ chỉ chuyển cho chủ dự án để xác nhận đơn. Biểu mẫu này chưa thu tiền hoặc xác nhận thanh toán.
                  </span>
                </div>
              </div>

              <button
                type="submit"
                className="ws-btn ws-btn-primary ws-btn-full"
                disabled={action.busy || !hasSelection}
              >
                {action.busy ? 'Đang gửi yêu cầu…' : 'Gửi yêu cầu đặt hàng'}
              </button>
            </form>
          )
        )}
      </main>
    </div>
  );
}
