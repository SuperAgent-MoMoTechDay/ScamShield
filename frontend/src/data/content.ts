export interface MessageSegment {
  text: string;
  signalIndex?: number;
}

export interface DemoSignal {
  ruleId: string;
  text: string;
}

export interface DemoScenario {
  id: string;
  label: string;
  docTypeLabel: string;
  sourceLabel: string;
  rawMessage: string;
  segments: MessageSegment[];
  statusLabel: string;
  signals: DemoSignal[];
  nextStep: string;
}

export interface CashflowItem {
  id: string;
  name: string;
  amount: number;
  sharePercent: number;
  color: string;
  note: string;
  isLargestOutflow?: boolean;
}

export interface InvestmentScenario {
  id: string;
  label: string;
  investAmount: number;
  remainingLiquidity: number;
  liquidityAllocationPct: number;
  emergencyRunwayMonths: number;
  statusLabel: string;
  isWithinLimit: boolean;
  stressTitle: string;
  stressSummary: string;
  recommendation: string;
}

export interface FaqItem {
  id: string;
  question: string;
  answer: string;
}

export const NAV_LINKS = [
  { href: "#cach-hoat-dong", label: "Cách hoạt động" },
  { href: "#trai-nghiem", label: "Soi hợp đồng mẫu" },
  { href: "#tai-chinh-ca-nhan", label: "Dòng tiền cá nhân" },
  { href: "#cau-hoi-thuong-gap", label: "Câu hỏi thường gặp" },
] as const;

export const DEMO_SCENARIOS: DemoScenario[] = [
  {
    id: "investment-contract",
    label: "Hợp đồng đầu tư",
    docTypeLabel: "Hợp đồng hợp tác đầu tư",
    sourceLabel: "Trích đoạn mẫu · 3 điều khoản",
    rawMessage:
      "Hợp tác đầu tư kỳ hạn 12 tháng, cam kết lợi nhuận cố định 22%/năm và bảo toàn 100% vốn gốc. Tài sản bảo đảm bổ sung sau qua phụ lục; nhà đầu tư chuyển khoản vào Công ty TNHH Dịch vụ Thu Hộ Bến Xanh.",
    segments: [
      { text: "Hợp tác đầu tư kỳ hạn 12 tháng, " },
      {
        text: "cam kết lợi nhuận cố định 22%/năm và bảo toàn 100% vốn gốc",
        signalIndex: 1,
      },
      { text: ". Tài sản bảo đảm " },
      { text: "bổ sung sau qua phụ lục", signalIndex: 3 },
      { text: "; nhà đầu tư chuyển khoản vào " },
      { text: "Công ty TNHH Dịch vụ Thu Hộ Bến Xanh", signalIndex: 2 },
      { text: "." },
    ],
    statusLabel: "Có dấu hiệu rủi ro cao cần cảnh giác",
    signals: [
      {
        ruleId: "IC-R01",
        text: "Cam kết lợi nhuận cố định từ 20%/năm trở lên kèm bảo toàn vốn gốc — dấu hiệu rủi ro huy động vốn bất thường.",
      },
      {
        ruleId: "IC-P03",
        text: "Bên nhận tiền thanh toán khác với pháp nhân đứng tên ký hợp đồng.",
      },
      {
        ruleId: "IC-K04",
        text: "Tài sản bảo đảm mới ghi treo ở “phụ lục bổ sung sau”, chưa được định danh lúc ký.",
      },
    ],
    nextStep:
      "Tạm dừng chuyển tiền; yêu cầu văn bản ủy quyền thu hộ hợp lệ, phụ lục định danh tài sản bảo đảm và tra cứu mã số thuế pháp nhân.",
  },
  {
    id: "real-estate",
    label: "Hồ sơ bất động sản",
    docTypeLabel: "Hợp đồng đặt cọc chuyển nhượng",
    sourceLabel: "Trích đoạn mẫu · Sổ đỏ & Đặt cọc",
    rawMessage:
      "Chuyển nhượng thửa đất giá 2.400.000.000 ₫, đặt cọc trước 900.000.000 ₫ (37,5%). Bên mua thanh toán đủ 100% trước ngày 15/12, công chứng sang tên dự kiến ngày 25/12; tình trạng thế chấp ghi chưa đối chiếu.",
    segments: [
      { text: "Chuyển nhượng thửa đất giá 2.400.000.000 ₫, " },
      { text: "đặt cọc trước 900.000.000 ₫ (37,5%)", signalIndex: 1 },
      { text: ". Bên mua " },
      {
        text: "thanh toán đủ 100% trước ngày 15/12, công chứng sang tên dự kiến ngày 25/12",
        signalIndex: 2,
      },
      { text: "; " },
      { text: "tình trạng thế chấp ghi chưa đối chiếu", signalIndex: 3 },
      { text: "." },
    ],
    statusLabel: "Có dấu hiệu rủi ro cao cần cảnh giác",
    signals: [
      {
        ruleId: "RE-I03",
        text: "Tỷ lệ đặt cọc 37,5% vượt ngưỡng thông lệ 30%, rủi ro chiếm dụng vốn lớn trước khi công chứng.",
      },
      {
        ruleId: "RE-I05",
        text: "Hạn thanh toán đủ tiền rơi trước ngày ký công chứng sang tên.",
      },
      {
        ruleId: "RE-L04",
        text: "Quyền sở hữu và tình trạng thế chấp/tranh chấp chưa được xác minh thực tế.",
      },
    ],
    nextStep:
      "Đối chiếu bản gốc Giấy chứng nhận tại Văn phòng đăng ký đất đai, hạ tỷ lệ đặt cọc và chỉ thanh toán phần lớn khi ký công chứng.",
  },
  {
    id: "employment-contract",
    label: "Hợp đồng lao động",
    docTypeLabel: "Thỏa thuận nhận việc & thử việc",
    sourceLabel: "Trích đoạn mẫu · Tuyển dụng",
    rawMessage:
      "Ứng viên nhận việc nộp trước 2.500.000 ₫ phí đào tạo và đồng phục, bàn giao bản gốc CCCD trong thời gian thử việc 60 ngày với mức hưởng 70% lương chính thức.",
    segments: [
      { text: "Ứng viên nhận việc " },
      {
        text: "nộp trước 2.500.000 ₫ phí đào tạo và đồng phục",
        signalIndex: 1,
      },
      { text: ", " },
      { text: "bàn giao bản gốc CCCD", signalIndex: 2 },
      { text: " trong thời gian thử việc 60 ngày với mức " },
      { text: "hưởng 70% lương chính thức", signalIndex: 3 },
      { text: "." },
    ],
    statusLabel: "Có dấu hiệu rủi ro nghiêm trọng",
    signals: [
      {
        ruleId: "EMP-F01",
        text: "Yêu cầu người lao động đóng tiền trước khi đi làm — dấu hiệu phổ biến của lừa đảo tuyển dụng.",
      },
      {
        ruleId: "EMP-L01",
        text: "Yêu cầu giữ bản gốc giấy tờ tùy thân (CCCD), trái quy định Bộ luật Lao động.",
      },
      {
        ruleId: "EMP-C02",
        text: "Lương thử việc 70%, thấp hơn mức tối thiểu 85% lương chính thức.",
      },
    ],
    nextStep:
      "Không chuyển phí tuyển dụng trước khi nhận việc, từ chối giao bản gốc CCCD và xác minh mã số thuế doanh nghiệp tuyển dụng.",
  },
  {
    id: "rental-contract",
    label: "Hợp đồng thuê nhà",
    docTypeLabel: "Hợp đồng thuê phòng / căn hộ",
    sourceLabel: "Trích đoạn mẫu · Thuê ở",
    rawMessage:
      "Giá thuê 6.000.000 ₫/tháng, đặt cọc 24.000.000 ₫ (4 tháng) chuyển về tài khoản cá nhân môi giới khác tên chủ nhà. Tiền điện 5.200 ₫/kWh; chủ nhà có quyền lấy lại phòng bất cứ lúc nào không hoàn cọc.",
    segments: [
      { text: "Giá thuê 6.000.000 ₫/tháng, " },
      { text: "đặt cọc 24.000.000 ₫ (4 tháng)", signalIndex: 2 },
      { text: " chuyển về " },
      {
        text: "tài khoản cá nhân môi giới khác tên chủ nhà",
        signalIndex: 1,
      },
      { text: ". " },
      {
        text: "Tiền điện 5.200 ₫/kWh; chủ nhà có quyền lấy lại phòng bất cứ lúc nào không hoàn cọc",
        signalIndex: 3,
      },
      { text: "." },
    ],
    statusLabel: "Có dấu hiệu rủi ro cao cần cảnh giác",
    signals: [
      {
        ruleId: "RNT-P02",
        text: "Bên nhận tiền cọc khác với chủ nhà đứng tên trên hợp đồng.",
      },
      {
        ruleId: "RNT-F02",
        text: "Tiền đặt cọc tương đương 4 tháng tiền thuê, vượt ngưỡng cảnh báo 3 tháng.",
      },
      {
        ruleId: "RNT-TERM",
        text: "Giá điện 5.200 ₫/kWh vượt mốc tham chiếu 4.500 ₫/kWh và có điều khoản đơn phương lấy lại phòng không hoàn cọc.",
      },
    ],
    nextStep:
      "Kiểm tra giấy tờ chứng minh quyền sở hữu của chủ nhà, xác nhận ủy quyền nhận tiền và sửa điều khoản hoàn cọc trước khi chuyển tiền.",
  },
];

export const HOW_IT_WORKS_STEPS = [
  {
    step: "01",
    title: "Trích xuất dữ kiện từ hồ sơ",
    description:
      "Đọc nội dung hợp đồng bất động sản, đầu tư, lao động hoặc thuê nhà thành các trường có cấu trúc và tự động đánh dấu khi điều khoản giữa các trang mâu thuẫn nhau.",
    demoCueLabel: "4 nhóm hồ sơ hỗ trợ",
    demoCueText: "Bất động sản · Đầu tư · Lao động · Thuê nhà",
  },
  {
    step: "02",
    title: "Đối chiếu bộ quy tắc rủi ro",
    description:
      "Kiểm tra các điều kiện cụ thể theo đúng loại văn bản như tỷ lệ đặt cọc, lãi suất cam kết, bên nhận tiền, điều khoản giữ giấy tờ hoặc phụ lục tài sản bảo đảm.",
    demoCueLabel: "Mã quy tắc kèm bằng chứng",
    demoCueText: "IC-R01 · RE-I03 · EMP-F01 · RNT-P02",
  },
  {
    step: "03",
    title: "Đo sức chịu tải dòng tiền & xác minh",
    description:
      "Đặt khoản dự định xuống tiền cạnh quỹ dự phòng cá nhân, chạy kịch bản stress test và nhận danh sách các điểm cần đối chiếu thực tế trước khi ký.",
    demoCueLabel: "Đầu ra trước khi xuống tiền",
    demoCueText: "Quỹ dự phòng còn lại · Mức đầu tư gợi ý · Checklist xác minh",
  },
] as const;

export const CASHFLOW_OVERVIEW = {
  monthLabel: "Hồ sơ mẫu theo tháng",
  monthlyIncome: 25_000_000,
  monthlyOutflow: 18_000_000,
  monthlySurplus: 7_000_000,
  debtToIncomePct: 14.0,
  currentLiquidity: 126_000_000,
  minReserveMonths: 6,
  minReserveAmount: 108_000_000,
  suggestedMaxInvestment: 18_000_000,
} as const;

export const CASHFLOW_BREAKDOWN: CashflowItem[] = [
  {
    id: "essential",
    name: "Chi thiết yếu",
    amount: 10_000_000,
    sharePercent: 40.0,
    color: "#60A5FA",
    note: "Nhà ở, ăn uống, điện nước sinh hoạt",
    isLargestOutflow: true,
  },
  {
    id: "non-essential",
    name: "Chi không thiết yếu",
    amount: 4_500_000,
    sharePercent: 18.0,
    color: "#A78BFA",
    note: "Giải trí, mua sắm linh hoạt",
  },
  {
    id: "repay",
    name: "Trả nợ hàng tháng",
    amount: 3_500_000,
    sharePercent: 14.0,
    color: "#94A3B8",
    note: "Tỷ lệ trả nợ / thu nhập (DTI): 14,0%",
  },
  {
    id: "surplus",
    name: "Thặng dư tích lũy",
    amount: 7_000_000,
    sharePercent: 28.0,
    color: "#2DD4BF",
    note: "Phần dư sau chi tiêu & trả nợ mỗi tháng",
  },
];

export const INVESTMENT_SCENARIOS: InvestmentScenario[] = [
  {
    id: "safe-tier",
    label: "Xuống tiền 15.000.000 ₫",
    investAmount: 15_000_000,
    remainingLiquidity: 111_000_000,
    liquidityAllocationPct: 11.9,
    emergencyRunwayMonths: 6.2,
    statusLabel: "Trong ngưỡng dự phòng an toàn",
    isWithinLimit: true,
    stressTitle: "Stress test (thu nhập -20%, chi tiêu +10%)",
    stressSummary:
      "Thặng dư bị nén từ 7.000.000 ₫ còn +550.000 ₫/tháng; quỹ dự phòng vẫn giữ 6,2 tháng chi tiêu & trả nợ.",
    recommendation:
      "Khoản 15.000.000 ₫ nằm dưới mức đầu tư tối đa khuyến nghị (18.000.000 ₫) để giữ tối thiểu 6 tháng dự phòng (108.000.000 ₫).",
  },
  {
    id: "over-limit",
    label: "Đặt cọc 54.000.000 ₫",
    investAmount: 54_000_000,
    remainingLiquidity: 72_000_000,
    liquidityAllocationPct: 42.9,
    emergencyRunwayMonths: 4.0,
    statusLabel: "Vượt ngưỡng dự phòng khuyến nghị",
    isWithinLimit: false,
    stressTitle: "Stress test (thu nhập -20%, chi tiêu +10%)",
    stressSummary:
      "Thanh khoản giảm còn 72.000.000 ₫ (4,0 tháng dự phòng), thấp hơn mốc tối thiểu 6 tháng nếu phát sinh sự cố.",
    recommendation:
      "Khoản 54.000.000 ₫ cao hơn mức gợi ý 18.000.000 ₫. Nên cân nhắc giảm số tiền xuống một lần hoặc tích lũy thêm trước khi cam kết.",
  },
];

export const CONTROL_PRINCIPLES = [
  {
    title: "Mỗi cảnh báo gắn mã quy tắc và bằng chứng cụ thể",
    description:
      "Thay vì kết luận mơ hồ, bộ quy tắc chỉ rõ điều khoản hay trường thông tin nào kích hoạt cảnh báo để bạn tự đối chiếu trên văn bản gốc.",
  },
  {
    title: "Bắt mâu thuẫn dữ kiện thay vì tự đoán số liệu",
    description:
      "Khi cùng một hợp đồng có hai điều khoản lệch nhau (như khác mức lãi suất, lệch tên chủ hoặc số thửa), hệ thống đánh dấu rõ điểm mâu thuẫn thay vì tự chọn một con số.",
  },
  {
    title: "Hỗ trợ kiểm tra thêm, không thay bạn kết luận pháp lý",
    description:
      "Kết quả rà soát và danh sách xác minh chỉ là căn cứ tham khảo trước khi hành động. Chưa thấy dấu hiệu rủi ro không đồng nghĩa hợp đồng đã an toàn tuyệt đối.",
  },
  {
    title: "Tách biệt dữ liệu cá nhân và bản minh họa trên trang",
    description:
      "Trong kiến trúc tài khoản, mỗi người dùng chỉ truy cập hồ sơ dòng tiền của đúng mình và mật khẩu không lưu vào hồ sơ. Trên trang giới thiệu này, mọi tương tác chỉ dùng dữ liệu mẫu tại trình duyệt.",
  },
] as const;

export const FAQ_ITEMS: FaqItem[] = [
  {
    id: "faq-doc-types",
    question: "ScamSheild hiện hỗ trợ kiểm tra những loại hợp đồng nào?",
    answer:
      "Hệ thống tập trung vào bốn nhóm giấy tờ tài chính phổ biến với người dùng Việt Nam: hồ sơ bất động sản (sổ đỏ, đặt cọc, mua bán), hợp đồng đầu tư/góp vốn, hợp đồng lao động và hợp đồng thuê nhà.",
  },
  {
    id: "faq-certainty",
    question: "ScamSheild có kết luận chắc chắn một hợp đồng là lừa đảo không?",
    answer:
      "Không. ScamSheild kết hợp trích xuất dữ kiện và bộ quy tắc để chỉ ra các điều khoản bất lợi, thiếu sót hoặc mâu thuẫn kèm danh sách cần xác minh. Quyết định kiểm chứng và giao dịch luôn thuộc về bạn.",
  },
  {
    id: "faq-demo-data",
    question: "Bản demo trên trang này có gửi tài liệu thật của tôi ra ngoài không?",
    answer:
      "Chưa. Toàn bộ trích đoạn hợp đồng và kịch bản dòng tiền trên landing page đều là dữ liệu minh họa chạy trực tiếp trên trình duyệt, không tải tệp lên máy chủ và không mở liên kết lạ.",
  },
  {
    id: "faq-cashflow",
    question: "Phần dòng tiền cá nhân giúp gì trước khi tôi xuống tiền đầu tư?",
    answer:
      "Từ sáu chỉ số cơ bản (thu nhập, chi thiết yếu, chi không thiết yếu, trả nợ, thanh khoản và số tiền dự định đầu tư), phần phân tích tính quỹ dự phòng còn lại, mô phỏng stress test khi thu nhập giảm/chi phí tăng và gợi ý mức đầu tư tối đa phù hợp, bên cạnh nhu cầu tra cứu tham khảo thông tin cổ phiếu và giá vàng theo ngày.",
  },
];

export function formatVnd(amount: number): string {
  return `${amount.toLocaleString("vi-VN")} ₫`;
}
