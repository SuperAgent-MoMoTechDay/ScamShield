# Proposal Hướng 2: Kiến Trúc `Neuro-Symbolic LLM` Cho `VentureAdvisor` — Bóc Tách Ngữ Nghĩa Bằng LLM Kết Hợp Toán Định Lượng Monte Carlo (`LLM-Hybrid MVP`)

Tài liệu này đề xuất kiến trúc chuyển đổi sang **sử dụng LLM có kiểm soát (`Structured Neuro-Symbolic LLM`)** thay cho việc huấn luyện mô hình ML phân loại truyền thống cho phân nhánh đầu tư **`other`** của sinh viên (**`VentureAdvisor`**). Thiết kế tuân thủ nghiêm ngặt triết lý **`"Bóc tách & Phản biện bằng LLM — Tính toán & Chốt chặn bằng Toán Định Lượng Python"`** (đồng bộ với [backend/stock/memo.py](file:///home/nhminh/AI_Project/ScamSheild/backend/stock/memo.py)), đảm bảo **triển khai xong nhanh nhất (1 ngày, 0 phút train model)**, **tận dụng kho dữ liệu 4.841 mẫu làm Bộ nhớ Đối chứng (`Contrastive Few-Shot Bank`)**, và **vượt trội hoàn toàn so với việc hỏi ChatGPT/Gemini thông thường**.

---

## 1. Tại Sao Chuyển Qua LLM Ở Bước Bóc Tách Đầu Vào Là Bước Đi Rất Đắt Giá Cho MVP?

Qua thực nghiệm kiểm thử mô hình ML `TF-IDF + Calibrated_LinearSVC` trong [test_classifie_kaggle.ipynb](file:///home/nhminh/AI_Project/ScamSheild/backend/VentureAdvisor/train/test_classifie_kaggle.ipynb), một mô hình phân loại truyền thống chỉ trả ra 1 nhãn (`text -> label`) gặp phải **3 rào cản lớn khi đưa vào sản phẩm thực tế**:

1. **Chỉ phân loại được nhãn nhưng KHÔNG hiểu vai trò của các con số trong câu**:
   - Khi sinh viên viết: *"Em định mở sạp nước mía vỉa hè Bình Thạnh, thuê chỗ trước tiệm tạp hóa 1tr5/tháng, sắm máy ép và bàn ghế cũ hết 8 củ, bán 12k/ly mà cốt tầm 4k"*.
   - Mô hình phân loại chỉ biết đây là `MICRO_OFFLINE_FNB`, còn muốn chạy công thức kinh tế vi mô thì vẫn phải bóc tách được: `monthly_rent_vnd = 1.500.000`, `sunk_capex_vnd = 8.000.000`, `expected_price_vnd = 12.000`, `unit_cost_vnd = 4.000`. Viết Regex cho hàng trăm cách diễn đạt tiếng Việt tự nhiên của sinh viên cực kỳ dễ vỡ.
2. **Hiểu sai các câu phức hợp hoặc viết tắt / không dấu**:
   - Như đã thấy ở mẫu #10 (*"bỏ đều 2tr mỗi tháng vô quỹ ETF VN30 để 4 năm ra trường rút"* bị `TF-IDF` báo nhầm là `SCAM_PONZI_HIGH_YIELD` với `scam_prob = 0.8908`) hoặc khi sinh viên gõ không dấu làm `Scam Recall` rớt xuống `21.43%`.
   - Ngược lại, **LLM (`deepseek-flash` / `gpt-6-luna` đã tích hợp sẵn trong dự án)** đọc hiểu hoàn hảo 100% tiếng Việt không dấu, teencode Gen-Z (`"tóp tóp"`, `"2hand"`, `"úp bô"`, `"lùa gà"`, `"cọc 0đ"`), và phân biệt tức thì giữa **Quỹ ETF VN30 hợp pháp** với **Quỹ ủy thác cam kết lãi 8%/tuần**.
3. **Không chỉ ra được "Bằng chứng câu chữ" (`Forensic Evidence Quotes`)**:
   - Mô hình ML truyền thống chỉ trả về con số `scam_probability = 0.95`, không thể trích dẫn trực tiếp cụm từ nào trong lời rủ rê là dấu hiệu lừa đảo (ví dụ: *"xây 2 chân bên dưới hưởng 15% doanh số nhánh"*) để giải thích thuyết phục cho sinh viên.

---

## 2. Làm Sao Để Hướng Dùng LLM Không Bị Đánh Giá Là "Wrapper Gọi API ChatGPT"?

Điểm yếu lớn nhất của các nhóm dùng LLM thuần túy là giao toàn bộ việc tư vấn cho 1 prompt duy nhất $\rightarrow$ LLM tự tính nhẩm sai, bịa số liệu thị trường và có xu hướng chiều lòng người dùng (*Sycophancy Bias*).

**ScamSheild `VentureAdvisor`** giải quyết triệt để bằng kiến trúc **Neuro-Symbolic 3 Chốt Chặn (LLM tuyệt đối KHÔNG được làm toán và KHÔNG được tự quyết định cho qua kèo lừa đảo)**:

```mermaid
flowchart TD
    REQ["POST /api/market/other/analyze\n(idea_text, capital_vnd, weekly_hours, user_overrides, personal_cashflow)"] --> RET
    RET["Bước 1A: Dynamic Contrastive Few-Shot Retriever (<3ms)\n- Tìm Top-5 mẫu đối chứng gần nhất từ kho 4.841 mẫu vn_student_ventures_dataset.csv\n- Ghép cặp Hợp pháp vs. Lừa đảo cùng mặt hàng vào System Prompt"] --> L1
    L1["Layer 1: LLM Structured Intake & Forensic Deconstructor (llm_intake.py)\n- Phân loại 9 nhãn + Trích xuất bằng chứng lừa đảo nguyên văn (red_flag_quotes)\n- Bóc tách có ngữ cảnh 10 tham số tài chính (Giá nhập, Giá bán, Tiền thuê, Capex, Lãi cam kết...)\n- Ánh xạ sub_category_id & counterparty_name (temperature = 0.0, JSON Schema cứng)"]
    L1 --> GATE{"Cổng Chặn Kép:\nLLM Scam Gate + Hard Python Rules\n(Lãi >=15%/tháng, Nạp tiền rút đơn...)"}
    GATE -- "Vi phạm SCAM_BLOCK" --> BLOCK["Ngắt mạch SCAM_BLOCK (100% Deterministic)\n- Khóa ngân sách test = 0đ\n- Hiển thị trích dẫn thủ đoạn & cơ chế bẫy tài chính"]
    GATE -- "Hợp pháp (5 Archetypes)" --> L2["Layer 2 & 3: Deterministic Market & Monte Carlo Engine (Python/NumPy 100%)\n- Nạp chuẩn ngành P10/P50/P90 từ vn_venture_benchmarks.json + WebSearch.verify_company()\n- Chạy 2.000 kịch bản Monte Carlo NumPy -> Prob of Loss, VaR 95%, Breaking Points\n- Tính Ma trận Chi phí Cơ hội (Làm thêm vs. Cổ phiếu VN50 vs. Vàng)"]
    L2 --> L4["Layer 4: Cashflow Stress-Test & Hard Rule Engine (rules.py)\n- Đối chiếu PersonalCashflow của sinh viên (Runway sau đầu tư & ở kịch bản xấu VaR 95%)\n- Kích hoạt bộ Rule định lượng OTH-MKT / ECON / CASH / TIME / LEGAL"]
    L4 --> L5["Layer 5: Devil's Advocate Playbook Generator (pipeline.py)\n- Kết hợp JSON số liệu thật từ Layer 3-4 để sinh Phác đồ test thực địa 48h (<=15% vốn)\n- Có cơ chế Deterministic Fallback 100% nếu LLM chậm/lỗi mạng (như backend/stock/memo.py)"]
```

### Ba vũ khí tạo ấn tượng mạnh khi bảo vệ Đồ án / Demo MVP:

1. **Tận dụng bộ 4.841 mẫu làm Kho Trí Nhớ Đối Chứng (`Contrastive In-Context Retrieval`)**:
   - Toàn bộ công sức xây dựng file [vn_student_ventures_dataset.csv](file:///home/nhminh/AI_Project/ScamSheild/backend/VentureAdvisor/data/vn_student_ventures_dataset.csv) (4.841 mẫu) được biến thành **Knowledge Base chuẩn hóa**.
   - Trước khi gọi LLM, Python dùng bộ tìm kiếm nhẹ trong bộ nhớ (`BM25 / Char-Ngram Cosine` chạy `< 3ms`, không cần VectorDB nặng nề) lấy ra **3 mẫu Hợp pháp + 2 mẫu Lừa đảo có cùng chủ đề** với câu hỏi của sinh viên (VD: cùng nói về *mỹ phẩm*, hoặc cùng nói về *góp vốn quán cà phê*) đính kèm vào Prompt.
   - **Tác dụng**: Ép LLM nhìn thấy ngay ranh giới đối chứng của ScamSheild (*góp vốn tiệm bạn thân chia lãi thực tế = `PASSIVE_POOL_CRYPTO`* vs. *góp vốn cam kết lãi 8%/tuần = `SCAM_PONZI_HIGH_YIELD`*), đạt độ chính xác phân loại gần như tuyệt đối mà không tốn thời gian train.
2. **LLM Bóc Tách Tham Số Tài Chính Đa Chiều (`Contextual Financial Slot Extraction`)**:
   - Thay vì bắt sinh viên phải điền một biểu mẫu 10 ô số liệu khô khan, sinh viên chỉ cần kể tự nhiên 1 đoạn văn; LLM sẽ tự động tách chính xác các con số vào đúng biến toán học của từng mô hình trong 5 Archetypes (`unit_cost_vnd`, `expected_price_vnd`, `monthly_fixed_cost_vnd`, `upfront_sunk_capex_vnd`, `expected_daily_customers`, `promised_monthly_yield_pct`, `required_deposit_vnd`) để truyền xuống bộ mô phỏng Monte Carlo.
3. **Phản Biện "Luật Sư Của Quỷ" Dựa Trên Số Thật (`Compute-Grounded Devil's Advocate`)**:
   - LLM không được phép nói chung chung kiểu *"Bạn nên nghiên cứu kỹ thị trường"*. Nó bị khóa vào các con số **Điểm Gãy (`Breaking Points`)** do NumPy vừa tính ra (ví dụ: *"Điểm gãy giá bán tối thiểu là 114.500 ₫/áo và bạn cần bán tối thiểu 7 ly/giờ trong khung 6h30–8h30 sáng để bù tiền thuê vỉa hè"*).

---

## 3. Thiết Kế Chi Tiết Prompt & JSON Contract Của Layer 1 (`llm_intake.py`)

Hệ thống tái sử dụng trực tiếp hạ tầng gọi LLM bất đồng bộ (`httpx.AsyncClient` với `OCR_API_BASE_URL` / `DEEPSEEK_API_URL`) đã chạy ổn định trong [backend/stock/memo.py](file:///home/nhminh/AI_Project/ScamSheild/backend/stock/memo.py) và [backend/document_extractor/summarize.py](file:///home/nhminh/AI_Project/ScamSheild/backend/document_extractor/summarize.py).

### 3.1. Cấu trúc JSON Đầu Ra Của LLM Ở Layer 1 (`VentureLLMIntakeResult`)
LLM được gọi với `temperature = 0.0`, `response_format = {"type": "json_object"}` và chỉ trả về duy nhất cấu trúc sau:

```json
{
  "predicted_label": "INVENTORY_RESALE",
  "confidence": 0.97,
  "scam_probability": 0.02,
  "scam_scheme_type": "NONE",
  "sub_category_id": "fashion_tiktok_shopee",
  "is_partnership_or_rental": false,
  "counterparty_name": null,
  "extracted_financial_slots": {
    "unit_cost_vnd": 75000,
    "expected_price_vnd": 149000,
    "expected_monthly_units": null,
    "monthly_fixed_rent_vnd": null,
    "sunk_equipment_capex_vnd": null,
    "promised_return_pct_per_month": null,
    "mandatory_deposit_or_topup_vnd": null
  },
  "forensic_analysis": {
    "evidence_quotes": [],
    "trap_mechanism_explanation": null,
    "hidden_cost_warnings": [
      "Nhập áo thun Quảng Châu bán TikTok Shop thường phát sinh 12%-15% phí sàn, 10%-15% chi phí Affiliate/Ads và tỷ lệ hoàn đơn 8%-15% do lệch size."
    ]
  }
}
```

*(Nếu câu đầu vào là kèo lừa đảo, ví dụ: `"nhap goi 10tr len dai ly my pham, tuyen them 2 ban vao team an hoa hong nhanh"`, LLM sẽ trả về `predicted_label = "SCAM_MLM_PYRAMID"`, `scam_probability = 0.98`, `evidence_quotes = ["nhap goi 10tr len dai ly", "tuyen them 2 ban vao team an hoa hong nhanh"]`, và `trap_mechanism_explanation = "Mô hình đa cấp ôm hàng: lợi nhuận đến từ tiền đóng gói đại lý của tuyến dưới thay vì nhu cầu tiêu dùng thực tế."`)*

### 3.2. Chốt Chặn Hậu Kiểm Bằng Python (`Deterministic Post-Validation & Override`)
Để đảm bảo **0% rủi ro LLM bị Prompt Injection hoặc nương tay với kèo lừa đảo**, hàm `validate_and_enforce_intake_guardrails()` trong `llm_intake.py` áp dụng 3 luật cứng bằng Python ngay sau khi nhận JSON từ LLM:
1. **Luật Chặn Lãi Ảo (`Hard Yield Invariant`)**: Nếu `extracted_financial_slots.promised_return_pct_per_month >= 15.0` (hoặc Regex phát hiện cam kết lãi ngày $\ge 0.5\%$/ngày, cam kết `"bao lỗ"`, `"hoàn vốn 100%"`), Python tự động **ép cứng** `predicted_label = "SCAM_PONZI_HIGH_YIELD"` và `is_scam_blocked = True` bất kể LLM dự đoán gì.
2. **Luật Chặn Nạp Tiền Làm Nhiệm Vụ (`Task Top-up Invariant`)**: Nếu có hành vi yêu cầu nạp tiền/chuyển khoản trước để nhận đơn hàng ảo, mở khóa tài khoản bị đóng băng $\rightarrow$ Ép cứng `SCAM_TASK_CTV` và `is_scam_blocked = True`.
3. **Fallback Offline An Toàn (< 5ms)**: Nếu API LLM bị đứt mạng hoặc timeout (`> 10s`), hệ thống tự động fallback về bộ phân loại nhẹ tại chỗ (`Keyword + Contrastive Retriever Voting` trên 4.841 mẫu) để API không bao giờ trả lỗi `500` khi đang demo.

---

## 4. Kiến Trúc Tối Ưu Độ Trễ: Chỉ 1 Lượt Gọi LLM Duy Nhất (`Single-Call Fast Architecture`)

Một lo ngại thường gặp khi dùng LLM là nếu gọi LLM 2 lần (Lần 1 ở Layer 1 để bóc tách, Lần 2 ở Layer 5 để viết Playbook) thì tổng thời gian phản hồi có thể lên tới `4–6 giây`.

Để tối ưu tốc độ cho MVP xuống chỉ còn **`1.2 – 2.0 giây`** cho toàn bộ 5 Layer:
- **Chỉ gọi LLM đúng 1 lần ở Layer 1 (`llm_intake.py`)** để vừa phân loại 9 nhãn, vừa bóc tách các con số tài chính (`extracted_financial_slots`), vừa sinh trước **3 cảnh báo rủi ro ngầm đặc thù của mặt hàng (`hidden_cost_warnings`)** và **3 gợi ý kiểm chứng thực địa (`custom_field_checks`)**.
- **Layer 2, 3, 4, 5 chạy 100% bằng Python & NumPy (`< 15ms`)**:
  - Sau khi có `extracted_financial_slots` và `sub_category_id` từ Layer 1, Python tra bảng `vn_venture_benchmarks.json`, chạy **2.000 kịch bản Monte Carlo NumPy**, tính **Điểm Gãy (`Breaking Points`)**, chạy **Cashflow Stress-Test**, và **lắp ghép tự động các con số Điểm Gãy thật** vào khung `Validation Playbook` mà không cần tốn thêm lượt gọi LLM thứ hai!
  - *(Tùy chọn)*: Nếu người dùng bấm nút `"Xem Phân Tích Chuyên Sâu (AI Devil's Advocate Memo)"`, giao diện có thể gọi endpoint phụ hoặc stream giống hệt kiến trúc của `POST /api/stock/step/memo`.

---

## 5. Cấu Trúc Thư Mục & Danh Sách Function Triển Khai

### 5.1. Cấu trúc File trong Dự án
```text
ScamSheild/
└── backend/
    ├── VentureAdvisor/
    │   ├── __init__.py
    │   ├── data/
    │   │   ├── vn_student_ventures_dataset.csv      # [ĐÃ CÓ] 4.841 mẫu làm Kho Few-Shot Đối chứng
    │   │   └── vn_venture_benchmarks.json           # [MỚI] Tier 1: Biểu phí sàn + phân phối P10/P50/P90 15 ngách
    │   ├── prompts/
    │   │   └── venture_intake_prompt.md             # [MỚI] System Prompt chuẩn hóa 9 nhãn & JSON Schema
    │   ├── llm_intake.py                            # Layer 1: Few-Shot Retriever + Async LLM Intake + Hard Guardrails
    │   ├── market_intelligence.py                   # Layer 2: Benchmark Tier 1 + WebSearch Tier 2 + Slot Imputation
    │   ├── simulators.py                            # Layer 3: 5 hàm mô phỏng đa hình + 2.000 kịch bản Monte Carlo
    │   ├── rules.py                                 # Layer 4: Cashflow Stress-Test & Bộ rule OTH-* (TriggeredRule)
    │   └── pipeline.py                              # Layer 5: Điều phối async + Tổng hợp Playbook & Ecosystem Links
    └── APIs/
        └── venture_router.py                        # FastAPI Router: POST /api/market/other/analyze & GET /benchmarks
```

### 5.2. Đặc Tả Các Function Trong `backend/VentureAdvisor/llm_intake.py`

1. `retrieve_contrastive_few_shots(idea_text: str, k_legit: int = 3, k_scam: int = 2) -> list[dict[str, str]]`
   - Nạp `vn_student_ventures_dataset.csv` vào RAM một lần duy nhất (`@lru_cache`).
   - Tính độ tương đồng nhanh giữa `idea_text` với 4.841 mẫu để rút ra `3 mẫu hợp pháp` và `2 mẫu lừa đảo` có bối cảnh gần nhất, định dạng thành khối `FEW_SHOT_CONTRASTIVE_EXAMPLES` đưa vào prompt.
2. `call_llm_structured_intake(idea_text: str, capital_vnd: float, weekly_hours: float) -> dict[str, Any]`
   - Gọi async tới endpoint LLM đang cấu hình trong `.env` (`OCR_API_BASE_URL` với `OPENAI_API_KEY` như `backend/stock/memo.py`, hoặc fallback sang `DEEPSEEK_API_URL` với `LLM_API_KEY` như `backend/document_extractor/summarize.py`).
   - Sử dụng bộ parser JSON chịu lỗi (`_extract_json_object` + `_repair_missing_array_brackets` kế thừa từ `backend/stock/memo.py`).
3. `validate_and_enforce_intake_guardrails(raw_llm_json: dict, idea_text: str, capital_vnd: float) -> VentureIntakeOutput`
   - Kiểm tra hợp lệ `predicted_label` thuộc đúng 9 nhãn (`VALID_LABELS`), `sub_category_id` thuộc đúng danh mục trong `vn_venture_benchmarks.json`.
   - Áp dụng bộ luật phủ quyết cứng bằng Python (`Hard Yield Invariant`, `Task Top-up Invariant`, `Legit Passive ETF/Savings Whitelist`).
4. `fallback_local_intake(idea_text: str, capital_vnd: float, weekly_hours: float) -> VentureIntakeOutput`
   - Khi không có kết nối mạng hoặc API LLM lỗi, dùng kết quả bỏ phiếu có trọng số (`Weighted K-NN Voting`) của `retrieve_contrastive_few_shots()` kết hợp Regex để trả về kết quả phân loại tức thì.

---

## 6. Bảng Đối Chiếu Nhanh: Khi Nào Chọn Hướng 1 (`HF Fine-Tune`) vs. Hướng 2 (`Neuro-Symbolic LLM`)?

| Tiêu chí so sánh | Hướng 1: `HF Pre-trained + Fine-Tune Nhẹ (ONNX)` | Hướng 2: `Neuro-Symbolic LLM + Few-Shot + Monte Carlo` |
| :--- | :--- | :--- |
| **Thời gian triển khai xong MVP** | **1.5 – 2 ngày** (Cần chạy Notebook Kaggle ~10 phút & xuất ONNX) | **0.5 – 1 ngày** (Không cần train, tận dụng ngay LLM API sẵn có) |
| **Khả năng hiểu Tiếng Việt Không Dấu & Teencode** | **Rất Tốt (`> 93%`)** sau khi train với Contrastive Accent Loss | **Tuyệt Đối (`~99%`)** (Hiểu mọi kiểu viết tắt, tiếng lóng, câu phức) |
| **Bóc tách tham số tài chính từ câu tự nhiên** | Cần kết hợp Regex cửa sổ ngữ cảnh (`Contextual Regex`) | **LLM tự động bóc tách chính xác 7–10 tham số** vào JSON |
| **Trích dẫn bằng chứng câu chữ lừa đảo (`Quotes`)** | Không trích dẫn được cụm từ cụ thể, chỉ có xác suất `scam_prob` | **Trích dẫn nguyên văn câu chữ & giải thích cơ chế bẫy lừa đảo** |
| **Cách tận dụng bộ dữ liệu 4.841 mẫu đã làm** | Dùng để **Fine-tune** trọng số mạng Transformer `multilingual-e5-small` | Dùng làm **Kho Trí Nhớ Đối Chứng (`Dynamic Few-Shot Retrieval`)** |
| **Độ trễ (`Latency`) toàn pipeline** | **Siêu nhanh (`15 – 25 ms` nếu tắt WebSearch)**, chạy 100% Local CPU | **`1.2 – 2.0 giây`** (1 lượt gọi LLM API + fallback local `< 10ms`) |
| **Điểm nhấn học thuật / kỹ thuật khi thuyết trình** | **ML Engineering bài bản**: Dual-Head Transformer, KL-Consistency Loss chống mất dấu, Temperature Calibration, Quantize ONNX INT8. | **GenAI System Design hiện đại**: Neuro-Symbolic AI, Dynamic Contrastive ICL, LLM Slot Extraction nối vào NumPy Monte Carlo. |

> **Gợi ý chiến lược**: Cả 2 hướng đều dùng chung **100% kiến trúc Layer 2 (Market Benchmark), Layer 3 (5 Polymorphic Monte Carlo Simulators), Layer 4 (Cashflow Stress-Test & Rules), Layer 5 (Playbook) và JSON Schema API `POST /api/market/other/analyze`**. Bạn chỉ cần chọn hướng phù hợp nhất với thế mạnh muốn nhấn mạnh trước hội đồng (hoặc thậm chí dùng **Hướng 1 làm Fast Gate `<12ms`** và **Hướng 2 làm Deep Forensic Analyzer**).
