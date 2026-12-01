import type { StockSuitabilityStatus } from "../../api/market";
import type { BadgeTone } from "../workspace/StatusBadge";

export interface LabelMeta {
  label: string;
  tone: BadgeTone;
}

export const SUITABILITY_META: Record<StockSuitabilityStatus, LabelMeta & { headline: string }> = {
  SUITABLE: {
    label: "Phù hợp ví tiền",
    tone: "positive",
    headline: "Mức tiền này nằm trong vùng an toàn và chưa thấy cảnh báo rủi ro nổi bật",
  },
  CAUTION: {
    label: "Cần cân nhắc kỹ",
    tone: "warning",
    headline: "Có vài điểm cần chú ý về quy mô tiền mua, lô giao dịch hoặc độ biến động giá",
  },
  NOT_SUITABLE: {
    label: "Chưa phù hợp lúc này",
    tone: "danger",
    headline: "Mức tiền này hơi quá sức với dòng tiền hiện tại hoặc cổ phiếu đang biến động cao",
  },
  BLOCKED: {
    label: "Không nên mua lúc này",
    tone: "danger",
    headline: "Số tiền dự định mua vượt quá tiền mặt sẵn có hoặc thu chi hàng tháng đang bị âm",
  },
};

export const TREND_META: Record<string, LabelMeta> = {
  STRONG_UPTREND: { label: "Đang tăng mạnh", tone: "positive" },
  UPTREND: { label: "Đang có đà tăng", tone: "positive" },
  RECOVERY: { label: "Đang hồi phục dần", tone: "accent" },
  PULLBACK: { label: "Đang chững nhẹ", tone: "warning" },
  SIDEWAYS: { label: "Đi ngang ổn định", tone: "neutral" },
  DOWNTREND: { label: "Đang giảm giá", tone: "danger" },
  STRONG_DOWNTREND: { label: "Đang giảm mạnh", tone: "danger" },
};

export const RISK_TIER_META: Record<string, LabelMeta> = {
  LOW: { label: "Ít biến động", tone: "positive" },
  MEDIUM: { label: "Biến động vừa", tone: "warning" },
  HIGH: { label: "Biến động mạnh", tone: "danger" },
  UNKNOWN: { label: "Chưa đủ dữ liệu", tone: "neutral" },
};

export const BETA_PROFILE_META: Record<string, LabelMeta> = {
  DEFENSIVE: { label: "Phòng thủ (ít nhạy thị trường)", tone: "positive" },
  MARKET_LIKE: { label: "Đi sát nhịp VN-Index", tone: "neutral" },
  HIGH_BETA_SPECULATIVE: { label: "Nhạy sóng mạnh", tone: "warning" },
  UNKNOWN: { label: "Chưa xác định", tone: "neutral" },
};

export const SPREAD_SIGNAL_META: Record<string, LabelMeta> = {
  OVEREXTENDED_ABOVE_MARKET: {
    label: "Tăng nóng nhanh hơn thị trường",
    tone: "danger",
  },
  OUTPERFORMING: {
    label: "Khỏe hơn thị trường chung",
    tone: "positive",
  },
  IN_LINE_WITH_MARKET: {
    label: "Đi cùng nhịp thị trường",
    tone: "neutral",
  },
  UNDERPERFORMING: {
    label: "Yếu hơn thị trường chung",
    tone: "warning",
  },
  OVERSOLD_BELOW_MARKET: {
    label: "Giảm sâu hơn thị trường nhiều",
    tone: "warning",
  },
  UNKNOWN: {
    label: "Chưa đủ dữ liệu",
    tone: "neutral",
  },
};

export const GARCH_REGIME_META: Record<string, LabelMeta> = {
  CALM: { label: "Đang êm hơn bình thường", tone: "positive" },
  NORMAL: { label: "Rung lắc bình thường", tone: "neutral" },
  ELEVATED: { label: "Đang rung lắc mạnh hơn bình thường", tone: "danger" },
  UNKNOWN: { label: "Chưa xác định", tone: "neutral" },
};

export const RSI_ZONE_META: Record<string, LabelMeta> = {
  OVERBOUGHT: { label: "Mua quá nóng", tone: "danger" },
  OVERSOLD: { label: "Bị bán mạnh", tone: "warning" },
  NEUTRAL: { label: "Cân bằng", tone: "neutral" },
  UNKNOWN: { label: "—", tone: "neutral" },
};

export const MEMO_STANCE_META: Record<string, LabelMeta> = {
  POSITIVE: { label: "Khả quan có kiểm soát", tone: "positive" },
  NEUTRAL: { label: "Trung lập, nên theo dõi thêm", tone: "accent" },
  CAUTIOUS: { label: "Thận trọng", tone: "warning" },
  AVOID: { label: "Nên đứng ngoài quan sát", tone: "danger" },
};

export const SEVERITY_META: Record<string, LabelMeta> = {
  critical: { label: "Cần dừng lại", tone: "danger" },
  high: { label: "Rủi ro cao", tone: "danger" },
  medium: { label: "Lưu ý thêm", tone: "warning" },
  low: { label: "Thông tin", tone: "neutral" },
};

export const STOCK_HELP = {
  safeCap:
    "Mức tiền tối đa nên cân nhắc cho riêng mã này, tính từ phần tiền nhàn rỗi vượt quỹ dự phòng 6 tháng nhân với hệ số an toàn của cổ phiếu.",
  orderReality:
    "Trên sàn chứng khoán Việt Nam, lệnh chuẩn mua theo từng lô 100 cổ phiếu. Phí mua ước tính 0,15%, khi bán thêm ~0,25% phí và thuế, tiền về sau 2,5 ngày làm việc (T+2.5).",
  emergencyRunway:
    "Số tháng bạn vẫn đủ tiền mặt trang trải chi phí thiết yếu và trả nợ sau khi trích tiền mua cổ phiếu. Mốc an toàn phổ biến là từ 6 tháng trở lên.",
  badMonthLoss:
    "Mức tạm lỗ trung bình nếu bạn rơi vào 5% số tháng giảm giá mạnh nhất (kết hợp cả dữ liệu lịch sử và mô phỏng 5.000 kịch bản, lấy mức thận trọng hơn).",
  doubleShock:
    "Giả lập tình huống thu nhập hàng tháng bị sụt giảm và chi phí sinh hoạt tăng lên cùng lúc cổ phiếu giảm mạnh, để xem bạn có bị ép bán cắt lỗ lấy tiền tiêu hay không.",
  dti: "Tỷ lệ tiền trả nợ hàng tháng trên tổng thu nhập (DTI). Dưới 35% là khá nhẹ; từ 40% trở lên là áp lực nợ cao, nên tránh cổ phiếu biến động mạnh.",
  stabilityScore:
    "Thang điểm 0–100 đo mức độ êm của giá cổ phiếu, tổng hợp từ đợt giảm sâu nhất 1 năm, độ rung lắc dự báo, rủi ro tháng xấu và độ nhạy theo VN-Index. Điểm càng cao giá càng ít giật mạnh.",
  beta: "Đo độ nhạy của cổ phiếu theo VN-Index. Dưới 0,8 là cổ phiếu phòng thủ (ít bị kéo theo thị trường); quanh 1 là đi sát thị trường; trên 1,2 là nhạy sóng, tăng nhanh nhưng giảm cũng sâu.",
  maxDrawdown:
    "Mức sụt giảm lớn nhất từ đỉnh xuống đáy từng xảy ra trong 1 năm qua. Giúp bạn hình dung khoản tạm lỗ nặng nhất nếu lỡ mua đúng vùng giá đỉnh.",
  sharpe:
    "So sánh mức sinh lời đạt được với rủi ro biến động phải chịu (sau khi trừ lãi suất gửi tiết kiệm khoảng 4,5%/năm). Trên 1 là hiệu quả tốt; dưới 0 nghĩa là kém hơn gửi tiết kiệm.",
  monteCarlo:
    "Mô phỏng 5.000 tình huống giá có thể diễn ra trong 21 phiên giao dịch tới (1 tháng), có tính đến biên độ trần/sàn của sàn chứng khoán Việt Nam.",
  varVsCvar:
    "Ngưỡng 95% số tháng là mức lỗ bạn hiếm khi vượt qua trong tháng bình thường; Trung bình 5% tháng xấu (CVaR) là mức lỗ trung bình nếu chẳng may rơi vào những tháng giảm sâu nhất.",
  fomoRadar:
    "So sánh sức mạnh tăng giá của cổ phiếu với VN-Index trong 20 phiên gần nhất. Nếu vượt quá +2 độ lệch chuẩn (Z-Score), giá đang kéo nóng tách khỏi thị trường và dễ gặp nhịp chốt lời ngược.",
  garchVol:
    "Ước tính biên độ dao động giá dự kiến cho 1 tháng tới dựa trên trạng thái rung lắc gần đây (mô hình GARCH). Nếu cao hơn nhiều so với mức trung bình dài hạn, cổ phiếu đang vào nhịp giật mạnh.",
  rsi: "Chỉ báo nhịp mua/bán ngắn hạn (RSI 14 phiên, thang 0–100). Trên 70 là đang mua quá nóng dễ điều chỉnh; dưới 30 là bị bán mạnh; 40–65 là vùng cân bằng.",
  maOverlay:
    "Đường giá đóng cửa trung bình 20 phiên (~1 tháng) và 50 phiên (~2,5 tháng). Giá nằm trên các đường này thường cho thấy lực đỡ tốt hơn.",
  pillarValuation:
    "Đánh giá giá cổ phiếu hiện tại đang rẻ hay đắt (qua P/E, P/B) so với các doanh nghiệp cùng ngành và mức lịch sử 3 năm của chính công ty.",
  pillarProfitability:
    "Đo hiệu quả tạo ra lợi nhuận từ vốn và tài sản của doanh nghiệp (ROE, ROA, biên lợi nhuận hoặc biên lãi ròng với ngân hàng).",
  pillarGrowth:
    "Đo đà tăng trưởng doanh thu và lợi nhuận sau thuế trong 4 quý gần nhất so với cùng kỳ năm trước.",
  pillarSafety:
    "Đo sức khỏe bảng cân đối và dòng tiền thực (tỷ lệ nợ vay, dòng tiền kinh doanh, hoặc chất lượng nợ xấu và bộ đệm dự phòng với ngân hàng).",
} as const;

export function getRegimeLabel(regime: string | undefined): string {
  if (regime === "BANK") return "Ngân hàng";
  if (regime === "SECURITIES") return "Công ty chứng khoán";
  return "Doanh nghiệp";
}

export interface KeyRatioRow {
  key: string;
  label: string;
  value: string;
  help: string;
}

const numFmt = new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 2 });
const intFmt = new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 0 });

export function formatSignedPct(val: number | null | undefined): string {
  if (val == null || !Number.isFinite(val)) return "—";
  const prefix = val > 0 ? "+" : "";
  return `${prefix}${numFmt.format(val)}%`;
}

export function formatPct(val: number | null | undefined): string {
  if (val == null || !Number.isFinite(val)) return "—";
  return `${numFmt.format(val)}%`;
}

export function formatBillionVnd(val: number | null | undefined): string {
  if (val == null || !Number.isFinite(val)) return "—";
  return `${numFmt.format(val / 1e9)} tỷ ₫`;
}

export function getKeyRatioRows(
  regime: string | undefined,
  ratios: Record<string, number | null> | null | undefined,
): KeyRatioRow[] {
  if (!ratios) return [];
  const fmtX = (v: number | null | undefined) =>
    v == null || !Number.isFinite(v) ? "—" : `${numFmt.format(v)} lần`;
  const fmtVnd = (v: number | null | undefined) =>
    v == null || !Number.isFinite(v) ? "—" : `${intFmt.format(Math.round(v))} ₫`;

  const commonTop: KeyRatioRow[] = [
    {
      key: "pe",
      label: "Giá / Lợi nhuận (P/E)",
      value: fmtX(ratios.pe),
      help: "Cho biết cần bao nhiêu năm lợi nhuận hiện tại để hoàn vốn ở mức giá này. Thấp hơn trung bình ngành thường có biên an toàn tốt hơn, nhưng P/E âm nghĩa là công ty đang lỗ.",
    },
    {
      key: "pb",
      label: "Giá / Giá trị sổ sách (P/B)",
      value: fmtX(ratios.pb),
      help: "So sánh giá thị trường với phần tài sản ròng trên sổ sách của doanh nghiệp. Rất quan trọng khi đánh giá ngân hàng và công ty chứng khoán.",
    },
    {
      key: "eps_ttm_vnd",
      label: "Lợi nhuận trên mỗi cổ phiếu (EPS)",
      value: fmtVnd(ratios.eps_ttm_vnd),
      help: "Số tiền lợi nhuận sau thuế mà doanh nghiệp tạo ra cho mỗi cổ phiếu trong 4 quý gần nhất.",
    },
    {
      key: "roe_pct",
      label: "Hiệu quả dùng vốn chủ (ROE)",
      value: formatPct(ratios.roe_pct),
      help: "Cứ 100 đồng vốn chủ sở hữu tạo ra bao nhiêu đồng lợi nhuận sau thuế mỗi năm. Doanh nghiệp tốt thường duy trì ROE từ 15% trở lên.",
    },
    {
      key: "roa_pct",
      label: "Hiệu quả dùng tài sản (ROA)",
      value: formatPct(ratios.roa_pct),
      help: "Tỷ lệ lợi nhuận tạo ra trên tổng tài sản doanh nghiệp đang nắm giữ.",
    },
  ];

  if (regime === "BANK") {
    return [
      ...commonTop,
      {
        key: "nim_pct",
        label: "Biên lãi cho vay ròng (NIM)",
        value: formatPct(ratios.nim_pct),
        help: "Chênh lệch giữa lãi suất ngân hàng thu về khi cho vay/đầu tư và chi phí huy động vốn. NIM càng cao và ổn định thì khả năng sinh lời cốt lõi càng khỏe.",
      },
      {
        key: "npl_pct",
        label: "Tỷ lệ nợ xấu (NPL)",
        value: formatPct(ratios.npl_pct),
        help: "Tỷ lệ các khoản vay quá hạn khó thu hồi trên tổng dư nợ. Ngưỡng cảnh báo của Ngân hàng Nhà nước là 3%.",
      },
      {
        key: "llr_pct",
        label: "Bộ đệm dự phòng nợ xấu (LLR)",
        value: formatPct(ratios.llr_pct),
        help: "Ngân hàng đã trích lập sẵn bao nhiêu phần trăm tiền dự phòng so với tổng nợ xấu. Trên 100% là bộ đệm dày, an toàn hơn khi kinh tế khó khăn.",
      },
      {
        key: "cir_pct",
        label: "Chi phí vận hành / Thu nhập (CIR)",
        value: formatPct(ratios.cir_pct),
        help: "Ngân hàng tốn bao nhiêu đồng chi phí hoạt động để kiếm về 100 đồng thu nhập. Tỷ lệ càng thấp chứng tỏ quản trị chi phí càng gọn.",
      },
      {
        key: "casa_pct",
        label: "Tiền gửi không kỳ hạn (CASA)",
        value: formatPct(ratios.casa_pct),
        help: "Tỷ trọng tiền gửi thanh toán có lãi suất thấp trong tổng tiền gửi. CASA cao giúp ngân hàng có nguồn vốn rẻ và giữ biên lợi nhuận tốt.",
      },
      {
        key: "revenue_ttm_yoy_pct",
        label: "Tăng trưởng thu nhập 4 quý",
        value: formatSignedPct(ratios.revenue_ttm_yoy_pct),
        help: "Mức tăng hoặc giảm tổng thu nhập hoạt động 4 quý gần nhất so với cùng kỳ năm trước.",
      },
      {
        key: "net_profit_ttm_yoy_pct",
        label: "Tăng trưởng lợi nhuận 4 quý",
        value: formatSignedPct(ratios.net_profit_ttm_yoy_pct),
        help: "Mức tăng hoặc giảm lợi nhuận sau thuế 4 quý gần nhất so với cùng kỳ năm trước.",
      },
    ];
  }

  if (regime === "SECURITIES") {
    return [
      ...commonTop,
      {
        key: "net_profit_margin_pct",
        label: "Biên lợi nhuận ròng",
        value: formatPct(ratios.net_profit_margin_pct),
        help: "Cứ 100 đồng doanh thu thu về, doanh nghiệp giữ lại được bao nhiêu đồng lãi ròng sau mọi chi phí và thuế.",
      },
      {
        key: "debt_to_equity",
        label: "Tỷ lệ nợ vay / Vốn chủ (D/E)",
        value: fmtX(ratios.debt_to_equity),
        help: "Đo mức đòn bẩy vay vốn để cho vay ký quỹ (margin) và tự doanh. Vượt quá 2 lần làm công ty rất nhạy cảm khi thị trường đảo chiều.",
      },
      {
        key: "current_ratio",
        label: "Khả năng trả nợ ngắn hạn",
        value: fmtX(ratios.current_ratio),
        help: "Tài sản ngắn hạn gấp mấy lần nợ ngắn hạn. Lớn hơn 1,2 lần thường cho thấy thanh khoản ngắn hạn ổn.",
      },
      {
        key: "revenue_ttm_yoy_pct",
        label: "Tăng trưởng doanh thu 4 quý",
        value: formatSignedPct(ratios.revenue_ttm_yoy_pct),
        help: "Tốc độ tăng/giảm doanh thu hoạt động 4 quý trượt so với cùng kỳ năm trước.",
      },
      {
        key: "net_profit_ttm_yoy_pct",
        label: "Tăng trưởng lợi nhuận 4 quý",
        value: formatSignedPct(ratios.net_profit_ttm_yoy_pct),
        help: "Tốc độ tăng/giảm lợi nhuận sau thuế 4 quý trượt so với cùng kỳ năm trước.",
      },
      {
        key: "cfo_ttm_vnd",
        label: "Tiền thực thu từ kinh doanh (4 quý)",
        value: formatBillionVnd(ratios.cfo_ttm_vnd),
        help: "Dòng tiền kinh doanh (CFO) phản ánh tiền mặt thực sự chảy vào hoặc ra khỏi công ty, khác với lợi nhuận ghi trên sổ sách.",
      },
    ];
  }

  return [
    ...commonTop,
    {
      key: "net_profit_margin_pct",
      label: "Biên lợi nhuận ròng",
      value: formatPct(ratios.net_profit_margin_pct),
      help: "Cứ 100 đồng doanh thu, doanh nghiệp giữ lại được bao nhiêu đồng lãi ròng sau thuế.",
    },
    {
      key: "debt_to_equity",
      label: "Tỷ lệ nợ vay / Vốn chủ (D/E)",
      value: fmtX(ratios.debt_to_equity),
      help: "Đo mức độ dùng nợ vay so với vốn tự có. Dưới 1 lần thường an toàn; trên 2 lần cần kiểm tra kỹ áp lực trả lãi và dòng tiền.",
    },
    {
      key: "current_ratio",
      label: "Khả năng trả nợ ngắn hạn",
      value: fmtX(ratios.current_ratio),
      help: "Tài sản ngắn hạn chia cho nợ ngắn hạn. Trên 1,2 lần thường cho thấy doanh nghiệp đủ khả năng xoay vòng tiền ngắn hạn.",
    },
    {
      key: "revenue_ttm_yoy_pct",
      label: "Tăng trưởng doanh thu 4 quý",
      value: formatSignedPct(ratios.revenue_ttm_yoy_pct),
      help: "Tốc độ tăng hoặc giảm doanh thu thuần 4 quý gần nhất so với cùng kỳ năm trước.",
    },
    {
      key: "net_profit_ttm_yoy_pct",
      label: "Tăng trưởng lợi nhuận 4 quý",
      value: formatSignedPct(ratios.net_profit_ttm_yoy_pct),
      help: "Tốc độ tăng hoặc giảm lợi nhuận sau thuế 4 quý gần nhất so với cùng kỳ năm trước.",
    },
    {
      key: "cfo_ttm_vnd",
      label: "Tiền thực thu từ kinh doanh (4 quý)",
      value: formatBillionVnd(ratios.cfo_ttm_vnd),
      help: "Dòng tiền hoạt động kinh doanh (CFO) cho biết công ty có thực sự thu được tiền mặt về hay chỉ có lãi trên giấy. Âm liên tiếp nhiều quý là dấu hiệu cần cẩn trọng.",
    },
  ];
}
