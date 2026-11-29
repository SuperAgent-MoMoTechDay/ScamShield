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

export interface CoreModule {
  id: string;
  index: string;
  name: string;
  viTitle: string;
  description: string;
  tags: readonly string[];
  actionHref: string;
  actionLabel: string;
}

export interface UspItem {
  id: string;
  index: string;
  title: string;
  description: string;
}

export const NAV_LINKS = [
  { href: "#he-sinh-thai", label: "5 Module" },
  { href: "#diem-khac-biet", label: "Điểm khác biệt" },
  { href: "#trai-nghiem", label: "Kiểm tra rủi ro" },
  { href: "#tai-chinh-ca-nhan", label: "Dòng tiền cá nhân" },
  { href: "#cau-hoi-thuong-gap", label: "FAQ" },
] as const;

export const HERO_METRICS = [
  {
    value: "05",
    label: "Module tài chính",
  },
  {
    value: "AI + Quant",
    label: "Phân tích thông minh",
  },
  {
    value: "Risk-first",
    label: "Ưu tiên quản trị rủi ro",
  },
] as const;

export const CORE_PILLARS = [
  {
    id: "intelligence",
    name: "Intelligence",
    viLabel: "Hiểu cơ hội đầu tư",
  },
  {
    id: "personalization",
    name: "Personalization",
    viLabel: "Phù hợp với từng cá nhân",
  },
  {
    id: "protection",
    name: "Protection",
    viLabel: "Nhận diện và quản trị rủi ro",
  },
] as const;

export const CORE_MODULES: CoreModule[] = [
  {
    id: "gold-intelligence",
    index: "01",
    name: "Gold Intelligence",
    viTitle: "Đầu tư vàng dựa trên dữ liệu",
    description:
      "Kết hợp phân tích định lượng và dòng tiền cá nhân để đánh giá cơ hội đầu tư vàng, cân nhắc thời điểm, mức độ rủi ro và khả năng phân bổ vốn phù hợp.",
    tags: ["Personal Cash Flow", "Quantitative Analysis", "Gold Investment"],
    actionHref: "#tai-chinh-ca-nhan",
    actionLabel: "Xem phân bổ dòng tiền",
  },
  {
    id: "equity-intelligence",
    index: "02",
    name: "Equity Intelligence",
    viTitle: "Phân tích cổ phiếu thông minh",
    description:
      "Kết hợp dữ liệu thị trường, phương pháp phân tích định lượng và năng lực tài chính cá nhân để hỗ trợ lựa chọn cơ hội đầu tư cổ phiếu có cơ sở, thay vì chạy theo cảm tính.",
    tags: [
      "Quantitative Finance",
      "Stock Analysis",
      "Personalized Investment",
    ],
    actionHref: "#tai-chinh-ca-nhan",
    actionLabel: "Đo năng lực tài chính",
  },
  {
    id: "real-estate-intelligence",
    index: "03",
    name: "Real Estate Intelligence",
    viTitle: "Thẩm định đầu tư bất động sản",
    description:
      "Ứng dụng AI phân tích hồ sơ, giấy tờ và thông tin bất động sản nhằm hỗ trợ đánh giá cơ hội đầu tư, nhận diện các dấu hiệu bất thường và rủi ro tiềm ẩn trước khi xuống tiền.",
    tags: [
      "Document Intelligence",
      "Real Estate Due Diligence",
      "Risk Assessment",
    ],
    actionHref: "#ra-soat-bds",
    actionLabel: "Thẩm định hồ sơ BĐS",
  },
  {
    id: "fraud-intelligence",
    index: "04",
    name: "Fraud Intelligence",
    viTitle: "Nhận diện rủi ro và dấu hiệu lừa đảo",
    description:
      "Sử dụng AI để phân tích hợp đồng đầu tư, trích xuất thông tin quan trọng, phát hiện điều khoản đáng ngờ, cam kết lợi nhuận bất thường và các dấu hiệu rủi ro tài chính.",
    tags: [
      "AI Contract Analysis",
      "Scam Detection",
      "Financial Fraud Prevention",
    ],
    actionHref: "#trai-nghiem",
    actionLabel: "Thử kiểm tra hợp đồng",
  },
  {
    id: "student-investment-advisor",
    index: "05",
    name: "Student Investment Advisor",
    viTitle: "Định hướng đầu tư dành cho sinh viên",
    description:
      "Hỗ trợ sinh viên tiếp cận các hình thức đầu tư phù hợp với nguồn vốn hạn chế, năng lực tài chính và mức độ chấp nhận rủi ro, đồng thời cảnh báo những hình thức đầu tư có dấu hiệu lừa đảo.",
    tags: [
      "Financial Literacy",
      "Student Finance",
      "Investment Advisory",
      "Scam Awareness",
    ],
    actionHref: "#tai-chinh-ca-nhan",
    actionLabel: "Khám phá dòng tiền cá nhân",
  },
];

export const USP_ITEMS: UspItem[] = [
  {
    id: "personalized-financial-intelligence",
    index: "01",
    title: "Personalized Financial Intelligence",
    description:
      "Phân tích đầu tư gắn với tình hình tài chính thực tế của từng người dùng, thay vì đưa ra lời khuyên chung chung.",
  },
  {
    id: "quantitative-driven-decisions",
    index: "02",
    title: "Quantitative-Driven Decisions",
    description:
      "Kết hợp dữ liệu và các phương pháp phân tích định lượng để hỗ trợ ra quyết định đầu tư.",
  },
  {
    id: "ai-document-intelligence",
    index: "03",
    title: "AI Document Intelligence",
    description:
      "Chuyển đổi hợp đồng và hồ sơ tài chính phức tạp thành những thông tin rủi ro dễ hiểu.",
  },
  {
    id: "risk-aware-investment",
    index: "04",
    title: "Risk-Aware Investment",
    description:
      "Đặt khả năng quản trị rủi ro song song với việc tìm kiếm cơ hội sinh lời.",
  },
];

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
    title: "Cá nhân hóa từ năng lực tài chính thực tế",
    description:
      "Bắt đầu từ dòng tiền cá nhân (thu nhập, chi tiêu, nợ, thanh khoản và ngưỡng dự phòng) để xác định phạm vi vốn an toàn phù hợp cho từng nhà đầu tư và sinh viên.",
    demoCueLabel: "Trụ cột Personalization",
    demoCueText: "Personal Cash Flow · Stress Test · Mức phân bổ vốn",
  },
  {
    step: "02",
    title: "Phân tích định lượng & AI Document Intelligence",
    description:
      "Kết hợp dữ liệu thị trường vàng, cổ phiếu bằng phương pháp định lượng cùng AI trích xuất hồ sơ bất động sản và hợp đồng thành các trường dữ kiện có cấu trúc.",
    demoCueLabel: "Trụ cột Intelligence",
    demoCueText: "Gold · Equity · Real Estate · AI Contract Analysis",
  },
  {
    step: "03",
    title: "Nhận diện rủi ro & phòng vệ trước khi xuống tiền",
    description:
      "Đối chiếu bộ quy tắc rủi ro, chỉ ra cam kết lợi nhuận bất thường hoặc điều khoản mâu thuẫn kèm checklist xác minh để bạn ra quyết định có cơ sở hơn.",
    demoCueLabel: "Trụ cột Protection",
    demoCueText: "Scam Detection · Due Diligence · Checklist xác minh",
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
      "Thay vì kết luận mơ hồ, hệ thống chỉ rõ điều khoản hay trường dữ kiện nào kích hoạt cảnh báo để bạn tự đối chiếu trực tiếp trên văn bản và dữ liệu gốc.",
  },
  {
    title: "Bắt mâu thuẫn dữ kiện thay vì tự đoán số liệu",
    description:
      "Khi hồ sơ bất động sản hoặc hợp đồng có hai thông tin lệch nhau (lãi suất, tên chủ sở hữu, số thửa hoặc lịch thanh toán), hệ thống đánh dấu rõ điểm mâu thuẫn thay vì suy đoán.",
  },
  {
    title: "Hỗ trợ quyết định có cơ sở, không cam kết lợi nhuận tuyệt đối",
    description:
      "Phân tích định lượng, thẩm định hồ sơ và checklist xác minh là căn cứ tham khảo giúp quản trị rủi ro. Chưa thấy dấu hiệu rủi ro không đồng nghĩa khoản đầu tư an toàn tuyệt đối.",
  },
  {
    title: "Tách biệt dữ liệu cá nhân và bản minh họa trên trang",
    description:
      "Trong kiến trúc tài khoản, mỗi người dùng chỉ truy cập hồ sơ dòng tiền của đúng mình và mật khẩu không lưu vào hồ sơ. Bản minh họa tương tác trên trang chạy bằng dữ liệu mẫu tại trình duyệt.",
  },
] as const;

export const FAQ_ITEMS: FaqItem[] = [
  {
    id: "faq-modules",
    question: "ScamShield bao gồm những module chủ lực nào?",
    answer:
      "ScamShield tích hợp 5 module trong cùng một nền tảng Financial Intelligence: Gold Intelligence (đầu tư vàng dựa trên dữ liệu), Equity Intelligence (phân tích cổ phiếu định lượng), Real Estate Intelligence (thẩm định hồ sơ bất động sản), Fraud Intelligence (phân tích hợp đồng và nhận diện dấu hiệu lừa đảo) và Student Investment Advisor (định hướng đầu tư an toàn cho sinh viên).",
  },
  {
    id: "faq-not-chatbot",
    question:
      "ScamShield khác gì so với một chatbot AI hỏi đáp tài chính thông thường?",
    answer:
      "Thay vì chỉ sinh câu trả lời chung chung bằng LLM, ScamShield kết hợp 4 lớp năng lực: cá nhân hóa theo dòng tiền thực tế của người dùng, phân tích định lượng dựa trên dữ liệu thị trường, AI Document Intelligence trích xuất và đối chiếu quy tắc trên hợp đồng/hồ sơ, và tư duy Risk-first đặt quản trị rủi ro song hành cùng cơ hội sinh lời.",
  },
  {
    id: "faq-certainty",
    question:
      "ScamShield có cam kết sinh lời hay khẳng định tuyệt đối một hợp đồng là lừa đảo không?",
    answer:
      "Không. ScamShield không đưa ra cam kết lợi nhuận hay kết luận pháp lý thay thế chuyên gia. Hệ thống cung cấp dữ kiện định lượng, chỉ ra các điều khoản bất thường, mâu thuẫn và danh sách cần xác minh để bạn tự đưa ra quyết định tài chính có cơ sở hơn.",
  },
  {
    id: "faq-audience",
    question:
      "Sinh viên có vốn nhỏ hoặc người mới đầu tư có dùng được ScamShield không?",
    answer:
      "Có. Module Student Investment Advisor kết hợp cùng phân tích dòng tiền cá nhân giúp sinh viên và người mới hiểu rõ ngưỡng dự phòng an toàn, tiếp cận các hình thức đầu tư phù hợp với số vốn hạn chế và sớm nhận diện các mô hình huy động vốn hoặc việc làm có dấu hiệu lừa đảo.",
  },
];

export function formatVnd(amount: number): string {
  return `${amount.toLocaleString("vi-VN")} ₫`;
}
