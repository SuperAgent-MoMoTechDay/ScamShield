import {
  ChartPolar,
  FileMagnifyingGlass,
  ShieldCheck,
  SlidersHorizontal,
} from "@phosphor-icons/react";
import { USP_ITEMS } from "../data/content";
import { useReveal } from "../hooks/useReveal";

const USP_ICONS: Record<string, typeof SlidersHorizontal> = {
  "personalized-financial-intelligence": SlidersHorizontal,
  "quantitative-driven-decisions": ChartPolar,
  "ai-document-intelligence": FileMagnifyingGlass,
  "risk-aware-investment": ShieldCheck,
};

export function UniqueSellingPoints() {
  const { ref, isVisible } = useReveal<HTMLElement>();

  return (
    <section
      id="diem-khac-biet"
      ref={ref}
      className={`section-block section-usp reveal-block ${
        isVisible ? "is-visible" : ""
      }`}
      aria-labelledby="usp-heading"
    >
      <div className="container">
        <header className="section-intro usp-intro">
          <p className="section-eyebrow section-eyebrow-dark">
            Điểm khác biệt cốt lõi · Unique Selling Proposition
          </p>
          <h2 id="usp-heading" className="section-title">
            Hơn cả một chatbot AI — nền tảng Financial Intelligence gắn với dữ
            liệu thực tế.
          </h2>
          <p className="section-lead">
            ScamShield là trợ lý tài chính ứng dụng AI và phân tích định lượng,
            hỗ trợ cá nhân hóa quyết định đầu tư, thẩm định tài sản và nhận diện
            rủi ro lừa đảo tài chính.
          </p>
        </header>

        <ol className="usp-grid">
          {USP_ITEMS.map((item) => {
            const Icon = USP_ICONS[item.id] ?? ShieldCheck;
            return (
              <li key={item.id} className="usp-card">
                <div className="usp-card-head">
                  <span className="usp-icon" aria-hidden="true">
                    <Icon size={22} weight="duotone" />
                  </span>
                  <span className="usp-index" aria-hidden="true">
                    {item.index}
                  </span>
                </div>
                <h3 className="usp-title">{item.title}</h3>
                <p className="usp-desc">{item.description}</p>
              </li>
            );
          })}
        </ol>
      </div>
    </section>
  );
}
