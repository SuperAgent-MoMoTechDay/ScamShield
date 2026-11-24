import { HOW_IT_WORKS_STEPS } from "../data/content";
import { useReveal } from "../hooks/useReveal";

export function HowItWorks() {
  const { ref, isVisible } = useReveal<HTMLElement>();

  return (
    <section
      id="cach-hoat-dong"
      ref={ref}
      className={`section-block section-how reveal-block ${
        isVisible ? "is-visible" : ""
      }`}
      aria-labelledby="how-heading"
    >
      <div className="how-grid-bg" aria-hidden="true" />
      <div className="container how-inner">
        <div className="section-intro">
          <h2 id="how-heading" className="section-title">
            Dừng một nhịp. Soi rõ trước khi ký.
          </h2>
          <p className="section-lead">
            Ba bước nối tiếp nhau từ lúc đọc văn bản, đối chiếu quy tắc rủi ro
            đến kiểm tra sức chịu tải dòng tiền cá nhân.
          </p>
        </div>

        <ol className="steps-flow">
          {HOW_IT_WORKS_STEPS.map((item) => (
            <li key={item.step} className="step-node">
              <div className="step-rail" aria-hidden="true">
                <span className="step-number">{item.step}</span>
              </div>

              <div className="step-body">
                <h3 className="step-title">{item.title}</h3>
                <p className="step-desc">{item.description}</p>

                <div className="step-demo-cue">
                  <span className="step-cue-label">{item.demoCueLabel}</span>
                  <span className="step-cue-value">{item.demoCueText}</span>
                </div>
              </div>
            </li>
          ))}
        </ol>
      </div>
    </section>
  );
}
