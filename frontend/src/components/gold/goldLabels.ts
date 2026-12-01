import type { GoldOrderReality } from "../../api/market";
import { formatDecimalVi } from "../../utils/formatters";
import type { BadgeTone } from "../workspace/StatusBadge";

export const GOLD_HELP = {
  estimatedUnits:
    "Số lượng vàng ước tính quy đổi theo giá bán ra mới nhất. 1 lượng = 10 chỉ. Vàng miếng SJC thường giao dịch chuẩn theo từng lượng, còn nhẫn trơn 9999 dễ mua lẻ từng chỉ.",
  immediateSpreadLoss:
    "Khoản chênh lệch giữa giá tiệm bán ra và giá tiệm mua vào. Nếu bạn mua vàng xong rồi bán lại ngay lập tức trong cùng ngày, đây là phần tiền bạn sẽ bị hụt ngay từ đầu.",
  emergencyRunway:
    "Số tháng bạn vẫn đủ tiền mặt trang trải chi tiêu thiết yếu và trả nợ sau khi trừ đi khoản tiền dự định mua vàng. Mức an toàn phổ biến là ít nhất 6 tháng.",
  recommendedMax:
    "Mức tiền tối đa nên dùng để mua vàng dựa trên phần tiền nhàn rỗi vượt quá quỹ dự phòng, đồng thời có giảm trần nếu chênh lệch mua–bán hoặc biến động giá đang cao.",
  probLossAfterSpread:
    "Từ 5.000 kịch bản mô phỏng biến động giá vàng, đây là tỷ lệ số kịch bản mà bạn vẫn bị lỗ nếu bán ra sau đúng khoảng thời gian đã chọn (đã trừ chi phí chênh lệch mua–bán).",
  cashStressTiers:
    "Quy đổi các mức rủi ro thành số tiền VND ước tính trên khoản bạn định mua: từ phần lỗ chắc chắn do chênh lệch mua–bán, đến kịch bản xấu (VaR 95%), kịch bản rất xấu (CVaR 95%) và cú sốc kép từng xảy ra trong lịch sử.",
  var95:
    "Kịch bản xấu (VaR 95%): trong khoảng 19/20 trường hợp (95%), mức lỗ sau chênh lệch mua–bán sẽ không vượt quá con số này.",
  cvar95:
    "Kịch bản rất xấu (CVaR 95%): mức lỗ trung bình nếu rơi vào nhóm 5% trường hợp xấu nhất — giúp bạn chuẩn bị tâm lý và không bị ép bán tháo.",
  jointStress:
    "Cú sốc kép trong lịch sử: mô phỏng lại đợt xấu nhất từng xảy ra khi giá vàng giảm mạnh đồng thời tiệm vàng nới rộng chênh lệch mua–bán cùng lúc.",
  spreadZScore:
    "So sánh độ rộng chênh lệch mua–bán hôm nay với mức trung bình 20–60 phiên gần nhất. Từ +1,5 trở lên nghĩa là tiệm vàng đang kéo giãn chênh lệch cao hơn bình thường, người mua sẽ chịu thiệt hơn.",
  garchForecast:
    "Mô hình GARCH(1,1) dự báo độ rung lắc giá vàng theo từng phiên sắp tới dựa trên độ biến động gần đây. Đường đi lên báo hiệu thị trường đang vào nhịp biến động mạnh dần.",
  historicalReturn:
    "Mức thay đổi giá bán ra trong 21 phiên (~1 tháng), 63 phiên (~3 tháng) và 252 phiên (~1 năm) gần nhất có trong chuỗi dữ liệu phân tích.",
  maxDrawdown:
    "Mức giảm sâu nhất từ đỉnh xuống đáy từng xảy ra trong khoảng 1 năm dữ liệu gần nhất — cho thấy vàng cũng có những nhịp điều chỉnh đáng kể nếu mua đúng đỉnh.",
  dailyVol:
    "Mức dao động bình quân của giá vàng trong mỗi phiên giao dịch dựa trên dữ liệu lịch sử.",
};

export function formatRatioPct(ratio: number | null | undefined, digits = 2): string {
  if (ratio == null || !Number.isFinite(ratio)) return "—";
  return `${formatDecimalVi(ratio * 100, digits)}%`;
}

export function formatSignedRatioPct(ratio: number | null | undefined, digits = 2): string {
  if (ratio == null || !Number.isFinite(ratio)) return "—";
  const pct = ratio * 100;
  const sign = pct > 0 ? "+" : "";
  return `${sign}${formatDecimalVi(pct, digits)}%`;
}

export function formatGoldUnits(order: GoldOrderReality): string {
  if (!order.is_vnd_luong) {
    return `${formatDecimalVi(order.estimated_luong, 3)} ${order.weight_unit}`;
  }
  if (order.estimated_luong >= 1) {
    return `${formatDecimalVi(order.estimated_luong, 2)} lượng`;
  }
  if (order.estimated_chi != null) {
    return `${formatDecimalVi(order.estimated_chi, 1)} chỉ`;
  }
  return "0 chỉ";
}

export function describeSpreadRegime(
  z20: number | null | undefined,
  z60: number | null | undefined,
  spreadRatio: number,
): { label: string; tone: BadgeTone; note: string; zValue: number | null } {
  const z = z60 ?? z20 ?? null;
  if (spreadRatio >= 0.035 || (z != null && z >= 2.0)) {
    return {
      label: "Đang giãn rộng bất thường",
      tone: "danger",
      note: "Chênh lệch mua–bán đang cao hơn rõ rệt so với thông thường — mua vào lúc này chịu thiệt ngay từ đầu.",
      zValue: z,
    };
  }
  if (spreadRatio >= 0.025 || (z != null && z >= 1.5)) {
    return {
      label: "Hơi rộng hơn trung bình",
      tone: "warning",
      note: "Chênh lệch đang nhỉnh lên; cần nắm giữ đủ lâu để biên độ tăng giá bù đắp phần chênh lệch.",
      zValue: z,
    };
  }
  if (z != null && z <= -1.0) {
    return {
      label: "Đang hẹp hơn trung bình",
      tone: "positive",
      note: "Chênh lệch mua–bán đang thu hẹp, chi phí vào–ra thuận lợi hơn so với mức trung bình gần đây.",
      zValue: z,
    };
  }
  return {
    label: "Trong vùng bình thường",
    tone: "positive",
    note: "Độ rộng chênh lệch mua–bán hiện ổn định so với các phiên gần đây.",
    zValue: z,
  };
}
