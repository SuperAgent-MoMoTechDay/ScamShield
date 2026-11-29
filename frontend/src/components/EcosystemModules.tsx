import {
  ArrowRight,
  Buildings,
  ChartLineUp,
  Coins,
  GraduationCap,
  ShieldWarning,
} from "@phosphor-icons/react";
import { CORE_MODULES, CORE_PILLARS } from "../data/content";
import { useReveal } from "../hooks/useReveal";

const MODULE_ICONS: Record<string, typeof Coins> = {
  "gold-intelligence": Coins,
  "equity-intelligence": ChartLineUp,
  "real-estate-intelligence": Buildings,
  "fraud-intelligence": ShieldWarning,
  "student-investment-advisor": GraduationCap,
};

export function EcosystemModules() {
  const { ref, isVisible } = useReveal<HTMLElement>();

  return (
    <section
      id="he-sinh-thai"
      ref={ref}
      className={`section-block section-ecosystem reveal-block ${
        isVisible ? "is-visible" : ""
      }`}
      aria-labelledby="ecosystem-heading"
    >
      <div className="container">
        <header className="section-intro ecosystem-intro">
          <p className="section-eyebrow">
            AI FinTech · WealthTech · Fraud Detection
          </p>
          <h2 id="ecosystem-heading" className="section-title">
            Một nền tảng duy nhất. Từ phân tích cơ hội đầu tư đến nhận diện rủi
            ro tài chính.
          </h2>
          <p className="section-lead ecosystem-lead">
            Không chỉ giúp bạn biết nên đầu tư vào đâu, ScamShield còn giúp bạn
            hiểu khoản đầu tư đó có phù hợp với năng lực tài chính của mình hay
            không và những rủi ro nào cần được xem xét trước khi ra quyết định.
          </p>
        </header>

        <div
          className="pillars-strip"
          aria-label="Ba trụ cột hệ sinh thái ScamShield"
        >
          <div className="pillars-strip-head">
            <span className="pillars-motto">
              Intelligent Investing. Personalized Finance. Financial Protection.
            </span>
          </div>
          <ul className="pillars-grid">
            {CORE_PILLARS.map((pillar, index) => (
              <li key={pillar.id} className="pillar-item">
                <span className="pillar-num" aria-hidden="true">
                  0{index + 1}
                </span>
                <div className="pillar-copy">
                  <strong className="pillar-name">{pillar.name}</strong>
                  <span className="pillar-vi">{pillar.viLabel}</span>
                </div>
              </li>
            ))}
          </ul>
        </div>

        <div className="modules-grid" role="list" aria-label="5 module chủ lực của ScamShield">
          {CORE_MODULES.map((mod) => {
            const Icon = MODULE_ICONS[mod.id] ?? ChartLineUp;
            return (
              <article
                key={mod.id}
                role="listitem"
                className="module-card"
              >
                <div className="module-card-top">
                  <span className="module-icon" aria-hidden="true">
                    <Icon size={22} weight="duotone" />
                  </span>
                  <span className="module-index">{mod.index}</span>
                </div>

                <div className="module-card-body">
                  <h3 className="module-name">{mod.name}</h3>
                  <p className="module-vi-title">{mod.viTitle}</p>
                  <p className="module-desc">{mod.description}</p>
                </div>

                <div className="module-card-foot">
                  <ul className="module-tags" aria-label={`Từ khóa năng lực ${mod.name}`}>
                    {mod.tags.map((tag) => (
                      <li key={tag} className="module-tag">
                        {tag}
                      </li>
                    ))}
                  </ul>
                  <a href={mod.actionHref} className="module-link">
                    <span>{mod.actionLabel}</span>
                    <ArrowRight size={15} weight="bold" aria-hidden="true" />
                  </a>
                </div>
              </article>
            );
          })}
        </div>
      </div>
    </section>
  );
}
