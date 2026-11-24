import { ArrowDownRight, ArrowRight, WarningOctagon } from "@phosphor-icons/react";
import heroLensUrl from "../assets/hero-lens.jpg";

interface HeroProps {
  onJumpToDemo: () => void;
}

export function Hero({ onJumpToDemo }: HeroProps) {
  return (
    <section id="top" className="hero-section" aria-labelledby="hero-heading">
      <div className="container hero-grid">
        <div className="hero-copy hero-enter-copy">
          <h1 id="hero-heading" className="hero-title">
            <span className="hero-line">Đọc rõ hợp đồng.</span>
            <span className="hero-line">Vững tay xuống tiền.</span>
          </h1>
          <p className="hero-subtitle">
            Rà soát điều khoản rủi ro trong hợp đồng bất động sản, đầu tư, lao
            động, thuê nhà và đo sức chịu tải dòng tiền trước khi ký kết.
          </p>

          <div className="hero-actions">
            <button
              type="button"
              className="btn btn-primary"
              onClick={onJumpToDemo}
            >
              <span>Thử rà soát mẫu</span>
              <ArrowRight
                size={18}
                weight="bold"
                className="btn-icon-shift"
                aria-hidden="true"
              />
            </button>
            <a href="#cach-hoat-dong" className="btn btn-secondary">
              Xem cách hoạt động
            </a>
          </div>
        </div>

        <div className="hero-visual-col hero-enter-visual">
          <div className="hero-stage">
            {/* Restrained concentric focus rings motif */}
            <div className="focus-rings" aria-hidden="true">
              <span className="focus-ring focus-ring-outer" />
              <span className="focus-ring focus-ring-mid" />
              <span className="focus-ring focus-ring-inner" />
            </div>

            {/* Bespoke 3D translucent optical lens backdrop */}
            <div className="hero-lens-media" aria-hidden="true">
              <img
                src={heroLensUrl}
                alt=""
                width={1200}
                height={896}
                decoding="async"
                fetchPriority="high"
                className="hero-lens-img"
              />
            </div>

            {/* Readable live product preview passing through the transparent checking layer */}
            <div
              className="hero-preview-flow"
              aria-label="Minh họa trích đoạn hợp đồng đầu tư đi qua lớp kiểm tra quy tắc và hiển thị dấu hiệu cần cảnh giác"
            >
              <div className="hero-message-card">
                <div className="hero-card-meta">
                  <span className="hero-meta-label">
                    Trích đoạn hợp đồng đầu tư
                  </span>
                  <span className="hero-meta-tag">Minh họa</span>
                </div>
                <p className="hero-message-text">
                  “Cam kết{" "}
                  <mark className="inline-signal-mark">
                    lợi nhuận 22%/năm, bảo toàn 100% vốn
                  </mark>
                  . Chuyển khoản vào{" "}
                  <mark className="inline-signal-mark">
                    Công ty TNHH Thu Hộ Bến Xanh
                  </mark>
                  .”
                </p>
              </div>

              <div className="hero-lens-divider" aria-hidden="true">
                <span className="hero-lens-pill">
                  <ArrowDownRight size={15} weight="bold" />
                  <span>Trích xuất &amp; bộ quy tắc rà soát</span>
                </span>
              </div>

              <div className="hero-findings-card">
                <div className="hero-finding-status">
                  <WarningOctagon size={18} weight="fill" aria-hidden="true" />
                  <span>Có dấu hiệu rủi ro cao</span>
                </div>
                <ul className="hero-finding-list">
                  <li>
                    <span className="finding-index" aria-hidden="true">
                      1
                    </span>
                    <span>
                      <strong className="rule-code-inline">IC-R01</strong> Cam
                      kết lãi từ 20%/năm kèm bảo toàn vốn gốc.
                    </span>
                  </li>
                  <li>
                    <span className="finding-index" aria-hidden="true">
                      2
                    </span>
                    <span>
                      <strong className="rule-code-inline">IC-P03</strong> Bên
                      nhận tiền khác pháp nhân ký hợp đồng.
                    </span>
                  </li>
                </ul>
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
