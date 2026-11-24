import { useRef } from "react";
import { Header } from "./components/Header";
import { Hero } from "./components/Hero";
import { ScamDemo } from "./components/ScamDemo";
import { HowItWorks } from "./components/HowItWorks";
import { PersonalFinance } from "./components/PersonalFinance";
import { ControlAndLimits } from "./components/ControlAndLimits";
import { FaqSection } from "./components/FaqSection";
import { FinalCtaFooter } from "./components/FinalCtaFooter";

export function App() {
  const demoHeadingRef = useRef<HTMLHeadingElement | null>(null);

  const handleJumpToDemo = () => {
    const demoSection = document.getElementById("trai-nghiem");
    const prefersReduced = window.matchMedia(
      "(prefers-reduced-motion: reduce)"
    ).matches;

    if (demoSection) {
      demoSection.scrollIntoView({
        behavior: prefersReduced ? "auto" : "smooth",
        block: "start",
      });
    }

    window.setTimeout(
      () => {
        demoHeadingRef.current?.focus({ preventScroll: true });
      },
      prefersReduced ? 0 : 420
    );
  };

  return (
    <div className="page-shell">
      <a href="#main-content" className="skip-link">
        Chuyển tới nội dung chính
      </a>

      <Header onJumpToDemo={handleJumpToDemo} />

      <main id="main-content">
        <Hero onJumpToDemo={handleJumpToDemo} />
        <ScamDemo demoHeadingRef={demoHeadingRef} />
        <HowItWorks />
        <PersonalFinance />
        <ControlAndLimits />
        <FaqSection />
      </main>

      <FinalCtaFooter onJumpToDemo={handleJumpToDemo} />
    </div>
  );
}

export default App;
