# Final Proposal: Module Tư Vấn Đầu Tư "Other" Cho Sinh Viên (`VentureAdvisor`) — ScamSheild MVP

Tài liệu này chốt kiến trúc kỹ thuật và phạm vi MVP cho phân nhánh đầu tư **`other`** (kinh doanh nhỏ trên sàn TMĐT, affiliate, mở xe F&B vỉa hè/cổng trường, mua thiết bị/khóa học làm nghề, góp vốn bạn bè/crypto...) dành cho **sinh viên**. Thiết kế đảm bảo **khả thi trong 2–3 ngày**, **trung thực về mặt dữ liệu**, **đã hoàn thiện bộ dữ liệu huấn luyện 4.841 mẫu cùng Notebook benchmark 6 mô hình ML**, và **khác biệt bản chất với ChatGPT/Gemini**.

---

## 1. Định vị Khác biệt Thực Chất (Tại sao ChatGPT/Gemini không thể thay thế?)

Một khung chat LLM thông thường (kể cả khi bật Deep Research) chỉ sinh văn bản ước lượng tĩnh trong một lượt hội thoại và luôn có xu hướng "chiều lòng người dùng" (*sycophancy bias* — cố vẽ ra kế hoạch để tiêu tiền). **ScamSheild `VentureAdvisor`** giải quyết bài toán bằng **3 năng lực hệ thống độc quyền**:

1. **Liên thông Trạng thái Tài chính & Pháp lý Có Cấu Trúc (`Stateful Cross-Module Context`)**:
   - Khóa chéo trực tiếp với hồ sơ `PersonalCashflow` của sinh viên ([data_contracts.py](file:///home/nhminh/AI_Project/ScamSheild/backend/DataContract/data_contracts.py)), đặt lên bàn cân chi phí cơ hội với dữ liệu thật từ `StockAdvisor` (VN50) / `GoldInfo`, và điều hướng thẳng sang các pipeline **Soi Hợp đồng Thuê mặt bằng / Hợp đồng Góp vốn / Hợp đồng Việc làm** sẵn có trong ScamSheild.
2. **5 Mô hình Toán Đa hình + Mô phỏng Monte Carlo Tìm "Điểm Gãy" (`Polymorphic Engine & Breaking-Point Finder`)**:
   - Không dùng LLM tính nhẩm và **không áp một công thức chung cho mọi ý tưởng**. Mỗi khuôn mẫu (`Archetype`) có hàm kinh tế vi mô riêng và chạy **2.000 kịch bản Monte Carlo bằng NumPy** (đồng bộ triết lý với [monte_carlo.py](file:///home/nhminh/AI_Project/ScamSheild/backend/stock/quant/monte_carlo.py)) để tìm chính xác **Xác suất lỗ vốn (`Prob of Loss`)**, **Mức lỗ kịch bản xấu (`VaR 95%` bằng VNĐ)** và **Ngưỡng Chết (`Breaking-Point Threshold`)**.
3. **Cổng Chặn Rủi Ro Phản Biện & Ngắt Mạch Lừa Đảo (`Adversarial Risk Gate & Circuit Breaker`)**:
   - Kết hợp mô hình ML 9 lớp chạy local (`< 2ms`) với bộ Rule định lượng (`OTH-*`). Nếu phát hiện dấu hiệu lừa đảo/đa cấp (`SCAM_BLOCK`), hệ thống **ngắt mạch ngay lập tức** (khóa ngân sách thử nghiệm về `0 ₫`), tuyệt đối không gợi ý "test thử 15% vốn" vào bẫy lừa đảo.

---

## 2. Thiết Kế `Machine Learning` (Đã Có Dataset & Notebook Kaggle) và `Market Research`

### 2.1. Mô Hình ML Phân Loại 9 Lớp (`text -> label`) Trên Bộ Dữ Liệu Đối Chứng 4.841 Mẫu
- **Bài toán**: Sinh viên vừa hỏi về **ý tưởng tự kinh doanh**, vừa hỏi về **các lời mời hợp tác kinh doanh / góp vốn / đa cấp biến tướng**. Nhiều kèo đa cấp ôm hàng hoặc nhượng quyền lùa gà mượn đúng vỏ bọc mặt hàng của kinh doanh thật (mỹ phẩm, cà phê, quần áo, khóa học).
- **Bộ dữ liệu đã hoàn thiện ([vn_student_ventures_dataset.csv](file:///home/nhminh/AI_Project/ScamSheild/backend/VentureAdvisor/data/vn_student_ventures_dataset.csv))**:
  - Quy mô: **4.841 dòng sạch** (UTF-8-SIG, đã lọc trùng lặp, 0 lỗi định dạng), gồm đúng **2 cột `text,label`**.
  - Được sinh theo **3 kịch bản đối chứng (`Contrastive Scenarios`)** trên cùng các ngành nghề quen thuộc với sinh viên:
    1. *Tự kinh doanh / tự đầu tư* $\rightarrow$ **Không lừa đảo** (gán vào 1 trong 5 nhãn hợp pháp).
    2. *Hợp tác kinh doanh / góp vốn với bạn bè, người thân, nhượng quyền minh bạch (không cam kết lãi ảo, không tuyển tuyến dưới)* $\rightarrow$ **Không lừa đảo** (gán vào nhãn hợp pháp tương ứng để không báo động giả với các kèo góp vốn thật).
    3. *Hợp tác kinh doanh / đầu tư vào hệ thống có dấu hiệu trục lợi, đa cấp, nạp tiền hoàn đơn, cam kết bao đầu ra/lãi cố định phi thực tế* $\rightarrow$ **Lừa đảo / Đa cấp** (gán vào 1 trong 4 nhãn `SCAM_*`).

| Nhóm | Nhãn (`label`) | Số mẫu | Ý nghĩa & Hành động điều hướng trong Pipeline |
| :--- | :--- | :---: | :--- |
| **Hợp pháp (5 nhãn)**<br>*(55.8% — 2.699 mẫu)* | `INVENTORY_RESALE` | 559 | Tự nhập hoặc góp vốn bán lẻ quần áo, mỹ phẩm, phụ kiện, đồ 2hand, ăn vặt trên Shopee/TikTok/KTX $\rightarrow$ Chạy `simulate_inventory_resale()`. |
| | `MICRO_OFFLINE_FNB` | 538 | Mở xe cà phê, trà sữa, đồ ăn vặt cổng trường, photobooth, thuê phòng cho thuê lại $\rightarrow$ Chạy `simulate_micro_offline_fnb()`. |
| | `PASSIVE_POOL_CRYPTO` | 536 | Góp vốn thụ động vào quán của bạn bè/người quen (chia lãi thực tế), tự đầu tư crypto/forex/P2P không cam kết lãi ảo $\rightarrow$ Chạy `simulate_passive_pool_crypto()`. |
| | `CREATOR_AFFILIATE` | 534 | Làm Affiliate TikTok/Shopee, Dropship, POD, xây kênh nội dung kiếm tiền $\rightarrow$ Chạy `simulate_creator_affiliate()`. |
| | `TOOL_SKILL_INVEST` | 532 | Mua máy ảnh chụp kỷ yếu, nâng cấp laptop làm freelance, học khóa nghề/ngoại ngữ bình thường $\rightarrow$ Chạy `simulate_tool_skill_invest()`. |
| **Lừa đảo / Đa cấp (4 nhãn)**<br>*(44.2% — 2.142 mẫu)* | `SCAM_MLM_PYRAMID` | 537 | Đa cấp ôm hàng, đóng tiền nhập gói đại lý phân cấp, thưởng hoa hồng tuyển tuyến dưới $\rightarrow$ Ngắt mạch **`SCAM_BLOCK`**. |
| | `SCAM_PONZI_HIGH_YIELD` | 536 | Hợp tác/ủy thác đầu tư cam kết lãi cố định bất thường ($\ge 15\%$/tháng hoặc lãi theo ngày), bao lỗ $\rightarrow$ Ngắt mạch **`SCAM_BLOCK`**. |
| | `SCAM_FAKE_FRANCHISE_COURSE` | 535 | Nhượng quyền 0đ ép cọc nguyên liệu giá cắt cổ, khóa học làm giàu cam kết bao đầu ra/hoàn vốn 100% $\rightarrow$ Ngắt mạch **`SCAM_BLOCK`**. |
| | `SCAM_TASK_CTV` | 534 | Tuyển CTV/Dropship bắt nạp tiền hoàn đơn, thanh toán đơn hộ hưởng hoa hồng, nạp tiền mở khóa rút vốn $\rightarrow$ Ngắt mạch **`SCAM_BLOCK`**. |

- **Notebook Huấn luyện & Benchmark 6 Mô hình trên Kaggle ([venture_classifier_kaggle.ipynb](file:///home/nhminh/AI_Project/ScamSheild/train/venture_classifier_kaggle.ipynb))**:
  - **Đặc trưng (`FeatureUnion`)**: Kết hợp `Word TF-IDF (1, 2)` + `Char_wb TF-IDF (3, 5)` để bắt tốt cả cụm từ ngữ nghĩa lẫn từ viết tắt/teencode sinh viên (`tr`, `củ`, `k`, `sv`, `ktx`, `ctv`, `%/tháng`).
  - **So sánh 6 mô hình**: `LogisticRegression`, `Calibrated_LinearSVC`, `ComplementNB`, `SGD_LogLoss`, `RandomForest`, và `LightGBM` qua **5-Fold Stratified CV** + **Test Set 20%** (baseline thực nghiệm đạt **Accuracy `99.38%`**, **Macro-F1 `0.9939`**).
  - **Xuất Artifact**: Tự động chọn mô hình có `CV Macro-F1` cao nhất, refit trên 100% dữ liệu và đóng gói thành `backend/VentureAdvisor/data/venture_ml_bundle.joblib`.
  - **Công thức tính `scam_probability` khi suy luận (`< 2ms`)**:
    $$\text{scam\_probability} = \sum_{c \in \text{SCAM\_LABELS}} P(y = c \mid \text{text})$$

### 2.2. Kiến trúc `Hybrid 3-Tier Market Intelligence` (Khắc phục hạn chế của WebSearch)
`WebSearch` thông thường không thể cào bảng giá live bên trong tường đóng (walled garden) của Shopee/TikTok Shop hay biết mật độ quán ở một cổng trường cụ thể. Để **không bao giờ bịa số liệu**, hệ thống dùng kiến trúc 3 tầng:

| Tầng dữ liệu | Nguồn dữ liệu kỹ thuật | Vai trò trong Pipeline |
| :--- | :--- | :--- |
| **Tier 1: Kho Chuẩn Hóa Ngành (`vn_venture_benchmarks.json`)** | Biểu phí sàn Shopee/TikTok Shop 2025–2026 chính thức + Phân phối chuẩn (`P10 / P50 / P90`) của biên lợi nhuận, tỷ lệ hoàn hàng, hao hụt, chi phí chìm cho các ngách sinh viên phổ biến thuộc 5 Archetypes. | **Nguồn số học duy nhất** cấp tham số phân phối xác suất cho Engine tính toán & Monte Carlo (đảm bảo 0% ảo giác số liệu). |
| **Tier 2: Tín Hiệu Web Mục Tiêu (`backend/web_search.py`)** | Gọi `WebSearch.verify_company()` (khi có tên công ty/trung tâm/nhượng quyền) + 1 truy vấn kiểm tra tin tức báo chí về *thanh lý trào lưu / phốt lừa đảo / quy định thuế & phí mới*. | Cung cấp **bằng chứng định tính & cảnh báo phốt theo thời gian thực** mà không ép LLM phải tự bịa khoảng giá thị trường. |
| **Tier 3: Tham Số Thực Địa & Thanh Trượt (`Field-Check Anchors`)** | Các biến số bắt buộc phải đếm tại chỗ (VD: lưu lượng khách cổng trường 6h30–8h30 sáng) được khởi tạo theo phân phối `[Thấp, Trung vị, Cao]` của Tier 1. | Chạy mô phỏng độ nhạy trên cả dải và xuất **Checklist Khảo sát Thực địa 48h** để sinh viên tự kiểm chứng trước khi xuống tiền. |

---

## 3. Bảng Đối Chiếu 5 Mô Hình Tính Toán Đa Hình (`Polymorphic Simulators`)

Khi mô hình ML dự đoán câu hỏi thuộc **1 trong 5 nhãn hợp pháp**, **Layer 3 (`simulators.py`)** sẽ chạy mô hình toán học và 2.000 kịch bản Monte Carlo riêng cho đúng nhãn đó:

| Nhãn Hợp Pháp (`Archetype`) | Ví dụ thực tế | Công thức Toán & Biến ngẫu nhiên Monte Carlo (2.000 kịch bản) | Chỉ số "Điểm Gãy" (`Breaking Point`) đặc thù |
| :--- | :--- | :--- | :--- |
| **`INVENTORY_RESALE`** | Bán quần áo/mỹ phẩm/phụ kiện Shopee, TikTok Shop, gom đồ 2hand | `Lãi ròng = Sản lượng × [Giá bán × (1 - %Phí sàn - %Ads) - COGS] - Chi phí đơn hoàn - Vốn kẹt hàng tồn (Dead-stock)`. Biến ngẫu nhiên: *Tỷ lệ hoàn hàng, Tỷ lệ tồn kho ế, Giá bán thực tế*. | **Giá bán tối thiểu không lỗ (`Min Viable Price`)** & **Trần tỷ lệ hoàn hàng tối đa chịu được (`Max Return Rate %`)**. |
| **`CREATOR_AFFILIATE`** | Xây kênh TikTok/Shopee Affiliate, Dropship, POD | `Thu nhập = Số video × Views_MC × CTR_MC × CR_MC × AOV × %Hoa hồng - Chi phí mua mẫu/đạo cụ`. Biến ngẫu nhiên: *Phân phối lượt xem lệch phải (Log-normal) & Tỷ lệ chuyển đổi*. | **Số tháng "0 đồng" (`Zero-Income Burn Months`)** & **Tỷ lệ chuyển đổi tối thiểu để lương/giờ $\ge$ đi làm thêm**. |
| **`MICRO_OFFLINE_FNB`** | Xe cà phê mang đi, trà sữa/ăn vặt cổng trường, photobooth | `Lãi tháng = Số ngày thực bán_MC × [Số khách giờ cao điểm_MC × (Giá bán - Giá cốt) - Hao hụt nguyên liệu ngày] - Thuê chỗ - Khấu hao xe/máy (Sunk Capex mất 70% khi thanh lý)`. | **Số ly/ngày tối thiểu để hòa vốn (`Daily Breakeven Cups`)** & **Mức mất vốn cứng nếu nghỉ sau 2 tháng (`Liquidation Loss VNĐ`)**. |
| **`PASSIVE_POOL_CRYPTO`** | Góp vốn quán bạn bè (chia lãi thực), tự đầu tư Coin/Forex/P2P | Mô phỏng biến động dòng tiền chia lãi thực tế hoặc biến động tài sản rủi ro cao (`Volatility & Drawdown`), cộng rủi ro tranh chấp/kẹt thanh khoản khi góp vốn cá nhân không có tài sản đảm bảo. | **Mức sụt giảm vốn kịch bản xấu (`VaR 95% Loss VNĐ`)** & **Số tháng thu hồi vốn gốc (`Capital Recovery Months`)**. |
| **`TOOL_SKILL_INVEST`** | Mua máy ảnh chụp kỷ yếu, nâng cấp laptop freelance, khóa học nghề | `ROI = [(Số job/tháng_MC × Hệ số mùa vụ × (Đơn giá newbie - Chi phí đi lại)) × Số tháng - (Vốn mua máy/học phí - Giá trị thanh lý máy cũ)]`. | **Số job tối thiểu để thu hồi vốn (`Payback Jobs Count`)** & **Thời gian hoàn vốn thực tế có tính mùa thấp điểm (`Payback Months`)**. |

---

## 4. Kiến Trúc 5 Layer & Danh Sách Function Cần Thiết

### 4.1. Sơ đồ Luồng Xử Lý 5 Layer
```mermaid
flowchart TD
    REQ["POST /api/market/other/analyze\n(idea_text, capital_vnd, weekly_hours, user_overrides, personal_cashflow)"] --> L1
    L1["Layer 1: ML 9-Class Intake & Scam Gate (ml_classifier.py)\n- Dự đoán nhãn từ venture_ml_bundle.joblib (<2ms) + Tính scam_probability\n- Tách số liệu/từ khóa hợp tác & ánh xạ sub_category_id"]
    L1 -- "Nhãn thuộc SCAM_* hoặc scam_prob >= 0.75" --> BLOCK["Ngắt mạch SCAM_BLOCK\n(Chỉ rõ thủ đoạn MLM/Task CTV/Fake Franchise/Ponzi, khóa ngân sách test = 0đ)"]
    L1 -- "Nhãn thuộc 5 Archetype hợp pháp" --> L2["Layer 2: Hybrid Market Intelligence (market_intelligence.py)\n- Nạp phân phối chuẩn Tier 1 từ vn_venture_benchmarks.json\n- Điền tham số khuyết (Parameter Imputation)\n- Chạy WebSearch Tier 2 (verify_company / quét tín hiệu thoái trào)"]
    L2 --> L3["Layer 3: Polymorphic Economic & Monte Carlo Engine (simulators.py)\n- Điều hướng vào đúng 1 trong 5 hàm simulate_* theo Archetype\n- Chạy 2.000 kịch bản NumPy -> Prob of Loss, VaR 95%, Breaking Points\n- So sánh Chi phí cơ hội với Làm thêm / Vàng / Cổ phiếu VN50"]
    L3 --> L4["Layer 4: Cashflow Stress-Test & Rule Engine (rules.py)\n- Kiểm tra sức chịu tải lên PersonalCashflow (hỗ trợ cả sinh viên có income = 0)\n- Kích hoạt bộ Rule OTH-MKT / ECON / CASH / TIME / LEGAL"]
    BLOCK & L4 --> L5["Layer 5: Actionable Playbook & Ecosystem Linker (pipeline.py)\n- Sinh Checklist khảo sát thực địa 48h & Phác đồ test <=15% vốn (nếu không phải Scam)\n- Trả về JSON đồng nhất + Gợi ý chuyển sang Soi Hợp Đồng Thuê/Góp Vốn"]
```

### 4.2. Cấu trúc Thư mục Codebase (Khớp Thực Tế Đã Triển Khai)
```text
ScamSheild/
├── train/
│   └── venture_classifier_kaggle.ipynb      # [ĐÃ TẠO] Notebook Kaggle benchmark 6 mô hình ML & xuất .joblib
└── backend/
    ├── VentureAdvisor/
    │   ├── __init__.py
    │   ├── data/
    │   │   ├── vn_student_ventures_dataset.csv  # [ĐÃ TẠO] 4.841 mẫu sạch (2 cột text,label - 9 nhãn cân bằng)
    │   │   ├── venture_ml_bundle.joblib         # Artifact model ML tốt nhất xuất từ Notebook Kaggle
    │   │   └── vn_venture_benchmarks.json       # Tier 1: Biểu phí sàn + phân phối P10/P50/P90 các ngách sinh viên
    │   ├── ml_classifier.py                     # Layer 1: Load .joblib suy luận 9 nhãn (<2ms) + Regex hints + Scam Gate
    │   ├── market_intelligence.py               # Layer 2: Kết hợp Benchmark Tier 1 + WebSearch Tier 2 + Imputation
    │   ├── simulators.py                        # Layer 3: 5 hàm mô phỏng đa hình + 2.000 paths Monte Carlo NumPy
    │   ├── rules.py                             # Layer 4: Cashflow Stress-Test & Bộ rule OTH-* (TriggeredRule)
    │   └── pipeline.py                          # Layer 5: Điều phối async + Tổng hợp Playbook & Ecosystem Links
    └── APIs/
        └── venture_router.py                    # FastAPI Router: POST /api/market/other/analyze & GET /benchmarks
```

### 4.3. Đặc tả Chi tiết Các Function Cần Thiết Theo Từng Layer

#### **Layer 1 — `backend/VentureAdvisor/ml_classifier.py`**
1. `normalize_vn_text(text: str) -> str`
   - Chuẩn hóa Unicode NFC, hạ chữ thường, gom khoảng trắng thừa (đồng bộ 100% với hàm tiền xử lý trong [venture_classifier_kaggle.ipynb](file:///home/nhminh/AI_Project/ScamSheild/train/venture_classifier_kaggle.ipynb)).
2. `extract_context_hints(idea_text: str, capital_vnd: float, weekly_hours: float) -> dict[str, Any]`
   - Dùng Regex & từ khóa nhẹ tách nhanh: giá nhập/giá bán dự kiến (`"75k"`, `"149k"`), `%` lãi cam kết, dấu hiệu góp vốn chung/thuê mặt bằng (`is_partnership_or_rental: bool` để bật rule pháp lý `OTH-LEGAL01`), tên đối tác/công ty, và `sub_category_id` để tra bảng Benchmark Tier 1.
3. `predict_venture_label(idea_text: str) -> VentureMLPrediction`
   - Load `venture_ml_bundle.joblib` (cache bằng `@lru_cache`), gọi `predict_proba()` trả về:
     - `predicted_label`: 1 trong 9 nhãn (`VALID_LABELS`).
     - `confidence`: Xác suất của nhãn cao nhất.
     - `scam_probability`: Tổng xác suất của 4 nhãn `SCAM_*`.
     - `archetype`: Nếu `predicted_label` thuộc 5 nhãn hợp pháp thì giữ nguyên; nếu thuộc 4 nhãn `SCAM_*` thì gán `None` (hoặc khuôn mẫu bị mạo danh).
     - `scam_scheme_type`: `"NONE"` nếu hợp pháp, hoặc tên nhãn `SCAM_*` tương ứng.
4. `evaluate_preflight_scam_gate(prediction: VentureMLPrediction, hints: dict) -> tuple[bool, list[TriggeredRule]]`
   - Kích hoạt ngắt mạch `SCAM_BLOCK` ngay lập tức nếu `prediction.predicted_label` thuộc `SCAM_LABELS` hoặc `prediction.scam_probability >= 0.75` hoặc cam kết lãi cố định $\ge 15\%$/tháng.

#### **Layer 2 — `backend/VentureAdvisor/market_intelligence.py`**
1. `get_category_benchmark(sub_category_id: str, archetype: str) -> dict[str, Any]`
   - Đọc dữ liệu chuẩn Tier 1 từ `vn_venture_benchmarks.json` (gồm biểu phí sàn, dải giá tham chiếu `p10/p50/p90`, tỷ lệ hoàn hàng/hao hụt, `min_viable_capex_vnd`, và danh sách câu hỏi khảo sát thực địa).
2. `impute_missing_parameters(user_overrides: dict, hints: dict, benchmark: dict, capital_vnd: float) -> tuple[dict[str, float], list[str]]`
   - Tự động điền các tham số sinh viên bỏ trống bằng giá trị trung vị (`P50`) của ngành và ghi nhận danh sách các trường đã nội suy (`assumed_fields`) để minh bạch trên UI.
3. `fetch_live_market_signals(sub_category_label: str, counterparty_name: str | None, web_search: WebSearch) -> dict[str, Any]`
   - Nếu có `counterparty_name` (công ty, trung tâm, thương hiệu nhượng quyền), gọi `await web_search.verify_company()`.
   - Gọi 1 truy vấn gọn qua `web_search.search_query()` kiểm tra tín hiệu thoái trào/thanh lý hoặc cảnh báo lừa đảo mới nhất; có timeout ngắn (`8.0s`) và fallback an toàn về Tier 1 nếu mạng chậm.

#### **Layer 3 — `backend/VentureAdvisor/simulators.py`**
1. `run_polymorphic_simulation(archetype: str, params: dict, benchmark: dict, capital_vnd: float, weekly_hours: float) -> dict[str, Any]`
   - Hàm dispatcher điều hướng sang đúng 1 trong 5 hàm mô phỏng chuyên biệt bên dưới (mỗi hàm dùng `numpy.random.default_rng(seed)` chạy **2.000 kịch bản Monte Carlo trong 3–6 tháng**):
   - `simulate_inventory_resale(...)`: Tính thác nước bào mòn lợi nhuận đơn vị, vốn kẹt tồn kho (`dead_stock_vnd`), điểm gãy giá bán & tỷ lệ hoàn hàng.
   - `simulate_creator_affiliate(...)`: Mô phỏng phễu `Views -> Clicks -> Orders` theo phân phối Log-Normal, tính xác suất 0 đồng trong 2 tháng đầu và thu nhập kỳ vọng theo giờ.
   - `simulate_micro_offline_fnb(...)`: Mô phỏng công suất điểm bán theo thời tiết/mùa thi, hao hụt nguyên liệu tươi, khấu hao `Sunk Capex` khi thanh lý xe/máy móc.
   - `simulate_passive_pool_crypto(...)`: Mô phỏng biến động lợi nhuận chia lãi thực tế / rủi ro kẹt vốn khi góp vốn cá nhân hoặc biến động tài sản crypto.
   - `simulate_tool_skill_invest(...)`: Mô phỏng số lượng job theo mùa vụ, chi phí khấu hao thiết bị/khóa học và số tháng hoàn vốn (`Payback Months`).
2. `build_opportunity_cost_matrix(sim_result: dict, capital_vnd: float, weekly_hours: float) -> list[dict[str, Any]]`
   - Đặt kết quả P50 và rủi ro mất vốn (`VaR 95%`) của ý tưởng cạnh 3 phương án chuẩn trong ScamSheild: *(1) Làm thêm/Gia sư sinh viên (0đ rủi ro vốn)*, *(2) Tích sản Cổ phiếu cơ bản VN50 (`StockAdvisor`)*, và *(3) Giữ Vàng/Tiết kiệm (`GoldInfo`)*.

#### **Layer 4 — `backend/VentureAdvisor/rules.py`**
1. `stress_test_student_cashflow(capital_vnd: float, sim_result: dict, personal_cashflow: PersonalCashflow | None) -> dict[str, Any]`
   - Tính toán an toàn kể cả khi sinh viên có `income == 0` hoặc chưa khai báo `PersonalCashflow` (dùng ngưỡng chi tiêu sinh viên cơ sở nếu khuyết, không gọi `calculate_cashflow()` gốc để tránh `ValueError` khi `income == 0`).
   - Tính `post_invest_runway_months` (số tháng tiền trọ/ăn học còn lại sau khi trừ phần vốn bị khóa cứng và mức lỗ kịch bản xấu `mc_var_95_vnd`).
2. `evaluate_venture_rules(archetype: str | None, ml_pred: VentureMLPrediction, hints: dict, market_signals: dict, sim_result: dict | None, cashflow_stress: dict) -> list[TriggeredRule]`
   - Chạy bộ quy tắc định lượng (`OTH-SCAM01..04` ứng với 4 nhãn `SCAM_*`, cùng `OTH-MKT01`, `OTH-MKT02`, `OTH-ECON01`, `OTH-CASH01`, `OTH-TIME01`, `OTH-LEGAL01`), trả về danh sách `TriggeredRule` chuẩn của [common.py](file:///home/nhminh/AI_Project/ScamSheild/backend/FraudDetection/rules/common.py) với `severity` chuẩn hóa (`"low" | "medium" | "high"`).

#### **Layer 5 — `backend/VentureAdvisor/pipeline.py` & `backend/APIs/venture_router.py`**
1. `build_validation_playbook(archetype: str | None, verdict: str, capital_vnd: float, sim_result: dict | None, benchmark: dict | None) -> dict[str, Any]`
   - Nếu `verdict == "SCAM_BLOCK"`: Khóa `is_enabled = false`, `max_test_budget_vnd = 0`, trả về hướng dẫn nhận diện thủ đoạn lừa đảo & bảo toàn 100% vốn.
   - Nếu hợp lệ: Khóa trần ngân sách test ở `15%–20%` vốn, xuất **3 bước khảo sát thực địa 48h (`field_check_steps`)** và **Điều kiện cắt lỗ định lượng (`kill_criteria`)** lấy trực tiếp từ `breaking_points` của Layer 3.
2. `analyze_other_investment(request: VentureAnalyzeRequest) -> VentureAnalyzeResponse`
   - Hàm async chính điều phối trọn luồng 5 Layer, tổng hợp `risk_score (0–100)`, `verdict` (`"SCAM_BLOCK" | "HIGH_RISK_AVOID" | "CAUTION_MICRO_TEST" | "VIABLE_WITH_GUARDRAILS"`) và liên kết điều hướng sang module Soi Hợp Đồng tương ứng.

---

## 5. Mẫu Schema Input / Output Của Endpoint `POST /api/market/other/analyze`

### 5.1. Request Payload (`VentureAnalyzeRequest`)
```json
{
  "idea_text": "Em có 10 triệu tiết kiệm, định nhập áo thun unisex Quảng Châu giá sỉ 75k về bán trên TikTok Shop giá 149k, tuần rảnh khoảng 20 tiếng.",
  "capital_vnd": 10000000,
  "weekly_hours": 20,
  "user_overrides": {
    "unit_cost_vnd": 75000,
    "expected_price_vnd": 149000,
    "expected_monthly_units": null
  },
  "personal_cashflow": {
    "income": 0,
    "essential_spending": 3500000,
    "non_essential": 800000,
    "repay": 0,
    "liquidity": 14000000,
    "invest": 10000000
  }
}
```

### 5.2. Response Payload (`VentureAnalyzeResponse`)
```json
{
  "verdict": "CAUTION_MICRO_TEST",
  "risk_score": 64,
  "ml_classification": {
    "predicted_label": "INVENTORY_RESALE",
    "archetype": "INVENTORY_RESALE",
    "archetype_label": "Bán lẻ có ôm hàng tồn kho (Sàn TMĐT / KTX)",
    "confidence": 0.96,
    "scam_scheme_type": "NONE",
    "scam_probability": 0.03,
    "is_scam_blocked": false,
    "sub_category_id": "fashion_tiktok_shopee",
    "sub_category_label": "Thời trang phổ thông trên TikTok Shop / Shopee",
    "is_partnership_or_rental": false
  },
  "market_intelligence": {
    "data_tier_used": "TIER1_CURATED_BENCHMARK + TIER2_LIVE_SIGNAL",
    "lifecycle_status": "RED_OCEAN_SATURATED",
    "crowding_score": 82,
    "benchmark_ranges": {
      "platform_fee_pct": 14.0,
      "affiliate_ads_take_rate_pct": 12.0,
      "return_and_fail_rate_pct_p50": 10.0,
      "market_price_p10_vnd": 65000,
      "market_price_p50_vnd": 109000,
      "market_price_p90_vnd": 185000
    },
    "assumed_parameters": ["expected_monthly_units (nội suy P50 = 45 đơn/tháng)"],
    "live_signals": {
      "counterparty_verification": null,
      "market_notes": [
        "Cạnh tranh trực diện với các xưởng may gia công livestream bán lẻ ở vùng giá 69k–109k.",
        "Biểu phí cố định và phí thanh toán sàn TMĐT năm 2025–2026 dao động 12%–16% chưa gồm chi phí Affiliate."
      ]
    }
  },
  "polymorphic_simulation": {
    "model_type": "INVENTORY_RESALE_MONTE_CARLO_2000",
    "deterministic_unit_economics": {
      "at_user_price_vnd": 149000,
      "naive_gross_profit_per_unit_vnd": 74000,
      "real_net_profit_per_unit_vnd": 18600,
      "real_net_margin_pct": 12.5,
      "at_market_p50_price_vnd": 109000,
      "net_profit_at_market_p50_vnd": -2800
    },
    "monte_carlo_3m_summary": {
      "n_simulations": 2000,
      "prob_loss_pct": 48.5,
      "p05_net_profit_3m_vnd": -4200000,
      "p50_net_profit_3m_vnd": 350000,
      "p90_net_profit_3m_vnd": 3900000,
      "mc_var_95_loss_vnd": 4200000,
      "effective_hourly_wage_p50_vnd": 5800
    },
    "breaking_points": {
      "min_viable_selling_price_vnd": 114500,
      "max_tolerable_return_rate_pct": 16.4,
      "min_monthly_orders_to_cover_deadstock": 38
    }
  },
  "opportunity_cost_comparison": [
    {"option": "Phương án đang xét (Kịch bản trung vị P50)", "monthly_return_vnd": 116000, "var_95_loss_vnd": 4200000, "hours_per_month": 80},
    {"option": "Làm thêm / Gia sư sinh viên (80h/tháng @ 30k/h)", "monthly_return_vnd": 2400000, "var_95_loss_vnd": 0, "hours_per_month": 80},
    {"option": "Phân bổ vào Cổ phiếu cơ bản VN50 / Vàng", "monthly_return_vnd": 100000, "var_95_loss_vnd": 850000, "hours_per_month": 2}
  ],
  "cashflow_stress_test": {
    "remaining_liquidity_after_invest_vnd": 4000000,
    "post_invest_runway_months": 1.14,
    "worst_case_runway_months_at_var95": 0.95,
    "status": "below_minimum_reserve"
  },
  "triggered_rules": [
    {
      "rule_id": "OTH-MKT02",
      "severity": "high",
      "title": "Định giá dự kiến (149k) cao hơn trung vị thị trường (109k), nhưng hạ về 109k thì âm biên lợi nhuận (-2.800 ₫/đơn)",
      "detail": "Điểm gãy giá bán tối thiểu để không lỗ với giá nhập 75k là 114.500 ₫/đơn.",
      "evidence_fields": ["expected_price_vnd", "unit_cost_vnd", "min_viable_selling_price_vnd"]
    },
    {
      "rule_id": "OTH-CASH01",
      "severity": "high",
      "title": "Dồn 10/14 triệu tiền tiết kiệm vào hàng tồn kho kéo quỹ dự phòng sinh hoạt xuống còn 1,14 tháng",
      "detail": "Dưới ngưỡng an toàn tối thiểu 2 tháng chi phí thiết yếu (3,5 triệu/tháng) của sinh viên.",
      "evidence_fields": ["liquidity", "invest", "post_invest_runway_months"]
    }
  ],
  "validation_playbook": {
    "is_enabled": true,
    "max_test_budget_vnd": 1500000,
    "capital_preserved_vnd": 8500000,
    "field_check_steps": [
      "Bước 1 (0 ₫ tồn kho - 7 ngày): Đăng ký TikTok Affiliate gắn giỏ hàng của 3 shop đang bán đúng mẫu áo 139k–149k để kiểm chứng khả năng làm content ra đơn trước khi tự nhập hàng.",
      "Bước 2 (Khảo sát giá sỉ thực tế): Tìm tối thiểu 3 nguồn sỉ có giá nhập <= 62.000 ₫/áo (để điểm gãy hòa vốn hạ xuống mức an toàn 95.000 ₫).",
      "Bước 3 (Test tối đa 1,5 triệu ₫): Chỉ nhập thử 15–20 áo ở 1 màu/2 size dễ bán nhất sau khi có video đạt >5.000 views tự nhiên."
    ],
    "kill_criteria": "Dừng nhập hàng ngay nếu sau 14 ngày giá bán thực tế không giữ được trên ngưỡng gãy 114.500 ₫ hoặc tỷ lệ hoàn đơn vượt 16,4%."
  },
  "ecosystem_links": {
    "recommended_contract_checker": null,
    "recommended_stock_comparison_url": "/api/stock/recommendations"
  }
}
```
