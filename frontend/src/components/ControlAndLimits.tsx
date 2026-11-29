import { CONTROL_PRINCIPLES } from "../data/content";
import { useReveal } from "../hooks/useReveal";

export function ControlAndLimits() {
  const { ref, isVisible } = useReveal<HTMLElement>();

  return (
    <section
      id="nguyen-tac"
      ref={ref}
      className={`section-block section-principles reveal-block ${
        isVisible ? "is-visible" : ""
      }`}
      aria-labelledby="control-heading"
    >
      <div className="container control-grid">
        <div className="control-heading-col">
          <p className="section-eyebrow">
            Risk-first · Đầu tư có cơ sở. Tài chính có phòng vệ.
          </p>
          <h2 id="control-heading" className="section-title">
            Bạn hiểu thông tin.
            <br />
            Bạn giữ quyền quyết định.
          </h2>
          <p className="section-lead">
            ScamShield không đưa ra cam kết lợi nhuận hay tuyên bố chưa kiểm
            chứng. Sự tin cậy đến từ phân tích có căn cứ, nói rõ phạm vi hỗ trợ
            và minh bạch dữ kiện đằng sau mỗi gợi ý.
          </p>
        </div>

        <ol className="principles-list">
          {CONTROL_PRINCIPLES.map((item, idx) => (
            <li key={item.title} className="principle-item">
              <span className="principle-index" aria-hidden="true">
                0{idx + 1}
              </span>
              <div className="principle-content">
                <h3 className="principle-title">{item.title}</h3>
                <p className="principle-desc">{item.description}</p>
              </div>
            </li>
          ))}
        </ol>
      </div>
    </section>
  );
}
