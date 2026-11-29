import {
  ArrowRight,
  Buildings,
  FileText,
  ListChecks,
  ShieldWarning,
} from "@phosphor-icons/react";
import { useReveal } from "../hooks/useReveal";
import "./RealEstateReview.css";

const REAL_ESTATE_CAPABILITIES = [
  {
    index: "01",
    tag: "Document Intelligence",
    title: "Trích xuất dữ kiện từ hồ sơ đa trang",
    description:
      "Đọc và chuẩn hóa thông tin trọng yếu từ sổ đỏ, hợp đồng đặt cọc, hợp đồng chuyển nhượng và hồ sơ dự án thành các trường dữ liệu có cấu trúc.",
    icon: FileText,
  },
  {
    index: "02",
    tag: "Risk Assessment",
    title: "Nhận diện dấu hiệu rủi ro & điều khoản bất thường",
    description:
      "Đối chiếu tỷ lệ đặt cọc, mốc thanh toán so với ngày công chứng, tình trạng thế chấp/tranh chấp và phát hiện mâu thuẫn dữ kiện giữa các điều khoản.",
    icon: ShieldWarning,
  },
  {
    index: "03",
    tag: "Real Estate Due Diligence",
    title: "Đối chiếu quy hoạch & thông tin pháp nhân",
    description:
      "Hỗ trợ tra cứu nguồn thông tin quy hoạch theo địa chỉ thửa đất, đối chiếu số quyết định và kiểm tra thông tin doanh nghiệp liên quan đến giao dịch.",
    icon: Buildings,
  },
  {
    index: "04",
    tag: "Verification Checklist",
    title: "Danh mục xác minh trước khi xuống tiền",
    description:
      "Tổng hợp rõ tình trạng từng hạng mục pháp lý kèm danh sách bước cần tự kiểm chứng tại văn phòng công chứng hoặc cơ quan đăng ký đất đai.",
    icon: ListChecks,
  },
] as const;

const SUPPORTED_DOCUMENTS = [
  "Giấy chứng nhận quyền sử dụng đất",
  "Hợp đồng đặt cọc",
  "Hợp đồng mua bán / chuyển nhượng",
  "Hồ sơ dự án",
] as const;

interface RealEstateReviewProps {
  onNavigateRealEstate?: () => void;
}

export function RealEstateReview({
  onNavigateRealEstate,
}: RealEstateReviewProps) {
  const { ref, isVisible } = useReveal<HTMLElement>();

  return (
    <section
      id="ra-soat-bds"
      ref={ref}
      className={`section-block estate-review reveal-block ${
        isVisible ? "is-visible" : ""
      }`}
      aria-labelledby="estate-title"
    >
      <div className="container">
        <header className="section-intro estate-intro">
          <p className="section-eyebrow">
            Module 03 · Real Estate Intelligence
          </p>
          <h2 id="estate-title" className="section-title">
            Thẩm định hồ sơ đầu tư bất động sản
          </h2>
          <p className="section-lead">
            Ứng dụng AI phân tích hồ sơ, giấy tờ và thông tin bất động sản nhằm
            hỗ trợ đánh giá cơ hội đầu tư, nhận diện các dấu hiệu bất thường và
            rủi ro tiềm ẩn trước khi xuống tiền.
          </p>
        </header>

        <ol className="estate-grid" aria-label="Năng lực thẩm định hồ sơ bất động sản">
          {REAL_ESTATE_CAPABILITIES.map((item) => {
            const Icon = item.icon;
            return (
              <li key={item.index} className="estate-card">
                <div className="estate-card-head">
                  <span className="estate-card-icon" aria-hidden="true">
                    <Icon size={22} weight="duotone" />
                  </span>
                  <span className="estate-card-index" aria-hidden="true">
                    {item.index}
                  </span>
                </div>
                <span className="estate-card-tag">{item.tag}</span>
                <h3 className="estate-card-title">{item.title}</h3>
                <p className="estate-card-desc">{item.description}</p>
              </li>
            );
          })}
        </ol>

        <div className="estate-footer-bar">
          <div className="estate-scope">
            <span className="estate-scope-label">Nhóm hồ sơ hỗ trợ phân tích</span>
            <ul className="estate-scope-list">
              {SUPPORTED_DOCUMENTS.map((doc) => (
                <li key={doc} className="estate-scope-item">
                  {doc}
                </li>
              ))}
            </ul>
          </div>

          <div className="estate-footer-actions">
            <a
              href="/real-estate"
              className="btn btn-primary btn-sm estate-launch-btn"
              onClick={(event) => {
                if (
                  !onNavigateRealEstate ||
                  event.metaKey ||
                  event.ctrlKey ||
                  event.shiftKey ||
                  event.altKey ||
                  event.button !== 0
                ) {
                  return;
                }
                event.preventDefault();
                onNavigateRealEstate();
              }}
            >
              <span>Mở công cụ thẩm định BĐS</span>
              <ArrowRight size={16} weight="bold" aria-hidden="true" />
            </a>
            <a href="#trai-nghiem" className="estate-demo-link">
              <span>Xem minh họa trích đoạn BĐS</span>
              <ArrowRight size={16} weight="bold" aria-hidden="true" />
            </a>
          </div>
        </div>
      </div>
    </section>
  );
}
