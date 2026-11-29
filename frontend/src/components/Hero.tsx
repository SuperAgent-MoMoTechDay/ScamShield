import { useEffect, useRef, type PointerEvent } from "react";
import { ArrowDownRight, ArrowRight, WarningOctagon } from "@phosphor-icons/react";
import heroLensUrl from "../assets/hero-lens.jpg";
import { HERO_METRICS } from "../data/content";

interface HeroProps {
  onJumpToDemo: () => void;
}

const MAX_ROTATE_Y = 4;
const MAX_ROTATE_X = 3;

function clamp01(value: number): number {
  if (value < 0) return 0;
  if (value > 1) return 1;
  return value;
}

export function Hero({ onJumpToDemo }: HeroProps) {
  const stageRef = useRef<HTMLDivElement | null>(null);
  const tiltRef = useRef<HTMLDivElement | null>(null);
  const canTiltRef = useRef(false);
  const rafIdRef = useRef<number | null>(null);
  const targetTiltRef = useRef({ rx: 0, ry: 0 });
  const appliedTiltRef = useRef({ rx: 0, ry: 0 });

  useEffect(() => {
    const hoverFineMq = window.matchMedia("(hover: hover) and (pointer: fine)");
    const reducedMotionMq = window.matchMedia("(prefers-reduced-motion: reduce)");
    const desktopMq = window.matchMedia("(min-width: 769px)");

    const resetTilt = () => {
      if (rafIdRef.current !== null) {
        window.cancelAnimationFrame(rafIdRef.current);
        rafIdRef.current = null;
      }
      targetTiltRef.current = { rx: 0, ry: 0 };
      appliedTiltRef.current = { rx: 0, ry: 0 };
      const tiltEl = tiltRef.current;
      if (tiltEl) {
        tiltEl.classList.remove("is-tilting");
        tiltEl.style.setProperty("--tilt-rx", "0deg");
        tiltEl.style.setProperty("--tilt-ry", "0deg");
      }
    };

    const syncCapability = () => {
      const enabled =
        hoverFineMq.matches && !reducedMotionMq.matches && desktopMq.matches;
      canTiltRef.current = enabled;
      if (!enabled) {
        resetTilt();
      }
    };

    syncCapability();
    hoverFineMq.addEventListener("change", syncCapability);
    reducedMotionMq.addEventListener("change", syncCapability);
    desktopMq.addEventListener("change", syncCapability);

    return () => {
      hoverFineMq.removeEventListener("change", syncCapability);
      reducedMotionMq.removeEventListener("change", syncCapability);
      desktopMq.removeEventListener("change", syncCapability);
      if (rafIdRef.current !== null) {
        window.cancelAnimationFrame(rafIdRef.current);
      }
    };
  }, []);

  const scheduleTiltFlush = () => {
    if (rafIdRef.current !== null) return;
    rafIdRef.current = window.requestAnimationFrame(() => {
      rafIdRef.current = null;
      const tiltEl = tiltRef.current;
      if (!tiltEl) return;
      const { rx, ry } = targetTiltRef.current;
      if (
        appliedTiltRef.current.rx === rx &&
        appliedTiltRef.current.ry === ry
      ) {
        return;
      }
      appliedTiltRef.current = { rx, ry };
      tiltEl.style.setProperty("--tilt-rx", `${rx.toFixed(3)}deg`);
      tiltEl.style.setProperty("--tilt-ry", `${ry.toFixed(3)}deg`);
    });
  };

  const handlePointerEnter = () => {
    if (!canTiltRef.current) return;
    tiltRef.current?.classList.add("is-tilting");
  };

  const handlePointerMove = (event: PointerEvent<HTMLDivElement>) => {
    if (!canTiltRef.current || event.pointerType !== "mouse") return;
    const stageEl = stageRef.current;
    if (!stageEl) return;

    const rect = stageEl.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return;

    const nx = clamp01((event.clientX - rect.left) / rect.width) * 2 - 1;
    const ny = clamp01((event.clientY - rect.top) / rect.height) * 2 - 1;

    const nextRy = nx * MAX_ROTATE_Y;
    const nextRx = -ny * MAX_ROTATE_X;

    if (
      Math.abs(nextRx - targetTiltRef.current.rx) < 0.01 &&
      Math.abs(nextRy - targetTiltRef.current.ry) < 0.01
    ) {
      return;
    }

    tiltRef.current?.classList.add("is-tilting");
    targetTiltRef.current = { rx: nextRx, ry: nextRy };
    scheduleTiltFlush();
  };

  const handlePointerLeave = () => {
    if (rafIdRef.current !== null) {
      window.cancelAnimationFrame(rafIdRef.current);
      rafIdRef.current = null;
    }
    targetTiltRef.current = { rx: 0, ry: 0 };
    appliedTiltRef.current = { rx: 0, ry: 0 };
    const tiltEl = tiltRef.current;
    if (!tiltEl) return;
    tiltEl.classList.remove("is-tilting");
    tiltEl.style.setProperty("--tilt-rx", "0deg");
    tiltEl.style.setProperty("--tilt-ry", "0deg");
  };

  return (
    <section id="top" className="hero-section" aria-labelledby="hero-heading">
      {/* Concentric rounded-square contours echoing MoMo TechDay visual depth */}
      <div className="hero-contours" aria-hidden="true">
        <span className="hero-contour hero-contour-1" />
        <span className="hero-contour hero-contour-2" />
        <span className="hero-contour hero-contour-3" />
        <span className="hero-contour hero-contour-4" />
        <span className="hero-contour hero-contour-5" />
      </div>

      <div className="container hero-grid">
        <div className="hero-copy hero-enter-copy">
          <p className="hero-eyebrow">
            SCAMSHIELD / AI FINANCIAL INTELLIGENCE
          </p>
          <h1 id="hero-heading" className="hero-title">
            <span className="hero-line">Đầu tư thông minh hơn.</span>
            <span className="hero-line">
              Bảo vệ tài chính{" "}
              <span className="hero-title-accent">tốt hơn.</span>
            </span>
          </h1>
          <p className="hero-subtitle">
            ScamShield kết hợp trí tuệ nhân tạo, phân tích định lượng và dữ liệu
            tài chính cá nhân để giúp bạn đánh giá cơ hội đầu tư, nhận diện rủi
            ro và đưa ra quyết định tài chính có cơ sở.
          </p>

          <div className="hero-actions">
            <a href="#he-sinh-thai" className="btn btn-primary btn-lg">
              <span>Khám phá cơ hội đầu tư</span>
              <ArrowRight
                size={18}
                weight="bold"
                className="btn-icon-shift"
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

          <dl className="hero-metrics" aria-label="Điểm nổi bật nền tảng ScamShield">
            {HERO_METRICS.map((metric) => (
              <div key={metric.value} className="hero-metric-item">
                <dt className="hero-metric-label">{metric.label}</dt>
                <dd className="hero-metric-value">{metric.value}</dd>
              </div>
            ))}
          </dl>
        </div>

        <div className="hero-visual-col">
          <div
            ref={stageRef}
            className="hero-stage"
            onPointerEnter={handlePointerEnter}
            onPointerMove={handlePointerMove}
            onPointerLeave={handlePointerLeave}
            onPointerCancel={handlePointerLeave}
          >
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

            <div
              ref={tiltRef}
              className="hero-tilt-plane"
              aria-label="Minh họa trích đoạn hợp đồng đầu tư đi qua lớp kiểm tra quy tắc và hiển thị dấu hiệu cần cảnh giác"
            >
              <div className="hero-preview-flow">
                <div className="hero-doc-mid-group">
                  {/* Layer 1: Back document sheet, tilted slightly to show paper edges */}
                  <div className="hero-doc-back-layer" aria-hidden="true">
                    <div className="hero-layer-reveal hero-reveal-1">
                      <div className="hero-doc-back-sheet">
                        <span className="hero-back-rule hero-back-rule-short" />
                        <span className="hero-back-rule" />
                        <span className="hero-back-rule hero-back-rule-mid" />
                      </div>
                    </div>
                  </div>

                  {/* Layer 2: Middle contract excerpt card */}
                  <div className="hero-doc-mid-layer">
                    <div className="hero-layer-reveal hero-reveal-2">
                      <div className="hero-message-card">
                        <span className="hero-sheen-clip" aria-hidden="true">
                          <span className="hero-doc-sheen" />
                        </span>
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
                    </div>
                  </div>
                </div>

                <div className="hero-lens-divider" aria-hidden="true">
                  <div className="hero-layer-reveal hero-reveal-2">
                    <span className="hero-lens-pill">
                      <ArrowDownRight size={15} weight="bold" />
                      <span>Trích xuất &amp; bộ quy tắc rà soát</span>
                    </span>
                  </div>
                </div>

                {/* Layer 3: Front risk findings card */}
                <div className="hero-doc-front-layer">
                  <div className="hero-layer-reveal hero-reveal-3">
                    <div className="hero-findings-card">
                      <div className="hero-finding-status">
                        <WarningOctagon
                          size={18}
                          weight="fill"
                          aria-hidden="true"
                        />
                        <span>Có dấu hiệu rủi ro cao</span>
                      </div>
                      <ul className="hero-finding-list">
                        <li>
                          <span className="finding-index" aria-hidden="true">
                            1
                          </span>
                          <span>
                            <strong className="rule-code-inline">IC-R01</strong>{" "}
                            Cam kết lãi từ 20%/năm kèm bảo toàn vốn gốc.
                          </span>
                        </li>
                        <li>
                          <span className="finding-index" aria-hidden="true">
                            2
                          </span>
                          <span>
                            <strong className="rule-code-inline">IC-P03</strong>{" "}
                            Bên nhận tiền khác pháp nhân ký hợp đồng.
                          </span>
                        </li>
                      </ul>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
