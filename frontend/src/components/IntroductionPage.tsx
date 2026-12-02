import type { MouseEvent } from "react";
import {
  ArrowRight,
  Buildings,
  ChartLineUp,
  ChatCircleDots,
  Coins,
  Cpu,
  Database,
  FileMagnifyingGlass,
  GraduationCap,
  LockKey,
  ShieldCheck,
  ShieldWarning,
  Wallet,
} from "@phosphor-icons/react";
import type { AuthSession } from "../api/auth";
import type { AuthMode } from "./AuthView";
import { useReveal } from "../hooks/useReveal";

interface IntroductionPageProps {
  session: AuthSession | null;
  onNavigate: (path: string) => void;
  onOpenAuth: (mode?: AuthMode) => void;
}

const PRODUCT_QUESTIONS = [
  {
    index: "01",
    question: "Tôi đang chuẩn bị bỏ tiền vào điều gì?",
    answer:
      "Chuẩn hóa dữ kiện từ hợp đồng, hồ sơ tài sản, dữ liệu thị trường cổ phiếu/vàng hoặc mô tả ý tưởng kinh doanh thành các trường thông tin rõ ràng.",
  },
  {
    index: "02",
    question: "Những rủi ro nào cần xem xét?",
    answer:
      "Đối chiếu bộ quy tắc theo loại hồ sơ, chỉ rõ mã quy tắc và bằng chứng, mô phỏng tình huống bất lợi và cung cấp nguồn đối chiếu khi có.",
  },
  {
    index: "03",
    question: "Nếu xảy ra tình huống xấu, tôi có chịu được không?",
    answer:
      "Gắn trực tiếp với hồ sơ dòng tiền cá nhân: tính thanh khoản sau đầu tư, số tháng dự phòng, thặng dư và stress test thu nhập/chi tiêu.",
  },
] as const;

const SYSTEM_MODULES = [
  {
    id: "fraud",
    index: "01",
    name: "Fraud Intelligence",
    viName: "Kiểm tra hợp đồng & dấu hiệu lừa đảo",
    href: "/fraud-detection",
    icon: ShieldWarning,
    input:
      "Đọc hợp đồng đầu tư (IC-*), lao động (EMP-*) và thuê nhà (RNT-*) từ tệp PDF/ảnh hoặc văn bản.",
    output:
      "Điểm và mức rủi ro, mã quy tắc kích hoạt, bằng chứng trích xuất, xác minh pháp nhân và checklist cần hỏi lại.",
  },
  {
    id: "real-estate",
    index: "02",
    name: "Real Estate Intelligence",
    viName: "Thẩm định hồ sơ bất động sản",
    href: "/real-estate",
    icon: Buildings,
    input:
      "OCR đa trang (PDF/PNG/JPEG, tối đa 20 MB / 12 trang) cho sổ đỏ, hợp đồng đặt cọc và hồ sơ giao dịch.",
    output:
      "Chuẩn hóa thông tin thửa đất, bắt mâu thuẫn điều khoản (RE-*), đối chiếu nguồn quy hoạch và danh mục xác minh.",
  },
  {
    id: "stock",
    index: "03",
    name: "Equity Intelligence",
    viName: "Phân tích cổ phiếu định lượng",
    href: "/stock",
    icon: ChartLineUp,
    input:
      "Danh sách 50 mã cổ phiếu Việt Nam kết hợp snapshot giá OHLCV, chỉ số cơ bản và hồ sơ dòng tiền cá nhân.",
    output:
      "MA/RSI, drawdown, beta, Sharpe/Sortino, VaR/CVaR, GARCH(1,1), Monte Carlo, scorecard theo nhóm kế toán và AI memo tùy chọn.",
  },
  {
    id: "gold",
    index: "04",
    name: "Gold Intelligence",
    viName: "Đánh giá rủi ro thị trường vàng",
    href: "/gold",
    icon: Coins,
    input:
      "Lịch sử giá mua–bán vàng SJC / nhẫn PNJ hoặc CSV tự cung cấp, kết hợp mức vốn dự kiến.",
    output:
      "Tổn thất sau chênh lệch mua–bán (spread), VaR/CVaR, GARCH, Monte Carlo, stress test lịch sử và ngưỡng phân bổ vốn.",
  },
  {
    id: "venture",
    index: "05",
    name: "Student Venture Advisor",
    viName: "Cố vấn khởi nghiệp vốn nhỏ",
    href: "/venture-advisor",
    icon: GraduationCap,
    input:
      "Mô tả ý tưởng kinh doanh qua biểu mẫu từng bước; chuẩn hóa tham số theo 5 nhóm mô hình và benchmark ngành.",
    output:
      "Phát hiện dấu hiệu lừa đảo (OTH-SCAM*), xác suất lỗ vốn, điểm hòa vốn/điểm gãy, chi phí cơ hội và memo phản biện tùy chọn.",
  },
] as const;

const TECHNICAL_HIGHLIGHTS = [
  {
    index: "01",
    title: "Tách AI trích xuất khỏi tính toán & quy tắc",
    icon: Cpu,
    body: "LLM chỉ đảm nhiệm trích xuất cấu trúc theo Data Contract và diễn giải báo cáo (AI memo / hỏi đáp). Toàn bộ dòng tiền (Decimal), bộ quy tắc rủi ro và mô phỏng định lượng chạy bằng Python độc lập — dễ kiểm thử, truy vết đúng mã quy tắc và không để LLM tự tính nhẩm.",
  },
  {
    index: "02",
    title: "Định lượng rõ giả định, gắn với khả năng chịu lỗ",
    icon: Wallet,
    body: "Hồ sơ dòng tiền 6 trường dùng chung xuyên suốt các phân hệ. Mô hình Stock/Gold Quant trả rõ nguồn dữ liệu, cửa sổ thời gian, horizon, spread mua–bán và fallback lịch sử khi GARCH không hội tụ.",
  },
  {
    index: "03",
    title: "Pipeline tài liệu đa lớp & API phục vụ tương tác",
    icon: FileMagnifyingGlass,
    body: "Hỗ trợ trích xuất văn bản (PyMuPDF, python-docx), OCR qua LLM và nhánh OCR local (PaddleOCR/ONNX). FastAPI cung cấp REST từng bước và Server-Sent Events (SSE) theo tiến độ; snapshot cổ phiếu cập nhật qua staging + os.replace.",
  },
  {
    index: "04",
    title: "Danh tính xác thực & lưu lịch sử không chặn luồng",
    icon: LockKey,
    body: "Xác thực bằng Firebase ID token, cô lập dữ liệu theo UserAccount/{uid} trên Firestore. Báo cáo của các phân hệ tài liệu và khởi nghiệp được ghi lịch sử nền để không làm chậm trải nghiệm đọc kết quả.",
  },
] as const;

const ARCHITECTURE_LAYERS = [
  {
    layer: "Frontend",
    stack: "React 19 · TypeScript · Vite",
    detail:
      "Giao diện workspace cho 5 phân hệ, biểu mẫu từng bước, biểu đồ thị trường, báo cáo có dẫn chứng và chatbot nổi.",
  },
  {
    layer: "API & Orchestration",
    stack: "Python 3.12 · FastAPI · Pydantic · HTTPX",
    detail:
      "Kiểm duyệt schema qua OpenAPI, điều phối phân tích đồng bộ/REST từng bước và streaming tiến độ bằng SSE.",
  },
  {
    layer: "Document & AI",
    stack: "PyMuPDF · python-docx · OCR LLM / PaddleOCR · LangChain Core",
    detail:
      "Trích xuất cấu trúc hồ sơ đa trang, định tuyến ngữ cảnh báo cáo cho trợ lý AI và sinh memo phân tích tùy chọn.",
  },
  {
    layer: "Quant & Risk Engines",
    stack: "NumPy · pandas · SciPy · arch · Decimal",
    detail:
      "Bộ quy tắc truy vết (IC/EMP/RNT/RE/OTH), GARCH(1,1), Monte Carlo, VaR/CVaR, stress test dòng tiền và mô phỏng venture.",
  },
  {
    layer: "Identity & Storage",
    stack: "Firebase Authentication · Firestore",
    detail:
      "Quản lý tài khoản, hồ sơ dòng tiền cá nhân và lịch sử hội thoại/báo cáo tách biệt theo từng UID.",
  },
] as const;

const SCOPE_BOUNDARIES = [
  "Hỗ trợ nhận diện rủi ro và ra quyết định; trạng thái an toàn không đồng nghĩa bảo đảm tuyệt đối cho hợp đồng hay tài sản.",
  "OCR và AI có thể bỏ sót hoặc đọc lệch dữ kiện — luôn đối chiếu trực tiếp văn bản gốc, đặc biệt với số tiền, pháp nhân và điều khoản pháp lý.",
  "Kết quả VaR/CVaR, GARCH, Monte Carlo và benchmark khởi nghiệp phụ thuộc dữ liệu lịch sử và giả định mô hình, không phải cam kết lợi nhuận.",
  "Các nguồn đối chiếu quy hoạch hoặc pháp nhân là tín hiệu tham khảo ban đầu, không thay thế xác minh tại cơ quan có thẩm quyền.",
] as const;

function handleSpaClick(
  event: MouseEvent<HTMLAnchorElement>,
  path: string,
  onNavigate: (path: string) => void
) {
  if (
    event.defaultPrevented ||
    event.button !== 0 ||
    event.metaKey ||
    event.ctrlKey ||
    event.shiftKey ||
    event.altKey
  ) {
    return;
  }
  event.preventDefault();
  onNavigate(path);
}

export function IntroductionPage({
  session,
  onNavigate,
  onOpenAuth,
}: IntroductionPageProps) {
  const modulesReveal = useReveal<HTMLElement>();
  const techReveal = useReveal<HTMLElement>();
  const stackReveal = useReveal<HTMLElement>();

  return (
    <main id="main-content" className="public-page">
      {/* Hero Banner */}
      <section className="subpage-hero" aria-labelledby="intro-heading">
        <div className="hero-contours" aria-hidden="true">
          <span className="hero-contour hero-contour-1" />
          <span className="hero-contour hero-contour-2" />
          <span className="hero-contour hero-contour-3" />
        </div>

        <div className="container subpage-hero-inner">
          <div className="subpage-hero-copy hero-enter-copy">
            <p className="hero-eyebrow">
              SCAMSHIELD · GIỚI THIỆU SẢN PHẨM &amp; KỸ THUẬT
            </p>
            <h1 id="intro-heading" className="subpage-hero-title">
              Hiểu cơ hội đầu tư. Kiểm tra rủi ro.{" "}
              <span className="hero-title-accent">
                Bảo vệ dòng tiền trước khi xuống tiền.
              </span>
            </h1>
            <p className="subpage-hero-lead">
              ScamShield kết hợp AI đọc tài liệu, bộ quy tắc có thể truy vết,
              mô hình định lượng và hồ sơ dòng tiền cá nhân để chuyển hợp đồng,
              hồ sơ tài sản và dữ liệu thị trường thành cảnh báo rõ căn cứ cùng
              các bước cần xác minh.
            </p>

            <div className="subpage-hero-actions">
              {session ? (
                <a
                  href="/dashboard"
                  className="btn btn-primary btn-lg"
                  onClick={(e) => handleSpaClick(e, "/dashboard", onNavigate)}
                >
                  <span>Vào Dashboard</span>
                  <ArrowRight
                    size={18}
                    weight="bold"
                    className="btn-icon-shift"
                    aria-hidden="true"
                  />
                </a>
              ) : (
                <button
                  type="button"
                  className="btn btn-primary btn-lg"
                  onClick={() => onOpenAuth("login")}
                >
                  <span>Đăng nhập trải nghiệm</span>
                  <ArrowRight
                    size={18}
                    weight="bold"
                    className="btn-icon-shift"
                    aria-hidden="true"
                  />
                </button>
              )}
              <a
                href="/about"
                className="btn btn-hero-outline btn-lg"
                onClick={(e) => handleSpaClick(e, "/about", onNavigate)}
              >
                Về nhóm phát triển
              </a>
            </div>
          </div>

          <dl className="subpage-stat-strip" aria-label="Thông số hệ thống ScamShield">
            <div className="subpage-stat-item">
              <dt>Phân hệ nghiệp vụ</dt>
              <dd>05</dd>
            </div>
            <div className="subpage-stat-item">
              <dt>Tính toán tài chính</dt>
              <dd>Decimal + Quant</dd>
            </div>
            <div className="subpage-stat-item">
              <dt>Cảnh báo rủi ro</dt>
              <dd>Rule-based</dd>
            </div>
            <div className="subpage-stat-item">
              <dt>Giao thức API</dt>
              <dd>REST + SSE</dd>
            </div>
          </dl>
        </div>
      </section>

      {/* Product Value: 3 Core Questions */}
      <section className="section-block pub-section-light" aria-labelledby="intro-value-heading">
        <div className="container">
          <header className="section-intro">
            <p className="section-eyebrow">Giá trị sản phẩm</p>
            <h2 id="intro-value-heading" className="section-title">
              Ba câu hỏi trong cùng một quy trình thẩm định.
            </h2>
            <p className="section-lead">
              Một khoản đầu tư có thể hấp dẫn về lợi nhuận nhưng vượt khả năng
              chịu lỗ của người mua; một hợp đồng đầy đủ hình thức vẫn có thể
              chứa cam kết bất thường hoặc yêu cầu chuyển tiền sai pháp nhân.
            </p>
          </header>

          <ol className="pub-questions-grid">
            {PRODUCT_QUESTIONS.map((item) => (
              <li key={item.index} className="pub-question-card">
                <span className="pub-card-index" aria-hidden="true">
                  {item.index}
                </span>
                <h3 className="pub-question-title">{item.question}</h3>
                <p className="pub-card-desc">{item.answer}</p>
              </li>
            ))}
          </ol>
        </div>
      </section>

      {/* 5 Core Modules */}
      <section
        ref={modulesReveal.ref}
        className={`section-block pub-section-tint reveal-block ${
          modulesReveal.isVisible ? "is-visible" : ""
        }`}
        aria-labelledby="intro-modules-heading"
      >
        <div className="container">
          <header className="section-intro">
            <p className="section-eyebrow">Hệ sinh thái 5 phân hệ</p>
            <h2 id="intro-modules-heading" className="section-title">
              Dùng chung tài khoản, dòng tiền và trợ lý AI theo ngữ cảnh báo cáo.
            </h2>
            <p className="section-lead">
              Mỗi phân hệ giải quyết một loại quyết định tài chính cụ thể với đầu
              vào, bộ quy tắc/mô hình riêng và đầu ra hướng tới hành động kiểm
              chứng.
            </p>
          </header>

          <div className="pub-modules-list">
            {SYSTEM_MODULES.map((mod) => {
              const Icon = mod.icon;
              return (
                <article key={mod.id} className="pub-module-row">
                  <div className="pub-module-head">
                    <span className="module-icon" aria-hidden="true">
                      <Icon size={22} weight="duotone" />
                    </span>
                    <div>
                      <span className="pub-module-eyebrow">
                        {mod.index} · {mod.name}
                      </span>
                      <h3 className="pub-module-title">{mod.viName}</h3>
                    </div>
                  </div>

                  <div className="pub-module-details">
                    <div>
                      <span className="pub-detail-label">Đầu vào &amp; xử lý</span>
                      <p className="pub-detail-text">{mod.input}</p>
                    </div>
                    <div>
                      <span className="pub-detail-label">Giá trị đầu ra</span>
                      <p className="pub-detail-text">{mod.output}</p>
                    </div>
                  </div>

                  <div className="pub-module-action">
                    <a
                      href={mod.href}
                      className="module-link"
                      onClick={(e) => handleSpaClick(e, mod.href, onNavigate)}
                    >
                      <span>Mở phân hệ</span>
                      <ArrowRight size={15} weight="bold" aria-hidden="true" />
                    </a>
                  </div>
                </article>
              );
            })}
          </div>

          <div className="pub-shared-bar" aria-label="Năng lực dùng chung toàn hệ thống">
            <div className="pub-shared-item">
              <Wallet size={20} weight="duotone" aria-hidden="true" />
              <div>
                <strong>Hồ sơ dòng tiền 6 trường</strong>
                <span>Dùng lại xuyên suốt để đánh giá mức phù hợp &amp; stress test.</span>
              </div>
            </div>
            <div className="pub-shared-item">
              <ChatCircleDots size={20} weight="duotone" aria-hidden="true" />
              <div>
                <strong>Trợ lý AI theo ngữ cảnh</strong>
                <span>Đính kèm báo cáo phân tích để hỏi đáp sâu từng điều khoản &amp; chỉ số.</span>
              </div>
            </div>
            <div className="pub-shared-item">
              <Database size={20} weight="duotone" aria-hidden="true" />
              <div>
                <strong>Lịch sử gắn danh tính</strong>
                <span>Lưu trữ phiên phân tích và hội thoại tách biệt theo từng tài khoản.</span>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Architecture & Technical Design (Dark Ocean Band) */}
      <section
        ref={techReveal.ref}
        className={`section-block pub-section-dark reveal-block ${
          techReveal.isVisible ? "is-visible" : ""
        }`}
        aria-labelledby="intro-tech-heading"
      >
        <div className="container">
          <header className="section-intro">
            <p className="section-eyebrow section-eyebrow-dark">
              Kiến trúc &amp; điểm nhấn kỹ thuật
            </p>
            <h2 id="intro-tech-heading" className="section-title pub-title-dark">
              Thiết kế ưu tiên tính kiểm chứng và khả năng truy vết.
            </h2>
            <p className="section-lead pub-lead-dark">
              Thay vì đẩy mọi thứ vào một lời gọi LLM duy nhất, ScamShield tách
              rõ lớp đọc tài liệu, lớp tính toán xác định và lớp diễn giải để
              mỗi cảnh báo đều có căn cứ rõ ràng.
            </p>
          </header>

          {/* Visual Architecture Flow */}
          <div className="pub-arch-flow" aria-label="Luồng xử lý kiến trúc hệ thống ScamShield">
            <div className="pub-arch-node">
              <span className="pub-arch-step">01 · Giao diện</span>
              <strong>React 19 + TypeScript</strong>
              <span>Workspace 5 phân hệ, biểu mẫu &amp; báo cáo</span>
            </div>
            <span className="pub-arch-arrow" aria-hidden="true">→</span>
            <div className="pub-arch-node">
              <span className="pub-arch-step">02 · Điều phối API</span>
              <strong>FastAPI (REST + SSE)</strong>
              <span>Validation Pydantic, xác thực Firebase ID token</span>
            </div>
            <span className="pub-arch-arrow" aria-hidden="true">→</span>
            <div className="pub-arch-node pub-arch-node-accent">
              <span className="pub-arch-step">03 · Xử lý lõi</span>
              <strong>OCR/LLM + Engines</strong>
              <span>Trích xuất dữ kiện → Rule Engine · Quant · Cashflow</span>
            </div>
            <span className="pub-arch-arrow" aria-hidden="true">→</span>
            <div className="pub-arch-node">
              <span className="pub-arch-step">04 · Đầu ra &amp; Lưu trữ</span>
              <strong>Báo cáo + Chatbot + Firestore</strong>
              <span>Bằng chứng, checklist, AI memo &amp; lịch sử UID</span>
            </div>
          </div>

          <div className="pub-tech-grid">
            {TECHNICAL_HIGHLIGHTS.map((item) => {
              const Icon = item.icon;
              return (
                <article key={item.index} className="pub-tech-card">
                  <div className="usp-card-head">
                    <span className="usp-icon" aria-hidden="true">
                      <Icon size={22} weight="duotone" />
                    </span>
                    <span className="usp-index" aria-hidden="true">
                      {item.index}
                    </span>
                  </div>
                  <h3 className="usp-title">{item.title}</h3>
                  <p className="usp-desc">{item.body}</p>
                </article>
              );
            })}
          </div>
        </div>
      </section>

      {/* Tech Stack + Scope & Transparency */}
      <section
        ref={stackReveal.ref}
        className={`section-block pub-section-light reveal-block ${
          stackReveal.isVisible ? "is-visible" : ""
        }`}
        aria-labelledby="intro-stack-heading"
      >
        <div className="container pub-two-col">
          <div>
            <p className="section-eyebrow">Nền tảng công nghệ</p>
            <h2 id="intro-stack-heading" className="pub-sub-heading">
              Tech stack chính
            </h2>
            <dl className="pub-stack-list">
              {ARCHITECTURE_LAYERS.map((row) => (
                <div key={row.layer} className="pub-stack-row">
                  <dt>
                    <span className="pub-stack-layer">{row.layer}</span>
                    <span className="pub-stack-tools">{row.stack}</span>
                  </dt>
                  <dd>{row.detail}</dd>
                </div>
              ))}
            </dl>
          </div>

          <aside className="pub-scope-panel" aria-labelledby="intro-scope-heading">
            <div className="pub-scope-head">
              <ShieldCheck size={22} weight="duotone" aria-hidden="true" />
              <h2 id="intro-scope-heading" className="pub-scope-title">
                Phạm vi &amp; giới hạn minh bạch
              </h2>
            </div>
            <p className="pub-scope-lead">
              ScamShield được xây dựng theo nguyên tắc rõ ràng phạm vi hỗ trợ,
              không thay thế chuyên gia pháp lý hay cam kết hiệu quả đầu tư.
            </p>
            <ul className="pub-scope-list">
              {SCOPE_BOUNDARIES.map((line) => (
                <li key={line}>{line}</li>
              ))}
            </ul>
            <div className="pub-scope-footer">
              <a
                href="/about"
                className="btn btn-secondary btn-sm"
                onClick={(e) => handleSpaClick(e, "/about", onNavigate)}
              >
                <span>Gặp đội ngũ phát triển</span>
                <ArrowRight size={15} weight="bold" aria-hidden="true" />
              </a>
            </div>
          </aside>
        </div>
      </section>
    </main>
  );
}
