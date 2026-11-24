import { HOW_IT_WORKS_STEPS } from "../data/content";

export function HowItWorks() {
  return (
    <section
      id="cach-hoat-dong"
      className="section-block"
      aria-labelledby="how-heading"
    >
      <div className="container">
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
          {HOW_IT_WORKS_STEPS.map((item, idx) => (
            <li key={item.step} className="step-node">
              <div className="step-rail" aria-hidden="true">
                <span className="step-number">{item.step}</span>
                {idx < HOW_IT_WORKS_STEPS.length - 1 && (
                  <span className="step-connector" />
                )}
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
