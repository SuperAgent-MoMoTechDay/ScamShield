import { ArrowUpRight } from "@phosphor-icons/react";
import mascotLogo from "../assets/mascot.png";
import { NAV_LINKS } from "../data/content";

interface FinalCtaFooterProps {
  onJumpToDemo: () => void;
}

export function FinalCtaFooter({ onJumpToDemo }: FinalCtaFooterProps) {
  return (
    <>
      <section
        className="section-block final-cta-section"
        aria-labelledby="cta-heading"
      >
        <div className="cta-contours" aria-hidden="true">
          <span className="cta-contour cta-contour-1" />
          <span className="cta-contour cta-contour-2" />
          <span className="cta-contour cta-contour-3" />
        </div>

        <div className="container final-cta-content">
          <div className="final-cta-copy">
            <p className="section-eyebrow section-eyebrow-dark">
              Đầu tư có cơ sở · Tài chính có phòng vệ
            </p>
            <h2 id="cta-heading" className="final-cta-title">
              Đầu tư thông minh không chỉ là tìm kiếm lợi nhuận,{" "}
              <span className="cta-title-accent">
                mà còn là hiểu rõ những rủi ro trước khi xuống tiền.
              </span>
            </h2>
            <p className="final-cta-desc">
              ScamShield thu hẹp khoảng cách giữa kiến thức tài chính chuyên sâu
              và khả năng ra quyết định của nhà đầu tư cá nhân bằng cách kết hợp
              AI, phân tích định lượng và quản trị rủi ro trong một nền tảng
              thống nhất.
            </p>
            <p className="final-cta-desc final-cta-desc-muted">
              Từ sinh viên bắt đầu với khoản vốn nhỏ đến nhà đầu tư đang cân
              nhắc những tài sản có giá trị lớn, ScamShield hướng đến việc giúp
              mỗi người đưa ra quyết định tài chính có cơ sở hơn.
            </p>
          </div>

          <div className="final-cta-action">
            <a href="#he-sinh-thai" className="btn btn-primary btn-lg">
              <span>Khám phá cơ hội đầu tư</span>
              <ArrowUpRight
                size={18}
                weight="bold"
                className="btn-icon-diag"
                aria-hidden="true"
              />
            </a>
            <button
              type="button"
              className="btn btn-hero-outline btn-lg"
              onClick={onJumpToDemo}
            >
              Kiểm tra rủi ro
            </button>
          </div>
        </div>
      </section>

      <footer className="site-footer">
        <div className="container footer-inner">
          <div className="footer-brand">
            <a
              href="#top"
              className="wordmark"
              aria-label="Quay về đầu trang ScamShield"
            >
              <img
                src={mascotLogo}
                alt=""
                aria-hidden="true"
                className="wordmark-logo"
              />
              <span className="wordmark-text">
                Scam<span className="wordmark-accent">Shield</span>
              </span>
            </a>
            <p className="footer-tagline">
              ScamShield – Trợ lý AI đầu tư thông minh và bảo vệ tài chính cá
              nhân. Invest Smarter. Stay Protected.
            </p>
            <p className="footer-meta">
              AI FinTech · WealthTech · Fraud Detection — Intelligence ·
              Personalization · Protection
            </p>
          </div>

          <nav aria-label="Liên kết chân trang">
            <ul className="footer-links">
              {NAV_LINKS.map((item) => (
                <li key={item.href}>
                  <a href={item.href} className="footer-link">
                    {item.label}
                  </a>
                </li>
              ))}
              <li>
                <a href="#ra-soat-bds" className="footer-link">
                  Thẩm định BĐS
                </a>
              </li>
              <li>
                <a href="#nguyen-tac" className="footer-link">
                  Nguyên tắc rủi ro
                </a>
              </li>
            </ul>
          </nav>
        </div>
      </footer>
    </>
  );
}
