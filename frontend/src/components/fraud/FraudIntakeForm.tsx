import { useState, type ChangeEvent, type DragEvent, type FormEvent, type RefObject } from "react";
import {
  ArrowDown,
  ArrowUp,
  CaretDown,
  CaretUp,
  CloudArrowUp,
  FileDoc,
  FileImage,
  FilePdf,
  FileText,
  Trash,
  WarningCircle,
} from "@phosphor-icons/react";
import {
  ACCEPTED_FRAUD_EXTENSIONS,
  MAX_FRAUD_BYTES,
  MAX_FRAUD_FILES,
  MAX_FRAUD_PAGES,
  MAX_FRAUD_TEXT_LENGTH,
  type FraudContractType,
} from "../../api/fraud";
import { formatFileSize } from "../../utils/formatters";

export interface FraudQueuedFile {
  id: string;
  file: File;
  previewUrl: string | null;
}

export interface FraudContractTypeMeta {
  id: FraudContractType;
  label: string;
  shortLabel: string;
  description: string;
  highlights: string[];
}

interface FraudIntakeFormProps {
  contractTypes: FraudContractTypeMeta[];
  contractType: FraudContractType;
  onChangeContractType: (type: FraudContractType) => void;
  inputMode: "file" | "text";
  onChangeInputMode: (mode: "file" | "text") => void;
  queuedFiles: FraudQueuedFile[];
  totalBytes: number;
  isDragging: boolean;
  fileInputRef: RefObject<HTMLInputElement | null>;
  onDragOver: (event: DragEvent<HTMLDivElement>) => void;
  onDragLeave: (event: DragEvent<HTMLDivElement>) => void;
  onDrop: (event: DragEvent<HTMLDivElement>) => void;
  onFileInputChange: (event: ChangeEvent<HTMLInputElement>) => void;
  onMoveFile: (index: number, direction: -1 | 1) => void;
  onRemoveFile: (id: string) => void;
  onClearFiles: () => void;
  contractText: string;
  onChangeContractText: (text: string) => void;
  onFillSampleText: () => void;
  includeWeb: boolean;
  onChangeIncludeWeb: (checked: boolean) => void;
  busy: boolean;
  canSubmit: boolean;
  error: string | null;
  hasReport: boolean;
  onCollapseIntake: () => void;
  onSubmit: (event: FormEvent<HTMLFormElement>) => void;
}

function renderFileIcon(file: File) {
  const name = file.name.toLowerCase();
  if (name.endsWith(".pdf") || file.type === "application/pdf") {
    return <FilePdf size={17} weight="regular" aria-hidden="true" />;
  }
  if (name.endsWith(".docx")) {
    return <FileDoc size={17} weight="regular" aria-hidden="true" />;
  }
  if (file.type.startsWith("image/") || /\.(png|jpe?g|webp)$/i.test(name)) {
    return <FileImage size={17} weight="regular" aria-hidden="true" />;
  }
  return <FileText size={17} weight="regular" aria-hidden="true" />;
}

export function FraudIntakeForm({
  contractTypes,
  contractType,
  onChangeContractType,
  inputMode,
  onChangeInputMode,
  queuedFiles,
  totalBytes,
  isDragging,
  fileInputRef,
  onDragOver,
  onDragLeave,
  onDrop,
  onFileInputChange,
  onMoveFile,
  onRemoveFile,
  onClearFiles,
  contractText,
  onChangeContractText,
  onFillSampleText,
  includeWeb,
  onChangeIncludeWeb,
  busy,
  canSubmit,
  error,
  hasReport,
  onCollapseIntake,
  onSubmit,
}: FraudIntakeFormProps) {
  const [guideOpen, setGuideOpen] = useState(() =>
    typeof window !== "undefined"
      ? window.matchMedia("(min-width: 1024px)").matches
      : true
  );

  const selectedMeta =
    contractTypes.find((item) => item.id === contractType) ?? contractTypes[0];

  const maxMb = Math.round(MAX_FRAUD_BYTES / (1024 * 1024));

  return (
    <div className="wa-intake-grid">
      <form className="wa-intake-main" onSubmit={onSubmit} noValidate>
        {/* Top Row: Compact Contract Type & Input Mode Controls */}
        <div className="wa-segment-row">
          <div className="wa-segment-group">
            <span className="ws-label">Loại hợp đồng</span>
            <div
              className="wa-segmented"
              role="radiogroup"
              aria-label="Chọn loại hợp đồng"
            >
              {contractTypes.map((item) => {
                const active = item.id === contractType;
                return (
                  <button
                    key={item.id}
                    type="button"
                    role="radio"
                    aria-checked={active}
                    className={`wa-seg-btn ${active ? "is-active" : ""}`}
                    onClick={() => onChangeContractType(item.id)}
                    disabled={busy}
                  >
                    {item.shortLabel}
                  </button>
                );
              })}
            </div>
          </div>

          <div className="wa-segment-group">
            <span className="ws-label">Cách nhập</span>
            <div
              className="wa-segmented"
              role="tablist"
              aria-label="Cách đưa nội dung hợp đồng"
            >
              <button
                type="button"
                role="tab"
                aria-selected={inputMode === "file"}
                className={`wa-seg-btn ${inputMode === "file" ? "is-active" : ""}`}
                onClick={() => onChangeInputMode("file")}
                disabled={busy}
              >
                Tải tài liệu
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={inputMode === "text"}
                className={`wa-seg-btn ${inputMode === "text" ? "is-active" : ""}`}
                onClick={() => onChangeInputMode("text")}
                disabled={busy}
              >
                Dán nội dung
              </button>
            </div>
          </div>
        </div>

        {/* Error Alert (Inline, preserves user input) */}
        {error && (
          <div className="ws-callout is-danger" role="alert">
            <WarningCircle size={19} weight="fill" aria-hidden="true" />
            <div className="ws-callout-body">
              <span>{error}</span>
            </div>
          </div>
        )}

        {/* Primary Input Surface: File Upload or Text Paste */}
        {inputMode === "file" ? (
          <div style={{ display: "flex", flexDirection: "column", gap: "14px" }}>
            <div
              className={`wa-dropzone ${isDragging ? "is-dragging" : ""}`}
              onDragOver={onDragOver}
              onDragLeave={onDragLeave}
              onDrop={onDrop}
            >
              <input
                ref={fileInputRef}
                id="fd-file-input"
                type="file"
                multiple
                accept={ACCEPTED_FRAUD_EXTENSIONS.join(",")}
                onChange={onFileInputChange}
                className="ws-sr-only"
                disabled={busy}
              />

              <CloudArrowUp
                size={24}
                weight="regular"
                style={{ color: "var(--ws-muted)" }}
                aria-hidden="true"
              />
              <p className="wa-dropzone-title">
                Chọn hoặc kéo thả tệp hợp đồng vào đây
              </p>
              <p className="wa-dropzone-meta">
                Hỗ trợ PDF, DOCX, TXT, MD, PNG, JPEG, WEBP · tối đa{" "}
                {MAX_FRAUD_FILES} tệp ({MAX_FRAUD_PAGES} trang), tổng dung lượng{" "}
                {maxMb} MB.
              </p>

              <button
                type="button"
                className="ws-btn ws-btn-secondary ws-btn-sm"
                onClick={() => fileInputRef.current?.click()}
                disabled={busy}
              >
                Chọn tệp từ máy
              </button>
            </div>

            {queuedFiles.length > 0 && (
              <div className="wa-file-list-wrap">
                <div className="wa-file-list-head">
                  <span className="ws-num">
                    Đã chọn {queuedFiles.length} / {MAX_FRAUD_FILES} tệp (
                    {formatFileSize(totalBytes)} / {maxMb} MB)
                  </span>
                  <button
                    type="button"
                    className="ws-btn ws-btn-ghost ws-btn-sm"
                    onClick={onClearFiles}
                    disabled={busy}
                  >
                    Xóa toàn bộ tệp
                  </button>
                </div>

                <ul className="wa-file-list">
                  {queuedFiles.map((item, idx) => (
                    <li key={item.id} className="wa-file-item">
                      <div className="wa-file-info">
                        {item.previewUrl ? (
                          <img
                            src={item.previewUrl}
                            alt=""
                            className="wa-file-thumb"
                          />
                        ) : (
                          <span className="wa-file-icon" aria-hidden="true">
                            {renderFileIcon(item.file)}
                          </span>
                        )}
                        <div className="wa-file-name-wrap">
                          <span className="wa-file-name" title={item.file.name}>
                            {item.file.name}
                          </span>
                          <span className="wa-file-size">
                            {formatFileSize(item.file.size)} · Thứ tự {idx + 1}
                          </span>
                        </div>
                      </div>

                      <div className="wa-file-actions">
                        {queuedFiles.length > 1 && (
                          <>
                            <button
                              type="button"
                              className="ws-btn-icon"
                              aria-label={`Đưa tệp ${item.file.name} lên trước`}
                              disabled={busy || idx === 0}
                              onClick={() => onMoveFile(idx, -1)}
                            >
                              <ArrowUp size={15} weight="bold" aria-hidden="true" />
                            </button>
                            <button
                              type="button"
                              className="ws-btn-icon"
                              aria-label={`Đưa tệp ${item.file.name} xuống sau`}
                              disabled={busy || idx === queuedFiles.length - 1}
                              onClick={() => onMoveFile(idx, 1)}
                            >
                              <ArrowDown size={15} weight="bold" aria-hidden="true" />
                            </button>
                          </>
                        )}
                        <button
                          type="button"
                          className="ws-btn-icon"
                          aria-label={`Bỏ tệp ${item.file.name}`}
                          disabled={busy}
                          onClick={() => onRemoveFile(item.id)}
                        >
                          <Trash size={15} weight="regular" aria-hidden="true" />
                        </button>
                      </div>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        ) : (
          <div className="ws-field">
            <div
              style={{
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
                gap: "8px",
                flexWrap: "wrap",
              }}
            >
              <label htmlFor="fd-contract-textarea" className="ws-label">
                Nội dung hợp đồng ({selectedMeta.label})
              </label>
              <button
                type="button"
                className="ws-btn ws-btn-tertiary ws-btn-sm"
                onClick={onFillSampleText}
                disabled={busy}
              >
                Dán mẫu kiểm thử ({selectedMeta.shortLabel})
              </button>
            </div>

            <textarea
              id="fd-contract-textarea"
              className="ws-textarea"
              rows={9}
              maxLength={MAX_FRAUD_TEXT_LENGTH}
              placeholder="Dán toàn bộ điều khoản hợp đồng cần kiểm tra. Chuyển sang tab tải tài liệu sẽ không làm mất nội dung bạn vừa dán."
              value={contractText}
              onChange={(e) => onChangeContractText(e.target.value)}
              disabled={busy}
            />

            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                gap: "12px",
                flexWrap: "wrap",
              }}
            >
              <span className="ws-field-hint">
                Nội dung dán mẫu chỉ dùng để kiểm thử luồng phân tích, không phải dữ liệu thật của bạn.
              </span>
              <span className="ws-field-hint ws-num">
                {contractText.length.toLocaleString("vi-VN")} /{" "}
                {MAX_FRAUD_TEXT_LENGTH.toLocaleString("vi-VN")} ký tự
              </span>
            </div>
          </div>
        )}

        {/* Verification Option (Honest explanation of what is sent) */}
        <label className="wa-option-check">
          <input
            type="checkbox"
            checked={includeWeb}
            onChange={(e) => onChangeIncludeWeb(e.target.checked)}
            disabled={busy}
          />
          <span className="wa-option-copy">
            <strong>Đối chiếu thông tin doanh nghiệp và cảnh báo công khai</strong>
            <span>
              Gửi tên pháp nhân và mã số thuế trích xuất từ hợp đồng để máy chủ
              tra cứu trạng thái hoạt động và cảnh báo lừa đảo công khai.
            </span>
          </span>
        </label>

        {/* Form Footer: Single Primary CTA */}
        <div className="wa-form-footer">
          {hasReport ? (
            <button
              type="button"
              className="ws-btn ws-btn-ghost ws-btn-sm"
              onClick={onCollapseIntake}
              disabled={busy}
            >
              Ẩn khung nhập liệu
            </button>
          ) : (
            <span className="ws-field-hint">
              Lỗi kết nối hoặc lỗi phân tích sẽ không xóa tệp hay văn bản bạn đã nhập.
            </span>
          )}

          <button
            type="submit"
            className="ws-btn ws-btn-primary"
            disabled={!canSubmit}
          >
            <span>{busy ? "Đang phân tích..." : "Phân tích hợp đồng"}</span>
          </button>
        </div>
      </form>

      {/* Secondary Guidance Rail directly on canvas (collapsible disclosure on mobile) */}
      <aside className="wa-intake-rail" aria-label="Phạm vi kiểm tra">
        <div className="wa-rail-block">
          <button
            type="button"
            className="wa-disclosure-trigger"
            aria-expanded={guideOpen}
            onClick={() => setGuideOpen((prev) => !prev)}
          >
            <span>Điểm trọng tâm — {selectedMeta.shortLabel}</span>
            {guideOpen ? (
              <CaretUp size={15} weight="bold" aria-hidden="true" />
            ) : (
              <CaretDown size={15} weight="bold" aria-hidden="true" />
            )}
          </button>

          <p className="ws-field-hint" style={{ margin: 0 }}>
            {selectedMeta.description}
          </p>

          {guideOpen && (
            <ul className="wa-rail-list" style={{ marginTop: "4px" }}>
              {selectedMeta.highlights.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          )}
        </div>

        <div className="wa-rail-block">
          <h3 className="wa-rail-title">Cách kết quả được phân loại</h3>
          <ul className="wa-rail-list">
            <li>
              <strong>Quy tắc kiểm tra:</strong> đánh dấu điều khoản rủi ro theo
              bộ quy tắc định sẵn và tính điểm rủi ro.
            </li>
            <li>
              <strong>Nhận xét AI:</strong> chỉ ra điều khoản bất lợi bổ sung và
              hiển thị rõ có tính vào điểm hay không.
            </li>
            <li>
              <strong>Bằng chứng:</strong> chỉ hiển thị trích đoạn và số trang
              có trong phản hồi từ máy chủ.
            </li>
          </ul>
        </div>
      </aside>
    </div>
  );
}
