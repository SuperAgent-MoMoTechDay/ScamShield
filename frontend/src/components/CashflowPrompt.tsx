import {
  ArrowRight,
  CheckCircle,
  Info,
  Wallet,
  X,
} from "@phosphor-icons/react";
import { WorkspaceDialog } from "./workspace/WorkspaceDialog";
import "../styles/workspace-tokens.css";
import "../styles/workspace-components.css";
import "../styles/workspace-cashflow.css";

interface CashflowOnboardingModalProps {
  open: boolean;
  userName: string;
  onSetupNow: () => void;
  onDismiss: () => void;
}

interface CashflowCornerNudgeProps {
  open: boolean;
  featurePath: string;
  hasChatbotWidget: boolean;
  hasBottomToast: boolean;
  onSetupNow: () => void;
  onDismiss: () => void;
}

interface FeatureNudgeCopy {
  title: string;
  description: string;
}

const FEATURE_NUDGE_COPY: Record<string, FeatureNudgeCopy> = {
  "/fraud-detection": {
    title: "Thêm dòng tiền cá nhân",
    description:
      "Thiết lập dòng tiền để đối chiếu giá trị hợp đồng với quỹ dự phòng và nhận tư vấn tối ưu nhất.",
  },
  "/real-estate": {
    title: "Thêm dòng tiền cá nhân",
    description:
      "Thiết lập dòng tiền để đánh giá khoản đặt cọc BĐS so với thanh khoản và nhận tư vấn tối ưu nhất.",
  },
  "/venture-advisor": {
    title: "Thêm dòng tiền cá nhân",
    description:
      "Thiết lập dòng tiền để mô phỏng kế hoạch vốn khởi nghiệp sát thực tế và nhận tư vấn tối ưu nhất.",
  },
  "/stock": {
    title: "Thêm dòng tiền cá nhân",
    description:
      "Thiết lập dòng tiền để đánh giá mức độ phù hợp cổ phiếu và nhận tư vấn phân bổ vốn tối ưu nhất.",
  },
  "/gold": {
    title: "Thêm dòng tiền cá nhân",
    description:
      "Thiết lập dòng tiền để nhận gợi ý tỷ trọng mua vàng an toàn và tư vấn tối ưu nhất.",
  },
  "/chatbot": {
    title: "Thêm dòng tiền cá nhân",
    description:
      "Thiết lập dòng tiền để Trợ lý AI hiểu rõ khả năng tài chính và tư vấn tối ưu nhất cho bạn.",
  },
};

const DEFAULT_NUDGE_COPY: FeatureNudgeCopy = {
  title: "Thêm dòng tiền cá nhân",
  description:
    "Thiết lập dòng tiền để nhận được đánh giá và tư vấn tối ưu nhất cho tình hình tài chính của bạn.",
};

const ONBOARDING_BENEFITS = [
  "Tính tự động quỹ dự phòng 6 tháng, tiền dư hàng tháng và hạn mức đầu tư an toàn.",
  "Đối chiếu trực tiếp năng lực tài chính khi kiểm tra hợp đồng, BĐS, khởi nghiệp, cổ phiếu và vàng.",
  "Giúp Trợ lý AI đưa ra lời khuyên sát với thu nhập và thanh khoản thực tế của bạn.",
];

export function CashflowOnboardingModal({
  open,
  userName,
  onSetupNow,
  onDismiss,
}: CashflowOnboardingModalProps) {
  return (
    <WorkspaceDialog
      open={open}
      onClose={onDismiss}
      labelledBy="cf-onboarding-title"
      withThemeRoot
      panelClassName="wcf-onboard-dialog"
    >
      <div className="wcf-onboard-head">
        <div className="wcf-onboard-title-group">
          <span className="wcf-onboard-icon" aria-hidden="true">
            <Wallet size={20} weight="duotone" />
          </span>
          <div>
            <p className="wcf-onboard-eyebrow">Thiết lập tài khoản mới</p>
            <h2 id="cf-onboarding-title" className="wcf-onboard-title">
              Thiết lập dòng tiền cá nhân
            </h2>
          </div>
        </div>
        <button
          type="button"
          className="ws-btn-icon"
          aria-label="Đóng thông báo thiết lập dòng tiền"
          onClick={onDismiss}
        >
          <X size={18} weight="bold" aria-hidden="true" />
        </button>
      </div>

      <div className="wcf-onboard-body">
        <p className="wcf-onboard-lead">
          Chào mừng <strong>{userName}</strong>! Chỉ mất khoảng 1 phút để nhập 6 chỉ số
          tài chính cơ bản giúp ScamShield cá nhân hóa kết quả phân tích và tư vấn tối ưu nhất cho bạn.
        </p>

        <ul className="wcf-onboard-list">
          {ONBOARDING_BENEFITS.map((benefit) => (
            <li key={benefit} className="wcf-onboard-item">
              <CheckCircle size={17} weight="fill" aria-hidden="true" />
              <span>{benefit}</span>
            </li>
          ))}
        </ul>

        <div className="wcf-onboard-hint">
          <Info size={16} weight="fill" aria-hidden="true" />
          <span>
            Bạn có thể xem hoặc cập nhật lại bất kỳ lúc nào tại mục{" "}
            <strong>Thiết lập dòng tiền / Hồ sơ của tôi</strong> ở góc dưới thanh điều hướng
            hoặc khối <strong>Dòng tiền cá nhân</strong> trên Tổng quan.
          </span>
        </div>
      </div>

      <div className="wcf-onboard-foot">
        <button
          type="button"
          className="ws-btn ws-btn-secondary"
          onClick={onDismiss}
        >
          Để sau
        </button>
        <button
          type="button"
          className="ws-btn ws-btn-primary"
          onClick={onSetupNow}
        >
          <Wallet size={17} weight="regular" aria-hidden="true" />
          <span>Thiết lập dòng tiền ngay</span>
        </button>
      </div>
    </WorkspaceDialog>
  );
}

export function CashflowCornerNudge({
  open,
  featurePath,
  hasChatbotWidget,
  hasBottomToast,
  onSetupNow,
  onDismiss,
}: CashflowCornerNudgeProps) {
  if (!open) return null;

  const copy = FEATURE_NUDGE_COPY[featurePath] ?? DEFAULT_NUDGE_COPY;
  const positionClass = hasChatbotWidget
    ? "is-above-chatbot"
    : hasBottomToast
      ? "is-above-toast"
      : "";

  return (
    <aside
      className={`wcf-corner-nudge ${positionClass}`.trim()}
      aria-label="Gợi ý thiết lập dòng tiền cá nhân"
    >
      <div className="wcf-corner-nudge-head">
        <div className="wcf-corner-nudge-title-wrap">
          <span className="wcf-corner-nudge-icon" aria-hidden="true">
            <Wallet size={16} weight="duotone" />
          </span>
          <strong className="wcf-corner-nudge-title">{copy.title}</strong>
        </div>
        <button
          type="button"
          className="ws-btn-icon wcf-corner-nudge-close"
          aria-label="Đóng thông báo thiết lập dòng tiền"
          onClick={onDismiss}
        >
          <X size={15} weight="bold" aria-hidden="true" />
        </button>
      </div>

      <p className="wcf-corner-nudge-desc">{copy.description}</p>

      <div className="wcf-corner-nudge-actions">
        <button
          type="button"
          className="ws-btn ws-btn-primary ws-btn-sm"
          onClick={onSetupNow}
        >
          <span>Thiết lập ngay</span>
          <ArrowRight size={14} weight="bold" aria-hidden="true" />
        </button>
        <button
          type="button"
          className="ws-btn ws-btn-ghost ws-btn-sm"
          onClick={onDismiss}
        >
          Để sau
        </button>
      </div>
    </aside>
  );
}
