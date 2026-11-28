
# Đề xuất MVP Module Tư Vấn Cổ Phiếu (Stock Advisory & Quant Lite) cho ScamSheild

Tài liệu này đánh giá hiện trạng module cổ phiếu trong dự án **ScamSheild**, phân tích bài toán dữ liệu từ kho `BCTC/` đã thu thập, và đề xuất phạm vi **MVP Tư vấn Cổ phiếu** tối ưu cho thời hạn gấp: **khả thi trong vài ngày, không sa lầy vào OCR, không ảo giác số liệu (zero number hallucination), và tạo hiệu ứng ấn tượng mạnh khi demo nhờ gắn chặt với DNA Quản trị Rủi ro & Dòng tiền Cá nhân của ScamSheild.**

---

## 1. Đánh giá Hiện trạng Codebase & "Sự thật Dữ liệu" từ kho `BCTC/`

### 1.1. Nền móng đã có sẵn trong dự án
Qua rà soát mã nguồn hiện tại, dự án đã có 4 mảnh ghép nền tảng rất tốt để nối vào module cổ phiếu:
1. **Tra cứu tin tức cổ phiếu theo thời gian thực (`backend/web_search.py`)**: `WebSearch.search_with_input()` gọi DeepSeek kết hợp `deepseek_web_search` lấy tin tức 14 ngày gần nhất tác động lên giá cổ phiếu.
2. **Cache dữ liệu thị trường theo ngày (`backend/Database/market_info.py` & `backend/APIs/database_router.py`)**: Endpoint `GET/POST /api/market/stock` lưu và đọc cache Firestore tại `StockInfo/{EXCHANGE}_{SYMBOL}_{YYYY-MM-DD}`. Tuy nhiên, đầu ra hiện mới dừng ở chuỗi văn bản thô (`stock_info: str`).
3. ** Phân tích Dòng tiền & Sức chịu tải Cá nhân (`backend/DataContract/data_contracts.py` & `frontend/src/components/PersonalFinance.tsx`)**: Đã có mô hình 6 chỉ số `PersonalCashflow` (`income`, `essential_spending`, `non_essential`, `repay`, `liquidity`, `invest`), tính toán `emergency_runway_months`, `suggested_max_investment` và `StressTest`.
4. **Triết lý Rule Engine minh bạch (`backend/FraudDetection/`)**: Mọi cảnh báo đều gắn mã quy tắc (`rule_id`), mức độ nghiêm trọng (`severity`) và bằng chứng cụ thể thay vì phán đoán cảm tính.

### 1.2. Khảo sát thực tế kho `BCTC/` (Vì sao KHÔNG NÊN OCR toàn bộ lúc này?)
Kiểm tra trực tiếp 50 doanh nghiệp trong thư mục `BCTC/` (100 file PDF gồm BCTC Kiểm toán 2025 và BCTC Quý 3/2026) cho thấy:
- **Khối lượng**: **100 file PDF** với tổng cộng **6.658 trang**.
- **Tỷ lệ file scan ảnh**: **85/100 file là PDF scan ảnh** (không có lớp text gốc, chỉ 15/100 file như `HPG`, `NVL` có native text).
- **Độ phức tạp nghiệp vụ kế toán**: 50 mã trải rộng trên **3 chế độ kế toán có cấu trúc bảng hoàn toàn khác nhau**:
  - *Ngân hàng (8 mã: VCB, BID, CTG, TCB, MBB, ACB, VPB, STB)* — dùng Thu nhập lãi thuần, NIM, Dự phòng rủi ro tín dụng, Nợ nhóm 3–5 (không có Doanh thu bán hàng hay Hàng tồn kho).
  - *Chứng khoán (4 mã: SSI, VND, HCM, VCI)* — dùng Lãi từ tài sản tài chính FVTPL, Cho vay margin, Tự doanh.
  - *Doanh nghiệp phi tài chính (38 mã còn lại)* — theo Thông tư 200.

> **Kết luận chiến lược**: Quyết định **không chạy OCR toàn bộ 6.658 trang và không giao Agent tự tổng hợp BCTC từ PDF** trong thời hạn gấp là **hoàn toàn chính xác**. OCR bảng tài chính scan nhiều cột rất chậm, dễ lệch dòng/mất dấu âm, và chỉ cần sai 1 con số trên BCTC khi demo sẽ làm mất độ tin cậy của toàn bộ hệ thống.

---

## 2. Chiến lược "Đi Đường Tắt Thông Minh" (Smart Data Shortcut)

Để có đầy đủ dữ liệu **Quant + Cơ bản (Fundamental)** chuẩn xác 100% cho 50 mã cổ phiếu chỉ trong vài giờ chuẩn bị dữ liệu:

### 2.1. Lấy số liệu Giá & BCTC đã chuẩn hóa qua Structured Financial API (Thay cho OCR)
- Sử dụng thư viện mã nguồn mở chuyên chứng khoán Việt Nam (như `vnstock` lấy từ nguồn VCI/TCBS) hoặc script Python kéo JSON các chỉ số tài chính đã số hóa cho **đúng danh sách 50 mã (Universe VN50)** trong `BCTC/prompt.md`.
- **Chạy Offline 1 lần (Pre-fetch Snapshot)** lưu thành file gọn nhẹ `backend/StockAdvisor/data/vn50_fundamentals.json` và `vn50_ohlcv.parquet` (hoặc đồng bộ lên Firestore):
  - **Dữ liệu giá (`OHLCV`)**: Giá đóng cửa điều chỉnh & khối lượng giao dịch 1–3 năm gần nhất của 50 mã + `VNINDEX`.
  - **12–15 chỉ số tài chính cốt lõi theo Quý/Năm**: `P/E`, `P/B`, `EPS`, `ROE`, `ROA`, Tăng trưởng Doanh thu YoY, Tăng trưởng LNST YoY, Biên lợi nhuận ròng, `Nợ vay/VCSH`, Dòng tiền HĐKD (`CFO`), và riêng nhóm Bank có `NIM`, `NPL` (tỷ lệ nợ xấu).
- **Lợi ích**: Chạy mất 5–10 phút, **độ chính xác số học tuyệt đối**, chạy offline/sandbox siêu nhanh khi demo không lo đứt mạng hay timeout.

### 2.2. Tận dụng "đắt giá" kho `BCTC/` & `BCTC/sources.csv` mà không cần OCR toàn bộ
Không bỏ phí công sức đã crawl 100 file PDF! Hãy dùng chúng ở 2 điểm chạm cực kỳ thuyết phục:
1. **Nguồn Trích dẫn Pháp lý & Cờ Trạng thái Báo cáo (`Filing Citation & Metadata`)**:
   - Đọc trực tiếp từ `BCTC/sources.csv` để hiển thị trên UI link gốc PDF kiểm toán từ HOSE/Vietstock kèm nhãn minh bạch: *Đã kiểm toán FY2025*, *Soát xét bán niên/Q3*, *BCTC riêng* (như `DHG`, `HCM`, `VCI`, `VND`), hoặc **Cảnh báo BCTC đính chính/điều chỉnh** (như `MWG` Q3/2026 trong `sources.csv`).
2. **(Tùy chọn nâng cao cực nhẹ) Chỉ trích xuất "Ý kiến Kiểm toán" ở 5 trang đầu**:
   - Trong mọi cuốn BCTC kiểm toán 70 trang, **Báo cáo kiểm toán độc lập luôn nằm ở trang 3–6**. Nếu muốn có điểm nhấn AI đọc tài liệu, chỉ cần trích xuất trước trang 3–6 của 50 file `BC_2025.pdf` (~200 trang thay vì 6.658 trang) để lấy đúng 1 trường: **`audit_opinion`** (*Chấp nhận toàn phần* vs. *Ngoại trừ / Nhấn mạnh nghi ngờ khả năng hoạt động liên tục*). Đây là "Red Flag" cực kỳ giá trị mà các bảng chỉ số thông thường ít hiển thị rõ.

---

## 3. MVP Tư Vấn Cổ Phiếu Nên Có Gì Để Đủ Gây Ấn Tượng?

Một ứng dụng chỉ vẽ biểu đồ giá + đọc `RSI/MACD` + tóm tắt tin tức sẽ trông giống hàng trăm pet project khác. Điểm làm hội đồng/người dùng nhớ ngay tới **ScamSheild** là định vị:

> **"Cố vấn Cổ phiếu Định lượng Rủi ro & Tương thích Dòng tiền Cá nhân (Risk-First & Cashflow-Aware Stock Advisor)"**
> *Không phím hàng mù quáng — Đo lường rủi ro bằng toán thống kê, chấm điểm sức khỏe cơ bản, kiểm chứng tin đồn và quy đổi thẳng vào sức chịu tải ví tiền của chính người dùng.*

MVP chỉ cần tập trung vào **4 tính năng cốt lõi** sau:

```mermaid
flowchart LR
    U["Người dùng chọn Mã CP (50 mã)\n+ Số tiền dự định mua"] --> Q["1. Quant Risk & Trend\n(Python/Pandas tính 100%)"]
    U --> F["2. Fundamental Scorecard\n(Chấm điểm 4 trụ cột theo ngành)"]
    U --> W["3. News & Anti-Hype\n(DeepSeek WebSearch + Rule cảnh báo)"]
    U --> C["4. Cashflow Fit Check\n(Đối chiếu PersonalCashflow sẵn có)"]
    Q & F & W & C --> LLM["AI Investment Memo Synthesis\n(Chỉ diễn giải từ JSON số thật, không tự tính)"]
    LLM --> OUT["Dashboard Tư vấn Trực quan:\nRadar Score + Mức lỗ kịch bản xấu (VNĐ) + Bull/Bear + Link BCTC"]
```

### Tính năng 1: Quant Lite — Định lượng Rủi ro & Động lượng (Chuẩn Quỹ, Không Đen Hộp)
*Thay vì huấn luyện LSTM/Transformer dự báo giá ngày mai (tốn thời gian, dễ overfit và thiếu thuyết phục thực tế), dùng **Quantitative Risk & Regime Analytics** tính toán tức thời bằng `pandas`/`numpy`:*

| Nhóm chỉ báo | Chỉ số cụ thể trong MVP | Ý nghĩa tư vấn trực quan cho người dùng |
| :--- | :--- | :--- |
| **Xu hướng & Dòng tiền (Momentum)** | `Return 1M / 3M / 1Y`, Vị thế giá so với `MA20`, `MA50`, `MA200`, `RSI(14)`, `Volume Ratio (Vol / MA20_Vol)` | Cổ phiếu đang trong pha Tăng trưởng (Uptrend), Tích lũy hay Suy thoái (Downtrend)? Có dấu hiệu đột biến khối lượng bất thường không? |
| **Đo lường Rủi ro (Risk Quant — Điểm ăn tiền)** | **`Max Drawdown 1Y (MDD)`**, **`Annualized Volatility`**, **`Historical VaR (95%, 1 tháng)`** | *"Trong 1 năm qua, nhà đầu tư mua sai thời điểm lỗ nặng nhất bao nhiêu %?"* (VD: VCB ~ -12% khác hẳn NVL/DIG ~ -45%). |
| **Tương quan Thị trường** | **`Beta` (so với VN-Index)**, **`Sharpe Ratio (1Y)`** | Phân loại rõ cổ phiếu **Phòng thủ** (`Beta < 0.8`), **Theo thị trường** (`0.8–1.2`), hay **Đầu cơ nhạy sóng** (`Beta > 1.3`); lợi nhuận thu được có xứng đáng với độ rung lắc không? |

### Tính năng 2: Fundamental Health Scorecard — Chấm điểm Cơ bản 4 Trụ cột (Sector-Aware)
Chuẩn hóa sức khỏe doanh nghiệp thành **Thang điểm 0–100 (hiển thị dạng Biểu đồ Radar 4 trục)**, có phân nhánh công thức riêng cho *Ngân hàng*, *Chứng khoán* và *Doanh nghiệp sản xuất/dịch vụ*:
1. **Định giá (`Valuation` - 25đ)**: `P/E` và `P/B` hiện tại so với trung vị ngành và trung bình lịch sử 3 năm của chính mã đó (*Rẻ / Hợp lý / Đắt*).
2. **Khả năng sinh lời (`Profitability` - 25đ)**: `ROE`, `ROA`, Biên lợi nhuận ròng (hoặc `NIM` với Ngân hàng).
3. **Đà tăng trưởng (`Growth` - 25đ)**: Tăng trưởng Doanh thu & LNST của Quý 3/2026 so với cùng kỳ (`YoY`).
4. **An toàn tài chính (`Financial Safety` - 25đ)**: `Nợ vay/VCSH`, Dòng tiền HĐKD dương hay âm (hoặc tỷ lệ nợ xấu `NPL` với Ngân hàng) + kiểm tra trạng thái BCTC từ `BCTC/sources.csv`.

### Tính năng 3: "Killer Feature" độc quyền của ScamSheild — Cá nhân hóa theo Dòng tiền & Bộ lọc Chống "Lùa Gà"
Đây là phần tạo sự khác biệt lớn nhất giúp nối liền mạch toàn bộ sản phẩm từ *Chống lừa đảo hợp đồng* -> *Quản lý dòng tiền cá nhân* -> *Đầu tư cổ phiếu an toàn*:

1. **Kiểm tra Tương thích Ví tiền (`Cashflow Suitability & Stress Test bằng VNĐ`)**:
   - Đọc trực tiếp hồ sơ `PersonalCashflow` của user đang đăng nhập (hoặc cho kéo thanh trượt số tiền dự định mua).
   - **Rule đối chiếu chéo**:
     - Nếu `emergency_runway_months < 6` (quỹ dự phòng chưa đủ 6 tháng) mà user chọn mua cổ phiếu có `Max Drawdown > 30%` hoặc `Beta > 1.3` $\rightarrow$ Phát cảnh báo **HIGH**: *"Không dùng quỹ dự phòng ngắn hạn để giải ngân vào cổ phiếu biến động mạnh."*
     - **Mô phỏng kịch bản xấu ra tiền mặt cụ thể**: Ví dụ user định đầu tư `18.000.000 ₫` (mức tối đa khuyến nghị của hệ thống). Hệ thống tính ngay từ `VaR 95%` và `MDD 1Y`: *"Trong tháng thị trường điều chỉnh xấu, khoản 18 triệu này có thể tạm lỗ ~2,4 triệu ₫ (với FPT) hoặc ~7,5 triệu ₫ (với mã đầu cơ). Quỹ thanh khoản còn lại của bạn có chịu được không mà không phải bán cắt lỗ đáy?"*
2. **Bộ lọc Cảnh báo "Tăng Nóng / Phím Hàng / Rủi Ro Cơ Bản" (`Stock Red-Flag Rules`)**:
   - Kế thừa đúng cấu trúc `TriggeredRule` của `backend/FraudDetection/`, thiết kế 6–8 rule định lượng rõ ràng:
     - `STK-RF01` (**Đầu cơ quá nhiệt / FOMO Trap**): `RSI(14) > 75` + Giá cách xa `MA20 > 15%` + `Volume > 2.5x MA20` nhưng tăng trưởng LNST âm.
     - `STK-RF02` (**Đòn bẩy tài chính nguy hiểm**): `Nợ vay/VCSH > 2.0` (phi tài chính) đi kèm dòng tiền kinh doanh `CFO < 0` 2 kỳ liên tiếp.
     - `STK-RF03` (**Ảo ảnh lợi nhuận / P/E bẫy**): `P/E > 35` hoặc lợi nhuận đột biến từ thu nhập tài chính/khác chứ không đến từ cốt lõi.
     - `STK-RF04` (**Cảnh báo từ BCTC & Tin tức**): BCTC có đính chính/ý kiến kiểm toán ngoại trừ, hoặc `WebSearch` phát hiện tin xử phạt UBCKNN, chậm trả lãi trái phiếu, lãnh đạo bị bán giải chấp.

### Tính năng 4: AI Investment Memo — Bản Tư vấn Đối xứng (Bull vs. Bear) Không Bịa Số
- **Nguyên tắc kiến trúc**: **"Compute First, Narrate Second"** (Python tính toán 100% các con số Quant, Điểm số cơ bản, Rule cảnh báo và Tác động dòng tiền trước; LLM tuyệt đối không làm phép tính, chỉ đóng vai trò chuyên gia phân tích đọc JSON kết quả + bản tin `WebSearch` 14 ngày để viết nhận định).
- **Cấu trúc đầu ra ngắn gọn, khách quan**:
  - **Nhận định 1 câu (Executive Summary)** + Nhãn phân loại cổ phiếu (*Bluechip Tăng trưởng / Phòng thủ Cổ tức / Chu kỳ / Đầu cơ Rủi ro cao*).
  - **3 Động lực tích cực (`Bull Case`)** vs. **3 Rủi ro cần dè chừng (`Bear Case`)** — buộc luôn hiển thị cả 2 chiều để người dùng không bị thiên kiến xác nhận (confirmation bias).
  - **Hồ sơ nhà đầu tư phù hợp** & **Checklist câu hỏi cần theo dõi trong quý tới** + Link tải trực tiếp file PDF BCTC gốc từ kho `BCTC/`.

---

## 4. Phạm vi Cắt giảm (Những gì TUYỆT ĐỐI KHÔNG LÀM trong MVP)

Để kịp deadline mà chất lượng sản phẩm vẫn sắc nét, nên mạnh dạn cắt bỏ:
- **Không OCR toàn bộ 100 file PDF BCTC** và không dựng VectorDB/RAG phức tạp trên toàn văn thuyết minh BCTC.
- **Không làm mô hình AI dự đoán giá cổ phiếu ngày mai / tuần sau** (tránh bẫy sai số cao và rủi ro pháp lý "phím giá mục tiêu").
- **Không làm Backtesting Engine đa chiến lược phức tạp hay Tối ưu hóa danh mục Markowitz nhiều mã** (chỉ cần tập trung tư vấn thật sâu từng mã + so sánh nhanh với `VN-Index` và trung vị ngành).
- **Không crawl toàn sàn 1.600 mã**: Giới hạn cứng **50 mã đại diện 13 ngành** đã chọn sẵn trong `BCTC/prompt.md` (chiếm >75% vốn hóa và thanh khoản thị trường, dư sức trả lời mọi câu hỏi demo phổ biến như `FPT`, `VCB`, `HPG`, `MWG`, `NVL`, `SSI`...).

---

## 5. Đề xuất Thiết kế API & Data Contract (Khớp kiến trúc hiện tại)

Có thể giữ nguyên endpoint `GET /api/market/stock/{stock_name}` cũ để tương thích ngược, và mở rộng thêm module `backend/StockAdvisor/` với 1 endpoint tổng hợp duy nhất:

### Endpoint đề xuất
`POST /api/market/stock/analyze`

**Request Body:**
```json
{
  "symbol": "FPT",
  "exchange": "HOSE",
  "intended_investment_vnd": 18000000,
  "include_cashflow_check": true
}
```
*(Nếu người dùng gửi kèm `Bearer Token`, backend tự động lấy `PersonalCashflow` từ Firestore `UserAccount` để tính mức độ tương thích ví tiền).*

**Response JSON (Cấu trúc chuẩn hóa để dựng UI cực đẹp):**
```json
{
  "symbol": "FPT",
  "company_name": "CTCP FPT",
  "sector": "Công nghệ thông tin",
  "as_of_date": "2026-11-24",
  "quant_metrics": {
    "close_price_vnd": 134500,
    "return_1m_pct": 4.2,
    "return_3m_pct": 11.8,
    "return_1y_pct": 28.5,
    "ma20_gap_pct": 2.1,
    "ma200_gap_pct": 14.6,
    "trend_regime": "UPTREND",
    "rsi_14": 58.4,
    "volume_vs_ma20": 1.15,
    "annualized_volatility_pct": 22.4,
    "max_drawdown_1y_pct": -14.8,
    "beta_vnindex": 0.92,
    "sharpe_1y": 1.31,
    "var_95_monthly_pct": -6.8
  },
  "fundamental_scorecard": {
    "overall_score": 84,
    "valuation_score": 16,
    "profitability_score": 24,
    "growth_score": 22,
    "safety_score": 22,
    "key_ratios": {
      "pe": 21.4,
      "pb": 5.1,
      "roe_pct": 27.6,
      "debt_to_equity": 0.42,
      "revenue_yoy_pct": 19.3,
      "net_profit_yoy_pct": 21.0
    }
  },
  "risk_flags": [],
  "cashflow_fit": {
    "suitability_status": "SUITABLE",
    "intended_amount_vnd": 18000000,
    "estimated_monthly_var_loss_vnd": 1224000,
    "historical_worst_drawdown_vnd": 2664000,
    "post_investment_runway_months": 6.0,
    "guidance": "Khoản đầu tư nằm trong ngưỡng an toàn của quỹ dự phòng (giữ nguyên 6 tháng chi phí nền). Mức biến động lịch sử của FPT tương đối ổn định."
  },
  "ai_memo": {
    "stock_archetype": "Bluechip Tăng trưởng Bền vững",
    "summary": "Nền tảng tài chính lành mạnh, tăng trưởng lợi nhuận hai chữ số đều đặn, biến động thấp hơn thị trường chung; tuy nhiên định giá P/E đang ở vùng cao lịch sử.",
    "bull_case": [
      "ROE duy trì 27,6% với tăng trưởng LNST +21% YoY nhờ mảng CNTT nước ngoài.",
      "Tỷ lệ nợ vay thấp (D/E 0,42), dòng tiền kinh doanh dương vững chắc.",
      "Xu hướng giá nằm trên MA200 với Sharpe Ratio 1,31 và mức sụt giảm tối đa 1 năm chỉ -14,8%."
    ],
    "bear_case": [
      "Định giá P/E 21,4x cao hơn đáng kể mặt bằng VN-Index, dư địa mở rộng định giá ngắn hạn không lớn.",
      "Áp lực tỷ giá và chi phí nhân sự CNTT có thể ảnh hưởng biên lợi nhuận gộp.",
      "Cần giải ngân từng phần thay vì mua đuổi ở các phiên RSI tiến sát vùng quá mua (>70)."
    ]
  },
  "official_filings": [
    {
      "period": "Q3/2026",
      "title": "Báo cáo tài chính Hợp nhất quý 3 năm 2026",
      "source_url": "https://static2.vietstock.vn/data/HOSE/2026/BCTC/VN/QUY 3/FPT_Baocaotaichinh_Q3_2026_Hopnhat.pdf"
    },
    {
      "period": "FY2025 (kiểm toán)",
      "title": "Báo cáo tài chính Hợp nhất Kiểm toán năm 2025",
      "source_url": "https://static2.vietstock.vn/data/HOSE/2025/BCTC/VN/NAM/FPT_Baocaotaichinh_2025_Kiemtoan_Hopnhat.pdf"
    }
  ]
}
```

---

## 6. Lộ trình Triển khai Cấp tốc (3–4 Ngày) & Kịch bản Demo Ăn Điểm

### Lộ trình thực thi tinh gọn
- **Ngày 1 — Chuẩn bị Data Snapshot cho 50 mã**:
  - Viết script thu thập OHLCV 2 năm + bảng chỉ số cơ bản quý/năm của 50 mã lưu thành file local (`json`/`csv`) + nối với `BCTC/sources.csv`.
- **Ngày 2 — Xây dựng Core `QuantEngine` + `FundamentalScorer` + `StockRiskRules`**:
  - Viết hàm Python thuần tính `Return`, `MA`, `RSI`, `Volatility`, `Max Drawdown`, `Beta`, `Sharpe`, `VaR 95%`, bộ chấm điểm 4 trục và hàm nối với `PersonalCashflow`.
- **Ngày 3 — Tích hợp LLM Memo + FastAPI Endpoint**:
  - Kết hợp JSON chỉ số + `WebSearch.search_with_input()` hiện có (cache theo ngày trên Firestore) để sinh bản `ai_memo` dạng JSON chuẩn.
- **Ngày 4 — Giao diện Demo Trực quan trên Frontend**:
  - Thêm khu vực **"Thẩm định Cổ phiếu trước khi Xuống tiền"**: ô chọn mã (50 mã), biểu đồ Radar 4 trục sức khỏe, thẻ cảnh báo Red Flags, thanh đo kịch bản lỗ tối đa đặt cạnh Quỹ dự phòng cá nhân, và 2 cột Bull/Bear kèm nút mở file BCTC kiểm toán gốc.

### Kịch bản Demo 2 phút gây ấn tượng mạnh nhất
Khi trình diễn sản phẩm, hãy đặt **2 mã đối lập nhau** trên cùng **một hồ sơ dòng tiền cá nhân (VD: Thanh khoản 126 triệu, chỉ dư 18 triệu vượt mốc dự phòng 6 tháng)**:
1. **Lượt 1 — Tra cứu `FPT` hoặc `VCB` với dự định mua 18 triệu ₫**:
   - Radar điểm cơ bản xanh đều, không dính Red Flag, `Max Drawdown` thấp (-14%), hệ thống xác nhận **Phù hợp sức chịu tải ví tiền**, hiển thị rõ 2 chiều Bull/Bear kèm link BCTC kiểm toán 2025 & Q3/2026.
2. **Lượt 2 — Người dùng bị hội nhóm rủ "tất tay 60 triệu ₫" vào một mã đầu cơ biến động mạnh / đòn bẩy cao (VD: `NVL` hoặc `DIG`)**:
   - Hệ thống lập tức bật **2 lớp khiên bảo vệ**:
     - *Khiên Cổ phiếu*: Bắt cờ `Max Drawdown` sâu, `Beta` cao, cảnh báo đòn bẩy nợ/dòng tiền từ số liệu BCTC thật.
     - *Khiên Dòng tiền Cá nhân*: Báo động việc rút 60 triệu làm quỹ dự phòng tụt xuống dưới 4 tháng, và nếu cổ phiếu lặp lại nhịp sụt giảm lịch sử, người dùng sẽ bị áp lực tâm lý phải bán tháo đúng đáy khi cần tiền mặt khẩn cấp.
   - **Hiệu ứng**: Thể hiện trọn vẹn giá trị cốt lõi của **ScamSheild** — sự giao thoa giữa **Quant chuẩn xác**, **AI minh bạch có dẫn chứng** và **Bảo vệ an toàn tài chính cá nhân**.
