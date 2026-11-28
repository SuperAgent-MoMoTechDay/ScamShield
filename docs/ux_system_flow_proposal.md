# Proposal: Kiến Trúc Luồng Hệ Thống & Thiết Kế UX/UI Tổng Thể — VeriVest AI (ScamSheild)

## 1. Bối cảnh & Bài toán Sản phẩm

Hiện tại, nền tảng backend của **VeriVest AI (ScamSheild)** đã hoàn thiện các khối năng lực cốt lõi:
1. **Chống lừa đảo & Soi hợp đồng (`FraudDetection` + `document_extractor`)**: Trích xuất dữ kiện và chấm bộ quy tắc rủi ro cho Hợp đồng đầu tư (`IC-*`), Hợp đồng thuê nhà (`RNT-*`), Hợp đồng lao động (`EMP-*`) và xác minh pháp nhân.
2. **Bất động sản (`real_estate`)**: OCR hồ sơ nhiều trang (Sổ đỏ, HĐ đặt cọc, HĐMB), bộ quy tắc `RE-*`, đối chiếu nguồn quy hoạch và checklist xác minh.
3. **Đầu tư nhỏ lẻ & Kinh doanh tự do (`VentureAdvisor`)**: Mô hình ML 9 lớp chặn đa cấp/lừa đảo (`SCAM_BLOCK`), 5 mô hình kinh tế vi mô đa hình chạy 2.000 kịch bản Monte Carlo tìm "điểm gãy" (`breaking_points`) và ma trận chi phí cơ hội.
4. **Cổ phiếu VN50 (`stock`)**: Phân tích 4 bước qua REST/SSE (`quant`, `fundamental_scorecard`, `suitability_and_rules`, `ai_memo`).
5. **Vàng (`gold` + `MarketInfo`)**: Phân tích định lượng rủi ro biến động, chênh lệch mua–bán (spread), VaR/CVaR và thông tin thị trường theo ngày.
6. **Lõi tài chính cá nhân (`cashflow_analysis` + `UserAccount`)**: Đo lường thanh khoản, quỹ dự phòng khẩn cấp và kiểm tra sức chịu tải (stress test) theo hồ sơ người dùng.

**Thách thức trọng tâm:**
Làm thế nào để một sinh viên vào soi hợp đồng làm thêm / mở shop 10 triệu, một nhà đầu tư F0 mua cổ phiếu / vàng 20 triệu, và một gia đình đặt cọc đất 500 triệu cùng sử dụng chung một ứng dụng mà thấy **tiện lợi tối đa**, **tiếp cận nhanh nhất (0 rào cản)** và **5 module ăn khớp tự nhiên, không bị cảm giác "nhồi nhét 5 ứng dụng rời rạc vào chung một chỗ"**?

---

## 2. Tư tưởng Cốt lõi: Sợi Chỉ Đỏ Gắn Kết ("Loose Coupling, Shared DNA")

### 2.1. Định vị chung toàn hệ thống: "Trạm Kiểm Định Trước Khi Xuống Tiền & Đặt Bút Ký"
Nếu định vị ứng dụng là *"App quản lý danh mục đầu tư"*, module **Soi hợp đồng lao động/thuê nhà** và **Kinh doanh nhỏ** sẽ lập tức bị lạc quẻ.
Ngược lại, toàn bộ 5 module sẽ khớp nhau tự nhiên khi cùng xoay quanh **một khoảnh khắc tâm lý duy nhất của người dùng Việt Nam**:

> **“Trước khi chuyển khoản, đặt cọc hoặc đặt bút ký — vào đây kiểm tra xem có bẫy không, kịch bản xấu nhất mất bao nhiêu tiền, và ví mình có gồng nổi không.”**

Mọi module trong hệ thống đều trả lời chung **3 câu hỏi gốc**:
1. **Có bẫy lừa đảo hay điều khoản bất lợi không?** *(Rule Engine `IC/RE/EMP/RNT/OTH`, ML Scam Gate, Tra cứu quy hoạch & MST)*
2. **Rủi ro thực sự quy ra tiền mặt (VNĐ) là bao nhiêu?** *(VaR 95%, lỗ ngay do chênh lệch mua–bán vàng, điểm gãy hòa vốn, tiền cọc có nguy cơ mất)*
3. **Ví tiền hiện tại có chịu nổi nếu kịch bản xấu xảy ra không?** *(PersonalCashflow Runway & Stress Test)*

### 2.2. Nguyên tắc "Ăn khớp vừa đủ" (Không ép buộc gượng gạo)
* **KHÔNG làm (Gượng ép):** Không bắt người dùng đi qua phễu tuần tự cứng nhắc (*Bắt đăng nhập $\rightarrow$ Bắt khai báo 6 chỉ số thu chi $\rightarrow$ Ép phân bổ danh mục sang cả Vàng, Cổ phiếu, BĐS*). Người đi thuê phòng trọ không có nhu cầu xem mô phỏng GARCH của Vàng.
* **NÊN làm (Liên kết lỏng tự nhiên):** Mỗi module hoạt động **độc lập 100%** khi truy cập trực tiếp, nhưng chia sẻ **3 điểm chạm đồng nhất**:
  1. **Thanh Ví Dòng Tiền Tùy Chọn (`Cashflow Context Pill`)** nằm cố định trên Header, bật khi cần ướm thử sức chịu tải của ví.
  2. **Cấu trúc Khung Kết Quả 3 Tầng (`Unified Result Card`)** đồng nhất cách đọc ở cả 5 module.
  3. **Cầu nối Ngữ cảnh 1-Chạm (`Contextual Handoff`)** ở cuối báo cáo — chỉ xuất hiện khi nghiệp vụ thực sự liên quan và tự động mang theo số tiền đang xét.

---

## 3. Chiến lược Tiếp cận Tối đa Người dùng (Zero-Friction Onboarding)

Để tối đa hóa tỷ lệ chuyển đổi từ khách truy cập thành người dùng thực sự, luồng vào tuân thủ **3 nguyên tắc Không Ma Sát**:

### 3.1. 100% Guest-First (Trải nghiệm giá trị cốt lõi trong 5 giây, không chặn cửa Login)
* Khách vãng lai vào trang có thể tải ngay ảnh hợp đồng, chọn mã cổ phiếu VN50, chọn loại vàng, hoặc nhập ý tưởng kinh doanh và **nhận kết quả phân tích ngay lập tức** mà không cần tạo tài khoản trước.
* Khi chưa có hồ sơ dòng tiền, các module tài sản vẫn chạy bình thường với cờ `cashflow_checked = false`.

### 3.2. Progressive Cashflow ("Ướm thử vào ví" chỉ bằng 1 chạm)
* Ngay bên dưới kết quả phân tích tài sản/hợp đồng (khi chưa bật ví), hiển thị một thẻ mời gọi nhẹ nhàng:
  > *"Bạn muốn biết khoản **20.000.000 ₫** này tác động thế nào tới quỹ dự phòng khẩn cấp?"*
* Cung cấp **3 Preset Hồ sơ Mẫu 1-chạm** chạy ngay tại trình duyệt (`localStorage`):
  * `Sinh viên (Chi tiêu 4,3tr · Dự phòng 14tr)`
  * `Người mới đi làm (Thu nhập 18tr · Dự phòng 60tr)`
  * `Gia đình trẻ (Thu nhập 35tr · Dự phòng 150tr)`
* Nút **"Chỉnh theo số của tôi / Lưu cho lần sau"**: Cho phép sửa nhanh bằng thanh trượt ngay trên trình duyệt, và chỉ gợi ý **Đăng nhập / Đăng ký Firebase** khi người dùng muốn lưu trữ bảo mật lâu dài qua `/api/user/cashflow`.

### 3.3. Gọi tên theo "Nhu cầu Đời thực" thay vì Thuật ngữ Kỹ thuật
| Tên kỹ thuật trong Backend | Tên hiển thị thân thiện trên UI | Câu mô tả phụ hướng dẫn người dùng |
| :--- | :--- | :--- |
| `FraudDetection` + Contracts | **Soi Hợp Đồng & Chống Lừa Đảo** | Kiểm tra HĐ góp vốn, thuê nhà, tuyển dụng & tin nhắn rủ rê |
| `real_estate` | **Rà Soát Bất Động Sản** | Đọc Sổ đỏ, HĐ đặt cọc, đối chiếu quy hoạch trước khi xuống cọc |
| `VentureAdvisor` (`other`) | **Kinh Doanh & Vốn Nhỏ** | Tính lời lỗ mở shop, F&B nhỏ, làm nghề & lọc bẫy đa cấp/CTV |
| `stock` (VN50) | **Cổ Phiếu VN50** | Đo rủi ro biến động, chấm điểm 4 trụ cột BCTC & sức chịu tải ví |
| `gold` + `MarketInfo` | **Vàng** | Tính rủi ro chênh lệch mua–bán, biến động ngắn hạn & giữ tiền |

---

## 4. Kiến trúc Thông tin (IA) & Luồng Hệ thống Tổng thể

Hiện tại `frontend/src/App.tsx` là một trang Landing Page cuộn dọc duy nhất. Nếu đưa cả 5 module tương tác sâu vào chung một trang cuộn dọc, trang sẽ quá dài và làm loãng sự tập trung.

### 4.1. Đề xuất Kiến trúc 2 Lớp trong cùng 1 SPA
1. **Lớp 1 — Trang chủ & Khung Chọn Nhu Cầu Nhanh (`Landing + Intent Launcher`):**
   * Giữ vai trò giới thiệu độ tin cậy của sản phẩm, nguyên tắc minh bạch, và đặt ngay **5 Thẻ Hành Động Nhanh** ở vị trí trung tâm để người dùng chọn đúng bài toán của mình chỉ sau 1 cú nhấp.
2. **Lớp 2 — Không gian Thẩm định (`Workspace`):**
   * Gom 5 module vào **2 Cụm chức năng rõ ràng** trên thanh điều hướng để giao diện thoáng, dễ hiểu, kèm **Nút Ví Dòng Tiền** luôn đi theo ở góc phải.

### 4.2. Sơ đồ Luồng Hệ thống & Liên kết Ngữ cảnh

```mermaid
flowchart TD
    subgraph ENTRY["1. ĐIỂM VÀO KHÔNG RÀO CẢN (Guest-First, Không bắt Login)"]
        HOME["Trang chủ / Intent Launcher:\n'Hôm nay bạn sắp xuống tiền hay đặt bút ký việc gì?'"]
    end

    HOME --> CLUSTER_SHIELD["CỤM 1: LÁ CHẮN HỒ SƠ & CHỐNG LỪA ĐẢO\n(Kiểm tra trước khi ký kết / chuyển khoản)"]
    HOME --> CLUSTER_INVEST["CỤM 2: THẨM ĐỊNH KÊNH XUỐNG TIỀN\n(Đo rủi ro trước khi đầu tư / kinh doanh)"]

    subgraph SHIELD_MODULES["Các Module Cụm 1"]
        M_SCAM["1. Soi Hợp Đồng & Chống Lừa Đảo\n(Góp vốn · Thuê nhà · Lao động · Tin nhắn gạ kèo)"]
        M_RE["2. Rà Soát Bất Động Sản\n(Sổ đỏ · HĐ Đặt cọc · HĐMB · Quy hoạch)"]
    end

    subgraph INVEST_MODULES["Các Module Cụm 2"]
        M_VENTURE["3. Kinh Doanh & Vốn Nhỏ\n(Shop TMĐT, F&B nhỏ, làm nghề, chặn MLM/Task CTV)"]
        M_STOCK["4. Cổ Phiếu VN50\n(Quant Lite · 4 trụ cột BCTC · AI Memo)"]
        M_GOLD["5. Vàng\n(Chênh lệch mua-bán · VaR · Giữ giá trị)"]
    end

    CLUSTER_SHIELD --> M_SCAM & M_RE
    CLUSTER_INVEST --> M_VENTURE & M_STOCK & M_GOLD

    subgraph SHARED_CORE["LỚP ĐỆM DÙNG CHUNG (Tùy chọn - Bật bất cứ lúc nào)"]
        CF_BAR["Ví Dòng Tiền Cá Nhân (PersonalCashflow)\nPreset mẫu 1-click / Local Guest / Tài khoản Firebase\n+ Số tiền đang xét (effective_investment_vnd)"]
    end

    CF_BAR -. "Kiểm tra thanh khoản & quỹ dự phòng" .-> M_RE & M_VENTURE & M_STOCK & M_GOLD

    %% Cầu nối ngữ cảnh 1-chạm (Chỉ hiển thị khi thực sự liên quan)
    M_VENTURE -- "Có thuê mặt bằng / góp vốn chung" --> M_SCAM
    M_VENTURE -- "So sánh chi phí cơ hội cùng số vốn" --> M_STOCK
    M_VENTURE -- "So sánh phương án trú ẩn an toàn" --> M_GOLD
    M_SCAM -- "Kèo cam kết lãi ảo (IC-R01) -> Đối chiếu kênh minh bạch" --> M_STOCK
    M_RE -- "Truyền 'Tiền đặt cọc' kiểm tra sức chịu tải ví" --> CF_BAR
```

### 4.3. Bố cục Thanh Điều Hướng (Header Navigation)
Để tránh hiện 6–7 mục ngang hàng gây rối mắt trên cả Desktop lẫn Mobile:
* **Trái:** Logo `VeriVest AI / ScamSheild` (bấm về Trang chủ).
* **Giữa (Chuyển đổi Workspace):**
  * Cụm **`Khiên Hồ Sơ`**: `Soi Hợp Đồng` · `Bất Động Sản`
  * Cụm **`Thẩm Định Đầu Tư`**: `Kinh Doanh Nhỏ` · `Cổ Phiếu VN50` · `Vàng`
  *(Trên Mobile chuyển thành Bottom Bar gọn gồm 3 tab chính: `Khiên Hồ Sơ` | `Đầu Tư` | `Ví Của Tôi`)*.
* **Phải:**
  * Nút trạng thái **`[Ví dòng tiền: Chưa bật]`** hoặc **`[Ví: Dự phòng 5,2 tháng]`** (mở nhanh `PersonalCashflowModal`).
  * Nút `Đăng nhập` / Avatar tài khoản.

---

## 5. Thiết kế UX Chi tiết cho Từng Module & Các "Cầu Nối Mềm"

### 5.1. Module 1: Chống lừa đảo & Soi Hợp đồng
* **Đầu vào tối giản:** Một vùng tương tác duy nhất hỗ trợ song song **Tải tệp ảnh/PDF (chụp trực tiếp trên điện thoại)** hoặc **Dán văn bản điều khoản / tin nhắn đáng ngờ**, kèm 3 nút chọn loại văn bản (`Hợp đồng đầu tư/góp vốn`, `Thuê nhà/mặt bằng`, `Lao động/tuyển dụng`).
* **Trải nghiệm đọc kết quả:** Kế thừa trực tiếp kiểu hiển thị **"Tô sáng bằng chứng trên văn bản gốc"** từ `ScamDemo.tsx` — người dùng bấm vào thẻ cảnh báo (`IC-R01`, `RNT-P02`, `EMP-F01`) là thấy ngay dòng chữ nào trong hợp đồng kích hoạt cảnh báo đó.
* **Cầu nối tự nhiên:**
  * Khi phát hiện hợp đồng đầu tư cam kết lãi cố định bất thường (`IC-R01`), gợi ý nhẹ ở cuối báo cáo: *"Xem thử cùng số tiền này nếu phân bổ vào Cổ phiếu VN50 hoặc Vàng thì mức sinh lời & rủi ro thực tế là bao nhiêu"*.
  * Khi soi hợp đồng thuê nhà, cho phép bấm 1 nút để ướm thử khoản `Tiền cọc + Tiền thuê tháng đầu` vào `PersonalCashflow`.

### 5.2. Module 2: Rà soát Hồ sơ Bất động sản
* **Đầu vào & hiển thị (kế thừa `RealEstateReview.tsx`):** Giữ quy trình tải lên tối đa 12 trang (Sổ đỏ, HĐ đặt cọc, HĐMB) và trả về thông tin trích xuất, cờ rủi ro `RE-*`, trạng thái đối chiếu quyết định quy hoạch và checklist công chứng.
* **Điểm tinh chỉnh UX quan trọng:** Tách biệt rõ bằng thị giác giữa **Tổng giá trị chuyển nhượng** (VD: `2.400.000.000 ₫`) và **Khoản phải thanh toán ngay / Tiền đặt cọc** (VD: `300.000.000 ₫`).
* **Cầu nối tự nhiên:** Nút *"Kiểm tra sức chịu tải Ví với khoản cọc này"* chỉ lấy đúng `deposit_amount` (hoặc đợt thanh toán gần nhất) đưa vào `cashflow_analysis`, tránh hiểu nhầm là trừ toàn bộ giá trị căn nhà vào tiền mặt sẵn có.

### 5.3. Module 3: Đầu tư nhỏ lẻ & Kinh doanh tự do (`VentureAdvisor`)
* **Đầu vào 3 bước cực nhẹ (Không biến thành biểu mẫu kế toán):**
  1. Ô nhập tự nhiên: *"Mô tả ý tưởng kinh doanh hoặc dán lời mời hợp tác/nhượng quyền..."* + 4 chip kịch bản mẫu 1-chạm cho người dùng thử ngay.
  2. Thanh trượt **Số vốn dự định bỏ ra** (`capital_vnd`).
  3. Thanh trượt **Số giờ rảnh mỗi tuần** (`weekly_hours`).
* **Ẩn độ phức tạp thông minh (Progressive Disclosure):** Các thông số ngành (phí sàn TMĐT, tỷ lệ hoàn đơn, hao hụt nguyên liệu...) được tự động điền bằng trung vị ngành `P50` từ `vn_venture_benchmarks.json`. Hiển thị dòng thông báo minh bạch *"Đang tính theo mặt bằng ngành — [Mở bảng chỉnh tay nếu bạn đã có số riêng]"*.
* **Chế độ Ngắt mạch Lừa đảo (`SCAM_BLOCK`):** Khi dính bẫy đa cấp ôm hàng, nạp tiền hoàn đơn CTV, khóa học cam kết bao đầu ra hay Ponzi, giao diện bật thẻ cảnh báo khẩn cấp, khóa ngân sách thử nghiệm về **`0 ₫`** và giải thích rõ mô thức lừa đảo thay vì hiển thị bài toán hoàn vốn.
* **Cầu nối tự nhiên:**
  * Bảng **So sánh Chi phí Cơ hội** có nút nhảy 1-chạm sang tab `Cổ phiếu VN50` hoặc `Vàng` (tự động mang theo đúng `capital_vnd` người dùng vừa nhập).
  * Nếu phát hiện có yếu tố thuê mặt bằng hoặc góp vốn chung (`is_partnership_or_rental == true`), hiển thị nút chuyển thẳng sang `Soi Hợp Đồng Thuê Mặt Bằng / Góp Vốn`.

### 5.4. Module 4: Cổ phiếu VN50 (`Stock Advisory`)
* **Đầu vào:** Thanh tìm kiếm nhanh 50 mã trong rổ VN50 (hiển thị kèm tên công ty, sàn, ngành) + Thanh trượt **Số tiền dự định đầu tư**.
* **Tận dụng tối đa tốc độ SSE (`POST /api/stock/analyze/stream`):**
  * Hiển thị tức thì (`< 5ms`) 3 khối định lượng tất định: **(1) Rủi ro đuôi VaR quy ra VNĐ**, **(2) Scorecard 4 trụ cột cơ bản kèm link BCTC gốc**, và **(3) Kiểm tra lô chẵn 100 cổ phiếu + Tác động lên quỹ dự phòng (`CF-*`, `STK-*`)**.
  * Khi người dùng kéo thanh trượt thay đổi số tiền mua, chỉ gọi lại `/api/stock/step/suitability` để cập nhật tức thời mức lỗ kịch bản xấu và số tháng dự phòng còn lại mà không phải tải lại toàn bộ trang.
  * Khối **AI Investment Memo (Góc nhìn Tích cực vs. Thận trọng)** tải bất đồng bộ ở khung cuối, không chặn người dùng đọc số liệu.

### 5.5. Module 5: Vàng (`Gold Quant`)
* **Gỡ rào cản CSV cho người dùng phổ thông:**
  * Người dùng phổ thông không có sẵn tệp CSV lịch sử giá mua/bán để gửi vào `/api/gold/quant`.
  * **Mặc định trên UI (Chế độ Phổ thông):** Người dùng chỉ chọn loại vàng chuẩn (`Vàng miếng SJC` / `Vàng nhẫn 9999` — lấy từ chuỗi giá lịch sử chuẩn do backend quản lý kết hợp thông tin thị trường `/api/market/gold`) và nhập **Số tiền dự định mua** (hoặc số chỉ/lượng).
  * Nhấn mạnh chỉ số sát sườn nhất với người mua vàng tại Việt Nam: **Mức lỗ tức thời ngay khi mua do chênh lệch giá Mua – Bán (Spread)** + **Rủi ro biến động trong 21 phiên tới (VaR bằng VNĐ)**.
  * **Chế độ Nâng cao (Thu gọn trong Accordion):** Giữ tùy chọn tải lên tệp CSV chuỗi báo giá riêng (`date,buy_price,sell_price`) cho nhà phân tích hoặc nhu cầu kiểm thử chuyên sâu.

---

## 6. Ngôn ngữ Thiết kế (UI Grammar) Đồng nhất cho Cả 5 Module

Kế thừa hệ thống Design Tokens hiện có trong `frontend/src/styles/tokens.css` (tông thương hiệu **Deep Plum `#2E0319`**, **Pink CTA `#D9186F`**, nền sáng **`#FAF7F9`** và font **`Be Vietnam Pro`**):

### 6.1. Quy tắc Phân bổ Màu sắc & Ngữ nghĩa Trạng thái
* **80% diện tích Workspace dùng nền sáng (`--surface-white`, `--surface-subtle`):** Đảm bảo bảng số liệu tài chính, trích đoạn hợp đồng và biểu đồ có độ tương phản cao, dễ đọc lâu và mang lại cảm giác minh bạch.
* **15% diện tích dùng nền tối thương hiệu (`--plum-950` đến `--plum-800`):** Dành cho Header, Hero và thanh tóm tắt Ví dòng tiền.
* **5% màu ngữ nghĩa rủi ro (Bắt buộc thống nhất trên cả 5 module, tách biệt khỏi màu nút bấm `--pink-cta`):**
  * **An toàn / Trong ngưỡng (`Safe` — Xanh lá/Ngọc):** Quỹ dự phòng đảm bảo, chưa phát hiện điều khoản bất thường.
  * **Cần thận trọng / Xác minh thêm (`Caution` — Vàng Hổ phách):** Chạm ngưỡng cảnh báo nhẹ, thiếu dữ kiện hợp đồng hoặc cần khảo sát thực địa.
  * **Rủi ro cao / Ngắt mạch lừa đảo (`Danger / Scam Block` — Đỏ Đậm `#DC2626`):** Vi phạm quy tắc trọng yếu, thủng quỹ dự phòng khẩn cấp, hoặc phát hiện mô hình lừa đảo.

### 6.2. Bố cục Khung Kết Quả 3 Tầng (`Unified Result Card`)
Mọi module sau khi bấm phân tích đều hiển thị kết quả theo đúng **1 nhịp điệu thị giác 3 tầng từ trên xuống dưới**, giúp người dùng chỉ cần học cách đọc 1 lần là dùng được cả 5 công cụ:

```text
┌──────────────────────────────────────────────────────────────────────────────┐
│ TẦNG 1: PHÁN QUYẾT TÓM TẮT (Đọc hiểu trong 3 giây)                           │
│ [Nhãn Mức Độ Rủi Ro]  Câu kết luận 1 dòng bằng ngôn ngữ đời thường           │
│ Chỉ số tiền mặt nổi bật: Rủi ro kịch bản xấu (VaR / Tiền cọc / Khóa vốn 0₫) │
├──────────────────────────────────────┬───────────────────────────────────────┤
│ TẦNG 2A: BẰNG CHỨNG & CHỈ SỐ GỐC    │ TẦNG 2B: KHIÊN DÒNG TIỀN CÁ NHÂN      │
│ - Thẻ mã quy tắc (IC-R01, RE-I03,    │ - Số tiền đang xét: 20.000.000 ₫      │
│   OTH-MKT02...) kèm trích dẫn gốc    │ - Thanh khoản còn lại sau giao dịch   │
│ - Hoặc Scorecard 4 trụ cột / Điểm    │ - Quỹ dự phòng còn: X,X tháng         │
│   gãy hòa vốn / Chênh lệch mua-bán   │   (Nút bật Preset / Sửa ví nếu ẩn)    │
├──────────────────────────────────────┴───────────────────────────────────────┤
│ TẦNG 3: HÀNH ĐỘNG TRƯỚC KHI XUỐNG TIỀN & CẦU NỐI NGỮ CẢNH                   │
│ ☑ 3 bước kiểm chứng thực tế (Checklist công chứng / Khảo sát 48h / Cắt lỗ)  │
│ [Nút phụ chuyển tiếp mềm sang module liên quan — mang sẵn số tiền đang xét] │
└──────────────────────────────────────────────────────────────────────────────┘
```

---

## 7. Hạng mục Khớp nối Kỹ thuật Gọn nhẹ & Lộ trình Triển khai

Không cần viết lại các engine tính toán ở backend hay ép mọi API về chung một schema cứng nhắc. Chỉ cần bổ sung **3 lớp nối mỏng**:

### 7.1. Ba điểm nối kỹ thuật cần bổ sung
1. **Bổ sung Router cho 3 loại Hợp đồng thông dụng (`/api/contracts/analyze`):**
   * Kết nối các pipeline đã có sẵn trong `backend/document_extractor/pipeline/` (`investment_contract_pipeline.py`, `rental_contract_pipeline.py`, `employment_contract_pipeline.py`) và `FraudDetection/rules/` lên `backend/APIs/app.py` (hỗ trợ cả upload PDF/ảnh và truyền văn bản).
2. **Bổ sung Chuỗi Giá Mặc Định cho Vàng (`/api/gold/presets` hoặc endpoint phân tích nhanh):**
   * Cung cấp dữ liệu chuỗi giá chuẩn sẵn có ở backend để UI Vàng chạy được ngay với thao tác *"Chọn loại vàng + Nhập số tiền"*, đồng thời vẫn giữ nguyên tùy chọn gửi `quotes_csv` cho chế độ nâng cao.
3. **Khởi tạo `WorkspaceContext` siêu nhẹ ở Frontend:**
   * Quản lý 2 trạng thái dùng chung xuyên suốt các tab mà không gây phụ thuộc chặt:
     * `cashflowProfile`: Đồng bộ hai chiều với `/api/user/cashflow` khi đã đăng nhập, hoặc lưu tạm ở `localStorage` (kèm 3 Preset mẫu) khi ở chế độ Khách.
     * `handoffIntent`: `{ amountVnd?: number; fromModule?: string; targetTab: string; contractType?: string }` — giúp truyền tự động số tiền dự kiến khi người dùng bấm chuyển từ module này sang đối chiếu ở module khác.

### 7.2. Lộ trình Triển khai Đề xuất (3 Giai đoạn)

| Giai đoạn | Hạng mục triển khai chính | Kết quả đạt được |
| :--- | :--- | :--- |
| **Giai đoạn 1: Khung Workspace & Ví Linh Hoạt** | - Tách giao diện thành `Intent Launcher` (Trang chủ) + `Workspace` 2 Cụm (5 tab).<br>- Nâng cấp `PersonalCashflowModal` hỗ trợ chế độ Khách (3 Preset 1-chạm + `localStorage`) bên cạnh tài khoản Firebase.<br>- Tạo component dùng chung `UnifiedResultLayout` (3 tầng). | Người dùng vào trang thấy rõ bức tranh tổng thể, chuyển đổi mượt giữa 5 tính năng và thử được Ví dòng tiền mà không bị ép đăng nhập. |
| **Giai đoạn 2: Kết nối Trọn vẹn 5 Module** | - Đưa `RealEstateReview` vào tab Bất động sản.<br>- Xây dựng UI cho `Cổ phiếu VN50` (SSE 4 bước + thanh trượt số tiền), `Kinh doanh nhỏ` (ô nhập tự nhiên + 2 thanh trượt + ngắt mạch Scam), `Vàng` (chế độ phổ thông + nâng cao), và mở router + UI `Soi Hợp đồng`. | Cả 5 tính năng hoạt động sống 100% với backend thật và có chung ngôn ngữ thị giác nhất quán. |
| **Giai đoạn 3: Cầu nối 1-Chạm & Tối ưu Mobile** | - Gắn `handoffIntent` nối mềm giữa *Kinh doanh nhỏ $\leftrightarrow$ Hợp đồng / Cổ phiếu / Vàng* và *BĐS $\leftrightarrow$ Ví dòng tiền*.<br>- Tối ưu trải nghiệm chụp ảnh hợp đồng trực tiếp bằng camera trên trình duyệt di động và thanh điều hướng dưới (Bottom Nav). | Hoàn thiện trải nghiệm liền mạch, tự nhiên, tối ưu tỷ lệ giữ chân người dùng trên cả máy tính và điện thoại. |
