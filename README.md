# ScamShield

### AI Investment & Financial Risk Intelligence

**Hiểu cơ hội đầu tư. Kiểm tra rủi ro. Bảo vệ dòng tiền trước khi xuống tiền.**

ScamShield là ứng dụng web hỗ trợ người dùng Việt Nam đánh giá rủi ro tài chính trước khi ký hợp đồng, mua tài sản hoặc bắt đầu kinh doanh. Hệ thống kết hợp **AI đọc tài liệu**, **bộ quy tắc có thể truy vết**, **phân tích định lượng** và **hồ sơ dòng tiền cá nhân** để chuyển dữ liệu phức tạp thành cảnh báo, kịch bản và các bước cần xác minh.

Ứng dụng gồm năm phân hệ nghiệp vụ — hợp đồng, bất động sản, cổ phiếu, vàng và khởi nghiệp sinh viên — dùng chung tài khoản, dòng tiền và trợ lý AI hỏi đáp theo ngữ cảnh báo cáo.

![Trang giới thiệu ScamShield](docs/images/landing.jpg)

[Giá trị sản phẩm](#giá-trị-sản-phẩm) · [Tính năng](#các-phân-hệ-chính) · [Kiến trúc](#kiến-trúc-hệ-thống) · [Chạy local](#chạy-local) · [API](#api-chính) · [Kiểm thử](#kiểm-thử) · [Giới hạn](#phạm-vi-và-giới-hạn)

## Giá trị sản phẩm

Một khoản đầu tư có thể hấp dẫn về lợi nhuận nhưng vượt khả năng chịu lỗ của người mua. Một hợp đồng có thể đầy đủ hình thức nhưng chứa cam kết bất thường, thiếu thông tin trọng yếu hoặc yêu cầu chuyển tiền cho bên khác.

ScamShield đặt ba câu hỏi trong cùng một quy trình:

| Câu hỏi của người dùng | Cách sản phẩm hỗ trợ |
| --- | --- |
| **Tôi đang chuẩn bị bỏ tiền vào điều gì?** | Chuẩn hóa dữ kiện từ hợp đồng, hồ sơ tài sản, dữ liệu thị trường hoặc mô tả ý tưởng kinh doanh. |
| **Những rủi ro nào cần xem xét?** | Đối chiếu quy tắc, chỉ ra bằng chứng, mô phỏng tình huống bất lợi và cung cấp nguồn đối chiếu khi có. |
| **Nếu xảy ra tình huống xấu, tôi có chịu được không?** | Tính thanh khoản sau đầu tư, số tháng dự phòng, thặng dư và tác động khi thu nhập giảm hoặc chi phí tăng. |

Đầu ra hướng tới hành động: điều khoản cần hỏi lại, dữ kiện cần xác minh, mức vốn theo giới hạn dự phòng hoặc điều kiện nên dừng thử nghiệm.

## Các phân hệ chính

| Phân hệ | Đầu vào và xử lý | Giá trị đầu ra |
| --- | --- | --- |
| **Fraud Intelligence** | Đọc hợp đồng đầu tư, lao động và thuê nhà từ tệp hoặc văn bản; trích xuất dữ kiện; chạy quy tắc theo loại hợp đồng. | Điểm và mức rủi ro, mã quy tắc kích hoạt, bằng chứng và checklist xác minh. |
| **Real Estate Intelligence** | Đọc hồ sơ PDF/ảnh đa trang; đối chiếu thông tin quyền sử dụng đất, đặt cọc, thanh toán và nguồn quy hoạch. | Dữ kiện chuẩn hóa, dấu hiệu mâu thuẫn, nguồn tham khảo và các việc cần kiểm tra trước giao dịch. |
| **Equity Intelligence** | Phân tích danh sách 50 mã Việt Nam do dự án định nghĩa; kết hợp snapshot giá, chỉ số cơ bản và dòng tiền. | Xu hướng, rủi ro định lượng, scorecard doanh nghiệp theo nhóm kế toán, mức phù hợp và AI investment memo tùy chọn. |
| **Gold Intelligence** | Nhận lịch sử giá SJC/nhẫn PNJ hoặc CSV giá mua–bán; phân tích biến động và chênh lệch mua–bán. | VaR/CVaR, GARCH, Monte Carlo, stress test sau spread và đánh giá khả năng phân bổ vốn. |
| **Student Venture Advisor** | Nhận mô tả ý tưởng; chuẩn hóa tham số; kết hợp benchmark, quy tắc và mô phỏng theo mô hình kinh doanh. | Rủi ro mất vốn, điểm hòa vốn/điểm gãy, chi phí cơ hội, kế hoạch thử nhỏ và memo phản biện tùy chọn. |

**Năng lực dùng chung:** Firebase Authentication, hồ sơ dòng tiền cá nhân, lịch sử hồ sơ theo người dùng và trợ lý AI có thể nhận ngữ cảnh báo cáo.

### Xem nhanh trải nghiệm

1. Mở trang chủ và chọn **Kiểm tra rủi ro → Xem dấu hiệu** để xem ví dụ chạy tại trình duyệt, không cần tài khoản hoặc API key.
2. Mở `/fraud-detection` hoặc `/real-estate` để trải nghiệm luồng nhập hồ sơ và đọc báo cáo khi backend đã được cấu hình.
3. Mở `/stock` hoặc `/gold` để xem dữ liệu thị trường, phân tích rủi ro và đối chiếu khoản đầu tư dự kiến với dòng tiền.
4. Mở `/venture-advisor` để đánh giá một ý tưởng kinh doanh vốn nhỏ; dùng trợ lý AI để hỏi tiếp về báo cáo.

![Minh họa đối chiếu hợp đồng với mã quy tắc, bằng chứng và checklist](docs/images/contract-demo.jpg)

*Ảnh chụp từ giao diện local. Tình huống hợp đồng phía trên là dữ liệu minh họa chạy trong trình duyệt, không phải kết quả phân tích tài liệu thực tế.*

## Điểm nổi bật kỹ thuật

### 1. Tách trích xuất AI khỏi tính toán và quy tắc nghiệp vụ

AI chuyển tài liệu hoặc ngôn ngữ tự nhiên thành dữ kiện có cấu trúc. Các module Python xử lý phép tính dòng tiền, mô phỏng, quy tắc và ngưỡng đánh giá. Lớp AI memo diễn giải kết quả đã có trong các luồng cổ phiếu và khởi nghiệp.

Cách tổ chức này cho phép kiểm thử độc lập phần tính toán, truy vết nguyên nhân cảnh báo và thay đổi prompt mà không phải viết lại công thức tài chính.

- [Document extraction pipelines](backend/document_extractor/pipeline/)
- [Rule engine và cấu hình ngưỡng](backend/FraudDetection/rules/)
- [Data contracts](backend/DataContract/data_contracts.py)

### 2. Phân tích tài sản gắn với khả năng chịu lỗ của từng người

Hồ sơ sáu trường — thu nhập, chi thiết yếu, chi không thiết yếu, trả nợ, thanh khoản và khoản đầu tư — được dùng lại trong các luồng đánh giá mức phù hợp. Bộ tính dòng tiền dùng `Decimal`, quy ước làm tròn rõ ràng và trả `null` khi tỷ lệ không xác định do mẫu số bằng 0.

[Xem bộ tính dòng tiền](backend/cashflow_analysis.py) · [Contract chi tiết và ví dụ](docs/cashflow_contract.md)

### 3. Định lượng có giả định và dữ liệu đầu vào rõ ràng

- **Cổ phiếu:** MA/RSI, biến động, drawdown, beta, Sharpe/Sortino, VaR/CVaR, GARCH(1,1) và Monte Carlo; scorecard phân biệt doanh nghiệp thông thường, ngân hàng và công ty chứng khoán.
- **Vàng:** phân biệt giá mua–bán, tính tổn thất sau spread và trả metadata về nguồn, đơn vị, cửa sổ dữ liệu, horizon và trạng thái mô hình.
- **Khởi nghiệp:** mô phỏng riêng cho năm nhóm hoạt động; kết hợp benchmark tham khảo với thông tin người dùng và tách memo phản biện thành bước tùy chọn.

[Xem Stock Quant](backend/stock/quant/) · [Gold Quant](backend/gold/) · [Venture simulations](backend/VentureAdvisor/simulators.py)

### 4. API và luồng dữ liệu phục vụ giao diện tương tác

FastAPI cung cấp schema qua OpenAPI. Luồng cổ phiếu có cả REST từng bước và Server-Sent Events để giao diện nhận kết quả theo tiến độ; memo có TTL cache. Pipeline cập nhật snapshot cổ phiếu sử dụng thư mục staging, kiểm tra dữ liệu và `os.replace` từng tệp; loader phát hiện thay đổi tệp để nạp lại cache.

[Xem stock router](backend/APIs/stock_router.py) · [Snapshot refresh](backend/stock/refresh_daily.py) · [Data loader](backend/stock/loader.py)

### 5. Lịch sử và báo cáo gắn với danh tính đã xác thực

API lịch sử lấy UID từ Firebase ID token và truy cập dữ liệu dưới `UserAccount/{uid}`. Các module có schema tin nhắn/báo cáo riêng và phân trang có thứ tự xác định. Luồng bất động sản, hợp đồng và VentureAdvisor có bước ghi lịch sử nền; việc phân tích thành công không đồng nghĩa bước lưu nền đã hoàn tất.

[Xem lớp dữ liệu](backend/Database/) · [Firestore rules](backend/Database/firestore.rules)

## Kiến trúc hệ thống

```mermaid
flowchart TB
    User[Người dùng] --> UI[React + TypeScript / Vite]
    UI --> API[FastAPI / Pydantic / REST + SSE]
    API --> Docs[Document extraction / OCR / LLM]
    API --> Engines[Rules / Quant / Cashflow / Simulation]
    Docs --> Engines
    Engines --> Report[Báo cáo có cấu trúc]
    Report --> UI
    Report --> Assistant[AI memo / Chatbot theo ngữ cảnh]
    Assistant --> UI
    API --> Identity[Firebase Authentication]
    API --> Store[Firestore: hồ sơ và lịch sử]
    API --> Market[Snapshot cổ phiếu / PNJ / Web search]
    Market --> Engines
```

| Lớp | Công nghệ / trách nhiệm |
| --- | --- |
| Frontend | React 19, TypeScript, Vite; workspace theo phân hệ, biểu mẫu, báo cáo và chat. |
| API | Python, FastAPI, Pydantic, HTTPX; validation, điều phối nghiệp vụ, REST/SSE. |
| Document Intelligence | PyMuPDF, python-docx, OCR qua API tương thích OpenAI; có nhánh OCR local dùng PaddleOCR/ONNX Runtime. |
| Analytics | NumPy, pandas, SciPy, `arch`, `Decimal`; mô hình định lượng, mô phỏng và stress test. |
| AI orchestration | HTTPX, LangChain Core; structured extraction, routing, memo và hỏi đáp theo báo cáo. |
| Identity & storage | Firebase Authentication, Firestore REST, Google Application Default Credentials cho các thao tác server cần IAM. |
| Verification | Python `unittest`, mock HTTP/LLM/Firebase, GitHub Actions; TypeScript check và Vite production build. |

### Cấu trúc repository

```text
.
├── frontend/src/
│   ├── api/                   # API clients và kiểu dữ liệu TypeScript
│   ├── components/            # Workspace, biểu mẫu, báo cáo, chatbot
│   ├── styles/                # Design tokens và CSS
│   └── utils/                 # Routing, formatters, tính toán hỗ trợ UI
├── backend/
│   ├── APIs/                  # App FastAPI, routers và request/response schemas
│   ├── DataContract/          # Data contracts dùng chung
│   ├── Database/              # Firebase Auth, Firestore, lịch sử và rules
│   ├── document_extractor/    # Trích xuất văn bản, OCR, prompt, pipelines
│   ├── FraudDetection/        # Bộ quy tắc theo loại hồ sơ
│   ├── real_estate/           # Điều phối thẩm định và đối chiếu nguồn
│   ├── stock/                 # Snapshot, scorecard, quant, suitability, memo
│   ├── gold/                  # Giá mua–bán, forecast, quant, suitability
│   ├── VentureAdvisor/        # Intake, benchmark, rules, simulators, playbook
│   ├── chatbot/               # Routing, ngữ cảnh báo cáo, hội thoại
│   └── cashflow_analysis.py   # Bộ tính dòng tiền và stress test
├── tests/                     # Unit tests, API contracts, mock integrations
├── benchmarks/                # Notebooks đánh giá từng module
├── evalution/                 # Đánh giá HTTP, backtest VaR và báo cáo theo từng ca
└── docs/                      # Tài liệu kỹ thuật và ảnh minh họa
```

## Chạy local

### Yêu cầu

- **Python 3.12** — phiên bản được cấu hình trong CI.
- **Node.js 24 và npm** — phiên bản đã dùng để kiểm tra build; script Vite dùng `--configLoader native` để nạp config ESM.
- Sử dụng môi trường Python có sẵn của dự án (`.venv`/`venv`); nếu không có, dùng Conda `DL_Env`.
- Kết nối mạng và credentials tương ứng nếu chạy Firebase, AI hoặc nguồn dữ liệu bên ngoài. Demo hợp đồng trên trang chủ chạy độc lập trong trình duyệt.

### 1. Lấy mã nguồn và cài dependencies

```bash
git clone https://github.com/SuperAgent-MoMoTechDay/ScamShield.git
cd ScamShield

# Kích hoạt một môi trường có sẵn phù hợp:
# source .venv/bin/activate
# hoặc: source venv/bin/activate
# hoặc: conda activate DL_Env

python -m pip install -r backend/requirements.txt
cd frontend
npm ci
cd ..
```

Nhánh OCR local có thể cần runtime và model riêng tùy backend PaddleOCR/ONNX. Không cần chạy OCR local để xem frontend hoặc chạy các bài kiểm thử thuần tính toán.

### 2. Cấu hình dịch vụ

```bash
cp backend/.env.example backend/.env
```

Điền giá trị cho dịch vụ bạn muốn sử dụng:

| Biến | Mục đích |
| --- | --- |
| `OPENAI_API_KEY` | Credential cho endpoint AI chính dùng trong OCR, extraction và các luồng AI liên quan. Xem lưu ý endpoint bên dưới. |
| `LLM_API_KEY` | Credential DeepSeek cho web-search adapter và các luồng fallback/summarization. |
| `FIREBASE_PROJECT_ID` | Firebase project của môi trường đang chạy. Thay giá trị mẫu bằng project của bạn. |
| `FIREBASE_API_KEY` | Firebase Web API key cho Authentication. |
| `GOOGLE_APPLICATION_CREDENTIALS` | Tùy chọn: đường dẫn service-account JSON nếu không dùng ADC có sẵn; server cần quyền IAM phù hợp cho các thao tác Firestore. |
| `CHATBOT_API_BASE_URL`, `CHATBOT_MODEL` | Tùy chọn: ghi đè endpoint/model riêng của chatbot. |
| `CORS_ORIGINS` | Tùy chọn: danh sách origin phân cách bằng dấu phẩy; mặc định cho phép localhost/127.0.0.1 tại cổng 5173. |
| `VITE_API_PROXY_TARGET` | Tùy chọn lúc chạy Vite dev server; mặc định `http://127.0.0.1:8000`. |
| `VITE_API_BASE_URL` | Tùy chọn khi build frontend để gọi backend khác origin; mặc định gọi cùng origin qua `/api`. |

**Lưu ý AI endpoint:** tên biến `OPENAI_API_KEY` không có nghĩa mọi request được gửi tới OpenAI. [Client OCR hiện tại](backend/document_extractor/ocr_llm.py) dùng mặc định `https://codex.fosta.app/v1`; credential phải tương thích với endpoint này. Cấu hình `CHATBOT_API_BASE_URL` chỉ áp dụng cho chatbot, không thay endpoint của toàn bộ pipeline. Kiểm tra cấu hình provider trước khi dùng tài liệu thật.

Để dùng tài khoản và lịch sử, bật Email/Password trong Firebase Authentication, tạo Firestore database `(default)` và triển khai [rules của dự án](backend/Database/firestore.rules) lên project của bạn. Backend có quyền IAM vẫn phải kiểm tra UID vì truy cập server không dựa vào client Security Rules. Xem [hướng dẫn Database](backend/Database/README.md).

Không đưa `.env`, token hoặc service-account JSON vào Git. Tài liệu và ảnh gửi vào pipeline AI có thể được chuyển đến provider bên ngoài.

### 3. Khởi động backend và frontend

Từ **thư mục gốc**, trong terminal đã kích hoạt môi trường Python:

```bash
python -m uvicorn backend.APIs.app:app --host 127.0.0.1 --port 8000 --reload
```

Trong terminal khác:

```bash
cd frontend
npm run dev
```

- Giao diện: <http://localhost:5173>
- API documentation: <http://127.0.0.1:8000/docs>
- OpenAPI schema: <http://127.0.0.1:8000/openapi.json>
- Health check: `curl http://127.0.0.1:8000/health` → `{"status":"ok"}`

Vite dev server chuyển tiếp `/api` và `/health` đến backend. `/health` xác nhận ứng dụng đang phục vụ, không kiểm tra credentials hoặc khả năng kết nối các dịch vụ bên ngoài.

### 4. Chuẩn bị dữ liệu cổ phiếu khi cần

Git chứa snapshot JSON cho fundamentals, scorecards, quant và metadata. Tệp `backend/stock/data/vn50_ohlcv.parquet` bị loại khỏi Git; các luồng cần chuỗi OHLCV sẽ cần tạo tệp này sau khi clone.

Từ thư mục gốc, trong môi trường Python đã chọn:

```bash
python -m backend.stock.refresh_daily --ohlcv-only
```

Lệnh này **gọi nguồn dữ liệu thị trường, ghi snapshot và tính lại quant**; không phải bước bắt buộc để mở trang chủ. Nếu muốn cập nhật cả fundamentals/scorecards, chạy `python -m backend.stock.refresh_daily`. Script bỏ qua cuối tuần theo mặc định; dùng `--force` khi chủ động cần chạy ngày đó. Pipeline refresh dùng `fcntl` nên hướng dẫn này phù hợp Linux/WSL.

Dữ liệu JSON đi kèm là snapshot, không phải cam kết dữ liệu thời gian thực. Kiểm tra `as_of_date` và [snapshot metadata](backend/stock/data/snapshot_metadata.json). Các liên kết BCTC có thể không đầy đủ nếu thiếu `BCTC/sources.csv`, vì thư mục `BCTC/` cũng không được lưu trong Git.

## API chính

Bảng dưới là điểm vào để khám phá hệ thống; schema đầy đủ và các trường bắt buộc nằm tại `/docs` khi backend chạy.

| Nhóm | Endpoint tiêu biểu |
| --- | --- |
| Authentication | `POST /api/auth/register`, `POST /api/auth/login`, `POST /api/auth/refresh` |
| Tài khoản và dòng tiền | `GET /api/user/me`, `GET/PUT/PATCH/DELETE /api/user/cashflow` |
| Hợp đồng | `POST /api/fraud/contracts/analyze-file`, `POST /api/fraud/contracts/analyze-text`, `POST /api/fraud/evaluate` |
| Bất động sản | `POST /api/real-estate/analyze` — multipart PDF/PNG/JPEG, tổng tối đa 20 MB và 12 trang |
| Cổ phiếu | `GET /api/stock/universe`, `POST /api/stock/analyze`, `POST /api/stock/analyze/stream`, `POST /api/stock/step/{quant\|fundamental\|suitability\|memo}` |
| Vàng | `GET /api/gold/history`, `POST /api/gold/quant`, `POST /api/gold/analyze` |
| Khởi nghiệp | `GET /api/market/other/benchmarks`, `POST /api/market/other/analyze`, `POST /api/market/other/memo` |
| Trợ lý AI | `POST /api/chatbot/detect-module`, `POST /api/chatbot/import-report`, `POST /api/chatbot/chat` |

Các API tài khoản và lịch sử yêu cầu `Authorization: Bearer <Firebase ID token>`. API lịch sử được tổ chức dưới `/api/real-estate/conversations`, `/api/fraud/conversations`, `/api/market/other/conversations` và `/api/chatbot/conversations`.

Các luồng bất động sản, hợp đồng và VentureAdvisor có bước ghi báo cáo nền khi được xác thực/cấu hình phù hợp. VentureAdvisor hỗ trợ lưu kết quả `/analyze` và cập nhật memo vào báo cáo đã lưu; trạng thái lưu thực tế cần được kiểm tra qua API lịch sử.

## Kiểm thử

Chạy từ thư mục gốc trong môi trường Python đã kích hoạt. Các lệnh dưới tập trung vào logic tính toán và quy tắc, không cần gọi LLM hoặc Firebase thật:

```bash
python -m unittest tests.test_cashflow_analysis tests.test_fraud_rules -v
python -m unittest tests.test_gold_quant tests.test_stock_suitability_and_rules -v
```

Các suite API, extraction và Firebase dùng mock để kiểm tra contract và xử lý lỗi. Ví dụ:

```bash
python -m unittest tests.test_database_apis tests.test_ocr_llm -v
```

Kiểm tra TypeScript và build frontend:

```bash
cd frontend
npm run build
```

[GitHub Actions](.github/workflows/ci.yml) hiện kiểm tra syntax, imports và một tập backend tests cho Auth, Cashflow, Database API, Market cache, Gold Quant, OCR, Fraud Rules, Real Estate API và Chatbot. Frontend build là lệnh kiểm tra riêng, chưa nằm trong workflow này.

Unit tests và mocked integration tests xác nhận hành vi trong phạm vi dữ liệu kiểm thử; chúng không chứng minh độ chính xác OCR/LLM trên tài liệu mới, khả năng kết nối provider, Firestore rules đã triển khai hoặc hiệu quả đầu tư thực tế. Các [benchmark notebooks](benchmarks/) phục vụ khảo sát từng module, không được dùng ở đây để công bố SLA hay tỷ lệ chính xác tổng thể.

### Đánh giá qua HTTP và backtest VaR

[Báo cáo ngày 13/12/2026](evalution/evidence/REPORT.md) · [Phương pháp và cách chạy lại](evalution/README.md) · [Kết quả theo mã](evalution/evidence/by_symbol.csv)

Trên phiên bản [559d884](https://github.com/SuperAgent-MoMoTechDay/ScamShield/commit/559d884e56df1b4edeca2412a1ec970f6ddd9dbc), **258/258 yêu cầu HTTP** tới FastAPI local đạt tiêu chí, gồm 6 ca từ chối đầu vào sai. Bộ đo đối chiếu 550 giá trị định lượng với dữ liệu giá gốc, gọi API thị trường và dùng LLM thật trên 15 tình huống giả lập. Kết quả này chưa cho biết tỷ lệ phát hiện gian lận trên hồ sơ thực tế.

Backtest riêng trên 50 cổ phiếu trong 252 phiên ghi nhận **12.600 dự báo VaR một phiên**. So với ngưỡng cố định đầu kỳ, VaR cập nhật theo lịch sử có pinball loss thấp hơn 4,01%. Tỷ lệ vượt ngưỡng là 6,12% so với mức danh nghĩa 5%.

Chạy `python -m evalution` trên Linux sau khi chuẩn bị [dữ liệu giá cục bộ](evalution/README.md#điều-kiện-dữ-liệu). Thêm `--live` để gọi nguồn thị trường và LLM, có thể phát sinh phí API.

## Phạm vi và giới hạn

Dự án ở giai đoạn phát triển và tích hợp. Các luồng nghiệp vụ đã có mã nguồn, nhưng sử dụng đầy đủ cần cấu hình đúng dịch vụ và dữ liệu tương ứng.

- Kết quả là hỗ trợ nhận diện rủi ro và ra quyết định; điểm rủi ro hoặc trạng thái `SAFE` không bảo đảm một hợp đồng/tài sản an toàn.
- OCR và AI có thể bỏ sót hoặc đọc sai dữ kiện. Cần đối chiếu văn bản gốc, đặc biệt với số tiền, pháp nhân và điều khoản pháp lý.
- Nguồn quy hoạch khớp số quyết định/ngày/tên dự án chưa xác nhận phạm vi áp dụng cho một thửa đất; vẫn cần xác minh với cơ quan có thẩm quyền.
- VaR/CVaR và Monte Carlo phụ thuộc dữ liệu, mô hình và giả định; không phải cam kết lợi nhuận hay mức lỗ tối đa. Benchmark khởi nghiệp là số liệu tham khảo.
- Lưu lịch sử nền có thể thất bại độc lập với phân tích. Rules, IAM, lưu giữ tệp gốc và các luồng end-to-end cần được kiểm tra trên môi trường triển khai cụ thể.
- Vite proxy chỉ áp dụng khi phát triển. Khi triển khai frontend, cần cấu hình backend URL hoặc reverse proxy và SPA fallback cho các đường dẫn như `/dashboard`.

## Tài liệu kỹ thuật

- [Contract dòng tiền](docs/cashflow_contract.md) — input/output, đơn vị, làm tròn, trạng thái và trường hợp biên.
- [Database và lịch sử](backend/Database/README.md) — schema, phân trang, authentication và Firestore rules; một số ghi chú tiến độ có thể chậm hơn code router.
- [Đề xuất tích hợp module](docs/module_integration_proposal.md) — tài liệu thiết kế, không phải danh sách tính năng đã hoàn tất.
- [Kiểm chứng Cashflow/Firebase](docs/cashflow_completion_verification.md) — bằng chứng và phạm vi kiểm chứng được ghi tại thời điểm thực hiện.
- [Bộ quy tắc Fraud Detection](backend/FraudDetection/docs/rule_based_fraud_detection_proposal.md) — cơ sở thiết kế rule engine.

## Đóng góp và giấy phép

Khi thay đổi nghiệp vụ, giữ rõ data contract, đơn vị tiền/tỷ lệ, nguồn dữ liệu và quy tắc kích hoạt; chạy các kiểm thử liên quan và frontend build nếu có sửa giao diện.

Repository hiện chưa có tệp `LICENSE` để khai báo giấy phép sử dụng. Liên hệ chủ sở hữu dự án để làm rõ điều kiện tái sử dụng mã nguồn.
