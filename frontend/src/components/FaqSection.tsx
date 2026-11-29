import { useState } from "react";
import { CaretDown } from "@phosphor-icons/react";
import { FAQ_ITEMS } from "../data/content";
import { useReveal } from "../hooks/useReveal";

export function FaqSection() {
  const [openId, setOpenId] = useState<string | null>(FAQ_ITEMS[0].id);
  const { ref, isVisible } = useReveal<HTMLElement>();

  return (
    <section
      id="cau-hoi-thuong-gap"
      ref={ref}
      className={`section-block section-faq reveal-block ${
        isVisible ? "is-visible" : ""
      }`}
      aria-labelledby="faq-heading"
    >
      <div className="container faq-container">
        <div className="section-intro">
          <h2 id="faq-heading" className="section-title">
            Câu hỏi thường gặp
          </h2>
          <p className="section-lead">
            Những câu hỏi trọng tâm về 5 module chủ lực, năng lực AI + phân tích
            định lượng và nguyên tắc quản trị rủi ro của ScamShield.
          </p>
        </div>

        <div className="faq-list">
          {FAQ_ITEMS.map((item) => {
            const isOpen = openId === item.id;
            const panelId = `panel-${item.id}`;
            const buttonId = `trigger-${item.id}`;

            return (
              <div
                key={item.id}
                className={`faq-item ${isOpen ? "is-open" : ""}`}
              >
                <h3 className="faq-question-heading">
                  <button
                    id={buttonId}
                    type="button"
                    className="faq-trigger"
                    aria-expanded={isOpen}
                    aria-controls={panelId}
                    onClick={() => setOpenId(isOpen ? null : item.id)}
                  >
                    <span>{item.question}</span>
                    <CaretDown
                      size={20}
                      weight="bold"
                      className="faq-caret"
                      aria-hidden="true"
                    />
                  </button>
                </h3>
                <div
                  id={panelId}
                  role="region"
                  aria-labelledby={buttonId}
                  hidden={!isOpen}
                  className="faq-answer-panel"
                >
                  <p className="faq-answer">{item.answer}</p>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </section>
  );
}
