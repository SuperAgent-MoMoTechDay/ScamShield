import {
  useState,
  type ChangeEvent,
  type DragEvent,
  type FormEvent,
  type RefObject,
} from "react";
import {
  ArrowDown,
  ArrowUp,
  CaretDown,
  CaretUp,
  CloudArrowUp,
  FileImage,
  FilePdf,
  Trash,
  WarningCircle,
} from "@phosphor-icons/react";
import {
  ACCEPTED_REAL_ESTATE_EXTENSIONS,
  MAX_REAL_ESTATE_BYTES,
  MAX_REAL_ESTATE_FILES,
} from "../../api/realEstate";
import { formatFileSize } from "../../utils/formatters";

export interface RealEstateQueuedFile {
  id: string;
  file: File;
  previewUrl: string | null;
}

const SUPPORTED_DOC_TYPES = [
  {
    title: "Giấy chứng nhận (Sổ đỏ / Sổ hồng)",
    detail: "Đọc số tờ, số thửa, diện tích, đất ở, thời hạn sử dụng và tọa độ VN2000.",
  },
  {
    title: "Hợp đồng đặt cọc",
    detail: "Rà soát tỷ lệ cọc, hạn thanh toán so với mốc công chứng và điều khoản phạt cọc.",
  },
  {
    title: "Hợp đồng mua bán / chuyển nhượng",
    detail: "Kiểm tra thông tin chủ sở hữu, tình trạng pháp lý và mâu thuẫn giữa các trang.",
  },
  {
    title: "Hồ sơ dự án & tài liệu khác",
    detail: "Đối chiếu số quyết định quy hoạch và thông tin doanh nghiệp chủ đầu tư.",
  },
];

interface RealEstateIntakeFormProps {
  queuedFiles: RealEstateQueuedFile[];
  totalBytes: number;
  isDragging: boolean;
  fileInputRef: RefObject<HTMLInputElement | null>;
  includeWeb: boolean;
  onChangeIncludeWeb: (checked: boolean) => void;
  onDragOver: (event: DragEvent<HTMLDivElement>) => void;
  onDragLeave: (event: DragEvent<HTMLDivElement>) => void;
  onDrop: (event: DragEvent<HTMLDivElement>) => void;
  onFileInputChange: (event: ChangeEvent<HTMLInputElement>) => void;
  onMoveFile: (index: number, direction: -1 | 1) => void;
  onRemoveFile: (id: string) => void;
  onClearFiles: () => void;
  busy: boolean;
  error: string | null;
  hasReport: boolean;
  onCollapseIntake: () => void;
  onSubmit: (event: FormEvent<HTMLFormElement>) => void;
}

export function RealEstateIntakeForm({
  queuedFiles,
  totalBytes,
  isDragging,
  fileInputRef,
  includeWeb,
  onChangeIncludeWeb,
  onDragOver,
  onDragLeave,
  onDrop,
  onFileInputChange,
  onMoveFile,
  onRemoveFile,
  onClearFiles,
  busy,
  error,
  hasReport,
  onCollapseIntake,
  onSubmit,
}: RealEstateIntakeFormProps) {
  const [guideOpen, setGuideOpen] = useState(() =>
    typeof window !== "undefined"
      ? window.matchMedia("(min-width: 1024px)").matches
      : true
  );
  const maxMb = Math.round(MAX_REAL_ESTATE_BYTES / (1024 * 1024));

  return (
    <div className="wa-intake-grid">
      {/* Primary Column: Document Upload & Queue directly on white */}
      <form className="wa-intake-main" onSubmit={onSubmit} noValidate>
        {error && (
          <div className="ws-callout is-danger" role="alert">
            <WarningCircle size={19} weight="fill" aria-hidden="true" />
            <div className="ws-callout-body">
              <span>{error}</span>
            </div>
          </div>
        )}

        <div
          className={`wa-dropzone ${isDragging ? "is-dragging" : ""}`}
          onDragOver={onDragOver}
          onDragLeave={onDragLeave}
          onDrop={onDrop}
        >
          <input
            ref={fileInputRef}
            id="re-file-input"
            type="file"
            multiple
            accept={ACCEPTED_REAL_ESTATE_EXTENSIONS.join(",")}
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
            Chọn hoặc kéo thả tệp sổ đỏ, đặt cọc hoặc hồ sơ dự án
          </p>
          <p className="wa-dropzone-meta">
            Hỗ trợ PDF, PNG, JPEG · tối đa {MAX_REAL_ESTATE_FILES} tệp/trang,
            tổng dung lượng {maxMb} MB.
          </p>

          <button
            type="button"
            className="ws-btn ws-btn-secondary ws-btn-sm"
            onClick={() => fileInputRef.current?.click()}
            disabled={busy}
          >
            Chọn tài liệu từ máy
          </button>
        </div>

        {queuedFiles.length > 0 && (
          <div className="wa-file-list-wrap">
            <div className="wa-file-list-head">
              <span className="ws-num">
                Đã chọn {queuedFiles.length} / {MAX_REAL_ESTATE_FILES} tệp (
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
              {queuedFiles.map((item, idx) => {
                const isPdf =
                  item.file.type === "application/pdf" ||
                  item.file.name.toLowerCase().endsWith(".pdf");
                return (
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
                          {isPdf ? (
                            <FilePdf size={17} weight="regular" />
                          ) : (
                            <FileImage size={17} weight="regular" />
                          )}
                        </span>
                      )}

                      <div className="wa-file-name-wrap">
                        <span className="wa-file-name" title={item.file.name}>
                          {item.file.name}
                        </span>
                        <span className="wa-file-size">
                          {formatFileSize(item.file.size)} · Trang / Tệp #{idx + 1}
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
                );
              })}
            </ul>
          </div>
        )}

        <label className="wa-option-check">
          <input
            type="checkbox"
            checked={includeWeb}
            onChange={(e) => onChangeIncludeWeb(e.target.checked)}
            disabled={busy}
          />
          <span className="wa-option-copy">
            <strong>Đối chiếu nguồn quy hoạch và doanh nghiệp công khai</strong>
            <span>
              Sử dụng địa chỉ, số quyết định quy hoạch và tên chủ đầu tư trích
              xuất từ hồ sơ để tìm nguồn tham khảo trực tuyến.
            </span>
          </span>
        </label>

        <div className="wa-form-footer">
          {hasReport ? (
            <button
              type="button"
              className="ws-btn ws-btn-ghost ws-btn-sm"
              onClick={onCollapseIntake}
              disabled={busy}
            >
              Ẩn khung tải tài liệu
            </button>
          ) : (
            <span className="ws-field-hint">
              Lỗi kết nối không làm mất danh sách tệp bạn đã chọn.
            </span>
          )}

          <button
            type="submit"
            className="ws-btn ws-btn-primary"
            disabled={busy || queuedFiles.length === 0}
          >
            <span>{busy ? "Đang thẩm định..." : "Thẩm định hồ sơ BĐS"}</span>
          </button>
        </div>
      </form>

      {/* Secondary Narrow Rail (1/3) on canvas, collapsible */}
      <aside className="wa-intake-rail" aria-label="Loại tài liệu hỗ trợ">
        <div className="wa-rail-block">
          <button
            type="button"
            className="wa-disclosure-trigger"
            aria-expanded={guideOpen}
            onClick={() => setGuideOpen((prev) => !prev)}
          >
            <span>Hồ sơ được hỗ trợ đọc</span>
            {guideOpen ? (
              <CaretUp size={15} weight="bold" aria-hidden="true" />
            ) : (
              <CaretDown size={15} weight="bold" aria-hidden="true" />
            )}
          </button>

          {guideOpen && (
            <ul className="wa-rail-list" style={{ marginTop: "6px" }}>
              {SUPPORTED_DOC_TYPES.map((item) => (
                <li key={item.title}>
                  <strong>{item.title}:</strong> {item.detail}
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="wa-rail-block">
          <h3 className="wa-rail-title">Giới hạn xác minh tự động</h3>
          <p className="ws-field-hint" style={{ margin: 0 }}>
            Hệ thống đọc nội dung văn bản trên hồ sơ và tìm nguồn quy hoạch công
            khai nếu bật tra cứu. Tình trạng thế chấp, tranh chấp thực tế và ranh
            giới thửa đất vẫn cần xác minh tại Văn phòng Đăng ký đất đai.
          </p>
        </div>
      </aside>
    </div>
  );
}
