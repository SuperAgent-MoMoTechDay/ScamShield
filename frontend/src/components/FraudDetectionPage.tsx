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
  CaretDown,
  ChatCircleDots,
  ClockCounterClockwise,
  FileMagnifyingGlass,
  Printer,
  SignIn,
  WarningCircle,
} from "@phosphor-icons/react";
import {
  AuthApiError,
  refreshAuthSession,
  type AuthSession,
} from "../api/auth";
import {
  buildChatbotReportUrl,
  savePendingChatbotReport,
  type ActivePageReport,
} from "../api/chatbot";
import {
  FraudApiError,
  MAX_FRAUD_BYTES,
  MAX_FRAUD_FILES,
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
import { describeHistoryError, formatVietnamDateTime } from "../utils/formatters";
import type { AuthMode } from "./AuthView";
import { FraudConversationPanel } from "./FraudConversationPanel";
import { FraudHistoryDrawer } from "./FraudHistoryDrawer";
import type { HistorySyncState } from "./RealEstateConversationPanel";
import { WorkspaceShell, type CommandCaseItem } from "./WorkspaceShell";
import {
  WorkspaceWaitingPanel,
  type WaitingStep,
} from "./workspace/AsyncState";
import {
  FraudIntakeForm,
  type FraudContractTypeMeta,
  type FraudQueuedFile,
} from "./fraud/FraudIntakeForm";
import {
  FraudReportView,
  type FraudKvField,
  type FraudReevalFieldDef,
} from "./fraud/FraudReportView";

interface FraudDetectionPageProps {
  session: AuthSession | null;
  routeConversationId?: string | null;
  routeAnalysisId?: string | null;
  onSyncRouteCase?: (
    conversationId: string | null,
    analysisId: string | null,
    replace?: boolean
  ) => void;
  onNavigate: (path: string) => void;
  onOpenAuth: (mode?: AuthMode) => void;
  onOpenCashflow: () => void;
  onSessionUpdate: (nextSession: AuthSession, notice?: string) => void;
  onLogout: () => void;
  onActiveReportChange?: (report: ActivePageReport | null) => void;
  onOpenChatbot?: (report?: ActivePageReport | null) => void;
}

type InputMode = "file" | "text";

const DRAFT_STORAGE_KEY = "scamshield_fraud_draft_v1";

const CONTRACT_TYPES: FraudContractTypeMeta[] = [
  {
    id: "investment_contract",
    label: "Hợp đồng đầu tư / góp vốn",
    shortLabel: "Đầu tư",
    description: "Góp vốn, cam kết lợi nhuận, tài sản đảm bảo và điều kiện hoàn gốc.",
    highlights: [
      "Lãi suất cam kết bất thường hoặc trả lãi cố định không rõ nguồn thu.",
      "Tài khoản nhận tiền là cá nhân khác với pháp nhân ký hợp đồng.",
      "Phạt rút vốn sớm nặng, thiếu tài sản đảm bảo hoặc thiếu mốc hoàn vốn.",
    ],
  },
  {
    id: "employment_contract",
    label: "Hợp đồng lao động / thử việc",
    shortLabel: "Lao động",
    description: "Thử việc, phí thu trước khi nhận việc và điều khoản giữ giấy tờ.",
    highlights: [
      "Yêu cầu nộp phí đồng phục, mở tài khoản hoặc đặt cọc trước khi đi làm.",
      "Giữ bản gốc CCCD, bằng cấp hoặc lương thử việc thấp hơn quy định.",
      "Bồi hoàn đào tạo không rõ căn cứ hoặc thiếu thông tin doanh nghiệp.",
    ],
  },
  {
    id: "rental_contract",
    label: "Hợp đồng thuê nhà / phòng trọ",
    shortLabel: "Thuê nhà",
    description: "Tiền đặt cọc, đơn giá điện nước và điều kiện hoàn trả cọc.",
    highlights: [
      "Tiền đặt cọc quá cao hoặc thiếu điều kiện hoàn cọc khi kết thúc hợp đồng.",
      "Bên cho thuê thiếu chứng minh quyền sở hữu hoặc nhận tiền qua bên thứ ba.",
      "Đơn giá điện nước vượt mức hoặc điều khoản đơn phương lấy lại phòng.",
    ],
  },
];

const DOC_TYPE_LABELS: Record<FraudDocumentType, string> = {
  investment_contract: "Hợp đồng đầu tư / góp vốn",
  employment_contract: "Hợp đồng lao động / thử việc",
  rental_contract: "Hợp đồng thuê nhà / phòng trọ",
  real_estate: "Hồ sơ bất động sản",
};

const SEVERITY_RANK: Record<string, number> = {
  critical: 0,
  high: 1,
  medium: 2,
  low: 3,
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

const REEVAL_FIELDS_BY_TYPE: Record<FraudDocumentType, FraudReevalFieldDef[]> = {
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

function createQueuedFile(file: File): FraudQueuedFile {
  const isImage = file.type.startsWith("image/");
  return {
    id: `${file.name}-${file.size}-${file.lastModified}-${Math.random().toString(36).slice(2, 8)}`,
    file,
    previewUrl: isImage ? URL.createObjectURL(file) : null,
  };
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

function formatBoolVi(
  value: boolean | null,
  yesLabel = "Có",
  noLabel = "Không"
): string | null {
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

function buildExtractedSections(
  documentType: FraudDocumentType,
  doc: Record<string, unknown>
): Array<{ title: string; fields: FraudKvField[] }> {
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
            tone: depositMonths !== null && depositMonths > 2 ? "alert" : undefined,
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

function loadDraft(): {
  contractType: FraudContractType;
  inputMode: InputMode;
  contractText: string;
} {
  try {
    const raw = window.sessionStorage.getItem(DRAFT_STORAGE_KEY);
    if (!raw) {
      return {
        contractType: "investment_contract",
        inputMode: "file",
        contractText: "",
      };
    }
    const parsed = JSON.parse(raw) as Partial<{
      contractType: FraudContractType;
      inputMode: InputMode;
      contractText: string;
    }>;
    const validType =
      parsed.contractType === "investment_contract" ||
      parsed.contractType === "employment_contract" ||
      parsed.contractType === "rental_contract"
        ? parsed.contractType
        : "investment_contract";
    const validMode = parsed.inputMode === "text" ? "text" : "file";
    return {
      contractType: validType,
      inputMode: validMode,
      contractText: typeof parsed.contractText === "string" ? parsed.contractText : "",
    };
  } catch {
    return {
      contractType: "investment_contract",
      inputMode: "file",
      contractText: "",
    };
  }
}

export function FraudDetectionPage({
  session,
  routeConversationId = null,
  routeAnalysisId = null,
  onSyncRouteCase,
  onNavigate,
  onOpenAuth,
  onOpenCashflow,
  onSessionUpdate,
  onLogout,
  onActiveReportChange,
  onOpenChatbot,
}: FraudDetectionPageProps) {
  const initialDraft = useMemo(() => loadDraft(), []);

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
  const lastHandledRouteKeyRef = useRef<string | null>(null);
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
  const [contractType, setContractType] = useState<FraudContractType>(
    initialDraft.contractType
  );
  const [inputMode, setInputMode] = useState<InputMode>(initialDraft.inputMode);
  const [queuedFiles, setQueuedFiles] = useState<FraudQueuedFile[]>([]);
  const [contractText, setContractText] = useState(initialDraft.contractText);
  const [includeWeb, setIncludeWeb] = useState(true);
  const [isDragging, setIsDragging] = useState(false);

  // Re-evaluation states (POST /api/fraud/evaluate)
  const [reevalOpen, setReevalOpen] = useState(false);
  const [reevalDraft, setReevalDraft] = useState<Record<string, string>>({});
  const [reevalBusy, setReevalBusy] = useState(false);
  const [reevalError, setReevalError] = useState<string | null>(null);

  // Execution & Report states
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [report, setReport] = useState<FraudReport | null>(null);
  const [intakeExpanded, setIntakeExpanded] = useState(false);
  const [reportDocType, setReportDocType] =
    useState<FraudDocumentType>("investment_contract");
  const [checkedItems, setCheckedItems] = useState<Record<string, boolean>>({});

  // Conversation History states (strictly non-blocking)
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

  // Persist non-sensitive text draft in sessionStorage across auth transitions
  useEffect(() => {
    try {
      window.sessionStorage.setItem(
        DRAFT_STORAGE_KEY,
        JSON.stringify({ contractType, inputMode, contractText })
      );
    } catch {
      // Ignore storage quota errors
    }
  }, [contractType, inputMode, contractText]);

  useEffect(() => {
    sessionRef.current = session;
  }, [session]);

  useEffect(() => {
    activeConversationIdRef.current = activeConversationId;
  }, [activeConversationId]);

  useEffect(() => {
    mountedRef.current = true;
    document.title = "Kiểm tra hợp đồng - ScamShield";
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
            "Chưa tải được lịch sử kiểm tra hợp đồng."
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
    lastHandledRouteKeyRef.current = null;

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

  const loadSavedAnalysis = useCallback(
    async (
      conversationId: string,
      analysisId: string,
      options?: { scrollToReport?: boolean; syncUrl?: boolean }
    ) => {
      const activeSession = sessionRef.current;
      if (!activeSession) return;

      if (options?.syncUrl) {
        onSyncRouteCase?.(conversationId, analysisId, false);
      }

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
              behavior: "auto",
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
                behavior: "auto",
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
            "Không thể tải báo cáo phân tích đã lưu trong hồ sơ này."
          )
        );
      } finally {
        if (mountedRef.current && analysisAbortRef.current === controller) {
          setAnalysisLoading(false);
          analysisAbortRef.current = null;
        }
      }
    },
    [onSyncRouteCase, runAuthedHistoryCall]
  );

  const openConversation = useCallback(
    async (
      conversation: FraudConversation,
      options?: {
        closeDrawer?: boolean;
        explicitAnalysisId?: string | null;
        syncUrl?: boolean;
      }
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

      // Respect explicit analysis ID from URL without silently replacing it with a newer version
      const targetAnalysisId =
        options?.explicitAnalysisId ??
        conversation.active_analysis_id ??
        conversation.latest_analysis_id ??
        null;

      if (options?.syncUrl) {
        onSyncRouteCase?.(conversation.id, targetAnalysisId, false);
      }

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
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") return;
        if (
          !mountedRef.current ||
          activeConversationIdRef.current !== conversation.id
        ) {
          return;
        }
        setAnalysisError(
          describeHistoryError(
            err,
            "Không thể mở hồ sơ kiểm tra hợp đồng theo đường dẫn này."
          )
        );
      } finally {
        if (mountedRef.current && conversationAbortRef.current === controller) {
          conversationAbortRef.current = null;
        }
      }
    },
    [loadSavedAnalysis, onSyncRouteCase, runAuthedHistoryCall]
  );

  // Sync deep-link query (?conversation=<id>&analysis=<id>) on direct load, reload, Back/Forward
  useEffect(() => {
    if (!currentUid) return;
    const routeKey = `${currentUid}:${routeConversationId ?? ""}:${routeAnalysisId ?? ""}`;
    if (lastHandledRouteKeyRef.current === routeKey) return;

    if (!routeConversationId) {
      lastHandledRouteKeyRef.current = routeKey;
      return;
    }

    lastHandledRouteKeyRef.current = routeKey;
    const existing = conversations.find((c) => c.id === routeConversationId);

    if (existing) {
      void openConversation(existing, {
        explicitAnalysisId: routeAnalysisId,
        syncUrl: false,
      });
      return;
    }

    // Conversation may not be in the first 20 items (or may be invalid/deleted);
    // set active ID and verify access directly via the backend API.
    const synthetic: FraudConversation = {
      id: routeConversationId,
      title: `Hồ sơ ${routeConversationId.slice(0, 10)}`,
      created_at: "",
      updated_at: "",
      last_message_preview: "",
      active_analysis_id: routeAnalysisId,
      latest_analysis_id: routeAnalysisId,
      archived: false,
      schema_version: 1,
    };
    void openConversation(synthetic, {
      explicitAnalysisId: routeAnalysisId,
      syncUrl: false,
    });
  }, [
    conversations,
    currentUid,
    openConversation,
    routeAnalysisId,
    routeConversationId,
  ]);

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
        describeHistoryError(err, "Không thể tải thêm hồ sơ cũ hơn.")
      );
    } finally {
      if (mountedRef.current) setConversationsLoadingMore(false);
    }
  };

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
      onSyncRouteCase?.(created.id, null, false);
      setSyncState({
        status: "synced",
        message: "Đã tạo phiên kiểm tra mới",
        conversationId: created.id,
      });
    } catch (err) {
      if (!mountedRef.current) return;
      setConversationsError(
        describeHistoryError(err, "Không thể tạo phiên kiểm tra mới lúc này.")
      );
    } finally {
      if (mountedRef.current) setCreatingConversation(false);
    }
  };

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
        message: "Đang lưu vào lịch sử...",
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
        onSyncRouteCase?.(created.id, null, true);
        setSyncState({
          status: "synced",
          message: "Đã lưu phiên vào lịch sử",
          conversationId: created.id,
        });
      } catch (err) {
        if (!mountedRef.current) return;
        setSyncState({
          status: "error",
          message: describeHistoryError(
            err,
            "Đã có kết quả. Chưa lưu được vào lịch sử."
          ),
          canRetry: true,
        });
      }
    },
    [onSyncRouteCase, runAuthedHistoryCall]
  );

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
        message: "Đang lưu báo cáo vào lịch sử...",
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
        onSyncRouteCase?.(conversationId, analysisId, true);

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
            // Keep optimistic list quietly
          }
        })();

        setSyncState({
          status: "synced",
          message: "Đã lưu báo cáo vào lịch sử",
          conversationId,
        });
        return;
      }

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
          onSyncRouteCase?.(created.id, null, true);
          setSyncState({
            status: "synced",
            message: "Đã lưu phiên vào lịch sử",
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
          ? "Đã có kết quả. Chưa lưu được vào lịch sử."
          : describeHistoryError(
              lastError,
              "Đã có kết quả. Chưa đồng bộ được vào lịch sử."
            ),
        canRetry: true,
      });
    },
    [onSyncRouteCase, runAuthedHistoryCall]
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
    lastHandledRouteKeyRef.current = `${currentUid ?? ""}::`;
    setActiveConversationId(null);
    setActiveAnalysis(null);
    setActiveAnalysisId(null);
    setAnalysisError(null);
    setSyncState({ status: "idle" });
    setReport(null);
    setCheckedItems({});
    setReevalOpen(false);
    setReevalError(null);
    onSyncRouteCase?.(null, null, false);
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
        `Tối đa ${MAX_FRAUD_FILES} tệp mỗi lần phân tích (hiện có ${queuedFiles.length} tệp).`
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
    window.scrollTo({ top: 0, behavior: "auto" });
  };

  const handleStopWaiting = () => {
    abortRef.current?.abort();
    abortRef.current = null;
    setBusy(false);
    setError(
      "Đã dừng chờ phản hồi trên trình duyệt. Dữ liệu bạn đã nhập vẫn được giữ nguyên."
    );
  };

  const canSubmit = useMemo(() => {
    if (busy || reevalBusy) return false;
    if (inputMode === "file") return queuedFiles.length > 0;
    return contractText.trim().length > 0;
  }, [busy, reevalBusy, inputMode, queuedFiles.length, contractText]);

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

      setReport(analyzedReport);
      setReportDocType(resolvedDocType);
      setBusy(false);
      if (abortRef.current === controller) {
        abortRef.current = null;
      }

      window.requestAnimationFrame(() => {
        reportTopRef.current?.scrollIntoView({
          behavior: "auto",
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

  const reevalFields = useMemo(
    () => REEVAL_FIELDS_BY_TYPE[reportDocType] ?? [],
    [reportDocType]
  );

  const reevalInitialValues = useMemo(
    () => (report ? buildReevalDraft(reportDocType, report.document) : {}),
    [report, reportDocType]
  );

  const handleToggleReeval = () => {
    if (!report) return;
    if (!reevalOpen) {
      setReevalDraft(reevalInitialValues);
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
        const parsed = raw === "true" ? true : raw === "false" ? false : null;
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
        setError(null);
        setReevalError(err.message);
      } else if (err instanceof Error) {
        setReevalError(err.message);
      } else {
        setReevalError("Không thể đánh giá lại lúc này. Vui lòng thử lại.");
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
      const rankA = SEVERITY_RANK[a.severity] ?? 9;
      const rankB = SEVERITY_RANK[b.severity] ?? 9;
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
      ? raw.filter(
          (item): item is string =>
            typeof item === "string" && item.trim().length > 0
        )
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

  const commandCases = useMemo<CommandCaseItem[]>(
    () =>
      conversations.map((conv) => ({
        id: conv.id,
        label: conv.title,
        hint: `Hợp đồng · ${formatVietnamDateTime(conv.updated_at)}`,
        onSelect: () => void openConversation(conv, { syncUrl: true }),
      })),
    [conversations, openConversation]
  );

  const waitingSteps = useMemo<WaitingStep[]>(() => {
    const steps: WaitingStep[] = [
      inputMode === "file"
        ? {
            id: "fd-read",
            label: "Đọc và nhận diện nội dung tài liệu",
            speech:
              "ScamShield đang tiến hành đọc và nhận diện cấu trúc từng trang hợp đồng bạn tải lên...",
            afterSeconds: 0,
          }
        : {
            id: "fd-read",
            label: "Tiếp nhận nội dung hợp đồng",
            speech:
              "ScamShield đang tiến hành tiếp nhận và phân tách cấu trúc các điều khoản hợp đồng...",
            afterSeconds: 0,
          },
      {
        id: "fd-extract",
        label: "Trích xuất điều khoản và các bên ký kết",
        speech:
          "ScamShield đang tiến hành trích xuất tên đối tác, giá trị giao dịch, lãi suất và điều khoản ràng buộc...",
        afterSeconds: 3,
      },
    ];

    if (includeWeb) {
      steps.push({
        id: "fd-company",
        label: "Đối chiếu pháp nhân và cảnh báo công khai",
        speech:
          "ScamShield đang tiến hành tra cứu mã số thuế, tình trạng doanh nghiệp và cảnh báo lừa đảo công khai...",
        afterSeconds: 8,
      });
    }

    steps.push(
      {
        id: "fd-rules",
        label: "Chấm điểm rủi ro theo bộ quy tắc",
        speech:
          "ScamShield đang tiến hành rà soát các điều khoản bất lợi và chấm điểm rủi ro theo bộ quy tắc...",
        afterSeconds: includeWeb ? 13 : 8,
      },
      {
        id: "fd-summary",
        label: "Tổng hợp bằng chứng và danh mục xác minh",
        speech:
          "ScamShield đang tiến hành tổng hợp trích đoạn bằng chứng và lập danh mục cần xác minh cho bạn...",
        afterSeconds: includeWeb ? 19 : 14,
      }
    );

    return steps;
  }, [includeWeb, inputMode]);

  const currentChatbotReport = useMemo<ActivePageReport | null>(() => {
    if (!report) return null;
    const title = activeConversation?.title || "Báo cáo Kiểm tra hợp đồng";
    return {
      module: "fraud",
      title,
      conversationId: activeConversationId,
      analysisId: activeAnalysisId,
      report: report as unknown as Record<string, unknown>,
    };
  }, [activeAnalysisId, activeConversation?.title, activeConversationId, report]);

  useEffect(() => {
    onActiveReportChange?.(currentChatbotReport);
  }, [currentChatbotReport, onActiveReportChange]);

  useEffect(() => {
    return () => {
      onActiveReportChange?.(null);
    };
  }, [onActiveReportChange]);

  return (
    <WorkspaceShell
      activeNav="contracts"
      title="Kiểm tra hợp đồng"
      subtitle="Đọc điều khoản đầu tư, lao động hoặc thuê nhà và đối chiếu thông tin doanh nghiệp trước khi ký."
      breadcrumbCaseTitle={activeConversation?.title ?? null}
      session={session}
      onNavigate={onNavigate}
      onOpenAuth={onOpenAuth}
      onOpenCashflow={onOpenCashflow}
      onLogout={onLogout}
      loadedCasesForSearch={commandCases}
      topbarActions={
        <>
          <button
            type="button"
            className="ws-btn ws-btn-ghost ws-btn-sm"
            onClick={() => setHistoryDrawerOpen(true)}
          >
            <ClockCounterClockwise size={16} weight="regular" aria-hidden="true" />
            <span>
              Lịch sử
              {session && conversations.length > 0
                ? ` (${conversations.length})`
                : ""}
            </span>
          </button>
          <button
            type="button"
            className="ws-btn ws-btn-secondary ws-btn-sm"
            onClick={() => {
              if (onOpenChatbot) {
                onOpenChatbot(currentChatbotReport);
                return;
              }
              if (currentChatbotReport) {
                savePendingChatbotReport(currentChatbotReport);
                onNavigate(
                  buildChatbotReportUrl({
                    module: "fraud",
                    conversationId: currentChatbotReport.conversationId,
                    analysisId: currentChatbotReport.analysisId,
                    title: currentChatbotReport.title,
                  })
                );
              } else {
                onNavigate("/chatbot");
              }
            }}
          >
            <ChatCircleDots size={15} weight="regular" aria-hidden="true" />
            <span>Hỏi AI</span>
          </button>
          {report && (
            <>
              <button
                type="button"
                className="ws-btn ws-btn-secondary ws-btn-sm"
                onClick={() => window.print()}
              >
                <Printer size={15} weight="regular" aria-hidden="true" />
                <span>In báo cáo</span>
              </button>
              <button
                type="button"
                className="ws-btn ws-btn-primary ws-btn-sm"
                onClick={handleResetAll}
              >
                <FileMagnifyingGlass size={15} weight="bold" aria-hidden="true" />
                <span>Kiểm tra hợp đồng khác</span>
              </button>
            </>
          )}
        </>
      }
    >
      {/* Guest opening a deep-link case URL */}
      {!session && routeConversationId && (
        <div className="ws-callout is-accent" style={{ marginBottom: "16px" }}>
          <WarningCircle size={19} weight="fill" aria-hidden="true" />
          <div className="ws-callout-body">
            <strong>Hồ sơ này yêu cầu đăng nhập để mở lại.</strong>
            <span>
              Đăng nhập bằng tài khoản sở hữu hồ sơ để tải đúng phiên bản báo cáo
              từ đường dẫn hiện tại.
            </span>
            <div className="ws-callout-actions">
              <button
                type="button"
                className="ws-btn ws-btn-primary ws-btn-sm"
                onClick={() => onOpenAuth("login")}
              >
                <SignIn size={15} weight="regular" aria-hidden="true" />
                <span>Đăng nhập để mở hồ sơ</span>
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Flat Context & Sync Strip */}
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
          if (activeConversationId) {
            void loadSavedAnalysis(activeConversationId, analysisId, {
              scrollToReport: true,
              syncUrl: true,
            });
          }
        }}
        onRetrySync={handleRetrySync}
        onDismissSync={() => setSyncState({ status: "idle" })}
      />

      {/* Slide-over History Drawer */}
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
          void openConversation(conv, { closeDrawer: true, syncUrl: true })
        }
      />

      {/* Intake Workbench or Compact Source Bar */}
      {report && !intakeExpanded ? (
        <div className="wa-source-bar" aria-label="Tóm tắt nguồn hợp đồng">
          <div className="wa-source-bar-copy">
            <strong>{DOC_TYPE_LABELS[reportDocType] ?? reportDocType}</strong>
            <span>
              {typeof report.file_count === "number"
                ? `${report.file_count} tệp đã kiểm tra`
                : inputMode === "text" && contractText.trim().length > 0
                  ? `${contractText.trim().length.toLocaleString("vi-VN")} ký tự văn bản`
                  : "Đang xem báo cáo đã lưu"}
            </span>
          </div>
          <button
            type="button"
            className="ws-btn ws-btn-secondary ws-btn-sm"
            onClick={() => setIntakeExpanded(true)}
          >
            <span>Mở lại khung nhập liệu</span>
            <CaretDown size={14} weight="bold" aria-hidden="true" />
          </button>
        </div>
      ) : (
        <FraudIntakeForm
          contractTypes={CONTRACT_TYPES}
          contractType={contractType}
          onChangeContractType={setContractType}
          inputMode={inputMode}
          onChangeInputMode={setInputMode}
          queuedFiles={queuedFiles}
          totalBytes={totalBytes}
          isDragging={isDragging}
          fileInputRef={fileInputRef}
          onDragOver={handleDragOver}
          onDragLeave={handleDragLeave}
          onDrop={handleDrop}
          onFileInputChange={handleFileInputChange}
          onMoveFile={handleMoveFile}
          onRemoveFile={handleRemoveFile}
          onClearFiles={handleClearFiles}
          contractText={contractText}
          onChangeContractText={setContractText}
          onFillSampleText={() => {
            setContractText(SAMPLE_CONTRACT_TEXTS[contractType]);
            setError(null);
          }}
          includeWeb={includeWeb}
          onChangeIncludeWeb={setIncludeWeb}
          busy={busy}
          canSubmit={canSubmit}
          error={error}
          hasReport={Boolean(report)}
          onCollapseIntake={() => setIntakeExpanded(false)}
          onSubmit={handleSubmit}
        />
      )}

      {/* Analysis Progress Pop-up with Mascot Dialogue */}
      <WorkspaceWaitingPanel
        open={busy}
        title="Đang phân tích hợp đồng"
        steps={waitingSteps}
        onStopWaiting={handleStopWaiting}
      />

      {/* Structured Report & Evidence Workbench */}
      {report && !busy && (
        <div
          ref={reportTopRef}
          className="wa-report-anchor"
          style={{ marginTop: intakeExpanded ? "24px" : "0" }}
        >
          <FraudReportView
            report={report}
            reportDocType={reportDocType}
            docTypeLabel={DOC_TYPE_LABELS[reportDocType] ?? reportDocType}
            activeAnalysis={activeAnalysis}
            sortedRules={sortedRules}
            llmFindings={llmFindings}
            companyVerification={companyVerification}
            missingInfoList={missingInfoList}
            extractedSections={extractedSections}
            commitment={commitment}
            cashflowSummary={cashflowSummary}
            checkedItems={checkedItems}
            onToggleChecklist={toggleChecklistItem}
            onOpenCashflow={onOpenCashflow}
            formatMissingFieldLabel={formatMissingFieldLabel}
            reevalOpen={reevalOpen}
            reevalFields={reevalFields}
            reevalInitialValues={reevalInitialValues}
            reevalDraft={reevalDraft}
            reevalBusy={reevalBusy}
            reevalError={reevalError}
            onToggleReeval={handleToggleReeval}
            onChangeReevalField={(path, value) =>
              setReevalDraft((prev) => ({ ...prev, [path]: value }))
            }
            onSubmitReeval={handleReevaluateSubmit}
          />
        </div>
      )}
    </WorkspaceShell>
  );
}
