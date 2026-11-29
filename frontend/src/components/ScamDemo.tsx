import { useState, type RefObject } from "react";
import {
  ArrowCounterClockwise,
  ArrowRight,
  FileText,
  Info,
  WarningOctagon,
} from "@phosphor-icons/react";
import { DEMO_SCENARIOS } from "../data/content";
import { useReveal } from "../hooks/useReveal";

interface ScamDemoProps {
  demoHeadingRef: RefObject<HTMLHeadingElement | null>;
}

export function ScamDemo({ demoHeadingRef }: ScamDemoProps) {
  const [selectedId, setSelectedId] = useState<string>(DEMO_SCENARIOS[0].id);
  const [revealed, setRevealed] = useState<boolean>(false);
  const { ref, isVisible } = useReveal<HTMLElement>();

  const activeScenario =
    DEMO_SCENARIOS.find((item) => item.id === selectedId) ?? DEMO_SCENARIOS[0];

  const handleSelectScenario = (id: string) => {
    setSelectedId(id);
    setRevealed(false);
  };

  return (
    <section
      id="trai-nghiem"
      ref={ref}
      className={`section-block section-demo reveal-block ${
        isVisible ? "is-visible" : ""
      }`}
      aria-labelledby="demo-heading"
    >
      <div className="container">
        <div className="section-intro">
          <p className="section-eyebrow">
            Module 04 · Fraud Intelligence
          </p>
          <h2
            id="demo-heading"
            ref={demoHeadingRef}
            tabIndex={-1}
            className="section-title"
          >
            Nhận diện rủi ro và dấu hiệu lừa đảo trong hợp đồng
          </h2>
          <p className="section-lead">
            Sử dụng AI phân tích hợp đồng, trích xuất điều khoản trọng yếu và
            phát hiện cam kết lợi nhuận bất thường, điểm mâu thuẫn cùng danh
            sách cần xác minh trước khi xuống tiền.
          </p>
        </div>

        <div className="demo-workbench">
          <div className="demo-topbar">
            <div
              className="scenario-pills"
              role="group"
              aria-label="Chọn loại hợp đồng mẫu"
            >
              {DEMO_SCENARIOS.map((scenario) => {
                const isSelected = scenario.id === activeScenario.id;
                return (
                  <button
                    key={scenario.id}
                    type="button"
                    className={`pill-btn ${isSelected ? "is-active" : ""}`}
                    aria-pressed={isSelected}
                    onClick={() => handleSelectScenario(scenario.id)}
                  >
                    {scenario.label}
                  </button>
                );
              })}
            </div>

            <div className="demo-disclaimer" role="note">
              <Info size={16} weight="bold" aria-hidden="true" />
              <span>
                Tình huống minh họa — không phải kết quả kiểm tra thực tế.
              </span>
            </div>
          </div>

          <div
            key={activeScenario.id}
            className="demo-stage-grid scenario-transition"
          >
            <div className="demo-message-pane">
              <div className="demo-pane-header">
                <span className="demo-channel">
                  <FileText size={16} weight="bold" aria-hidden="true" />
                  <span>{activeScenario.docTypeLabel}</span>
                </span>
                <span className="demo-sender">{activeScenario.sourceLabel}</span>
              </div>

              <blockquote className="demo-message-bubble">
                {revealed
                  ? activeScenario.segments.map((segment, index) =>
                      segment.signalIndex ? (
                        <mark key={index} className="demo-highlight">
                          {segment.text}
                          <sup className="demo-highlight-num">
                            {segment.signalIndex}
                          </sup>
                        </mark>
                      ) : (
                        <span key={index}>{segment.text}</span>
                      )
                    )
                  : activeScenario.rawMessage}
              </blockquote>

              <div className="demo-pane-actions">
                {!revealed ? (
                  <button
                    type="button"
                    className="btn btn-primary"
                    onClick={() => setRevealed(true)}
                  >
                    <span>Xem dấu hiệu</span>
                    <ArrowRight
                      size={18}
                      weight="bold"
                      className="btn-icon-shift"
                      aria-hidden="true"
                    />
                  </button>
                ) : (
                  <button
                    type="button"
                    className="btn btn-secondary"
                    onClick={() => setRevealed(false)}
                  >
                    <ArrowCounterClockwise
                      size={17}
                      weight="bold"
                      aria-hidden="true"
                    />
                    <span>Chạy lại tình huống</span>
                  </button>
                )}

                <span className="demo-local-note">
                  Chạy hoàn toàn trên trình duyệt bằng dữ liệu mẫu, không tải
                  tệp lên máy chủ.
                </span>
                {activeScenario.id === "real-estate" && (
                  <a className="btn btn-secondary" href="#ra-soat-bds">Rà soát hồ sơ của bạn</a>
                )}
              </div>
            </div>

            <div
              className="demo-result-pane"
              aria-live="polite"
              aria-atomic="true"
            >
              {!revealed ? (
                <div className="demo-empty-state">
                  <p className="demo-empty-title">
                    Đọc kỹ điều khoản trước khi đặt bút ký
                  </p>
                  <p className="demo-empty-body">
                    Nhấn <strong>Xem dấu hiệu</strong> để đối chiếu trích đoạn
                    này với bộ quy tắc rủi ro theo đúng loại hợp đồng và xem các
                    mục cần xác minh thực tế.
                  </p>
                </div>
              ) : (
                <div className="demo-result-content">
                  <div className="status-banner">
                    <WarningOctagon
                      size={20}
                      weight="fill"
                      aria-hidden="true"
                    />
                    <span>{activeScenario.statusLabel}</span>
                  </div>

                  <div className="signals-group">
                    <h3 className="signals-heading">
                      Quy tắc kích hoạt và lý do
                    </h3>
                    <ol className="signals-list">
                      {activeScenario.signals.map((signal, idx) => (
                        <li key={signal.ruleId} className="signal-item">
                          <span className="signal-badge" aria-hidden="true">
                            {idx + 1}
                          </span>
                          <div className="signal-text-wrap">
                            <span className="rule-code-pill">
                              {signal.ruleId}
                            </span>
                            <span>{signal.text}</span>
                          </div>
                        </li>
                      ))}
                    </ol>
                  </div>

                  <div className="next-step-box">
                    <span className="next-step-label">
                      Checklist cần xác minh trước khi hành động
                    </span>
                    <p className="next-step-text">{activeScenario.nextStep}</p>
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
