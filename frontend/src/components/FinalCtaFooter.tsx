import { ArrowUpRight } from "@phosphor-icons/react";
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
            <h2 id="cta-heading" className="final-cta-title">
              Trước khi đặt bút ký hay chuyển tiền,
              <br />
              <span className="cta-title-accent">
                dành một nhịp kiểm tra.
              </span>
            </h2>
          </div>

          <div className="final-cta-action">
            <button
              type="button"
              className="btn btn-primary btn-lg"
              onClick={onJumpToDemo}
            >
              <span>Thử rà soát mẫu</span>
              <ArrowUpRight
                size={18}
                weight="bold"
                className="btn-icon-diag"
                aria-hidden="true"
              />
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
              aria-label="Quay về đầu trang ScamSheild"
            >
              <span className="wordmark-text">
                Scam<span className="wordmark-accent">Sheild</span>
              </span>
            </a>
            <p className="footer-tagline">
              Trợ lý rà soát rủi ro hợp đồng và phân tích sức chịu tải dòng tiền
              cá nhân cho người dùng Việt Nam.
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
                <a href="#nguyen-tac" className="footer-link">
                  Quyền kiểm soát
                </a>
              </li>
            </ul>
          </nav>
        </div>
      </footer>
    </>
  );
}
