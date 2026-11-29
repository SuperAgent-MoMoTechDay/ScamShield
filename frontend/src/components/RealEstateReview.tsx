import { FileArrowUp, MagnifyingGlass, WarningCircle } from "@phosphor-icons/react";
import { useRef, useState, type FormEvent } from "react";
import { analyzeRealEstate, type RealEstateReport } from "../api/realEstate";
import "./RealEstateReview.css";

const documentTypes: Record<string, string> = {
  land_certificate: "Giấy chứng nhận quyền sử dụng đất",
  deposit_contract: "Hợp đồng đặt cọc",
  sale_contract: "Hợp đồng mua bán hoặc chuyển nhượng",
  project_document: "Hồ sơ dự án",
  other: "Hồ sơ khác",
};
const severityLabels: Record<string, string> = {
  low: "Lưu ý", medium: "Trung bình", high: "Cao", critical: "Nghiêm trọng",
};
const verdictLabels: Record<string, string> = {
  SAFE: "Chưa phát hiện dấu hiệu trong nội dung đã đọc",
  MEDIUM: "Có điểm cần kiểm tra",
  HIGH: "Có dấu hiệu rủi ro cao",
  CRITICAL: "Có dấu hiệu rủi ro nghiêm trọng",
};
const planningLabels: Record<string, string> = {
  disabled: "Đã tắt tra cứu web.",
  missing_location: "Chưa đọc được địa chỉ hoặc thông tin quyết định đủ để tra cứu.",
  unavailable: "Dịch vụ tra cứu đang gián đoạn. Bạn vẫn có thể xem kết quả đọc hồ sơ và đánh giá rủi ro.",
  no_sources: "Chưa tìm được nguồn phù hợp. Tình trạng quy hoạch của thửa đất vẫn cần xác minh.",
  sources_found: "Tìm được nguồn để đối chiếu. Hãy kiểm tra phạm vi quy hoạch của đúng thửa đất.",
  decision_reference_matched: "Có nguồn chính thức khớp số, ngày và tên dự án trong quyết định. Hãy xác nhận quyết định áp dụng cho đúng thửa đất.",
};
const legalLabels: Record<string, string> = {
  ownership_verified: "Chủ sử dụng",
  mortgage_status: "Thế chấp",
  dispute_status: "Tranh chấp",
  planning_status: "Quy hoạch thửa đất",
  transfer_eligibility: "Điều kiện chuyển nhượng",
};
const legalStatuses: Record<string, string> = {
  warning: "Hồ sơ có thông tin cần kiểm tra",
  unknown: "Thông tin chưa rõ hoặc mâu thuẫn",
  not_checked: "Cần xác minh",
};

function safeUrl(value: string): string | undefined {
  try {
    const url = new URL(value);
    if (["http:", "https:"].includes(url.protocol) && !url.username && !url.password) return url.href;
  } catch {
    return undefined;
  }
}

function ReviewResults({ report }: { report: RealEstateReport }) {
  const { document, risk, planning } = report;
  const property = document.property_info;
  const price = document.investment_info.asking_price_vnd;
  const deposit = document.investment_info.deposit_vnd;
  const amount = (value: string | number | null) =>
    typeof value === "number" ? `${value.toLocaleString("vi-VN")} ₫` : value;
  const details = [
    ["Địa chỉ", property.address],
    ["Số thửa / tờ bản đồ", [property.parcel_number, property.map_sheet_number].filter(Boolean).join(" / ")],
    ["Diện tích", property.area_m2 ? `${property.area_m2} m²` : null],
    ["Diện tích đất ở", property.residential_area_m2 ? `${property.residential_area_m2} m²` : null],
    ["Mục đích sử dụng", property.land_use_type],
    ["Thời hạn sử dụng", property.land_use_expiry],
    ["Chủ sử dụng ghi trong hồ sơ", document.legal_info.owner_name],
    ["Giá ghi trong hồ sơ", amount(price)],
    ["Tiền đặt cọc", amount(deposit)],
    ["Hạn thanh toán", document.investment_info.payment_deadline],
    ["Hạn công chứng", document.investment_info.notarization_deadline],
    ["Điều khoản phạt", document.investment_info.penalty_terms],
  ].filter(([, value]) => value !== null && value !== undefined && value !== "");
  return (
    <div className="estate-result">
      <article className="estate-card">
        <h3>Thông tin đọc từ hồ sơ</h3>
        <p>{documentTypes[document.document_type] ?? "Hồ sơ BĐS"} · {report.page_count} trang</p>
        {details.length > 0 ? (
          <dl className="estate-fields">
            {details.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}
          </dl>
        ) : <p>Chưa đọc được trường thông tin chính. Hãy thử ảnh rõ hơn hoặc bổ sung trang còn thiếu.</p>}
        {document.planning_reference && (
          <p>Quyết định ghi trong hồ sơ {document.planning_reference.decision_number}, ngày {document.planning_reference.issue_date} · {document.planning_reference.project_name}</p>
        )}
      </article>
      <article className="estate-card">
        <h3>Dấu hiệu rủi ro</h3>
        <p className="estate-verdict">
          {verdictLabels[risk.verdict] ?? "Đã rà soát"} <strong>{risk.risk_score}/100</strong>
        </p>
        {(risk.triggered_rules.length > 0 || risk.llm_risk_findings.length > 0) && (
          <ul className="estate-evidence">
            {risk.triggered_rules.map((rule) => (
              <li key={rule.rule_id}>
                <strong>{rule.title}</strong><span>{severityLabels[rule.severity] ?? "Lưu ý"}</span>
                <p>{rule.detail}</p>
              </li>
            ))}
            {risk.llm_risk_findings.map((finding, index) => (
              <li key={index}>
                <strong>{finding.category}</strong><span>{severityLabels[finding.severity] ?? "Lưu ý"}</span>
                <p>{finding.description}</p>
                {finding.evidence_text && <blockquote>“{finding.evidence_text}”</blockquote>}
                {finding.source_page && <small>Trang {finding.source_page}</small>}
              </li>
            ))}
          </ul>
        )}
      </article>
      <article className="estate-card">
        <h3>Nguồn quy hoạch</h3>
        <p>{planningLabels[planning.status] ?? "Trạng thái tra cứu chưa rõ."}</p>
        {planning.sources.length > 0 && (
          <ul className="estate-evidence">
            {planning.sources.map((source) => {
              const url = safeUrl(source.url);
              return (
                <li key={source.url}>
                  {url ? <a href={url} target="_blank" rel="noreferrer">{source.title}</a> : <strong>{source.title}</strong>}
                  <span>{source.decision_reference_matched ? "Khớp quyết định" : "Tham khảo"}</span>
                  <p>{source.snippet}</p>
                </li>
              );
            })}
          </ul>
        )}
        {risk.company_verification && (
          <div className="estate-company">
            <h4>Tra cứu doanh nghiệp</h4>
            <p>{risk.company_verification.company_name}</p>
            <p>{risk.company_verification.summary}</p>
            {risk.company_verification.sources.map((source) => {
              const url = safeUrl(source);
              return url && <a href={url} key={source} target="_blank" rel="noreferrer">{new URL(url).hostname}</a>;
            })}
          </div>
        )}
      </article>
      <article className="estate-card">
        <h3>Việc cần xác minh trước khi đặt cọc</h3>
        <dl className="estate-fields">
          {Object.entries(legalLabels).map(([key, label]) => (
            <div key={key}>
              <dt>{label}</dt>
              <dd>{legalStatuses[String(document.legal_info[key])] ?? "Cần xác minh"}</dd>
            </div>
          ))}
        </dl>
        <ol className="estate-checklist">
          {report.verification_checklist.map((item) => <li key={item}>{item}</li>)}
        </ol>
      </article>
    </div>
  );
}

export function RealEstateReview() {
  const fileInput = useRef<HTMLInputElement>(null);
  const [files, setFiles] = useState<File[]>([]);
  const [includeWeb, setIncludeWeb] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [report, setReport] = useState<RealEstateReport | null>(null);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy || !files.length) return;
    setError("");
    setReport(null);
    setBusy(true);
    try {
      setReport(await analyzeRealEstate(files, includeWeb));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Không thể rà soát hồ sơ. Hãy thử lại.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section id="ra-soat-bds" className="section-block estate-review" aria-labelledby="estate-title">
      <div className="container">
        <header className="section-intro">
          <p className="section-eyebrow">
            Module 03 · Real Estate Intelligence
          </p>
          <h2 id="estate-title" className="section-title">
            Thẩm định hồ sơ đầu tư bất động sản
          </h2>
          <p className="section-lead">
            Ứng dụng AI Document Intelligence đọc sổ đỏ, hợp đồng đặt cọc hoặc
            hồ sơ dự án để nhận diện dấu hiệu bất thường, rủi ro tiềm ẩn và đối
            chiếu nguồn quy hoạch trước khi xuống tiền.
          </p>
        </header>
        <form className="estate-form" onSubmit={handleSubmit}>
          <label className="estate-upload" htmlFor="estate-files">
            <FileArrowUp size={27} aria-hidden="true" />
            <span><strong>Tải hồ sơ cần rà soát</strong><small id="estate-file-hint">PDF, PNG hoặc JPEG · Tối đa 12 trang và tổng 20 MB</small></span>
          </label>
          <input
            ref={fileInput}
            id="estate-files"
            type="file"
            accept=".pdf,.png,.jpg,.jpeg,application/pdf,image/png,image/jpeg"
            multiple
            disabled={busy}
            aria-describedby="estate-file-hint"
            onChange={(event) => {
              const selected = Array.from(event.target.files ?? []);
              setReport(null);
              setError("");
              if (selected.length > 12 || selected.reduce((total, file) => total + file.size, 0) > 20 * 1024 * 1024) {
                setFiles([]);
                if (fileInput.current) fileInput.current.value = "";
                setError("Hãy chọn tối đa 12 tệp với tổng dung lượng không quá 20 MB.");
                return;
              }
              setFiles(selected);
            }}
          />
          {files.length > 1 && (
            <ol className="estate-file-list" aria-label="Thứ tự tệp sẽ được đọc">
              {files.map((file, index) => <li key={index}>{file.name}</li>)}
            </ol>
          )}
          <label className="estate-opt-in">
            <input type="checkbox" checked={includeWeb} disabled={busy} onChange={(event) => setIncludeWeb(event.target.checked)} />
            <span>Tra cứu thêm quy hoạch và doanh nghiệp trên web</span>
          </label>
          <p className="estate-file-note">Hồ sơ được gửi tới dịch vụ đọc tài liệu. Hãy che thông tin cá nhân không cần phân tích.</p>
          <button className="btn btn-primary" type="submit" disabled={!files.length || busy}>
            <MagnifyingGlass size={19} aria-hidden="true" /> {busy ? "Đang rà soát hồ sơ…" : "Rà soát hồ sơ"}
          </button>
          {error && <p className="estate-error" role="alert"><WarningCircle size={19} aria-hidden="true" /> {error}</p>}
        </form>
        <p className="estate-status" role="status">{busy ? "Đang đọc trang, chạy quy tắc và tổng hợp kết quả." : report ? `Đã rà soát ${report.page_count} trang.` : ""}</p>
        {report && <ReviewResults report={report} />}
      </div>
    </section>
  );
}
