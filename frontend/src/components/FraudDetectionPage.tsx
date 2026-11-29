import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ChangeEvent,
  type DragEvent,
  type FormEvent,
} from "react";
import {
  ArrowDown,
  ArrowSquareOut,
  ArrowUp,
  Briefcase,
  Buildings,
  CaretDown,
  CaretUp,
  CheckCircle,
  CheckSquare,
  CloudArrowUp,
  CurrencyCircleDollar,
  FileDoc,
  FileImage,
  FileMagnifyingGlass,
  FilePdf,
  FileText,
  HouseLine,
  Info,
  ListChecks,
  PaperPlaneTilt,
  Printer,
  Scales,
  ShieldCheck,
  ShieldWarning,
  SlidersHorizontal,
  Sparkle,
  Square,
  Trash,
  Wallet,
  WarningCircle,
  WarningOctagon,
  X,
} from "@phosphor-icons/react";
import {
  AuthApiError,
  refreshAuthSession,
  type AuthSession,
} from "../api/auth";
import {
  FraudApiError,
  MAX_FRAUD_BYTES,
  MAX_FRAUD_FILES,
  MAX_FRAUD_PAGES,
  MAX_FRAUD_TEXT_LENGTH,
  analyzeFraudContractFiles,
  analyzeFraudContractText,
  buildFraudConversationTitle,
  createFraudConversation,
  evaluateFraudDocument,
  getFraudAnalysis,
  isSupportedFraudFile,
  listFraudConversations,
  listFraudMessages,
  type FraudAnalysis,
  type FraudCompanyVerification,
  type FraudContractType,
  type FraudConversation,
  type FraudDocumentType,
  type FraudReport,
} from "../api/fraud";
import { formatVnd } from "../data/content";
import { computeCashflowSummary } from "../utils/cashflow";
import type { AuthMode } from "./AuthView";
import { FraudConversationPanel } from "./FraudConversationPanel";
import { FraudHistoryDrawer } from "./FraudHistoryDrawer";
import type { HistorySyncState } from "./RealEstateConversationPanel";
import { WorkspaceShell } from "./WorkspaceShell";
import "./RealEstatePage.css";
import "./FraudDetectionPage.css";

interface FraudDetectionPageProps {
  session: AuthSession | null;
  onNavigate: (path: string) => void;
  onOpenAuth: (mode?: AuthMode) => void;
  onOpenCashflow: () => void;
  onSessionUpdate: (nextSession: AuthSession, notice?: string) => void;
  onLogout: () => void;
}

type InputMode = "file" | "text";

interface QueuedFile {
  id: string;
  file: File;
  previewUrl: string | null;
}

interface ContractTypeMeta {
  id: FraudContractType;
  label: string;
  shortLabel: string;
  description: string;
  highlights: string[];
  icon: typeof CurrencyCircleDollar;
}

const CONTRACT_TYPES: ContractTypeMeta[] = [
  {
    id: "investment_contract",
    label: "Hợp đồng đầu tư / góp vốn",
    shortLabel: "HĐ đầu tư",
    description: "Góp vốn, cam kết lãi suất & bảo toàn gốc",
    highlights: [
      "Lãi suất cam kết vượt ngưỡng hợp lý hoặc trả lãi cố định không rõ nguồn thu",
      "Chuyển tiền góp vốn vào tài khoản cá nhân khác với bên ký hợp đồng",
      "Điều khoản phạt rút vốn sớm nặng, thiếu tài sản đảm bảo hoặc thời hạn hoàn gốc",
    ],
    icon: CurrencyCircleDollar,
  },
  {
    id: "employment_contract",
    label: "Hợp đồng lao động / thử việc",
    shortLabel: "HĐ lao động",
    description: "Thử việc, thu phí nhận việc & giữ giấy tờ",
    highlights: [
      "Yêu cầu đóng tiền đồng phục, mở tài khoản hoặc phí nhận việc trước khi làm",
      "Điều khoản giữ bản gốc CCCD, bằng cấp hoặc lương thử việc thấp hơn quy định",
      "Phạt bồi hoàn đào tạo bất hợp lý hoặc thông tin doanh nghiệp không rõ ràng",
    ],
    icon: Briefcase,
  },
  {
    id: "rental_contract",
    label: "Hợp đồng thuê nhà / phòng trọ",
    shortLabel: "HĐ thuê nhà",
    description: "Tiền cọc, giá điện nước & điều kiện hoàn cọc",
    highlights: [
      "Tiền đặt cọc quá cao hoặc không ghi rõ điều kiện hoàn trả khi hết hạn",
      "Chủ nhà thiếu giấy tờ sở hữu hoặc yêu cầu chuyển tiền cho bên thứ ba",
      "Giá điện nước vượt khung quy định và điều khoản lấy lại phòng đơn phương",
    ],
    icon: HouseLine,
  },
];

const DOC_TYPE_LABELS: Record<FraudDocumentType, string> = {
  investment_contract: "Hợp đồng đầu tư / góp vốn",
  employment_contract: "Hợp đồng lao động / thử việc",
  rental_contract: "Hợp đồng thuê nhà / phòng trọ",
  real_estate: "Hồ sơ bất động sản",
};

const VERDICT_META: Record<
  string,
  {
    tone: "safe" | "medium" | "high" | "critical";
    badge: string;
    headline: string;
    summary: string;
  }
> = {
  SAFE: {
    tone: "safe",
    badge: "Mức rủi ro thấp",
    headline: "Chưa ghi nhận dấu hiệu gian lận trọng yếu trong tài liệu",
    summary:
      "Các quy tắc kiểm tra không phát hiện dấu hiệu lừa đảo nghiêm trọng. Tuy vậy, vẫn nên đối chiếu bản gốc và thông tin pháp nhân trước khi ký.",
  },
  MEDIUM: {
    tone: "medium",
    badge: "Cần xác minh bổ sung",
    headline: "Có một số điều khoản thiếu minh bạch hoặc cần kiểm chứng",
    summary:
      "Tài liệu còn điều khoản bất lợi hoặc thiếu dữ kiện pháp lý quan trọng. Nên hoàn tất checklist xác minh trước khi chuyển tiền hoặc ký tên.",
  },
  HIGH: {
    tone: "high",
    badge: "Rủi ro cao",
    headline: "Phát hiện nhiều dấu hiệu bất thường, cần thận trọng trước khi ký",
    summary:
      "Hợp đồng kích hoạt các quy tắc rủi ro cao. Không nên đặt cọc hay chuyển khoản trước khi kiểm chứng độc lập bên đối tác và sửa điều khoản.",
  },
  CRITICAL: {
    tone: "critical",
    badge: "Rủi ro nghiêm trọng",
    headline: "Cảnh báo mạnh: xuất hiện dấu hiệu lừa đảo hoặc vi phạm pháp luật",
    summary:
      "Phát hiện quy tắc nghiêm trọng hoặc cảnh báo pháp nhân có dấu hiệu lừa đảo. Khuyến nghị dừng giao dịch ngay và không chuyển tiền.",
  },
};

const SEVERITY_META: Record<
  string,
  { label: string; tone: "low" | "medium" | "high" | "critical"; rank: number }
> = {
  critical: { label: "Nghiêm trọng", tone: "critical", rank: 0 },
  high: { label: "Rủi ro cao", tone: "high", rank: 1 },
  medium: { label: "Cần lưu ý", tone: "medium", rank: 2 },
  low: { label: "Thấp", tone: "low", rank: 3 },
};

const COMPANY_EXISTS_META: Record<
  string,
  { label: string; tone: "safe" | "warn" | "high" | "neutral" }
> = {
  active: { label: "Đang hoạt động", tone: "safe" },
  inactive: { label: "Ngừng hoạt động / giải thể", tone: "high" },
  not_found: { label: "Không tìm thấy hồ sơ", tone: "high" },
  mismatch: { label: "MST không khớp tên công ty", tone: "high" },
  unknown: { label: "Chưa đủ dữ liệu xác minh", tone: "neutral" },
};

const SCAM_ALERT_META: Record<
  string,
  { label: string; tone: "safe" | "warn" | "high" }
> = {
  none: { label: "Chưa ghi nhận cảnh báo", tone: "safe" },
  warning: { label: "Có phản ánh / cảnh báo", tone: "warn" },
  high: { label: "Cảnh báo lừa đảo nghiêm trọng", tone: "high" },
};

const MISSING_FIELD_LABELS: Record<string, string> = {
  "contract.contract_type": "Loại hợp đồng",
  "contract.signed_date": "Ngày ký hợp đồng",
  "contract.maturity_date": "Ngày đáo hạn",
  "contract.start_date": "Ngày bắt đầu hiệu lực",
  "contract.end_date": "Ngày kết thúc",
  "contract.probation_days": "Số ngày thử việc",
  "contract.duration_months": "Thời hạn thuê (tháng)",
  "parties.investor_name": "Tên nhà đầu tư",
  "parties.counterparty_name": "Tên bên nhận vốn / đối tác",
  "parties.counterparty_tax_id": "Mã số thuế đối tác",
  "parties.payment_recipient_name": "Người nhận tiền thanh toán",
  "parties.employer_name": "Tên doanh nghiệp tuyển dụng",
  "parties.employer_tax_id": "Mã số thuế doanh nghiệp",
  "parties.employee_name": "Tên người lao động",
  "parties.job_title": "Vị trí công việc",
  "parties.work_location": "Địa điểm làm việc",
  "investment.amount_vnd": "Số tiền đầu tư",
  "investment.purpose": "Mục đích sử dụng vốn",
  "investment.investment_asset": "Tài sản đầu tư",
  "investment.duration": "Kỳ hạn đầu tư",
  "returns.return_type": "Cơ chế chia lợi nhuận",
  "returns.annual_return_rate": "Tỷ suất lợi nhuận/năm",
  "returns.guaranteed_return": "Cam kết lợi nhuận",
  "returns.payout_schedule": "Lịch trả lợi nhuận",
  "compensation.base_salary_vnd": "Mức lương cơ bản",
  "compensation.probation_salary_pct": "Tỷ lệ lương thử việc",
  "compensation.payment_schedule": "Kỳ trả lương",
  "compensation.kpi_or_commission_terms": "Điều kiện KPI / hoa hồng",
  "compensation.upfront_fee_vnd": "Khoản phí thu trước",
  "compensation.upfront_fee_purpose": "Mục đích khoản phí thu trước",
  "parties_and_property.landlord_name": "Tên chủ nhà",
  "parties_and_property.tenant_name": "Tên người thuê",
  "parties_and_property.payment_recipient_name": "Người nhận tiền thuê",
  "parties_and_property.property_address": "Địa chỉ tài sản thuê",
  "parties_and_property.room_or_unit_code": "Mã phòng / căn hộ",
  "parties_and_property.area_m2": "Diện tích (m²)",
  "parties_and_property.landlord_ownership_proof": "Giấy tờ chứng minh quyền sở hữu",
  "financials.monthly_rent_vnd": "Tiền thuê hàng tháng",
  "financials.deposit_vnd": "Tiền đặt cọc",
  "financials.payment_cycle_months": "Kỳ đóng tiền",
  "financials.electricity_rate_vnd_per_kwh": "Đơn giá điện (VNĐ/kWh)",
  "financials.water_rate_vnd": "Đơn giá nước",
  "financials.water_pricing_unit": "Cách tính tiền nước",
  "financials.other_service_fees": "Các phí dịch vụ khác",
  "financials.rent_increase_terms": "Điều khoản tăng giá thuê",
  "risk_terms.principal_guaranteed": "Cam kết bảo toàn gốc",
  "risk_terms.capital_return_conditions": "Điều kiện hoàn vốn",
  "risk_terms.early_withdrawal_conditions": "Điều kiện rút vốn sớm",
  "risk_terms.collateral": "Tài sản đảm bảo",
  "risk_terms.loss_sharing_terms": "Điều khoản chia sẻ thua lỗ",
  "risk_terms.penalties": "Điều khoản phạt vi phạm",
  "risk_terms.retains_original_documents": "Điều khoản giữ giấy tờ bản gốc",
  "risk_terms.training_repayment_clause": "Cam kết bồi hoàn đào tạo",
  "risk_terms.early_termination_penalty": "Phạt chấm dứt trước hạn",
  "risk_terms.notice_period_days": "Thời hạn báo trước",
  "risk_terms.non_compete_terms": "Điều khoản không cạnh tranh",
  "risk_terms.deposit_return_conditions": "Điều kiện hoàn cọc",
  "risk_terms.unilateral_eviction_terms": "Điều khoản đơn phương chấm dứt thuê",
  "risk_terms.repair_responsibility": "Trách nhiệm sửa chữa",
  "risk_terms.sublease_allowed": "Quyền cho thuê lại",
};

const SAMPLE_CONTRACT_TEXTS: Record<FraudContractType, string> = {
  investment_contract: `HỢP ĐỒNG HỢP TÁC ĐẦU TƯ & GÓP VỐN
Ngày ký: 20/11/2026
Bên A (Nhà đầu tư): Nguyễn Minh An
Bên B (Bên nhận vốn): Công ty TNHH Đầu tư Siêu Lợi Toàn Cầu (MST: 0109999999)
Tài khoản nhận tiền góp vốn: Chủ tài khoản cá nhân Trần Văn X (Ngân hàng TMCP ABC).

Điều 1. Giá trị góp vốn và kỳ hạn
- Số tiền góp vốn: 200.000.000 VNĐ (Hai trăm triệu đồng).
- Kỳ hạn hợp tác: 12 tháng. Mục đích: Kinh doanh sàn thương mại & tài sản số.

Điều 2. Cam kết lợi nhuận & hoàn vốn
- Bên B cam kết mức lợi nhuận cố định 48%/năm, chi trả đều vào ngày 05 hàng tháng.
- Bên B bảo đảm hoàn trả 100% vốn gốc trong mọi trường hợp, không có tài sản đảm bảo thế chấp.
- Nếu Bên A rút vốn trước hạn sẽ bị khấu trừ 40% tổng số tiền đã góp và không được nhận lãi tích lũy.`,
  employment_contract: `HỢP ĐỒNG THỬ VIỆC & CỘNG TÁC VIÊN
Ngày ký: 20/11/2026 | Ngày bắt đầu: 01/12/2026
Bên sử dụng lao động: Công ty TNHH Tuyển dụng Nhanh 247 (MST: 0108888888)
Người lao động: Lê Thị Bình | Vị trí: Nhân viên tư vấn & CTV bán hàng | Địa điểm: Hà Nội

Điều 1. Thời gian thử việc và thu nhập
- Thời gian thử việc: 90 ngày. Lương cơ bản: 8.000.000 VNĐ/tháng; hưởng 70% lương cơ bản trong thời gian thử việc.
- Trước khi nhận việc, người lao động phải nộp 2.000.000 VNĐ tiền phí đồng phục, thẻ nhân viên và mở tài khoản nội bộ.

Điều 2. Ràng buộc & giấy tờ
- Công ty giữ bản gốc CCCD và bằng tốt nghiệp của người lao động trong suốt 12 tháng làm việc đầu tiên để đảm bảo trách nhiệm.
- Nếu người lao động tự ý nghỉ việc trước 12 tháng phải bồi thường 15.000.000 VNĐ chi phí đào tạo và không được trả lương tháng cuối.`,
  rental_contract: `HỢP ĐỒNG THUÊ PHÒNG TRỌ
Ngày ký: 20/11/2026 | Thời hạn: 12 tháng (01/12/2026 - 01/12/2027)
Bên cho thuê: Nguyễn Văn Cường (chưa cung cấp giấy chứng nhận quyền sở hữu nhà)
Bên thuê: Phạm Văn Dũng
Địa chỉ: Phòng P302, Ngõ 68 Cầu Giấy, Hà Nội. Diện tích: 20 m².

Điều 1. Giá thuê, tiền cọc và thanh toán
- Giá thuê: 3.500.000 VNĐ/tháng, thanh toán 1 tháng/lần vào tài khoản của ông Lê Văn Khác.
- Tiền đặt cọc: 14.000.000 VNĐ (tương đương 4 tháng tiền thuê). Không quy định điều kiện hoàn cọc khi hết hạn.
- Tiền điện: 5.500 VNĐ/kWh; Tiền nước: 150.000 VNĐ/người/tháng.

Điều 2. Chấm dứt hợp đồng
- Chủ nhà có quyền đơn phương chấm dứt hợp đồng và thu hồi phòng bất cứ lúc nào chỉ cần báo trước 3 ngày mà không cần bồi thường.
- Nếu bên thuê trả phòng sớm sẽ mất toàn bộ tiền cọc và phạt thêm 2 tháng tiền thuê.`,
};

interface ReevalFieldDef {
  path: string;
  label: string;
  kind: "text" | "number" | "boolean";
  placeholder?: string;
}

const REEVAL_FIELDS_BY_TYPE: Record<FraudDocumentType, ReevalFieldDef[]> = {
  investment_contract: [
    { path: "parties.counterparty_name", label: "Bên nhận vốn / đối tác", kind: "text", placeholder: "Tên công ty hoặc cá nhân" },
    { path: "parties.counterparty_tax_id", label: "Mã số thuế đối tác", kind: "text", placeholder: "Ví dụ: 0101234567" },
    { path: "parties.payment_recipient_name", label: "Người nhận tiền thanh toán", kind: "text", placeholder: "Tên chủ tài khoản nhận tiền" },
    { path: "investment.amount_vnd", label: "Số tiền góp vốn (VNĐ)", kind: "number", placeholder: "Ví dụ: 200000000" },
    { path: "returns.annual_return_rate", label: "Lợi nhuận cam kết (%/năm)", kind: "number", placeholder: "Ví dụ: 18" },
    { path: "risk_terms.principal_guaranteed", label: "Cam kết bảo toàn gốc", kind: "boolean" },
  ],
  employment_contract: [
    { path: "parties.employer_name", label: "Tên doanh nghiệp tuyển dụng", kind: "text", placeholder: "Tên công ty" },
    { path: "parties.employer_tax_id", label: "Mã số thuế doanh nghiệp", kind: "text", placeholder: "Ví dụ: 0101234567" },
    { path: "compensation.base_salary_vnd", label: "Lương cơ bản (VNĐ/tháng)", kind: "number", placeholder: "Ví dụ: 10000000" },
    { path: "compensation.upfront_fee_vnd", label: "Khoản phí thu trước (VNĐ)", kind: "number", placeholder: "0 nếu không có" },
    { path: "contract.probation_days", label: "Số ngày thử việc", kind: "number", placeholder: "Ví dụ: 60" },
    { path: "risk_terms.retains_original_documents", label: "Giữ bản gốc giấy tờ", kind: "boolean" },
  ],
  rental_contract: [
    { path: "parties_and_property.landlord_name", label: "Tên chủ nhà", kind: "text", placeholder: "Họ tên bên cho thuê" },
    { path: "parties_and_property.payment_recipient_name", label: "Người nhận tiền thuê", kind: "text", placeholder: "Tên chủ tài khoản nhận tiền" },
    { path: "financials.monthly_rent_vnd", label: "Tiền thuê hàng tháng (VNĐ)", kind: "number", placeholder: "Ví dụ: 4500000" },
    { path: "financials.deposit_vnd", label: "Tiền đặt cọc (VNĐ)", kind: "number", placeholder: "Ví dụ: 4500000" },
    { path: "financials.electricity_rate_vnd_per_kwh", label: "Đơn giá điện (VNĐ/kWh)", kind: "number", placeholder: "Ví dụ: 3500" },
    { path: "parties_and_property.landlord_ownership_proof", label: "Giấy tờ chứng minh sở hữu", kind: "text", placeholder: "Sổ hồng, hợp đồng ủy quyền..." },
  ],
  real_estate: [
    { path: "property_info.address", label: "Địa chỉ tài sản", kind: "text", placeholder: "Địa chỉ bất động sản" },
    { path: "investment_info.asking_price_vnd", label: "Giá chào bán (VNĐ)", kind: "number", placeholder: "Ví dụ: 3500000000" },
    { path: "investment_info.deposit_vnd", label: "Tiền đặt cọc (VNĐ)", kind: "number", placeholder: "Ví dụ: 200000000" },
  ],
};

function readNestedValue(obj: Record<string, unknown>, path: string): unknown {
  const parts = path.split(".");
  let cur: unknown = obj;
  for (const part of parts) {
    if (!cur || typeof cur !== "object" || Array.isArray(cur)) return undefined;
    cur = (cur as Record<string, unknown>)[part];
  }
  return cur;
}

function writeNestedValue(
  obj: Record<string, unknown>,
  path: string,
  value: unknown
): Record<string, unknown> {
  const cloned: Record<string, unknown> = JSON.parse(JSON.stringify(obj ?? {}));
  const parts = path.split(".");
  let cur: Record<string, unknown> = cloned;
  for (let i = 0; i < parts.length - 1; i += 1) {
    const key = parts[i];
    const next = cur[key];
    if (!next || typeof next !== "object" || Array.isArray(next)) {
      cur[key] = {};
    }
    cur = cur[key] as Record<string, unknown>;
  }
  cur[parts[parts.length - 1]] = value;
  return cloned;
}

function buildReevalDraft(
  docType: FraudDocumentType,
  doc: Record<string, unknown>
): Record<string, string> {
  const fields = REEVAL_FIELDS_BY_TYPE[docType] ?? [];
  const draft: Record<string, string> = {};
  for (const field of fields) {
    const val = readNestedValue(doc, field.path);
    if (field.kind === "boolean") {
      draft[field.path] = val === true ? "true" : val === false ? "false" : "";
    } else if (val === null || val === undefined) {
      draft[field.path] = "";
    } else {
      draft[field.path] = String(val);
    }
  }
  return draft;
}

const FILE_ANALYSIS_STEPS = [
  "Đọc nội dung hợp đồng từ tệp và ảnh đã tải lên",
  "Trích xuất các điều khoản tài chính và nghĩa vụ pháp lý",
  "Đối chiếu thông tin doanh nghiệp và cảnh báo công khai",
  "Tổng hợp điểm rủi ro và lập danh mục cần xác minh",
];

const TEXT_ANALYSIS_STEPS = [
  "Đọc và phân tách các điều khoản quan trọng trong văn bản",
  "Kiểm tra dấu hiệu bất thường về lãi suất, tiền cọc và điều khoản phạt",
  "Đối chiếu thông tin doanh nghiệp và cảnh báo công khai",
  "Tổng hợp điểm rủi ro và lập danh mục cần xác minh",
];

function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function getFileExtension(filename: string): string {
  const idx = filename.lastIndexOf(".");
  return idx >= 0 ? filename.slice(idx).toLowerCase() : "";
}

function createQueuedFile(file: File): QueuedFile {
  const isImage = file.type.startsWith("image/");
  return {
    id: `${file.name}-${file.size}-${file.lastModified}-${Math.random().toString(36).slice(2, 8)}`,
    file,
    previewUrl: isImage ? URL.createObjectURL(file) : null,
  };
}

function describeHistoryError(err: unknown, fallback: string): string {
  if (err instanceof AuthApiError) {
    if (err.status === 401) {
      return "Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại để xem lịch sử.";
    }
    if (err.status === 403) {
      return "Tài khoản hiện chưa có quyền truy cập lịch sử này. Vui lòng đăng nhập lại hoặc thử lại sau.";
    }
    if (err.status === 404) {
      return "Không tìm thấy phiên kiểm tra hoặc báo cáo đã chọn.";
    }
    if (err.status === 503) {
      return "Hệ thống lưu trữ lịch sử tạm thời gián đoạn. Vui lòng thử lại sau.";
    }
    return err.message || fallback;
  }
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

function mergeById<T extends { id: string }>(prev: T[], incoming: T[]): T[] {
  const seen = new Set(prev.map((item) => item.id));
  const merged = [...prev];
  for (const item of incoming) {
    if (!seen.has(item.id)) {
      seen.add(item.id);
      merged.push(item);
    }
  }
  return merged;
}

function waitWithAbort(ms: number, signal?: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) {
      reject(new DOMException("Aborted", "AbortError"));
      return;
    }
    const timer = window.setTimeout(() => {
      signal?.removeEventListener("abort", onAbort);
      resolve();
    }, ms);
    const onAbort = () => {
      window.clearTimeout(timer);
      reject(new DOMException("Aborted", "AbortError"));
    };
    signal?.addEventListener("abort", onAbort, { once: true });
  });
}

function asRecord(value: unknown): Record<string, unknown> {
  return value && typeof value === "object" && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : {};
}

function asNumber(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function asString(value: unknown): string | null {
  if (typeof value === "string" && value.trim()) return value.trim();
  return null;
}

function asBoolean(value: unknown): boolean | null {
  return typeof value === "boolean" ? value : null;
}

function formatBoolVi(value: boolean | null, yesLabel = "Có", noLabel = "Không"): string | null {
  if (value === null) return null;
  return value ? yesLabel : noLabel;
}

function formatMissingFieldLabel(field: string): string {
  return MISSING_FIELD_LABELS[field] ?? field;
}

function formatReturnType(value: string | null): string | null {
  if (!value) return null;
  const map: Record<string, string> = {
    fixed: "Lãi suất cố định",
    profit_sharing: "Chia sẻ lợi nhuận",
    variable: "Biến động theo kết quả",
    unknown: "Không rõ cơ chế",
  };
  return map[value] ?? value;
}

function formatWaterUnit(value: string | null): string | null {
  if (!value) return null;
  const map: Record<string, string> = {
    per_m3: "VNĐ / m³",
    per_person: "VNĐ / người / tháng",
    fixed_monthly: "VNĐ / tháng (cố định)",
    unknown: "Không rõ đơn vị",
  };
  return map[value] ?? value;
}

interface KvField {
  label: string;
  value: string | null;
  tone?: "alert" | "warn" | "safe";
}

function ExtractedSectionCard({
  title,
  fields,
}: {
  title: string;
  fields: KvField[];
}) {
  return (
    <div className="fd-section-block">
      <h3 className="fd-section-title">{title}</h3>
      <dl className="fd-field-grid">
        {fields.map((field) => (
          <div key={field.label} className="fd-field-cell">
            <dt>{field.label}</dt>
            <dd
              className={
                field.value === null
                  ? "is-missing"
                  : field.tone
                    ? `is-${field.tone}`
                    : ""
              }
            >
              {field.value ?? "Chưa thể hiện"}
            </dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

function buildExtractedSections(
  documentType: FraudDocumentType,
  doc: Record<string, unknown>
): Array<{ title: string; fields: KvField[] }> {
  if (documentType === "investment_contract") {
    const contract = asRecord(doc.contract);
    const parties = asRecord(doc.parties);
    const investment = asRecord(doc.investment);
    const returns = asRecord(doc.returns);
    const riskTerms = asRecord(doc.risk_terms);

    const amount = asNumber(investment.amount_vnd);
    const annualRate = asNumber(returns.annual_return_rate);
    const guaranteedReturn = asBoolean(returns.guaranteed_return);
    const principalGuaranteed = asBoolean(riskTerms.principal_guaranteed);
    const counterparty = asString(parties.counterparty_name);
    const recipient = asString(parties.payment_recipient_name);
    const recipientMismatch =
      Boolean(counterparty && recipient) &&
      counterparty!.toLowerCase() !== recipient!.toLowerCase();

    return [
      {
        title: "Thông tin hợp đồng & các bên",
        fields: [
          { label: "Loại hợp đồng", value: asString(contract.contract_type) },
          { label: "Ngày ký", value: asString(contract.signed_date) },
          { label: "Ngày đáo hạn", value: asString(contract.maturity_date) },
          { label: "Nhà đầu tư", value: asString(parties.investor_name) },
          { label: "Bên nhận vốn / Đối tác", value: counterparty },
          { label: "Mã số thuế đối tác", value: asString(parties.counterparty_tax_id) },
          {
            label: "Người nhận tiền",
            value: recipient,
            tone: recipientMismatch ? "alert" : undefined,
          },
        ],
      },
      {
        title: "Quy mô vốn & cam kết lợi nhuận",
        fields: [
          {
            label: "Số tiền đầu tư",
            value: amount !== null ? formatVnd(amount) : null,
          },
          { label: "Kỳ hạn đầu tư", value: asString(investment.duration) },
          { label: "Mục đích sử dụng vốn", value: asString(investment.purpose) },
          { label: "Tài sản đầu tư", value: asString(investment.investment_asset) },
          {
            label: "Cơ chế lợi nhuận",
            value: formatReturnType(asString(returns.return_type)),
          },
          {
            label: "Tỷ suất lợi nhuận / năm",
            value:
              annualRate !== null
                ? `${annualRate.toFixed(1).replace(".", ",")}% / năm`
                : null,
            tone:
              annualRate !== null && annualRate >= 24
                ? "alert"
                : annualRate !== null && annualRate >= 15
                  ? "warn"
                  : undefined,
          },
          {
            label: "Cam kết chắc chắn sinh lời",
            value: formatBoolVi(guaranteedReturn, "Có cam kết", "Không cam kết"),
            tone: guaranteedReturn === true ? "alert" : undefined,
          },
          { label: "Lịch chi trả", value: asString(returns.payout_schedule) },
        ],
      },
      {
        title: "Điều khoản bảo toàn vốn & ràng buộc rủi ro",
        fields: [
          {
            label: "Cam kết bảo toàn gốc",
            value: formatBoolVi(principalGuaranteed, "Có bảo toàn gốc", "Không bảo toàn"),
            tone:
              principalGuaranteed === true && !asString(riskTerms.collateral)
                ? "alert"
                : undefined,
          },
          {
            label: "Tài sản đảm bảo",
            value: asString(riskTerms.collateral),
            tone: (() => {
              const col = asString(riskTerms.collateral);
              if (!col || /^(không|chưa|none|no\b)/i.test(col)) return "warn";
              return "safe";
            })(),
          },
          {
            label: "Điều kiện hoàn vốn",
            value: asString(riskTerms.capital_return_conditions),
          },
          {
            label: "Điều kiện rút vốn sớm",
            value: asString(riskTerms.early_withdrawal_conditions),
          },
          {
            label: "Chia sẻ thua lỗ",
            value: asString(riskTerms.loss_sharing_terms),
          },
          {
            label: "Điều khoản phạt vi phạm",
            value: asString(riskTerms.penalties),
          },
        ],
      },
    ];
  }

  if (documentType === "employment_contract") {
    const contract = asRecord(doc.contract);
    const parties = asRecord(doc.parties);
    const comp = asRecord(doc.compensation);
    const riskTerms = asRecord(doc.risk_terms);

    const probationDays = asNumber(contract.probation_days);
    const baseSalary = asNumber(comp.base_salary_vnd);
    const probationPct = asNumber(comp.probation_salary_pct);
    const upfrontFee = asNumber(comp.upfront_fee_vnd);
    const retainsDocs = asBoolean(riskTerms.retains_original_documents);
    const noticeDays = asNumber(riskTerms.notice_period_days);

    return [
      {
        title: "Hợp đồng & thông tin tuyển dụng",
        fields: [
          { label: "Loại hợp đồng", value: asString(contract.contract_type) },
          { label: "Ngày ký", value: asString(contract.signed_date) },
          { label: "Ngày bắt đầu", value: asString(contract.start_date) },
          { label: "Ngày kết thúc", value: asString(contract.end_date) },
          {
            label: "Thời gian thử việc",
            value: probationDays !== null ? `${probationDays} ngày` : null,
            tone: probationDays !== null && probationDays > 60 ? "alert" : undefined,
          },
          { label: "Doanh nghiệp tuyển dụng", value: asString(parties.employer_name) },
          { label: "Mã số thuế", value: asString(parties.employer_tax_id) },
          { label: "Người lao động", value: asString(parties.employee_name) },
          { label: "Vị trí công việc", value: asString(parties.job_title) },
          { label: "Địa điểm làm việc", value: asString(parties.work_location) },
        ],
      },
      {
        title: "Thu nhập & khoản thu trước khi nhận việc",
        fields: [
          {
            label: "Lương cơ bản",
            value: baseSalary !== null ? formatVnd(baseSalary) : null,
          },
          {
            label: "Lương thử việc (%)",
            value: probationPct !== null ? `${probationPct}%` : null,
            tone: probationPct !== null && probationPct < 85 ? "alert" : "safe",
          },
          { label: "Kỳ trả lương", value: asString(comp.payment_schedule) },
          { label: "KPI / Hoa hồng", value: asString(comp.kpi_or_commission_terms) },
          {
            label: "Khoản phí yêu cầu nộp trước",
            value: upfrontFee !== null ? formatVnd(upfrontFee) : null,
            tone: upfrontFee !== null && upfrontFee > 0 ? "alert" : "safe",
          },
          {
            label: "Lý do thu phí trước",
            value: asString(comp.upfront_fee_purpose),
            tone: upfrontFee !== null && upfrontFee > 0 ? "alert" : undefined,
          },
        ],
      },
      {
        title: "Ràng buộc pháp lý & điều khoản chấm dứt",
        fields: [
          {
            label: "Giữ giấy tờ tùy thân / bằng gốc",
            value: formatBoolVi(retainsDocs, "Có giữ bản gốc", "Không giữ bản gốc"),
            tone: retainsDocs === true ? "alert" : retainsDocs === false ? "safe" : undefined,
          },
          {
            label: "Bồi hoàn chi phí đào tạo",
            value: asString(riskTerms.training_repayment_clause),
          },
          {
            label: "Phạt nghỉ việc / chấm dứt sớm",
            value: asString(riskTerms.early_termination_penalty),
            tone: asString(riskTerms.early_termination_penalty) ? "warn" : undefined,
          },
          {
            label: "Thời hạn báo trước",
            value: noticeDays !== null ? `${noticeDays} ngày` : null,
          },
          {
            label: "Điều khoản không cạnh tranh",
            value: asString(riskTerms.non_compete_terms),
          },
        ],
      },
    ];
  }

  if (documentType === "rental_contract") {
    const contract = asRecord(doc.contract);
    const partiesProp = asRecord(doc.parties_and_property);
    const fin = asRecord(doc.financials);
    const riskTerms = asRecord(doc.risk_terms);

    const durationMonths = asNumber(contract.duration_months);
    const areaM2 = asNumber(partiesProp.area_m2);
    const rent = asNumber(fin.monthly_rent_vnd);
    const deposit = asNumber(fin.deposit_vnd);
    const depositMonths =
      rent && rent > 0 && deposit !== null ? deposit / rent : null;
    const elecRate = asNumber(fin.electricity_rate_vnd_per_kwh);
    const waterRate = asNumber(fin.water_rate_vnd);
    const waterUnit = formatWaterUnit(asString(fin.water_pricing_unit));
    const paymentCycle = asNumber(fin.payment_cycle_months);
    const noticeDays = asNumber(riskTerms.notice_period_days);
    const sublease = asBoolean(riskTerms.sublease_allowed);
    const landlord = asString(partiesProp.landlord_name);
    const recipient = asString(partiesProp.payment_recipient_name);
    const recipientMismatch =
      Boolean(landlord && recipient) &&
      landlord!.toLowerCase() !== recipient!.toLowerCase();

    return [
      {
        title: "Các bên & tài sản cho thuê",
        fields: [
          { label: "Loại hợp đồng", value: asString(contract.contract_type) },
          {
            label: "Thời hạn thuê",
            value: durationMonths !== null ? `${durationMonths} tháng` : null,
          },
          { label: "Từ ngày", value: asString(contract.start_date) },
          { label: "Đến ngày", value: asString(contract.end_date) },
          { label: "Chủ nhà / Bên cho thuê", value: landlord },
          { label: "Bên thuê", value: asString(partiesProp.tenant_name) },
          {
            label: "Người nhận tiền thuê",
            value: recipient,
            tone: recipientMismatch ? "alert" : undefined,
          },
          { label: "Địa chỉ tài sản", value: asString(partiesProp.property_address) },
          { label: "Phòng / Căn hộ", value: asString(partiesProp.room_or_unit_code) },
          {
            label: "Diện tích",
            value: areaM2 !== null ? `${areaM2} m²` : null,
          },
          {
            label: "Chứng minh quyền sở hữu",
            value: asString(partiesProp.landlord_ownership_proof),
            tone: !asString(partiesProp.landlord_ownership_proof) ? "warn" : "safe",
          },
        ],
      },
      {
        title: "Giá thuê, đặt cọc & chi phí sinh hoạt",
        fields: [
          {
            label: "Tiền thuê hàng tháng",
            value: rent !== null ? formatVnd(rent) : null,
          },
          {
            label: "Tiền đặt cọc",
            value:
              deposit !== null
                ? depositMonths !== null
                  ? `${formatVnd(deposit)} (${depositMonths.toFixed(1).replace(".", ",")} tháng)`
                  : formatVnd(deposit)
                : null,
            tone:
              depositMonths !== null && depositMonths > 2
                ? "alert"
                : undefined,
          },
          {
            label: "Kỳ đóng tiền",
            value: paymentCycle !== null ? `${paymentCycle} tháng / lần` : null,
          },
          {
            label: "Đơn giá điện",
            value:
              elecRate !== null
                ? `${elecRate.toLocaleString("vi-VN")} VNĐ/kWh`
                : null,
            tone: elecRate !== null && elecRate > 4000 ? "alert" : undefined,
          },
          {
            label: "Đơn giá nước",
            value:
              waterRate !== null
                ? `${waterRate.toLocaleString("vi-VN")} ${waterUnit ?? "VNĐ"}`
                : null,
          },
          { label: "Phí dịch vụ khác", value: asString(fin.other_service_fees) },
          { label: "Điều khoản tăng giá", value: asString(fin.rent_increase_terms) },
        ],
      },
      {
        title: "Điều khoản hoàn cọc & chấm dứt hợp đồng",
        fields: [
          {
            label: "Điều kiện hoàn cọc",
            value: asString(riskTerms.deposit_return_conditions),
            tone: !asString(riskTerms.deposit_return_conditions) ? "warn" : undefined,
          },
          {
            label: "Phạt chấm dứt sớm",
            value: asString(riskTerms.early_termination_penalty),
          },
          {
            label: "Thời hạn báo trước",
            value: noticeDays !== null ? `${noticeDays} ngày` : null,
          },
          {
            label: "Đơn phương lấy lại phòng",
            value: asString(riskTerms.unilateral_eviction_terms),
            tone: asString(riskTerms.unilateral_eviction_terms) ? "alert" : undefined,
          },
          {
            label: "Trách nhiệm sửa chữa",
            value: asString(riskTerms.repair_responsibility),
          },
          {
            label: "Cho phép thuê lại",
            value: formatBoolVi(sublease, "Được phép", "Không được phép"),
          },
        ],
      },
    ];
  }

  // Fallback for real_estate JSON evaluated via /api/fraud/evaluate or loaded from history
  const prop = asRecord(doc.property_info);
  const legal = asRecord(doc.legal_info);
  const invest = asRecord(doc.investment_info);
  const area = asNumber(prop.area_m2);
  const asking = asNumber(invest.asking_price_vnd);
  const deposit = asNumber(invest.deposit_vnd);

  return [
    {
      title: "Thông tin bất động sản",
      fields: [
        { label: "Loại hồ sơ", value: asString(doc.document_type) },
        { label: "Địa chỉ", value: asString(prop.address) },
        { label: "Số thửa", value: asString(prop.parcel_number) },
        { label: "Số tờ bản đồ", value: asString(prop.map_sheet_number) },
        { label: "Diện tích", value: area !== null ? `${area} m²` : null },
        { label: "Chủ sở hữu", value: asString(legal.owner_name) },
      ],
    },
    {
      title: "Tài chính & pháp lý giao dịch",
      fields: [
        {
          label: "Giá chào / giao dịch",
          value: asking !== null ? formatVnd(asking) : null,
        },
        {
          label: "Số tiền đặt cọc",
          value: deposit !== null ? formatVnd(deposit) : null,
        },
        { label: "Hạn thanh toán", value: asString(invest.payment_deadline) },
        { label: "Hạn công chứng", value: asString(invest.notarization_deadline) },
        { label: "Điều khoản phạt", value: asString(invest.penalty_terms) },
      ],
    },
  ];
}

function extractCommitmentAmount(
  documentType: FraudDocumentType,
  doc: Record<string, unknown>
): { label: string; amountVnd: number } | null {
  if (documentType === "investment_contract") {
    const amt = asNumber(asRecord(doc.investment).amount_vnd);
    if (amt && amt > 0) return { label: "Khoản góp vốn / đầu tư", amountVnd: amt };
  } else if (documentType === "employment_contract") {
    const fee = asNumber(asRecord(doc.compensation).upfront_fee_vnd);
    if (fee && fee > 0) return { label: "Khoản phí yêu cầu nộp trước", amountVnd: fee };
  } else if (documentType === "rental_contract") {
    const deposit = asNumber(asRecord(doc.financials).deposit_vnd);
    if (deposit && deposit > 0) return { label: "Tiền đặt cọc thuê nhà", amountVnd: deposit };
  } else if (documentType === "real_estate") {
    const deposit = asNumber(asRecord(doc.investment_info).deposit_vnd);
    if (deposit && deposit > 0) return { label: "Số tiền đặt cọc BĐS", amountVnd: deposit };
  }
  return null;
}

export function FraudDetectionPage({
  session,
  onNavigate,
  onOpenAuth,
  onOpenCashflow,
  onSessionUpdate,
  onLogout,
}: FraudDetectionPageProps) {
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const reportTopRef = useRef<HTMLDivElement | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const historyListAbortRef = useRef<AbortController | null>(null);
  const conversationAbortRef = useRef<AbortController | null>(null);
  const analysisAbortRef = useRef<AbortController | null>(null);
  const syncAbortRef = useRef<AbortController | null>(null);
  const mountedRef = useRef(true);
  const sessionRef = useRef<AuthSession | null>(session);
  const activeConversationIdRef = useRef<string | null>(null);
  const analysisCacheRef = useRef<Map<string, FraudAnalysis>>(new Map());
  const localSessionReportsRef = useRef<
    Map<string, { report: FraudReport; documentType: FraudDocumentType }>
  >(new Map());
  const pendingSyncRef = useRef<{
    report: FraudReport;
    documentType: FraudDocumentType;
    title: string;
    conversationId?: string;
    analysisId?: string;
    hadExistingConversation?: boolean;
  } | null>(null);

  // Input states
  const [contractType, setContractType] =
    useState<FraudContractType>("investment_contract");
  const [inputMode, setInputMode] = useState<InputMode>("file");
  const [queuedFiles, setQueuedFiles] = useState<QueuedFile[]>([]);
  const [contractText, setContractText] = useState("");
  const [includeWeb, setIncludeWeb] = useState(true);
  const [isDragging, setIsDragging] = useState(false);

  // Inline friendly re-evaluation states (backed by POST /api/fraud/evaluate)
  const [reevalOpen, setReevalOpen] = useState(false);
  const [reevalDraft, setReevalDraft] = useState<Record<string, string>>({});
  const [reevalBusy, setReevalBusy] = useState(false);
  const [reevalError, setReevalError] = useState<string | null>(null);

  // Execution & Report states
  const [busy, setBusy] = useState(false);
  const [progressStep, setProgressStep] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [report, setReport] = useState<FraudReport | null>(null);
  const [intakeExpanded, setIntakeExpanded] = useState(false);
  const [reportDocType, setReportDocType] =
    useState<FraudDocumentType>("investment_contract");
  const [checkedItems, setCheckedItems] = useState<Record<string, boolean>>({});

  // Firebase Conversation History states (strictly non-blocking)
  const [historyDrawerOpen, setHistoryDrawerOpen] = useState(false);
  const [conversations, setConversations] = useState<FraudConversation[]>([]);
  const [conversationsNextPageToken, setConversationsNextPageToken] = useState<
    string | null
  >(null);
  const [conversationsLoading, setConversationsLoading] = useState(false);
  const [conversationsLoadingMore, setConversationsLoadingMore] =
    useState(false);
  const [conversationsError, setConversationsError] = useState<string | null>(
    null
  );
  const [creatingConversation, setCreatingConversation] = useState(false);
  const [activeConversationId, setActiveConversationId] = useState<
    string | null
  >(null);
  const [activeAnalysis, setActiveAnalysis] = useState<FraudAnalysis | null>(
    null
  );
  const [activeAnalysisId, setActiveAnalysisId] = useState<string | null>(null);
  const [analysisLoading, setAnalysisLoading] = useState(false);
  const [analysisError, setAnalysisError] = useState<string | null>(null);
  const [syncState, setSyncState] = useState<HistorySyncState>({
    status: "idle",
  });

  useEffect(() => {
    sessionRef.current = session;
  }, [session]);

  useEffect(() => {
    activeConversationIdRef.current = activeConversationId;
  }, [activeConversationId]);

  useEffect(() => {
    mountedRef.current = true;
    document.title =
      "Kiểm tra hợp đồng & Phát hiện gian lận - ScamShield Financial Intelligence";
    return () => {
      mountedRef.current = false;
      abortRef.current?.abort();
      historyListAbortRef.current?.abort();
      conversationAbortRef.current?.abort();
      analysisAbortRef.current?.abort();
      syncAbortRef.current?.abort();
      document.title =
        "ScamShield - Nền tảng Financial Intelligence, Chống Lừa Đảo & Hỗ Trợ Quyết Định Tài Chính Cá Nhân";
    };
  }, []);

  useEffect(() => {
    if (report) {
      setIntakeExpanded(false);
    }
  }, [report]);

  useEffect(() => {
    return () => {
      queuedFiles.forEach((item) => {
        if (item.previewUrl) URL.revokeObjectURL(item.previewUrl);
      });
    };
  }, [queuedFiles]);

  const activeProgressSteps = useMemo(() => {
    return inputMode === "file" ? FILE_ANALYSIS_STEPS : TEXT_ANALYSIS_STEPS;
  }, [inputMode]);

  useEffect(() => {
    if (!busy) {
      setProgressStep(0);
      return;
    }
    setProgressStep(0);
    const timers = activeProgressSteps.slice(1).map((_, idx) =>
      window.setTimeout(() => {
        setProgressStep(idx + 1);
      }, (idx + 1) * 2600)
    );
    return () => timers.forEach((t) => window.clearTimeout(t));
  }, [busy, activeProgressSteps]);

  // Helper: execute authenticated Firebase history API with transparent token refresh on 401
  const runAuthedHistoryCall = useCallback(
    async <T,>(
      activeSession: AuthSession,
      executor: (token: string) => Promise<T>
    ): Promise<{ data: T; session: AuthSession }> => {
      try {
        const data = await executor(activeSession.idToken);
        return { data, session: activeSession };
      } catch (err) {
        if (
          err instanceof AuthApiError &&
          err.status === 401 &&
          activeSession.refreshToken
        ) {
          const refreshed = await refreshAuthSession(
            activeSession.refreshToken
          );
          if (mountedRef.current) {
            sessionRef.current = refreshed;
            onSessionUpdate(refreshed);
          }
          const data = await executor(refreshed.idToken);
          return { data, session: refreshed };
        }
        throw err;
      }
    },
    [onSessionUpdate]
  );

  // GET /api/fraud/conversations
  const loadConversations = useCallback(
    async (options?: { silent?: boolean }) => {
      const activeSession = sessionRef.current;
      if (!activeSession) return;

      historyListAbortRef.current?.abort();
      const controller = new AbortController();
      historyListAbortRef.current = controller;

      if (!options?.silent) {
        setConversationsLoading(true);
      }
      setConversationsError(null);

      try {
        const { data } = await runAuthedHistoryCall(activeSession, (token) =>
          listFraudConversations(token, {
            limit: 20,
            signal: controller.signal,
          })
        );
        if (!mountedRef.current || controller.signal.aborted) return;
        setConversations(data.items);
        setConversationsNextPageToken(data.next_page_token);
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") return;
        if (!mountedRef.current) return;
        setConversationsError(
          describeHistoryError(
            err,
            "Không thể tải danh sách lịch sử kiểm tra lúc này."
          )
        );
      } finally {
        if (mountedRef.current && historyListAbortRef.current === controller) {
          setConversationsLoading(false);
          historyListAbortRef.current = null;
        }
      }
    },
    [runAuthedHistoryCall]
  );

  // Background-fetch conversation list on sign-in; clear on logout or user switch
  const currentUid = session?.uid ?? null;
  useEffect(() => {
    historyListAbortRef.current?.abort();
    conversationAbortRef.current?.abort();
    analysisAbortRef.current?.abort();
    syncAbortRef.current?.abort();
    analysisCacheRef.current.clear();
    localSessionReportsRef.current.clear();
    pendingSyncRef.current = null;
    activeConversationIdRef.current = null;

    setActiveConversationId(null);
    setConversations([]);
    setConversationsNextPageToken(null);
    setConversationsError(null);
    setActiveAnalysis(null);
    setActiveAnalysisId(null);
    setAnalysisError(null);
    setSyncState({ status: "idle" });

    if (!currentUid) return;
    void loadConversations({ silent: false });
  }, [currentUid, loadConversations]);

  const handleLoadMoreConversations = async () => {
    const activeSession = sessionRef.current;
    if (
      !activeSession ||
      !conversationsNextPageToken ||
      conversationsLoadingMore
    ) {
      return;
    }
    setConversationsLoadingMore(true);
    setConversationsError(null);
    try {
      const { data } = await runAuthedHistoryCall(activeSession, (token) =>
        listFraudConversations(token, {
          limit: 20,
          pageToken: conversationsNextPageToken,
        })
      );
      if (!mountedRef.current) return;
      setConversations((prev) => mergeById(prev, data.items));
      setConversationsNextPageToken(data.next_page_token);
    } catch (err) {
      if (!mountedRef.current) return;
      setConversationsError(
        describeHistoryError(err, "Không thể tải thêm hội thoại cũ hơn.")
      );
    } finally {
      if (mountedRef.current) setConversationsLoadingMore(false);
    }
  };

  // GET /api/fraud/conversations/{conversation_id}/analyses/{analysis_id}
  const loadSavedAnalysis = useCallback(
    async (
      conversationId: string,
      analysisId: string,
      options?: { scrollToReport?: boolean }
    ) => {
      const activeSession = sessionRef.current;
      if (!activeSession) return;

      const cacheKey = `${activeSession.uid}:${conversationId}:${analysisId}`;
      const cached = analysisCacheRef.current.get(cacheKey);
      if (cached && cached.status === "completed" && cached.result) {
        setActiveAnalysisId(analysisId);
        setActiveAnalysis(cached);
        setAnalysisError(null);
        setAnalysisLoading(false);
        setReport(cached.result);
        setReportDocType(cached.document_type);
        setCheckedItems({});
        if (options?.scrollToReport) {
          window.requestAnimationFrame(() => {
            reportTopRef.current?.scrollIntoView({
              behavior: "smooth",
              block: "start",
            });
          });
        }
        return;
      }

      analysisAbortRef.current?.abort();
      const controller = new AbortController();
      analysisAbortRef.current = controller;

      setActiveAnalysisId(analysisId);
      setAnalysisError(null);
      setAnalysisLoading(true);

      try {
        const { data } = await runAuthedHistoryCall(activeSession, (token) =>
          getFraudAnalysis(token, conversationId, analysisId, {
            signal: controller.signal,
          })
        );
        if (
          !mountedRef.current ||
          controller.signal.aborted ||
          activeConversationIdRef.current !== conversationId
        ) {
          return;
        }

        if (data.status === "completed") {
          analysisCacheRef.current.set(cacheKey, data);
        }

        setActiveAnalysis(data);
        if (data.status === "completed" && data.result) {
          setReport(data.result);
          setReportDocType(data.document_type);
          setCheckedItems({});
          if (options?.scrollToReport) {
            window.requestAnimationFrame(() => {
              reportTopRef.current?.scrollIntoView({
                behavior: "smooth",
                block: "start",
              });
            });
          }
        } else {
          setReport(null);
        }
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") return;
        if (
          !mountedRef.current ||
          activeConversationIdRef.current !== conversationId
        ) {
          return;
        }
        setAnalysisError(
          describeHistoryError(
            err,
            "Không thể tải báo cáo phân tích đã lưu trong hội thoại này."
          )
        );
      } finally {
        if (mountedRef.current && analysisAbortRef.current === controller) {
          setAnalysisLoading(false);
          analysisAbortRef.current = null;
        }
      }
    },
    [runAuthedHistoryCall]
  );

  // Open conversation from history drawer
  const openConversation = useCallback(
    async (
      conversation: FraudConversation,
      options?: { closeDrawer?: boolean }
    ) => {
      const activeSession = sessionRef.current;
      if (!activeSession) return;

      if (options?.closeDrawer) {
        setHistoryDrawerOpen(false);
      }

      conversationAbortRef.current?.abort();
      analysisAbortRef.current?.abort();
      syncAbortRef.current?.abort();
      const controller = new AbortController();
      conversationAbortRef.current = controller;

      activeConversationIdRef.current = conversation.id;
      setActiveConversationId(conversation.id);
      setActiveAnalysis(null);
      setActiveAnalysisId(null);
      setAnalysisError(null);
      setSyncState({ status: "idle" });

      const targetAnalysisId =
        conversation.active_analysis_id || conversation.latest_analysis_id;

      const inSession = localSessionReportsRef.current.get(conversation.id);
      if (!targetAnalysisId) {
        setReport(inSession?.report ?? null);
        if (inSession) setReportDocType(inSession.documentType);
        setCheckedItems({});
      }

      if (targetAnalysisId) {
        void loadSavedAnalysis(conversation.id, targetAnalysisId, {
          scrollToReport: true,
        });
        return;
      }

      // Fallback: if conversation metadata has no analysis pointer, check its messages quietly
      try {
        const { data } = await runAuthedHistoryCall(activeSession, (token) =>
          listFraudMessages(token, conversation.id, {
            limit: 20,
            signal: controller.signal,
          })
        );
        if (
          !mountedRef.current ||
          controller.signal.aborted ||
          activeConversationIdRef.current !== conversation.id
        ) {
          return;
        }

        let fallbackAnalysisId: string | null = null;
        for (let i = data.items.length - 1; i >= 0; i -= 1) {
          const ids = data.items[i].analysis_ids;
          if (ids && ids.length > 0) {
            fallbackAnalysisId = ids[ids.length - 1];
            break;
          }
        }
        if (fallbackAnalysisId) {
          void loadSavedAnalysis(conversation.id, fallbackAnalysisId, {
            scrollToReport: true,
          });
        }
      } catch {
        // Ignore silent fallback error
      } finally {
        if (mountedRef.current && conversationAbortRef.current === controller) {
          conversationAbortRef.current = null;
        }
      }
    },
    [loadSavedAnalysis, runAuthedHistoryCall]
  );

  // Manual creation from drawer: POST /api/fraud/conversations
  const handleCreateConversation = async (title?: string) => {
    const activeSession = sessionRef.current;
    if (!activeSession || creatingConversation) return;

    setCreatingConversation(true);
    setConversationsError(null);
    try {
      const { data: created } = await runAuthedHistoryCall(
        activeSession,
        (token) => createFraudConversation(token, title)
      );
      if (!mountedRef.current) return;

      setConversations((prev) => [
        created,
        ...prev.filter((item) => item.id !== created.id),
      ]);
      activeConversationIdRef.current = created.id;
      setActiveConversationId(created.id);
      setActiveAnalysis(null);
      setActiveAnalysisId(null);
      setAnalysisError(null);
      setReport(null);
      setCheckedItems({});
      setHistoryDrawerOpen(false);
      setSyncState({
        status: "synced",
        message: "Đã tạo phiên kiểm tra mới",
        conversationId: created.id,
      });
    } catch (err) {
      if (!mountedRef.current) return;
      setConversationsError(
        describeHistoryError(err, "Không thể tạo hội thoại mới lúc này.")
      );
    } finally {
      if (mountedRef.current) setCreatingConversation(false);
    }
  };

  // Post-result fallback POST /api/fraud/conversations (runs STRICTLY AFTER result is shown)
  const syncConversationAfterAnalysis = useCallback(
    async (
      activeSession: AuthSession,
      analyzedReport: FraudReport,
      analyzedDocType: FraudDocumentType,
      derivedTitle: string
    ) => {
      if (activeConversationIdRef.current) {
        localSessionReportsRef.current.set(activeConversationIdRef.current, {
          report: analyzedReport,
          documentType: analyzedDocType,
        });
        return;
      }

      pendingSyncRef.current = {
        report: analyzedReport,
        documentType: analyzedDocType,
        title: derivedTitle,
      };
      setSyncState({
        status: "syncing",
        message: "Đang lưu phiên vào lịch sử tài khoản...",
      });

      try {
        const { data: created } = await runAuthedHistoryCall(
          activeSession,
          (token) => createFraudConversation(token, derivedTitle)
        );
        if (!mountedRef.current) return;

        localSessionReportsRef.current.set(created.id, {
          report: analyzedReport,
          documentType: analyzedDocType,
        });
        pendingSyncRef.current = null;
        setConversations((prev) => [
          created,
          ...prev.filter((item) => item.id !== created.id),
        ]);
        activeConversationIdRef.current = created.id;
        setActiveConversationId(created.id);
        setSyncState({
          status: "synced",
          message: "Đã lưu phiên vào lịch sử tài khoản",
          conversationId: created.id,
        });
      } catch (err) {
        if (!mountedRef.current) return;
        setSyncState({
          status: "error",
          message: describeHistoryError(
            err,
            "Chưa lưu được vào lịch sử (báo cáo bên dưới vẫn đầy đủ)."
          ),
          canRetry: true,
        });
      }
    },
    [runAuthedHistoryCall]
  );

  // Post-result background reconciliation (runs STRICTLY AFTER result is painted)
  const reconcileBackendPersistence = useCallback(
    async (
      activeSession: AuthSession,
      conversationId: string,
      analysisId: string,
      analyzedReport: FraudReport,
      analyzedDocType: FraudDocumentType,
      derivedTitle: string,
      hadExistingConversation: boolean
    ) => {
      syncAbortRef.current?.abort();
      const controller = new AbortController();
      syncAbortRef.current = controller;

      localSessionReportsRef.current.set(conversationId, {
        report: analyzedReport,
        documentType: analyzedDocType,
      });
      pendingSyncRef.current = {
        report: analyzedReport,
        documentType: analyzedDocType,
        title: derivedTitle,
        conversationId,
        analysisId,
        hadExistingConversation,
      };
      activeConversationIdRef.current = conversationId;
      setActiveConversationId(conversationId);
      setActiveAnalysisId(analysisId);

      const nowIso = new Date().toISOString();
      const previousExisting: { current: FraudConversation | null } = {
        current: null,
      };
      setConversations((prev) => {
        const existing = prev.find((item) => item.id === conversationId);
        if (existing) {
          previousExisting.current = existing;
          const updated: FraudConversation = {
            ...existing,
            updated_at: nowIso,
            latest_analysis_id: analysisId,
            active_analysis_id: analysisId,
          };
          return [updated, ...prev.filter((item) => item.id !== conversationId)];
        }
        const optimistic: FraudConversation = {
          id: conversationId,
          title: derivedTitle,
          created_at: nowIso,
          updated_at: nowIso,
          last_message_preview: "",
          latest_analysis_id: analysisId,
          active_analysis_id: analysisId,
          archived: false,
          schema_version: 1,
        };
        return [optimistic, ...prev];
      });

      setSyncState({
        status: "syncing",
        message: "Đang lưu lịch sử và báo cáo vào tài khoản...",
      });

      const pollDelaysMs = [450, 1100, 2000];
      let latestSession = activeSession;
      let persistedAnalysis: FraudAnalysis | null = null;
      let lastError: unknown = null;

      for (const delay of pollDelaysMs) {
        try {
          await waitWithAbort(delay, controller.signal);
          const { data, session: nextSession } = await runAuthedHistoryCall(
            latestSession,
            (token) =>
              getFraudAnalysis(token, conversationId, analysisId, {
                signal: controller.signal,
              })
          );
          latestSession = nextSession;
          persistedAnalysis = data;
          break;
        } catch (err) {
          if (err instanceof DOMException && err.name === "AbortError") return;
          lastError = err;
          if (!(err instanceof AuthApiError && err.status === 404)) {
            break;
          }
        }
      }

      if (!mountedRef.current || controller.signal.aborted) return;

      if (persistedAnalysis) {
        const cacheKey = `${latestSession.uid}:${conversationId}:${analysisId}`;
        if (persistedAnalysis.status === "completed") {
          analysisCacheRef.current.set(cacheKey, persistedAnalysis);
        }
        pendingSyncRef.current = null;
        if (activeConversationIdRef.current === conversationId) {
          setActiveAnalysis(persistedAnalysis);
        }

        // Refresh conversation list quietly in background
        void (async () => {
          try {
            const { data } = await runAuthedHistoryCall(
              latestSession,
              (token) =>
                listFraudConversations(token, {
                  limit: 20,
                  signal: controller.signal,
                })
            );
            if (!mountedRef.current || controller.signal.aborted) return;
            setConversations(data.items);
            setConversationsNextPageToken(data.next_page_token);
          } catch {
            // Keep optimistic state quietly
          }
        })();

        setSyncState({
          status: "synced",
          message: "Đã lưu báo cáo vào lịch sử tài khoản",
          conversationId,
        });
        return;
      }

      // If IAM background persistence wasn't configured (404) and this was a brand-new conversation,
      // gracefully fall back to POST /api/fraud/conversations using the user's ID token!
      const isNotFound =
        lastError instanceof AuthApiError && lastError.status === 404;
      if (isNotFound && !hadExistingConversation) {
        try {
          const { data: created } = await runAuthedHistoryCall(
            latestSession,
            (token) =>
              createFraudConversation(token, derivedTitle, {
                signal: controller.signal,
              })
          );
          if (!mountedRef.current || controller.signal.aborted) return;

          localSessionReportsRef.current.delete(conversationId);
          localSessionReportsRef.current.set(created.id, {
            report: analyzedReport,
            documentType: analyzedDocType,
          });
          pendingSyncRef.current = null;
          setConversations((prev) => [
            created,
            ...prev.filter(
              (item) => item.id !== conversationId && item.id !== created.id
            ),
          ]);
          activeConversationIdRef.current = created.id;
          setActiveConversationId(created.id);
          setActiveAnalysisId(null);
          setSyncState({
            status: "synced",
            message: "Đã lưu phiên vào lịch sử tài khoản",
            conversationId: created.id,
          });
          return;
        } catch (fallbackErr) {
          if (
            fallbackErr instanceof DOMException &&
            fallbackErr.name === "AbortError"
          ) {
            return;
          }
          lastError = fallbackErr;
        }
      }

      if (!mountedRef.current || controller.signal.aborted) return;

      // Roll back unpersisted optimistic conversation/analysis pointers so clicking
      // the drawer never tries to fetch a non-existent or forbidden Firestore doc.
      if (!hadExistingConversation) {
        localSessionReportsRef.current.delete(conversationId);
        setConversations((prev) =>
          prev.filter((item) => item.id !== conversationId)
        );
        if (activeConversationIdRef.current === conversationId) {
          activeConversationIdRef.current = null;
          setActiveConversationId(null);
          setActiveAnalysisId(null);
        }
      } else if (previousExisting.current) {
        const restored = previousExisting.current;
        setConversations((prev) =>
          prev.map((item) => (item.id === conversationId ? restored : item))
        );
        if (activeConversationIdRef.current === conversationId) {
          setActiveAnalysisId(
            restored.active_analysis_id ?? restored.latest_analysis_id ?? null
          );
        }
      }

      setSyncState({
        status: "error",
        message: isNotFound
          ? "Chưa lưu được báo cáo vào lịch sử lúc này. Kết quả bên dưới vẫn giữ nguyên."
          : describeHistoryError(
              lastError,
              "Chưa đồng bộ được vào lịch sử lúc này. Kết quả bên dưới vẫn giữ nguyên."
            ),
        canRetry: true,
      });
    },
    [runAuthedHistoryCall]
  );

  const handleRetrySync = () => {
    const activeSession = sessionRef.current;
    const pending = pendingSyncRef.current;
    if (!activeSession || !pending) return;
    if (pending.conversationId && pending.analysisId) {
      void reconcileBackendPersistence(
        activeSession,
        pending.conversationId,
        pending.analysisId,
        pending.report,
        pending.documentType,
        pending.title,
        Boolean(pending.hadExistingConversation)
      );
      return;
    }
    void syncConversationAfterAnalysis(
      activeSession,
      pending.report,
      pending.documentType,
      pending.title
    );
  };

  const handleDetachConversation = () => {
    conversationAbortRef.current?.abort();
    analysisAbortRef.current?.abort();
    syncAbortRef.current?.abort();
    activeConversationIdRef.current = null;
    pendingSyncRef.current = null;
    setActiveConversationId(null);
    setActiveAnalysis(null);
    setActiveAnalysisId(null);
    setAnalysisError(null);
    setSyncState({ status: "idle" });
    setReport(null);
    setCheckedItems({});
    setReevalOpen(false);
    setReevalError(null);
  };

  const activeConversation = useMemo(
    () => conversations.find((item) => item.id === activeConversationId) ?? null,
    [conversations, activeConversationId]
  );

  const totalBytes = useMemo(
    () => queuedFiles.reduce((sum, item) => sum + item.file.size, 0),
    [queuedFiles]
  );

  const cashflowSummary = useMemo(() => {
    const cashflow = session?.account.PersonalCashflow;
    return cashflow ? computeCashflowSummary(cashflow) : null;
  }, [session]);

  // File Queue Handlers
  const appendFiles = (incoming: File[]) => {
    if (!incoming.length) return;
    setError(null);

    const invalidType = incoming.find((file) => !isSupportedFraudFile(file));
    if (invalidType) {
      setError(
        `Tệp "${invalidType.name}" không đúng định dạng. Chỉ hỗ trợ PDF, DOCX, TXT, MD, PNG, JPEG và WEBP.`
      );
      return;
    }

    const emptyFile = incoming.find((file) => file.size === 0);
    if (emptyFile) {
      setError(`Tệp "${emptyFile.name}" đang bị rỗng. Vui lòng chọn tệp hợp lệ.`);
      return;
    }

    if (queuedFiles.length + incoming.length > MAX_FRAUD_FILES) {
      setError(
        `Tối đa ${MAX_FRAUD_FILES} tệp mỗi lần phân tích (hiện đang có ${queuedFiles.length} tệp).`
      );
      return;
    }

    const incomingBytes = incoming.reduce((sum, file) => sum + file.size, 0);
    if (totalBytes + incomingBytes > MAX_FRAUD_BYTES) {
      setError("Tổng dung lượng hồ sơ không được vượt quá 20 MB.");
      return;
    }

    setQueuedFiles((prev) => [...prev, ...incoming.map(createQueuedFile)]);
  };

  const handleFileInputChange = (event: ChangeEvent<HTMLInputElement>) => {
    const selected = Array.from(event.target.files ?? []);
    appendFiles(selected);
    event.target.value = "";
  };

  const handleDragOver = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    if (!busy) setIsDragging(true);
  };

  const handleDragLeave = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setIsDragging(false);
  };

  const handleDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setIsDragging(false);
    if (busy) return;
    appendFiles(Array.from(event.dataTransfer.files ?? []));
  };

  const handleRemoveFile = (id: string) => {
    setQueuedFiles((prev) => {
      const target = prev.find((item) => item.id === id);
      if (target?.previewUrl) URL.revokeObjectURL(target.previewUrl);
      return prev.filter((item) => item.id !== id);
    });
    setError(null);
  };

  const handleMoveFile = (index: number, direction: -1 | 1) => {
    const targetIndex = index + direction;
    if (targetIndex < 0 || targetIndex >= queuedFiles.length) return;
    setQueuedFiles((prev) => {
      const next = [...prev];
      const [moved] = next.splice(index, 1);
      next.splice(targetIndex, 0, moved);
      return next;
    });
  };

  const handleClearFiles = () => {
    queuedFiles.forEach((item) => {
      if (item.previewUrl) URL.revokeObjectURL(item.previewUrl);
    });
    setQueuedFiles([]);
    setError(null);
    if (fileInputRef.current) fileInputRef.current.value = "";
  };

  const handleResetAll = () => {
    abortRef.current?.abort();
    handleClearFiles();
    setContractText("");
    handleDetachConversation();
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  const handleCancelAnalyze = () => {
    abortRef.current?.abort();
    abortRef.current = null;
    setBusy(false);
    setError("Đã hủy lượt kiểm tra hợp đồng.");
  };

  const canSubmit = useMemo(() => {
    if (busy || reevalBusy) return false;
    if (inputMode === "file") return queuedFiles.length > 0;
    return contractText.trim().length > 0;
  }, [busy, reevalBusy, inputMode, queuedFiles.length, contractText]);

  // Main Analysis Submit:
  // 1. Run ONLY the main Fraud Detection endpoint (NEVER block on history persistence!)
  // 2. Render full report IMMEDIATELY on screen
  // 3. STRICTLY AFTER paint (requestAnimationFrame), persist/reconcile history asynchronously
  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!canSubmit) return;

    const submitSession = sessionRef.current;
    const targetConversationId = activeConversationIdRef.current;
    const hadExistingConversation = Boolean(targetConversationId);
    const firstFilename = queuedFiles[0]?.file.name;

    abortRef.current?.abort();
    syncAbortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setError(null);
    setReport(null);
    setReevalOpen(false);
    setReevalError(null);
    setActiveAnalysis(null);
    setActiveAnalysisId(null);
    setAnalysisError(null);
    setCheckedItems({});
    setSyncState({ status: "idle" });
    setBusy(true);

    try {
      const responseBundle =
        inputMode === "file"
          ? await analyzeFraudContractFiles(
              contractType,
              queuedFiles.map((item) => item.file),
              includeWeb,
              {
                signal: controller.signal,
                idToken: submitSession?.idToken,
                conversationId: targetConversationId,
              }
            )
          : await analyzeFraudContractText(
              contractType,
              contractText.trim(),
              includeWeb,
              {
                signal: controller.signal,
                idToken: submitSession?.idToken,
                conversationId: targetConversationId,
              }
            );

      const {
        report: analyzedReport,
        documentType: resolvedDocType,
        conversationId: persistedConversationId,
        analysisId: persistedAnalysisId,
      } = responseBundle;

      // STEP 1: Render result IMMEDIATELY without waiting on history persistence
      setReport(analyzedReport);
      setReportDocType(resolvedDocType);
      setBusy(false);
      if (abortRef.current === controller) {
        abortRef.current = null;
      }

      // STEP 2: ONLY AFTER the report is painted, run history persistence / sync asynchronously
      window.requestAnimationFrame(() => {
        reportTopRef.current?.scrollIntoView({
          behavior: "smooth",
          block: "start",
        });

        const activeSession = sessionRef.current;
        if (!activeSession) return;

        const derivedTitle = buildFraudConversationTitle(
          resolvedDocType,
          analyzedReport,
          inputMode === "file" ? firstFilename : undefined
        );

        if (persistedConversationId && persistedAnalysisId) {
          void reconcileBackendPersistence(
            activeSession,
            persistedConversationId,
            persistedAnalysisId,
            analyzedReport,
            resolvedDocType,
            derivedTitle,
            hadExistingConversation
          );
        } else {
          void syncConversationAfterAnalysis(
            activeSession,
            analyzedReport,
            resolvedDocType,
            derivedTitle
          );
        }
      });
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") return;
      if (err instanceof FraudApiError) {
        setError(err.message);
      } else if (err instanceof Error) {
        setError(err.message);
      } else {
        setError("Không thể hoàn tất phân tích hợp đồng. Vui lòng thử lại.");
      }
    } finally {
      if (abortRef.current === controller) {
        abortRef.current = null;
      }
      setBusy(false);
    }
  };

  const handleToggleReeval = () => {
    if (!report) return;
    if (!reevalOpen) {
      setReevalDraft(buildReevalDraft(reportDocType, report.document));
      setReevalError(null);
      setReevalOpen(true);
    } else {
      setReevalOpen(false);
      setReevalError(null);
    }
  };

  const handleReevaluateSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!report || reevalBusy) return;

    const fields = REEVAL_FIELDS_BY_TYPE[reportDocType] ?? [];
    let updatedDoc: Record<string, unknown> = JSON.parse(
      JSON.stringify(report.document ?? {})
    );

    for (const field of fields) {
      const raw = (reevalDraft[field.path] ?? "").trim();
      if (field.kind === "boolean") {
        const parsed =
          raw === "true" ? true : raw === "false" ? false : null;
        updatedDoc = writeNestedValue(updatedDoc, field.path, parsed);
      } else if (field.kind === "number") {
        if (!raw) {
          updatedDoc = writeNestedValue(updatedDoc, field.path, null);
        } else {
          const cleaned = Number(raw.replace(/[.,\s]/g, ""));
          const fallbackNum = Number(raw.replace(/,/g, "."));
          const parsedNum = Number.isFinite(fallbackNum)
            ? fallbackNum
            : cleaned;
          if (!Number.isFinite(parsedNum) || parsedNum < 0) {
            setReevalError(`Giá trị "${field.label}" cần là số hợp lệ.`);
            return;
          }
          updatedDoc = writeNestedValue(updatedDoc, field.path, parsedNum);
        }
      } else {
        updatedDoc = writeNestedValue(updatedDoc, field.path, raw || null);
      }
    }

    const submitSession = sessionRef.current;
    const targetConversationId = activeConversationIdRef.current;
    const hadExistingConversation = Boolean(targetConversationId);

    setReevalError(null);
    setReevalBusy(true);

    try {
      const responseBundle = await evaluateFraudDocument(
        updatedDoc,
        {
          documentType: reportDocType,
          includeWeb,
        },
        {
          idToken: submitSession?.idToken,
          conversationId: targetConversationId,
        }
      );

      const {
        report: nextReport,
        documentType: resolvedDocType,
        conversationId: persistedConversationId,
        analysisId: persistedAnalysisId,
      } = responseBundle;

      setReport(nextReport);
      setReportDocType(resolvedDocType);
      setReevalOpen(false);
      setReevalBusy(false);

      window.requestAnimationFrame(() => {
        const activeSession = sessionRef.current;
        if (!activeSession) return;

        const derivedTitle = buildFraudConversationTitle(
          resolvedDocType,
          nextReport
        );

        if (persistedConversationId && persistedAnalysisId) {
          void reconcileBackendPersistence(
            activeSession,
            persistedConversationId,
            persistedAnalysisId,
            nextReport,
            resolvedDocType,
            derivedTitle,
            hadExistingConversation
          );
        } else {
          void syncConversationAfterAnalysis(
            activeSession,
            nextReport,
            resolvedDocType,
            derivedTitle
          );
        }
      });
    } catch (err) {
      if (err instanceof FraudApiError) {
        setReevalError(err.message);
      } else if (err instanceof Error) {
        setReevalError(err.message);
      } else {
        setReevalError("Không thể chấm điểm lại lúc này. Vui lòng thử lại.");
      }
    } finally {
      setReevalBusy(false);
    }
  };

  const toggleChecklistItem = (item: string) => {
    setCheckedItems((prev) => ({
      ...prev,
      [item]: !prev[item],
    }));
  };

  const sortedRules = useMemo(() => {
    if (!report) return [];
    return [...(report.risk.triggered_rules ?? [])].sort((a, b) => {
      const rankA = SEVERITY_META[a.severity]?.rank ?? 9;
      const rankB = SEVERITY_META[b.severity]?.rank ?? 9;
      return rankA - rankB;
    });
  }, [report]);

  const llmFindings = useMemo(
    () => report?.risk.llm_risk_findings ?? [],
    [report]
  );

  const companyVerification: FraudCompanyVerification | null = useMemo(
    () =>
      report?.company_verification ??
      report?.risk.company_verification ??
      null,
    [report]
  );

  const missingInfoList = useMemo(() => {
    if (!report) return [];
    const raw = report.document?.missing_information;
    return Array.isArray(raw)
      ? raw.filter((item): item is string => typeof item === "string" && item.trim().length > 0)
      : [];
  }, [report]);

  const extractedSections = useMemo(
    () => (report ? buildExtractedSections(reportDocType, report.document) : []),
    [report, reportDocType]
  );

  const commitment = useMemo(
    () => (report ? extractCommitmentAmount(reportDocType, report.document) : null),
    [report, reportDocType]
  );

  const verdictMeta = report
    ? VERDICT_META[report.risk.verdict] ?? {
        tone: "medium" as const,
        badge: report.risk.verdict,
        headline: "Đã hoàn tất rà soát rủi ro hợp đồng",
        summary: "Xem chi tiết các quy tắc kích hoạt và mục cần xác minh bên dưới.",
      }
    : null;

  const completedChecklistCount = report
    ? report.verification_checklist.filter((item) => checkedItems[item]).length
    : 0;

  const selectedTypeMeta = useMemo(
    () => CONTRACT_TYPES.find((item) => item.id === contractType) ?? CONTRACT_TYPES[0],
    [contractType]
  );

  const reevalFields = useMemo(
    () => REEVAL_FIELDS_BY_TYPE[reportDocType] ?? [],
    [reportDocType]
  );

  const sizePct = Math.min(100, (totalBytes / MAX_FRAUD_BYTES) * 100);

  return (
    <WorkspaceShell
      activeNav="contracts"
      title="Kiểm tra hợp đồng & Phát hiện gian lận"
      subtitle="Rà soát điều khoản đầu tư, lao động, thuê nhà và đối chiếu thông tin doanh nghiệp trước khi ký"
      session={session}
      onNavigate={onNavigate}
      onOpenAuth={onOpenAuth}
      onOpenCashflow={onOpenCashflow}
      onLogout={onLogout}
      topbarActions={
        report ? (
          <div className="re-topbar-tools">
            <button
              type="button"
              className="dash-home-link"
              onClick={() => window.print()}
              title="In hoặc lưu báo cáo PDF"
            >
              <Printer size={16} weight="bold" aria-hidden="true" />
              <span>In báo cáo</span>
            </button>
            <button
              type="button"
              className="btn btn-primary btn-sm dash-new-check-btn"
              onClick={handleResetAll}
            >
              <FileMagnifyingGlass
                size={16}
                weight="bold"
                aria-hidden="true"
              />
              <span>Kiểm tra hợp đồng khác</span>
            </button>
          </div>
        ) : undefined
      }
    >
      {/* Non-blocking Firebase Conversation Context & Sync Bar */}
      <FraudConversationPanel
        session={session}
        conversationsCount={conversations.length}
        activeConversation={activeConversation}
        activeAnalysis={activeAnalysis}
        activeAnalysisId={activeAnalysisId}
        analysisLoading={analysisLoading}
        analysisError={analysisError}
        syncState={syncState}
        onOpenDrawer={() => setHistoryDrawerOpen(true)}
        onOpenAuth={onOpenAuth}
        onDetachConversation={handleDetachConversation}
        onSelectAnalysisId={(analysisId) => {
          if (activeConversation) {
            void loadSavedAnalysis(activeConversation.id, analysisId, {
              scrollToReport: true,
            });
          }
        }}
        onRetrySync={handleRetrySync}
        onDismissSync={() => setSyncState({ status: "idle" })}
      />

      {/* Slide-over Firebase History Drawer */}
      <FraudHistoryDrawer
        open={historyDrawerOpen}
        session={session}
        conversations={conversations}
        activeConversationId={activeConversationId}
        loading={conversationsLoading}
        loadingMore={conversationsLoadingMore}
        creating={creatingConversation}
        error={conversationsError}
        nextPageToken={conversationsNextPageToken}
        onClose={() => setHistoryDrawerOpen(false)}
        onOpenAuth={onOpenAuth}
        onRefresh={() => void loadConversations()}
        onLoadMore={() => void handleLoadMoreConversations()}
        onCreateConversation={handleCreateConversation}
        onSelectConversation={(conv) =>
          void openConversation(conv, { closeDrawer: true })
        }
      />

      {/* Adaptive Intake Workbench: Collapses into Compact Source Bar when report is ready */}
      {report && !intakeExpanded ? (
        <div className="re-source-bar" aria-label="Tóm tắt nguồn hợp đồng đang xem">
          <div className="re-source-bar-left">
            <span className="re-source-bar-icon" aria-hidden="true">
              <FileMagnifyingGlass size={18} weight="duotone" />
            </span>
            <div className="re-source-bar-copy">
              <strong>
                {DOC_TYPE_LABELS[reportDocType] ?? reportDocType}
              </strong>
              <span>
                {typeof report.file_count === "number"
                  ? `${report.file_count} tệp đã phân tích`
                  : inputMode === "text" && contractText.trim().length > 0
                    ? `${contractText.trim().length.toLocaleString("vi-VN")} ký tự văn bản đã phân tích`
                    : "Đang xem báo cáo phân tích hợp đồng"}
              </span>
            </div>
          </div>
          <div className="re-source-bar-actions">
            <button
              type="button"
              className="re-context-btn"
              onClick={() => setIntakeExpanded(true)}
            >
              <span>Mở lại khung nhập liệu</span>
              <CaretDown size={14} weight="bold" aria-hidden="true" />
            </button>
          </div>
        </div>
      ) : (
        <section
          className="re-intake-workbench"
          aria-labelledby="fd-intake-heading"
        >
          <form
            className="re-upload-card"
            onSubmit={handleSubmit}
            noValidate
          >
            <div className="re-card-header">
              <div className="re-card-title-group">
                <h2 id="fd-intake-heading" className="re-card-title">
                  Tải hồ sơ hoặc dán nội dung hợp đồng cần rà soát
                </h2>
                <p className="re-card-lead">
                  Chọn đúng loại hợp đồng để hệ thống áp dụng bộ quy tắc pháp lý và kiểm chứng đối tác phù hợp.
                </p>
              </div>
              <div className="re-source-bar-actions">
                <span className="dash-panel-tag">
                  {inputMode === "file"
                    ? `Tối đa ${MAX_FRAUD_FILES} tệp (${MAX_FRAUD_PAGES} trang)`
                    : "Dán văn bản trực tiếp"}
                </span>
                {report && (
                  <button
                    type="button"
                    className="re-context-btn"
                    onClick={() => setIntakeExpanded(false)}
                  >
                    <span>Thu gọn</span>
                    <CaretUp size={14} weight="bold" aria-hidden="true" />
                  </button>
                )}
              </div>
            </div>

            {/* Contract Type Selector */}
            <div className="fd-type-section">
              <span className="fd-field-label">Chọn loại hợp đồng</span>
              <div className="fd-type-grid" role="radiogroup" aria-label="Loại hợp đồng">
                {CONTRACT_TYPES.map((item) => {
                  const Icon = item.icon;
                  const isSelected = contractType === item.id;
                  return (
                    <button
                      key={item.id}
                      type="button"
                      role="radio"
                      aria-checked={isSelected}
                      className={`fd-type-card ${isSelected ? "is-selected" : ""}`}
                      disabled={busy}
                      onClick={() => {
                        setContractType(item.id);
                        setError(null);
                      }}
                    >
                      <span className="fd-type-icon" aria-hidden="true">
                        <Icon size={18} weight="duotone" />
                      </span>
                      <div className="fd-type-copy">
                        <h3 className="fd-type-title">{item.shortLabel}</h3>
                        <p className="fd-type-desc">{item.description}</p>
                      </div>
                    </button>
                  );
                })}
              </div>
            </div>

            {/* Integrated 3-Column Criteria Strip for Selected Contract Type */}
            <div
              className="re-scope-strip"
              aria-label={`Trọng tâm kiểm tra cho ${selectedTypeMeta.label}`}
            >
              {selectedTypeMeta.highlights.map((item) => (
                <div key={item} className="re-scope-item">
                  <p>{item}</p>
                </div>
              ))}
            </div>

            {/* 2-Tab Input Mode Switcher */}
            <div className="fd-type-section">
              <span className="fd-field-label">Cung cấp nội dung hợp đồng</span>
              <div
                className="fd-mode-tabs"
                role="tablist"
                aria-label="Chọn cách gửi hợp đồng"
              >
                <button
                  type="button"
                  role="tab"
                  aria-selected={inputMode === "file"}
                  className={`fd-mode-tab ${inputMode === "file" ? "is-active" : ""}`}
                  disabled={busy}
                  onClick={() => {
                    setInputMode("file");
                    setError(null);
                  }}
                >
                  <CloudArrowUp size={17} weight="bold" aria-hidden="true" />
                  <span>Tải tệp / ảnh</span>
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={inputMode === "text"}
                  className={`fd-mode-tab ${inputMode === "text" ? "is-active" : ""}`}
                  disabled={busy}
                  onClick={() => {
                    setInputMode("text");
                    setError(null);
                  }}
                >
                  <FileText size={17} weight="bold" aria-hidden="true" />
                  <span>Dán văn bản</span>
                </button>
              </div>
            </div>

            {/* Mode 1: File Upload */}
            {inputMode === "file" && (
              <>
                <div
                  className={`re-dropzone fd-dropzone ${isDragging ? "is-dragging" : ""} ${
                    busy ? "is-disabled" : ""
                  }`}
                  onDragOver={handleDragOver}
                  onDragLeave={handleDragLeave}
                  onDrop={handleDrop}
                  onClick={() => {
                    if (!busy) fileInputRef.current?.click();
                  }}
                  role="button"
                  tabIndex={busy ? -1 : 0}
                  onKeyDown={(e) => {
                    if (!busy && (e.key === "Enter" || e.key === " ")) {
                      e.preventDefault();
                      fileInputRef.current?.click();
                    }
                  }}
                  aria-label="Kéo thả hoặc nhấn để chọn tệp hợp đồng"
                >
                  <input
                    ref={fileInputRef}
                    type="file"
                    className="re-sr-input"
                    accept=".pdf,.docx,.txt,.md,.png,.jpg,.jpeg,.webp"
                    multiple
                    disabled={busy}
                    onChange={handleFileInputChange}
                  />
                  <span className="re-dropzone-icon" aria-hidden="true">
                    <CloudArrowUp size={26} weight="duotone" />
                  </span>
                  <div className="re-dropzone-copy">
                    <strong>
                      Kéo thả tệp hợp đồng vào đây hoặc nhấn để chọn từ thiết bị
                    </strong>
                    <span>
                      Hỗ trợ PDF, Word (.docx), ảnh PNG/JPG. Tối đa{" "}
                      {MAX_FRAUD_FILES} tệp ({MAX_FRAUD_PAGES} trang), không quá
                      20 MB.
                    </span>
                  </div>
                </div>

                {queuedFiles.length > 0 && (
                  <>
                    <div className="re-quota-bar" aria-label="Hạn mức tệp tải lên">
                      <div className="re-quota-row">
                        <span>
                          Đã chọn{" "}
                          <strong>
                            {queuedFiles.length}/{MAX_FRAUD_FILES} tệp
                          </strong>
                        </span>
                        <span>
                          Dung lượng:{" "}
                          <strong>{formatFileSize(totalBytes)}</strong> / 20 MB
                        </span>
                      </div>
                      <div className="re-quota-track" aria-hidden="true">
                        <div
                          className={`re-quota-fill ${sizePct > 85 ? "is-near-limit" : ""}`}
                          style={{ width: `${sizePct}%` }}
                        />
                      </div>
                    </div>

                    <div className="re-queue-wrap">
                      <div className="re-queue-head">
                        <span>
                          Danh sách tệp theo thứ tự trang ({queuedFiles.length})
                        </span>
                        <button
                          type="button"
                          className="re-text-danger-btn"
                          onClick={handleClearFiles}
                          disabled={busy}
                        >
                          <Trash size={14} weight="bold" aria-hidden="true" />
                          <span>Xóa tất cả</span>
                        </button>
                      </div>

                      <ol className="re-file-queue">
                        {queuedFiles.map((item, idx) => {
                          const ext = getFileExtension(item.file.name);
                          const isPdf =
                            item.file.type === "application/pdf" || ext === ".pdf";
                          const isDocx = ext === ".docx";
                          const isImg = Boolean(item.previewUrl);

                          return (
                            <li key={item.id} className="re-file-row">
                              <span className="re-file-order">
                                {idx + 1}.
                              </span>
                              <div className="re-file-thumb" aria-hidden="true">
                                {item.previewUrl ? (
                                  <img
                                    src={item.previewUrl}
                                    alt={`Xem trước ${item.file.name}`}
                                  />
                                ) : isPdf ? (
                                  <FilePdf size={22} weight="duotone" />
                                ) : isDocx ? (
                                  <FileDoc size={22} weight="duotone" />
                                ) : isImg ? (
                                  <FileImage size={22} weight="duotone" />
                                ) : (
                                  <FileText size={22} weight="duotone" />
                                )}
                              </div>
                              <div className="re-file-meta">
                                <strong title={item.file.name}>
                                  {item.file.name}
                                </strong>
                                <span>
                                  {ext ? ext.slice(1).toUpperCase() : "FILE"} (
                                  {formatFileSize(item.file.size)})
                                </span>
                              </div>
                              <div className="re-file-actions">
                                <button
                                  type="button"
                                  className="re-icon-btn"
                                  aria-label={`Đưa ${item.file.name} lên trước`}
                                  disabled={busy || idx === 0}
                                  onClick={() => handleMoveFile(idx, -1)}
                                >
                                  <ArrowUp size={15} weight="bold" />
                                </button>
                                <button
                                  type="button"
                                  className="re-icon-btn"
                                  aria-label={`Đưa ${item.file.name} xuống sau`}
                                  disabled={busy || idx === queuedFiles.length - 1}
                                  onClick={() => handleMoveFile(idx, 1)}
                                >
                                  <ArrowDown size={15} weight="bold" />
                                </button>
                                <button
                                  type="button"
                                  className="re-icon-btn is-danger"
                                  aria-label={`Xóa ${item.file.name}`}
                                  disabled={busy}
                                  onClick={() => handleRemoveFile(item.id)}
                                >
                                  <X size={15} weight="bold" />
                                </button>
                              </div>
                            </li>
                          );
                        })}
                      </ol>
                    </div>
                  </>
                )}
              </>
            )}

            {/* Mode 2: Contract Text Paste */}
            {inputMode === "text" && (
              <div className="fd-editor-block">
                <div className="fd-editor-toolbar">
                  <label htmlFor="fd-contract-text" className="fd-field-label">
                    Nội dung {selectedTypeMeta.label.toLowerCase()}
                  </label>
                  <div className="fd-editor-tools">
                    <button
                      type="button"
                      className="fd-sample-btn"
                      disabled={busy}
                      onClick={() => {
                        setContractText(SAMPLE_CONTRACT_TEXTS[contractType]);
                        setError(null);
                      }}
                    >
                      <Sparkle size={14} weight="fill" aria-hidden="true" />
                      <span>Thử với hợp đồng mẫu</span>
                    </button>
                    {contractText && (
                      <button
                        type="button"
                        className="re-text-danger-btn"
                        disabled={busy}
                        onClick={() => setContractText("")}
                      >
                        <Trash size={14} weight="bold" aria-hidden="true" />
                        <span>Xóa nội dung</span>
                      </button>
                    )}
                  </div>
                </div>

                <textarea
                  id="fd-contract-text"
                  className="fd-textarea"
                  placeholder="Dán nội dung hợp đồng, tin nhắn cam kết lợi nhuận, điều khoản đặt cọc hoặc thử việc vào đây..."
                  value={contractText}
                  maxLength={MAX_FRAUD_TEXT_LENGTH}
                  disabled={busy}
                  onChange={(e) => {
                    setContractText(e.target.value);
                    setError(null);
                  }}
                />

                <div className="fd-editor-meta">
                  <span>
                    Hỗ trợ tối đa {MAX_FRAUD_TEXT_LENGTH.toLocaleString("vi-VN")}{" "}
                    ký tự
                  </span>
                  <span>
                    <strong>{contractText.trim().length.toLocaleString("vi-VN")}</strong>{" "}
                    ký tự
                  </span>
                </div>
              </div>
            )}

            {/* Company Verification Option */}
            <div className="re-options-box">
              <label className="re-checkbox-row">
                <input
                  type="checkbox"
                  checked={includeWeb}
                  disabled={busy}
                  onChange={(e) => setIncludeWeb(e.target.checked)}
                />
                <span className="re-checkbox-copy">
                  <strong>
                    Tự động xác minh doanh nghiệp &amp; cảnh báo lừa đảo công khai
                  </strong>
                  <small>
                    Đối chiếu tên công ty, mã số thuế và các phản ánh lừa đảo liên
                    quan đến bên ký hợp đồng.
                  </small>
                </span>
              </label>

              <p className="re-privacy-note">
                <Info size={16} weight="fill" aria-hidden="true" />
                <span>
                  Tệp hợp đồng chỉ được xử lý tạm thời để phân tích và xóa ngay
                  sau khi trả báo cáo.
                </span>
              </p>
            </div>

            {/* Error alert */}
            {error && (
              <div className="re-error-banner" role="alert">
                <WarningCircle size={18} weight="fill" aria-hidden="true" />
                <span>{error}</span>
              </div>
            )}

            {/* Submit bar */}
            <div className="re-submit-row">
              <div className="re-submit-group">
                <button
                  type="submit"
                  className="btn btn-primary re-submit-btn"
                  disabled={!canSubmit}
                >
                  <PaperPlaneTilt size={18} weight="bold" aria-hidden="true" />
                  <span>
                    {busy
                      ? "Đang kiểm tra hợp đồng..."
                      : "Kiểm tra rủi ro hợp đồng"}
                  </span>
                </button>

                {busy && (
                  <button
                    type="button"
                    className="btn btn-secondary re-cancel-btn"
                    onClick={handleCancelAnalyze}
                  >
                    <X size={16} weight="bold" aria-hidden="true" />
                    <span>Hủy lượt kiểm tra</span>
                  </button>
                )}
              </div>

              <p className="re-caution-inline">
                <ShieldCheck size={16} weight="duotone" aria-hidden="true" />
                <span>
                  Hỗ trợ nhận diện sớm rủi ro, không thay thế tư vấn pháp lý độc lập.
                </span>
              </p>
            </div>
          </form>

          {/* Light Editorial Stepper + Report Skeleton Shimmer while Processing */}
          {busy && (
            <div className="re-progress-shell" role="status" aria-live="polite">
              <div className="re-progress-box">
                <div className="re-progress-head">
                  <span>Đang rà soát điều khoản và đối chiếu dữ kiện</span>
                  <span className="re-progress-pulse">
                    <span className="re-spinner-tiny" aria-hidden="true" />
                    <span>
                      Bước {Math.min(progressStep + 1, activeProgressSteps.length)}/
                      {activeProgressSteps.length}
                    </span>
                  </span>
                </div>
                <ol className="re-progress-steps">
                  {activeProgressSteps.map((label, idx) => {
                    const done = idx < progressStep;
                    const active = idx === progressStep;
                    return (
                      <li
                        key={label}
                        className={done ? "is-done" : active ? "is-active" : ""}
                      >
                        <span className="re-progress-indicator" aria-hidden="true">
                          {done ? "✓" : idx + 1}
                        </span>
                        <p>{label}</p>
                      </li>
                    );
                  })}
                </ol>
              </div>

              <div className="re-skeleton-report" aria-hidden="true">
                <div className="re-skeleton-banner" />
                <div className="re-skeleton-cols">
                  <div className="re-skeleton-panel" />
                  <div className="re-skeleton-panel" />
                </div>
              </div>
            </div>
          )}
        </section>
      )}

      {/* ==================== ANALYSIS REPORT ==================== */}
      {report && verdictMeta && (
        <div
          ref={reportTopRef}
          className="re-report-shell"
          aria-label="Báo cáo phân tích gian lận"
        >
          {/* 1. Executive Risk Summary Banner */}
          <section
            id="fd-sec-overview"
            className={`re-hero-verdict is-${verdictMeta.tone}`}
            aria-labelledby="fd-verdict-heading"
          >
            <div className="re-verdict-top">
              <div className="re-verdict-copy">
                <div className="re-verdict-pills">
                  <span className={`re-verdict-pill is-${verdictMeta.tone}`}>
                    {verdictMeta.tone === "safe" ? (
                      <CheckCircle size={15} weight="fill" aria-hidden="true" />
                    ) : verdictMeta.tone === "medium" ? (
                      <ShieldWarning size={15} weight="fill" aria-hidden="true" />
                    ) : (
                      <WarningOctagon size={15} weight="fill" aria-hidden="true" />
                    )}
                    <span>{verdictMeta.badge}</span>
                  </span>
                  <span className="re-doc-pill">
                    <FileText size={14} weight="bold" aria-hidden="true" />
                    <span>
                      {DOC_TYPE_LABELS[reportDocType] ?? reportDocType}
                    </span>
                  </span>
                  {typeof report.file_count === "number" && (
                    <span className="re-doc-pill">
                      <span>{report.file_count} tệp đã phân tích</span>
                    </span>
                  )}
                </div>

                <h2 id="fd-verdict-heading" className="re-verdict-title">
                  {verdictMeta.headline}
                </h2>
                <p className="re-verdict-summary">{verdictMeta.summary}</p>

                {reevalFields.length > 0 && (
                  <div className="fd-hero-actions">
                    <button
                      type="button"
                      className={`fd-hero-action-btn ${reevalOpen ? "is-active" : ""}`}
                      onClick={handleToggleReeval}
                    >
                      <SlidersHorizontal
                        size={15}
                        weight="bold"
                        aria-hidden="true"
                      />
                      <span>
                        {reevalOpen
                          ? "Đóng chỉnh sửa thông tin"
                          : "Chỉnh thông tin & chấm điểm lại"}
                      </span>
                    </button>
                  </div>
                )}
              </div>

              <div
                className={`re-score-box is-${verdictMeta.tone}`}
                aria-label={`Điểm rủi ro ${Math.round(report.risk.risk_score)} trên 100`}
              >
                <span className="re-score-label">Điểm rủi ro tổng hợp</span>
                <div className="re-score-value">
                  <strong>{Math.round(report.risk.risk_score)}</strong>
                  <span>/ 100</span>
                </div>
                <div className="re-score-line" aria-hidden="true">
                  <div
                    className={`re-score-line-fill is-${verdictMeta.tone}`}
                    style={{
                      width: `${Math.min(100, Math.max(4, report.risk.risk_score))}%`,
                    }}
                  />
                </div>
                <div className="re-score-scale" aria-hidden="true">
                  <span>0 (An toàn)</span>
                  <span>100 (Nghiêm trọng)</span>
                </div>
              </div>
            </div>

            <dl className="re-kpi-strip">
              <div className="re-kpi-item">
                <dt>Cảnh báo điều khoản</dt>
                <dd
                  className={
                    sortedRules.length > 0 ? "is-warn" : "is-positive"
                  }
                >
                  {sortedRules.length} cảnh báo
                </dd>
                <span className="re-kpi-note">
                  {
                    sortedRules.filter(
                      (r) => r.severity === "high" || r.severity === "critical"
                    ).length
                  }{" "}
                  mức cao / nghiêm trọng
                </span>
              </div>

              <div className="re-kpi-item">
                <dt>Điểm bất thường khác</dt>
                <dd>{llmFindings.length} mục</dd>
                <span className="re-kpi-note">
                  Trích dẫn câu chữ nguyên văn
                </span>
              </div>

              <div className="re-kpi-item">
                <dt>Xác minh pháp nhân</dt>
                <dd
                  className={
                    companyVerification?.exists_status === "active"
                      ? "is-positive"
                      : companyVerification?.exists_status === "inactive" ||
                          companyVerification?.exists_status === "not_found" ||
                          companyVerification?.exists_status === "mismatch"
                        ? "is-warn"
                        : ""
                  }
                >
                  {companyVerification
                    ? (
                        COMPANY_EXISTS_META[
                          companyVerification.exists_status ?? "unknown"
                        ] ?? COMPANY_EXISTS_META.unknown
                      ).label
                    : "Chưa bật tra cứu"}
                </dd>
                <span className="re-kpi-note">
                  {companyVerification?.sources?.length
                    ? `${companyVerification.sources.length} nguồn công khai`
                    : "Đối chiếu doanh nghiệp"}
                </span>
              </div>

              <div className="re-kpi-item">
                <dt>Mục cần xác minh</dt>
                <dd>
                  {completedChecklistCount}/{report.verification_checklist.length}
                </dd>
                <span className="re-kpi-note">
                  {missingInfoList.length} thông tin còn thiếu
                </span>
              </div>
            </dl>
          </section>

          {/* Inline Human-Friendly Re-Evaluation Form (powered by /api/fraud/evaluate) */}
          {reevalOpen && reevalFields.length > 0 && (
            <section
              className="fd-reeval-panel"
              aria-labelledby="fd-reeval-heading"
            >
              <div className="dash-panel-head">
                <div className="dash-panel-title-wrap">
                  <SlidersHorizontal
                    size={18}
                    weight="bold"
                    className="dash-panel-icon"
                    aria-hidden="true"
                  />
                  <h2 id="fd-reeval-heading" className="dash-panel-title">
                    Chỉnh sửa thông tin trích xuất để chấm điểm lại
                  </h2>
                </div>
                <button
                  type="button"
                  className="re-icon-btn"
                  aria-label="Đóng bảng chỉnh sửa"
                  onClick={() => setReevalOpen(false)}
                >
                  <X size={16} weight="bold" />
                </button>
              </div>

              <form className="fd-reeval-body" onSubmit={handleReevaluateSubmit}>
                <p className="fd-reeval-intro">
                  Nếu bản chụp hợp đồng bị đọc nhầm số liệu hoặc bạn muốn thử
                  điều chỉnh các điều khoản sau khi thương lượng với đối tác, hãy
                  cập nhật bên dưới để tính lại mức rủi ro ngay.
                </p>

                <div className="fd-reeval-grid">
                  {reevalFields.map((field) => {
                    const inputId = `fd-reeval-${field.path.replace(/\./g, "-")}`;
                    const value = reevalDraft[field.path] ?? "";
                    return (
                      <div key={field.path} className="fd-reeval-field">
                        <label htmlFor={inputId}>{field.label}</label>
                        {field.kind === "boolean" ? (
                          <select
                            id={inputId}
                            className="fd-reeval-select"
                            value={value}
                            disabled={reevalBusy}
                            onChange={(e) =>
                              setReevalDraft((prev) => ({
                                ...prev,
                                [field.path]: e.target.value,
                              }))
                            }
                          >
                            <option value="">Chưa thể hiện</option>
                            <option value="true">Có</option>
                            <option value="false">Không</option>
                          </select>
                        ) : (
                          <input
                            id={inputId}
                            type={field.kind === "number" ? "text" : "text"}
                            inputMode={field.kind === "number" ? "decimal" : "text"}
                            className="fd-reeval-input"
                            placeholder={field.placeholder}
                            value={value}
                            disabled={reevalBusy}
                            onChange={(e) =>
                              setReevalDraft((prev) => ({
                                ...prev,
                                [field.path]: e.target.value,
                              }))
                            }
                          />
                        )}
                      </div>
                    );
                  })}
                </div>

                {reevalError && (
                  <div className="re-error-banner" role="alert">
                    <WarningCircle size={18} weight="fill" aria-hidden="true" />
                    <span>{reevalError}</span>
                  </div>
                )}

                <div className="fd-reeval-actions">
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    disabled={reevalBusy}
                    onClick={() => setReevalOpen(false)}
                  >
                    Hủy
                  </button>
                  <button
                    type="submit"
                    className="btn btn-primary btn-sm"
                    disabled={reevalBusy}
                  >
                    {reevalBusy ? "Đang tính lại điểm..." : "Chấm điểm lại ngay"}
                  </button>
                </div>
              </form>
            </section>
          )}

          {/* Cashflow Cross-check Banner */}
          {commitment && (
            <section className="dash-panel" aria-labelledby="fd-cashflow-title">
              <div className="dash-panel-head">
                <div className="dash-panel-title-wrap">
                  <Wallet
                    size={19}
                    weight="bold"
                    className="dash-panel-icon"
                    aria-hidden="true"
                  />
                  <h2 id="fd-cashflow-title" className="dash-panel-title">
                    Đối chiếu dòng tiền cá nhân với {commitment.label.toLowerCase()}
                  </h2>
                </div>
                <span className="dash-panel-tag">
                  {formatVnd(commitment.amountVnd)}
                </span>
              </div>

              <div className="re-panel-body">
                {cashflowSummary ? (
                  <div className="fd-cashflow-grid">
                    <div className="fd-cashflow-metric">
                      <span>{commitment.label}</span>
                      <strong>{formatVnd(commitment.amountVnd)}</strong>
                    </div>
                    <div className="fd-cashflow-metric">
                      <span>Hạn mức xuống tiền gợi ý</span>
                      <strong>
                        {formatVnd(cashflowSummary.suggestedMaxInvestment)}
                      </strong>
                    </div>
                    <div className="fd-cashflow-metric">
                      <span>Trạng thái sức chịu tải</span>
                      <strong
                        className={
                          commitment.amountVnd >
                          cashflowSummary.suggestedMaxInvestment
                            ? "is-warn"
                            : "is-positive"
                        }
                      >
                        {commitment.amountVnd >
                        cashflowSummary.suggestedMaxInvestment
                          ? "Vượt hạn mức an toàn gợi ý"
                          : "Nằm trong hạn mức an toàn"}
                      </strong>
                    </div>
                  </div>
                ) : (
                  <div className="fd-cashflow-cta">
                    <p>
                      {session
                        ? "Thiết lập hồ sơ dòng tiền cá nhân để kiểm tra xem khoản cam kết này có ảnh hưởng đến quỹ dự phòng 6 tháng của bạn không."
                        : "Đăng nhập để đối chiếu khoản tiền trong hợp đồng với thanh khoản và quỹ dự phòng cá nhân."}
                    </p>
                    <button
                      type="button"
                      className="btn btn-primary btn-sm"
                      onClick={() =>
                        session ? onOpenCashflow() : onOpenAuth("login")
                      }
                    >
                      {session ? "Thiết lập dòng tiền" : "Đăng nhập ngay"}
                    </button>
                  </div>
                )}
              </div>
            </section>
          )}

          {/* Quick Anchor Navigation */}
          <nav className="re-anchor-bar" aria-label="Điều hướng nhanh trong báo cáo">
            <a href="#fd-sec-risks" className="re-anchor-link">
              Cảnh báo rủi ro ({sortedRules.length + llmFindings.length})
            </a>
            <a href="#fd-sec-extracted" className="re-anchor-link">
              Dữ kiện hợp đồng
            </a>
            {companyVerification && (
              <a href="#fd-sec-company" className="re-anchor-link">
                Xác minh pháp nhân
              </a>
            )}
            <a href="#fd-sec-checklist" className="re-anchor-link">
              Checklist xác minh ({completedChecklistCount}/{report.verification_checklist.length})
            </a>
          </nav>

          {/* Main 2-Column Report Grid (matching /real-estate layout) */}
          <div className="re-report-grid">
            {/* LEFT COLUMN: Rules, AI Findings, Extracted Fields */}
            <div className="re-report-main">
              <section
                id="fd-sec-risks"
                className="dash-panel"
                aria-labelledby="fd-risks-title"
              >
                <div className="dash-panel-head">
                  <div className="dash-panel-title-wrap">
                    <ShieldWarning
                      size={19}
                      weight="bold"
                      className="dash-panel-icon"
                      aria-hidden="true"
                    />
                    <h2 id="fd-risks-title" className="dash-panel-title">
                      Cảnh báo rủi ro &amp; Dấu hiệu cần lưu ý
                    </h2>
                  </div>
                  <span className="dash-panel-tag">
                    {sortedRules.length + llmFindings.length} cảnh báo
                  </span>
                </div>

                <div className="re-panel-body">
                  {/* Core Risk Alerts */}
                  <div className="re-subblock">
                    <h3 className="re-subblock-title">
                      <Scales size={16} weight="bold" aria-hidden="true" />
                      <span>Cảnh báo từ điều khoản hợp đồng</span>
                    </h3>

                    {sortedRules.length === 0 ? (
                      <div className="re-empty-safe">
                        <CheckCircle size={20} weight="fill" aria-hidden="true" />
                        <p>
                          Chưa phát hiện dấu hiệu rủi ro nghiêm trọng trong các
                          điều khoản chính của hợp đồng.
                        </p>
                      </div>
                    ) : (
                      <ul className="re-rule-list">
                        {sortedRules.map((rule) => {
                          const sev = SEVERITY_META[
                            rule.severity.toLowerCase()
                          ] ?? {
                            label: rule.severity,
                            tone: "medium" as const,
                            rank: 2,
                          };
                          return (
                            <li
                              key={`${rule.rule_id}-${rule.title}`}
                              className={`re-rule-card is-${sev.tone}`}
                            >
                              <div className="re-rule-top">
                                <h4 className="re-rule-title">{rule.title}</h4>
                                <span className={`re-sev-badge is-${sev.tone}`}>
                                  {sev.label}
                                </span>
                              </div>
                              <p className="re-rule-detail">{rule.detail}</p>
                              {rule.evidence_fields &&
                                rule.evidence_fields.length > 0 && (
                                  <div className="re-chip-row">
                                    {rule.evidence_fields.map((field) => (
                                      <span key={field} className="re-field-chip">
                                        {formatMissingFieldLabel(field)}
                                      </span>
                                    ))}
                                  </div>
                                )}
                              {rule.verification_item && (
                                <p className="re-rule-action">
                                  <strong>Khuyến nghị:</strong>{" "}
                                  {rule.verification_item}
                                </p>
                              )}
                            </li>
                          );
                        })}
                      </ul>
                    )}
                  </div>

                  {/* Additional Clause Findings */}
                  <div className="re-subblock">
                    <h3 className="re-subblock-title">
                      <Sparkle size={16} weight="bold" aria-hidden="true" />
                      <span>Điều khoản bất thường trích dẫn từ văn bản</span>
                    </h3>

                    {llmFindings.length === 0 ? (
                      <p className="re-muted-note">
                        Không ghi nhận thêm câu chữ bất thường nào ngoài danh
                        sách cảnh báo ở trên.
                      </p>
                    ) : (
                      <ul className="re-finding-list">
                        {llmFindings.map((finding, idx) => {
                          const sev = SEVERITY_META[
                            finding.severity.toLowerCase()
                          ] ?? {
                            label: finding.severity,
                            tone: "medium" as const,
                            rank: 2,
                          };
                          const quote = finding.evidence_text ?? finding.evidence;
                          return (
                            <li
                              key={`${finding.category ?? "finding"}-${idx}`}
                              className={`re-finding-card is-${sev.tone}`}
                            >
                              <div className="re-finding-head">
                                <div className="re-finding-meta-left">
                                  <strong>
                                    {finding.category || "Phát hiện điều khoản"}
                                  </strong>
                                  {finding.source_page !== null &&
                                    finding.source_page !== undefined && (
                                      <span className="re-page-tag">
                                        Trang {finding.source_page}
                                      </span>
                                    )}
                                  {finding.counted_in_score === false && (
                                    <span className="re-dedup-tag">
                                      Đã gộp điểm quy tắc
                                    </span>
                                  )}
                                </div>
                                <span className={`re-sev-badge is-${sev.tone}`}>
                                  {sev.label}
                                </span>
                              </div>
                              <p className="re-finding-desc">
                                {finding.description}
                              </p>
                              {quote && (
                                <blockquote className="re-quote">
                                  “{quote}”
                                </blockquote>
                              )}
                              {finding.requires_verification && (
                                <p className="re-rule-action">
                                  <strong>Cần đối chiếu:</strong> Mục này cần
                                  kiểm chứng thêm với bản gốc hoặc bên thứ ba.
                                </p>
                              )}
                            </li>
                          );
                        })}
                      </ul>
                    )}
                  </div>
                </div>
              </section>

              {/* Structured Extracted Contract Fields */}
              {extractedSections.length > 0 && (
                <section
                  id="fd-sec-extracted"
                  className="dash-panel"
                  aria-labelledby="fd-extracted-heading"
                >
                  <div className="dash-panel-head">
                    <div className="dash-panel-title-wrap">
                      <FileMagnifyingGlass
                        size={19}
                        weight="bold"
                        className="dash-panel-icon"
                        aria-hidden="true"
                      />
                      <h2 id="fd-extracted-heading" className="dash-panel-title">
                        Dữ kiện hợp đồng đã trích xuất
                      </h2>
                    </div>
                    <span className="dash-panel-tag">
                      {DOC_TYPE_LABELS[reportDocType] ?? reportDocType}
                    </span>
                  </div>

                  <div className="re-panel-body">
                    <div className="fd-extracted-stack">
                      {extractedSections.map((section) => (
                        <ExtractedSectionCard
                          key={section.title}
                          title={section.title}
                          fields={section.fields}
                        />
                      ))}
                    </div>
                  </div>
                </section>
              )}
            </div>

            {/* RIGHT COLUMN: Company Verification, Checklist, Missing Info */}
            <div className="re-report-side">
              {/* Company & Tax ID Verification */}
              {companyVerification && (
                <section
                  id="fd-sec-company"
                  className="dash-panel"
                  aria-labelledby="fd-company-verify-title"
                >
                  <div className="dash-panel-head">
                    <div className="dash-panel-title-wrap">
                      <Buildings
                        size={19}
                        weight="bold"
                        className="dash-panel-icon"
                        aria-hidden="true"
                      />
                      <h2 id="fd-company-verify-title" className="dash-panel-title">
                        Xác minh doanh nghiệp &amp; pháp nhân
                      </h2>
                    </div>
                    {(() => {
                      const existsMeta =
                        COMPANY_EXISTS_META[
                          companyVerification.exists_status ?? "unknown"
                        ] ?? COMPANY_EXISTS_META.unknown;
                      return (
                        <span className={`re-status-pill is-${existsMeta.tone}`}>
                          {existsMeta.label}
                        </span>
                      );
                    })()}
                  </div>

                  <div className="re-panel-body fd-company-card">
                    <div className="fd-company-grid">
                      <div className="fd-company-stat">
                        <span className="fd-company-stat-label">
                          Tên doanh nghiệp
                        </span>
                        <span className="fd-company-stat-val">
                          {companyVerification.company_name || "Chưa xác định"}
                        </span>
                      </div>
                      <div className="fd-company-stat">
                        <span className="fd-company-stat-label">
                          Mã số thuế
                        </span>
                        <span className="fd-company-stat-val">
                          {companyVerification.tax_id || "Không có"}
                        </span>
                      </div>
                      <div className="fd-company-stat">
                        <span className="fd-company-stat-label">
                          Khớp MST &amp; tên
                        </span>
                        <span className="fd-company-stat-val">
                          {companyVerification.tax_id_matches_name === true
                            ? "Trùng khớp"
                            : companyVerification.tax_id_matches_name === false
                              ? "Không khớp (Cảnh báo)"
                              : "Chưa đủ dữ liệu"}
                        </span>
                      </div>
                      <div className="fd-company-stat">
                        <span className="fd-company-stat-label">
                          Cảnh báo lừa đảo
                        </span>
                        <span className="fd-company-stat-val">
                          {(
                            SCAM_ALERT_META[
                              companyVerification.scam_alert_level ?? "none"
                            ] ?? SCAM_ALERT_META.none
                          ).label}
                        </span>
                      </div>
                    </div>

                    {companyVerification.scam_alerts &&
                      companyVerification.scam_alerts.length > 0 && (
                        <div
                          className={`fd-scam-alert-box ${
                            companyVerification.scam_alert_level === "warning"
                              ? "is-warning"
                              : ""
                          }`}
                        >
                          <div className="fd-scam-alert-head">
                            <WarningOctagon
                              size={17}
                              weight="fill"
                              aria-hidden="true"
                            />
                            <span>
                              Ghi nhận {companyVerification.scam_alerts.length}{" "}
                              cảnh báo công khai
                            </span>
                          </div>
                          <ul className="fd-scam-alert-list">
                            {companyVerification.scam_alerts.map((alert, idx) => (
                              <li key={idx}>{alert}</li>
                            ))}
                          </ul>
                        </div>
                      )}

                    {companyVerification.summary && (
                      <p className="fd-company-summary">
                        {companyVerification.summary}
                      </p>
                    )}

                    {companyVerification.sources &&
                      companyVerification.sources.length > 0 && (
                        <div className="fd-sources-list">
                          <span className="fd-company-stat-label">
                            Nguồn tham chiếu ({companyVerification.sources.length})
                          </span>
                          {companyVerification.sources.map((src, idx) => (
                            <a
                              key={idx}
                              href={src}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="fd-source-link"
                            >
                              <ArrowSquareOut
                                size={14}
                                weight="bold"
                                aria-hidden="true"
                              />
                              <span>{src}</span>
                            </a>
                          ))}
                        </div>
                      )}
                  </div>
                </section>
              )}

              {/* Interactive Verification Checklist */}
              <section
                id="fd-sec-checklist"
                className="dash-panel"
                aria-labelledby="fd-checklist-title"
              >
                <div className="dash-panel-head">
                  <div className="dash-panel-title-wrap">
                    <ListChecks
                      size={19}
                      weight="bold"
                      className="dash-panel-icon"
                      aria-hidden="true"
                    />
                    <h2 id="fd-checklist-title" className="dash-panel-title">
                      Checklist cần xác minh trước khi ký
                    </h2>
                  </div>
                  <span className="dash-panel-tag">
                    {completedChecklistCount}/{report.verification_checklist.length}
                  </span>
                </div>

                <div className="re-panel-body">
                  {report.verification_checklist.length === 0 ? (
                    <p className="re-muted-note">
                      Không có mục xác minh bắt buộc nào được tạo cho tài liệu
                      này.
                    </p>
                  ) : (
                    <>
                      <div
                        className="re-checklist-progress"
                        aria-hidden="true"
                      >
                        <div
                          className="re-checklist-progress-fill"
                          style={{
                            width: `${
                              report.verification_checklist.length > 0
                                ? Math.round(
                                    (completedChecklistCount /
                                      report.verification_checklist.length) *
                                      100
                                  )
                                : 0
                            }%`,
                          }}
                        />
                      </div>
                      <p className="re-muted-note">
                        Đánh dấu từng mục sau khi bạn đã tự đối chiếu thông tin
                        bản gốc hoặc xác nhận với bên liên quan.
                      </p>
                      <ol className="re-checklist">
                        {report.verification_checklist.map((item, idx) => {
                          const done = Boolean(checkedItems[item]);
                          return (
                            <li
                              key={`${idx}-${item}`}
                              className={`re-checklist-item ${
                                done ? "is-done" : ""
                              }`}
                            >
                              <button
                                type="button"
                                className="re-checklist-btn"
                                aria-pressed={done}
                                onClick={() => toggleChecklistItem(item)}
                              >
                                <span
                                  className="re-check-icon"
                                  aria-hidden="true"
                                >
                                  {done ? (
                                    <CheckSquare size={20} weight="fill" />
                                  ) : (
                                    <Square size={20} weight="regular" />
                                  )}
                                </span>
                                <span>{item}</span>
                              </button>
                            </li>
                          );
                        })}
                      </ol>
                    </>
                  )}
                </div>
              </section>

              {/* Missing Information */}
              <section className="dash-panel" aria-labelledby="fd-missing-title">
                <div className="dash-panel-head">
                  <div className="dash-panel-title-wrap">
                    <WarningCircle
                      size={19}
                      weight="bold"
                      className="dash-panel-icon"
                      aria-hidden="true"
                    />
                    <h2 id="fd-missing-title" className="dash-panel-title">
                      Thông tin còn thiếu trên hợp đồng
                    </h2>
                  </div>
                  <span className="dash-panel-tag">
                    {missingInfoList.length} mục
                  </span>
                </div>

                <div className="re-panel-body">
                  {missingInfoList.length === 0 ? (
                    <div className="re-empty-safe">
                      <CheckCircle size={20} weight="fill" aria-hidden="true" />
                      <p>
                        Các trường thông tin cơ bản đều đã được thể hiện trên
                        tài liệu.
                      </p>
                    </div>
                  ) : (
                    <>
                      <p className="re-muted-note">
                        Những dữ kiện dưới đây chưa có hoặc bị bỏ trống. Bạn nên
                        yêu cầu đối tác bổ sung rõ bằng văn bản trước khi ký:
                      </p>
                      <div className="fd-missing-list">
                        {missingInfoList.map((field) => (
                          <span key={field} className="fd-missing-chip">
                            {formatMissingFieldLabel(field)}
                          </span>
                        ))}
                      </div>
                    </>
                  )}
                </div>
              </section>
            </div>
          </div>
        </div>
      )}
    </WorkspaceShell>
  );
}
