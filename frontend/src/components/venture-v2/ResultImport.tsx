import { useEffect, useState } from 'react';
import {
  CheckCircle,
  FileCsv,
  Info,
  NotePencil,
  PencilSimple,
  Sparkle,
} from '@phosphor-icons/react';
import { keyV2, type CallV2, type PageV2, type RecordV2 } from '../../api/ventureV2';
import { kindLabels, useAction } from './shared';
import { StatusBadge } from '../workspace/StatusBadge';

const columns: Record<string, string> = {
  kind: 'Loại bằng chứng *',
  value: 'Giá trị số *',
  unit: 'Đơn vị *',
  period: 'Kỳ / ngày *',
  source_ref: 'Mã nguồn / đơn',
  customer_ref: 'Mã khách ẩn danh',
  cohort: 'Nhóm khách',
  notes: 'Ghi chú',
};

const MODES = [
  { id: 'manual', label: 'Nhập tay', icon: PencilSimple },
  { id: 'notes', label: 'Dán ghi chú (Trợ lý trích)', icon: NotePencil },
  { id: 'file', label: 'Nhập CSV / XLSX', icon: FileCsv },
] as const;

export function ResultImport({
  call,
  base,
  onJob,
  onReload,
  notePreview: latestPreview,
}: {
  call: CallV2;
  base: string;
  onJob: (j: RecordV2) => void;
  onReload: () => Promise<void>;
  notePreview: RecordV2 | null;
}) {
  const [notePreview, setNotePreview] = useState<RecordV2 | null>(latestPreview);
  const [noteHistory, setNoteHistory] = useState<RecordV2[]>([]);
  const [mode, setMode] = useState('manual');
  const [kind, setKind] = useState('inquiry');
  const [value, setValue] = useState('');
  const [unit, setUnit] = useState('người');
  const [period, setPeriod] = useState(() => new Date().toISOString().slice(0, 10));
  const [source, setSource] = useState('');
  const [cohort, setCohort] = useState('');
  const [manualNotes, setManualNotes] = useState('');
  const [rawNotes, setRawNotes] = useState('');
  const [imp, setImp] = useState<RecordV2 | null>(null);
  const [mapping, setMapping] = useState<Record<string, string>>({});
  const [skip, setSkip] = useState(false);
  const [saved, setSaved] = useState('');
  const [selected, setSelected] = useState<number[]>([]);
  const action = useAction();

  useEffect(() => {
    setNotePreview(latestPreview);
    setSelected([]);
  }, [latestPreview?.id]);

  useEffect(() => {
    if (mode === 'notes') {
      void action.run(async () => {
        const page = await call<PageV2>(`${base}/note-extractions`);
        setNoteHistory(page.items);
        if (!notePreview) setNotePreview(page.items[0] || null);
      });
    }
  }, [mode, base]);

  const candidates: RecordV2[] = notePreview?.candidates || [];
  const limitations: string[] = notePreview?.limitations || [];

  return (
    <div className="va-panel">
      <div className="va-panel-head">
        <div>
          <h3>Ghi nhận kết quả thực tế</h3>
          <p className="va-panel-sub">
            Nhập trực tiếp, dán ghi chú để trợ lý tách số liệu, hoặc tải lên bảng CSV / XLSX.
          </p>
        </div>
      </div>

      <nav className="va-sub-tabs" aria-label="Cách nhập kết quả">
        {MODES.map(({ id, label, icon: Icon }) => (
          <button
            type="button"
            key={id}
            className={`va-sub-tab ${mode === id ? 'is-active' : ''}`}
            aria-current={mode === id ? 'page' : undefined}
            onClick={() => {
              setMode(id);
              setSaved('');
            }}
          >
            <Icon size={15} weight={mode === id ? 'fill' : 'regular'} aria-hidden="true" />
            <span>{label}</span>
          </button>
        ))}
      </nav>

      {mode === 'manual' && (
        <form
          style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}
          onSubmit={(e) => {
            e.preventDefault();
            void action.run(async () => {
              await call(
                `${base}/observations`,
                {
                  kind,
                  value: Number(value),
                  unit: unit.trim(),
                  period: period.trim(),
                  source_type: 'manual',
                  source_ref: source.trim(),
                  cohort: cohort.trim() || null,
                  notes: manualNotes.trim(),
                },
                'POST',
                keyV2()
              );
              setValue('');
              setManualNotes('');
              setSaved('Đã lưu kết quả vào phép thử.');
              await onReload();
            });
          }}
        >
          <div className="va-form-grid-3">
            <label className="ws-field">
              <span className="ws-label">Loại bằng chứng</span>
              <select className="ws-select" value={kind} onChange={(e) => setKind(e.target.value)}>
                {Object.entries(kindLabels).map(([k, l]) => (
                  <option key={k} value={k}>
                    {l}
                  </option>
                ))}
              </select>
            </label>

            <label className="ws-field">
              <span className="ws-label">Giá trị</span>
              <input
                className="ws-input"
                required
                min="0"
                type="number"
                step="any"
                placeholder="VD: 12"
                value={value}
                onChange={(e) => setValue(e.target.value)}
              />
            </label>

            <label className="ws-field">
              <span className="ws-label">Đơn vị</span>
              <input
                className="ws-input"
                required
                placeholder="người, lượt, đơn, VND"
                value={unit}
                onChange={(e) => setUnit(e.target.value)}
              />
            </label>

            <label className="ws-field">
              <span className="ws-label">Kỳ / ngày</span>
              <input
                className="ws-input"
                required
                value={period}
                onChange={(e) => setPeriod(e.target.value)}
              />
            </label>

            <label className="ws-field">
              <span className="ws-label">Mã nguồn / đơn (chống trùng)</span>
              <input
                className="ws-input"
                placeholder="VD: post-ktx-01"
                value={source}
                onChange={(e) => setSource(e.target.value)}
              />
            </label>

            <label className="ws-field">
              <span className="ws-label">Nhóm khách cùng kỳ</span>
              <input
                className="ws-input"
                placeholder="VD: sv-ktx-khu-a"
                value={cohort}
                onChange={(e) => setCohort(e.target.value)}
              />
            </label>
          </div>

          <label className="ws-field">
            <span className="ws-label">Ghi chú bối cảnh</span>
            <textarea
              className="ws-textarea"
              style={{ minHeight: '84px' }}
              value={manualNotes}
              onChange={(e) => setManualNotes(e.target.value)}
            />
          </label>

          <div>
            <button type="submit" className="ws-btn ws-btn-primary" disabled={action.busy}>
              Lưu kết quả
            </button>
          </div>
        </form>
      )}

      {mode === 'notes' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
          <div className="ws-callout">
            <Info size={17} weight="regular" aria-hidden="true" />
            <div className="ws-callout-body">
              <span>
                Chỉ dán ghi chú kinh doanh cần thiết. Vui lòng xóa tên thật, số điện thoại và thông tin cá nhân trước khi nhờ trợ lý trích xuất.
              </span>
            </div>
          </div>

          <label className="ws-field">
            <span className="ws-label">Ghi chú kết quả khảo sát / bán thử</span>
            <textarea
              className="ws-textarea"
              rows={5}
              style={{ minHeight: '130px' }}
              placeholder="VD: Ngày 03/12 hỏi 25 bạn ở KTX khu A, có 6 bạn hỏi chi tiết giá, 2 bạn đặt đơn cơm trưa."
              value={rawNotes}
              onChange={(e) => setRawNotes(e.target.value)}
            />
          </label>

          <div className="va-actions-row">
            <button
              type="button"
              className="ws-btn ws-btn-primary"
              disabled={action.busy || !rawNotes.trim()}
              onClick={() =>
                void action.run(async () =>
                  onJob(
                    await call(
                      `${base}/note-extractions`,
                      { notes: rawNotes },
                      'POST',
                      keyV2()
                    )
                  )
                )
              }
            >
              <Sparkle size={15} weight="fill" aria-hidden="true" />
              <span>Nhờ trợ lý trích vào bản xem trước</span>
            </button>

            {noteHistory.length > 0 && (
              <select
                className="ws-select"
                style={{ width: 'auto', minWidth: '220px' }}
                aria-label="Lịch sử trích xuất ghi chú"
                value={notePreview?.id || ''}
                onChange={(e) => {
                  setNotePreview(noteHistory.find((n) => n.id === e.target.value) || null);
                  setSelected([]);
                }}
              >
                {noteHistory.map((n) => (
                  <option key={n.id} value={n.id}>
                    Trích lúc {new Date(n.created_at).toLocaleString('vi-VN')}
                  </option>
                ))}
              </select>
            )}
          </div>

          {notePreview && (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
              {limitations.length > 0 && (
                <div className="ws-callout is-warning" role="status">
                  <Info size={17} weight="fill" aria-hidden="true" />
                  <div className="ws-callout-body">
                    <strong>Lưu ý & câu hỏi cần xác nhận từ ghi chú</strong>
                    {limitations.map((item, idx) => (
                      <span key={idx}>• {item}</span>
                    ))}
                  </div>
                </div>
              )}

              {candidates.length === 0 ? (
                <p className="va-section-note">
                  Chưa tách được dòng số liệu đủ rõ (loại, số, đơn vị, kỳ). Hãy bổ sung thông tin cụ thể rồi trích lại hoặc chuyển sang Nhập tay.
                </p>
              ) : (
                <>
                  <div className="va-actions-row" style={{ justifyContent: 'space-between' }}>
                    <span className="ws-label">
                      Đề xuất tách được ({candidates.length} dòng — chỉ dòng được chọn mới lưu)
                    </span>
                    <button
                      type="button"
                      className="ws-btn ws-btn-ghost ws-btn-sm"
                      onClick={() =>
                        setSelected(
                          selected.length === candidates.length
                            ? []
                            : candidates.map((_, idx) => idx)
                        )
                      }
                    >
                      {selected.length === candidates.length ? 'Bỏ chọn tất cả' : 'Chọn tất cả'}
                    </button>
                  </div>

                  <div className="va-list-stack">
                    {candidates.map((row: RecordV2, i: number) => (
                      <label className="va-list-row va-check-row" key={i} style={{ margin: 0 }}>
                        <input
                          type="checkbox"
                          checked={selected.includes(i)}
                          onChange={(e) =>
                            setSelected(
                              e.target.checked
                                ? [...selected, i]
                                : selected.filter((n) => n !== i)
                            )
                          }
                        />
                        <div className="va-list-row-copy">
                          <strong>
                            {kindLabels[row.kind] || row.kind}: {row.value} {row.unit}
                          </strong>
                          <span>
                            Kỳ: {row.period}
                            {row.cohort ? ` · Nhóm: ${row.cohort}` : ''}
                            {row.notes ? ` · ${row.notes}` : ''}
                          </span>
                        </div>
                      </label>
                    ))}
                  </div>

                  <div>
                    <button
                      type="button"
                      className="ws-btn ws-btn-primary"
                      disabled={action.busy || selected.length === 0}
                      onClick={() =>
                        void action.run(async () => {
                          for (const i of selected) {
                            await call(
                              `${base}/observations`,
                              {
                                ...candidates[i],
                                source_type: 'notes',
                                source_ref:
                                  candidates[i].source_ref || `note:${notePreview.id}:${i}`,
                              },
                              'POST',
                              `note-${notePreview.id}-${i}`
                            );
                          }
                          setSelected([]);
                          setSaved(`Đã xác nhận và lưu ${selected.length} dòng số liệu.`);
                          await onReload();
                        })
                      }
                    >
                      Xác nhận lưu {selected.length > 0 ? `${selected.length} dòng đã chọn` : 'dòng đã chọn'}
                    </button>
                  </div>
                </>
              )}
            </div>
          )}
        </div>
      )}

      {mode === 'file' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
          <p className="va-section-note">
            Hỗ trợ CSV UTF-8 hoặc XLSX values-only (tối đa 5 MB / 5.000 dòng). Số thập phân dùng dấu chấm, không dùng dấu phân cách hàng nghìn. Mã loại hợp lệ:{' '}
            <code>{Object.keys(kindLabels).join(', ')}</code>.
          </p>

          <label className="ws-field">
            <span className="ws-label">Chọn tệp dữ liệu (.csv, .xlsx)</span>
            <input
              className="ws-input"
              style={{ paddingTop: '8px' }}
              type="file"
              accept=".csv,.xlsx"
              onChange={(e) => {
                const file = e.target.files?.[0];
                if (file) {
                  void action.run(async () => {
                    const body = new FormData();
                    body.append('file', file);
                    const next = await call(`${base}/imports`, body, 'POST');
                    setImp(next);
                    setMapping(next.mapping || {});
                  });
                }
              }}
            />
          </label>

          {imp && (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
              <div className="va-studio-meta-bar">
                <span>
                  <strong className="ws-num">{imp.row_count}</strong> dòng dữ liệu
                </span>
                <StatusBadge tone={imp.state === 'committed' ? 'positive' : 'warning'}>
                  {imp.state === 'committed'
                    ? `Đã nhập ${imp.imported} dòng`
                    : 'Chờ ánh xạ cột & xác nhận'}
                </StatusBadge>
              </div>

              <div className="va-form-grid-3">
                {Object.entries(columns).map(([key, label]) => (
                  <label className="ws-field" key={key}>
                    <span className="ws-label">{label}</span>
                    <select
                      className="ws-select"
                      disabled={imp.state !== 'preview'}
                      value={mapping[key] || ''}
                      onChange={(e) => {
                        const next = { ...mapping };
                        if (e.target.value) next[key] = e.target.value;
                        else delete next[key];
                        setMapping(next);
                      }}
                    >
                      <option value="">Chưa chọn cột</option>
                      {imp.headers.map((h: string) => (
                        <option key={h} value={h}>
                          {h}
                        </option>
                      ))}
                    </select>
                  </label>
                ))}
              </div>

              <div>
                <button
                  type="button"
                  className="ws-btn ws-btn-secondary"
                  disabled={action.busy || imp.state !== 'preview'}
                  onClick={() =>
                    void action.run(async () =>
                      setImp(
                        await call(`${base}/imports/${imp.id}/mapping`, { mapping }, 'POST')
                      )
                    )
                  }
                >
                  Kiểm tra mapping & xem trước
                </button>
              </div>

              {imp.mapped && (
                <>
                  <div className="va-actions-row">
                    <StatusBadge tone="positive">Hợp lệ: {imp.valid_count}</StatusBadge>
                    <StatusBadge tone="neutral">Trùng bỏ qua: {imp.duplicate_count}</StatusBadge>
                    <StatusBadge tone={imp.error_count ? 'danger' : 'neutral'}>
                      Lỗi: {imp.error_count}
                    </StatusBadge>
                  </div>

                  <div className="va-import-preview-box">
                    {imp.preview.map((r: RecordV2) => (
                      <div key={r.row_number}>
                        <strong>Dòng {r.row_number}:</strong>{' '}
                        {r.errors.length > 0
                          ? r.errors.join(', ')
                          : r.duplicate
                            ? 'Trùng dữ liệu đã có (bỏ qua)'
                            : `${kindLabels[r.candidate.kind] || r.candidate.kind} · ${r.candidate.value} ${r.candidate.unit} · ${r.candidate.period}`}
                      </div>
                    ))}
                  </div>

                  <label className="va-check-row">
                    <input
                      type="checkbox"
                      checked={skip}
                      onChange={(e) => setSkip(e.target.checked)}
                    />
                    <span>Bỏ qua các dòng lỗi, chỉ lưu dòng hợp lệ không trùng</span>
                  </label>

                  <div>
                    <button
                      type="button"
                      className="ws-btn ws-btn-primary"
                      disabled={action.busy || imp.state === 'committed'}
                      onClick={() =>
                        void action.run(async () => {
                          setImp(
                            await call(
                              `${base}/imports/${imp.id}/commit`,
                              { skip_errors: skip },
                              'POST',
                              `import-${imp.id}`
                            )
                          );
                          setSaved('Đã nhập dữ liệu từ bảng vào phép thử.');
                          await onReload();
                        })
                      }
                    >
                      Xác nhận nhập dữ liệu
                    </button>
                  </div>
                </>
              )}
            </div>
          )}
        </div>
      )}

      {action.status}

      {saved && (
        <div className="ws-callout is-positive" role="status">
          <CheckCircle size={17} weight="fill" aria-hidden="true" />
          <div className="ws-callout-body">
            <span>{saved}</span>
          </div>
        </div>
      )}
    </div>
  );
}
