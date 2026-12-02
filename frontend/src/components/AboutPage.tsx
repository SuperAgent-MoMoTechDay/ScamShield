import type { MouseEvent } from "react";
import {
  ArrowRight,
  ArrowUpRight,
  EnvelopeSimple,
  GithubLogo,
} from "@phosphor-icons/react";
import type { AuthSession } from "../api/auth";
import type { AuthMode } from "./AuthView";

interface AboutPageProps {
  session: AuthSession | null;
  onNavigate: (path: string) => void;
  onOpenAuth: (mode?: AuthMode) => void;
}

interface TeamMember {
  id: string;
  name: string;
  initials: string;
  role: string;
  bio: string;
  email: string;
  githubHandle?: string;
  githubUrl?: string;
  focusTags: readonly string[];
  contributions: readonly string[];
}

const TEAM_MEMBERS: readonly TeamMember[] = [
  {
    id: "ngo-hoang-minh",
    name: "Ngô Hoàng Minh",
    initials: "NM",
    role: "Đồng phát triển · Hệ thống AI, Backend & Giao diện sản phẩm",
    bio: "Sinh viên Trường ĐH Khoa học Tự nhiên, ĐHQG-HCM (HCMUS). Phụ trách kiến trúc tổng thể, các luồng AI phân tích tài liệu và trải nghiệm giao diện người dùng.",
    email: "24120381@student.hcmus.edu.vn",
    focusTags: [
      "Document AI & OCR",
      "Fraud Rules",
      "Stock & Venture",
      "Chatbot Core",
      "Frontend UI",
    ],
    contributions: [
      "Xây dựng pipeline OCR/trích xuất tài liệu (LLM & local) cùng bộ quy tắc rủi ro cho hợp đồng đầu tư, lao động, thuê nhà và xác minh pháp nhân.",
      "Phát triển Equity Intelligence (thu thập & làm mới snapshot VN50, chấm điểm cơ bản, định lượng, AI memo) và Student Venture Advisor (huấn luyện phân loại, intake wizard, mô phỏng).",
      "Xây dựng lõi Trợ lý AI Chatbot (LangChain routing, ngữ cảnh báo cáo, popup nổi và trang /chatbot).",
      "Thiết lập xác thực tài khoản, API lịch sử trên Firebase/Firestore và kiểm thử tự động CI.",
      "Thiết kế và phát triển Landing Page, hệ thống workspace và các luồng tương tác chính trên React/TypeScript.",
    ],
  },
  {
    id: "gia-hien",
    name: "Gia Hiển",
    initials: "GH",
    role: "Đồng phát triển · Định lượng tài chính, Dòng tiền & Thẩm định BĐS",
    bio: "Đồng xây dựng ScamShield, tập trung vào mô hình định lượng tài chính, động cơ dòng tiền cá nhân và đối chiếu nguồn dữ liệu bất động sản — thị trường.",
    email: "hiengiahien217@gmail.com",
    githubHandle: "@GiaHien2206",
    githubUrl: "https://github.com/GiaHien2206",
    focusTags: [
      "Cashflow Engine",
      "Gold Quant",
      "Real Estate Verification",
      "Market UI",
      "Workspace UX",
    ],
    contributions: [
      "Xây dựng bộ tính Dòng tiền cá nhân & Stress Test chuẩn xác bằng Decimal, data contract và đồng bộ an toàn trên Firebase.",
      "Phát triển Gold Intelligence: chuẩn hóa giá mua–bán, đo rủi ro sau spread, dự báo GARCH, mô phỏng Monte Carlo, stress test lịch sử và walk-forward backtest.",
      "Xây dựng luồng tìm kiếm & đối chiếu nguồn quy hoạch chính thức từ PDF cho Real Estate Intelligence, kết nối quy tắc rủi ro.",
      "Phát triển giao diện phân tích thị trường Cổ phiếu (/stock), Vàng (/gold), biểu đồ lịch sử giá và giải thích chỉ số.",
      "Tham gia hoàn thiện Dashboard, Workspace Shell, Cashflow Modal, Chatbot Widget và đồng bộ giao diện xác thực.",
    ],
  },
];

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

export function AboutPage({ session, onNavigate, onOpenAuth }: AboutPageProps) {
  return (
    <main id="main-content" className="public-page">
      {/* Compact Deep Ocean Hero */}
      <section className="subpage-hero subpage-hero-compact" aria-labelledby="about-heading">
        <div className="hero-contours" aria-hidden="true">
          <span className="hero-contour hero-contour-1" />
          <span className="hero-contour hero-contour-2" />
        </div>

        <div className="container subpage-hero-inner">
          <div className="subpage-hero-copy hero-enter-copy">
            <p className="hero-eyebrow">ABOUT · SUPERAGENT — MOMO TECHDAY</p>
            <h1 id="about-heading" className="subpage-hero-title">
              Hai người xây dựng ScamShield.
            </h1>
            <p className="subpage-hero-lead">
              ScamShield là sản phẩm được tụi mình cùng phát triển với mục tiêu
              kết hợp AI đọc tài liệu, phân tích định lượng và dòng tiền cá nhân
              để hỗ trợ người dùng Việt Nam kiểm tra rủi ro trước khi xuống
              tiền.
            </p>
          </div>
        </div>
      </section>

      {/* Team Section */}
      <section className="section-block pub-section-light" aria-labelledby="about-team-heading">
        <div className="container">
          <header className="section-intro">
            <p className="section-eyebrow">Đội ngũ phát triển</p>
            <h2 id="about-team-heading" className="section-title">
              Phân chia công việc trong dự án.
            </h2>
          </header>

          <div className="about-team-grid">
            {TEAM_MEMBERS.map((member) => (
              <article key={member.id} className="about-member-card">
                <div className="about-member-top">
                  <span className="about-avatar" aria-hidden="true">
                    {member.initials}
                  </span>
                  <div>
                    <h3 className="about-member-name">{member.name}</h3>
                    <p className="about-member-role">{member.role}</p>
                  </div>
                </div>

                <p className="about-member-bio">{member.bio}</p>

                <ul className="about-member-tags" aria-label={`Mảng phụ trách của ${member.name}`}>
                  {member.focusTags.map((tag) => (
                    <li key={tag} className="about-member-tag">
                      {tag}
                    </li>
                  ))}
                </ul>

                <div className="about-work-block">
                  <span className="about-work-label">Công việc chính</span>
                  <ul className="about-work-list">
                    {member.contributions.map((item) => (
                      <li key={item}>{item}</li>
                    ))}
                  </ul>
                </div>

                <div className="about-member-links">
                  <a
                    href={`mailto:${member.email}`}
                    className="about-meta-link"
                  >
                    <EnvelopeSimple size={16} weight="duotone" aria-hidden="true" />
                    <span>{member.email}</span>
                  </a>
                  {member.githubUrl && member.githubHandle && (
                    <a
                      href={member.githubUrl}
                      target="_blank"
                      rel="noreferrer"
                      className="about-meta-link"
                    >
                      <GithubLogo size={16} weight="duotone" aria-hidden="true" />
                      <span>{member.githubHandle}</span>
                    </a>
                  )}
                </div>
              </article>
            ))}
          </div>

          <div className="about-note-band">
            <div className="about-note-copy">
              <strong>Muốn tìm hiểu sâu hơn về sản phẩm và kiến trúc kỹ thuật?</strong>
              <p>
                Xem tổng quan 5 phân hệ, cách tách AI khỏi tính toán định lượng
                và phạm vi hoạt động của ScamShield tại trang Giới thiệu hoặc mã
                nguồn trên GitHub.
              </p>
            </div>
            <div className="about-note-actions">
              <a
                href="/introduction"
                className="btn btn-primary btn-sm"
                onClick={(e) => handleSpaClick(e, "/introduction", onNavigate)}
              >
                <span>Xem trang Giới thiệu</span>
                <ArrowRight size={15} weight="bold" aria-hidden="true" />
              </a>
              {session ? (
                <a
                  href="/dashboard"
                  className="btn btn-secondary btn-sm"
                  onClick={(e) => handleSpaClick(e, "/dashboard", onNavigate)}
                >
                  <span>Vào Dashboard</span>
                </a>
              ) : (
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={() => onOpenAuth("login")}
                >
                  Đăng nhập
                </button>
              )}
              <a
                href="https://github.com/SuperAgent-MoMoTechDay/ScamShield"
                target="_blank"
                rel="noreferrer"
                className="btn btn-secondary btn-sm"
              >
                <GithubLogo size={16} weight="bold" aria-hidden="true" />
                <span>GitHub</span>
                <ArrowUpRight size={14} weight="bold" aria-hidden="true" />
              </a>
            </div>
          </div>
        </div>
      </section>
    </main>
  );
}
