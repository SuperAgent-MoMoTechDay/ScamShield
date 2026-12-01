# User Account

Firebase Authentication quản lý email/mật khẩu. Firestore lưu hồ sơ tại
`UserAccount/{Firebase UID}` với đúng 3 trường:

```json
{
  "Name": "Tên người dùng",
  "Email": "user@example.com",
  "PersonalCashflow": null
}
```

`PersonalCashflow` nhận `None` (JSON `null`), một `dict`, hoặc dataclass
`PersonalCashflow` trong `backend/DataContract/data_contracts.py`. Khi có dữ liệu,
phải đủ 6 trường số: `income`, `essential_spending`, `non_essential`, `repay`,
`liquidity`, `invest`.

Thiết lập `FIREBASE_PROJECT_ID` và `FIREBASE_API_KEY` trong `backend/.env` theo
`backend/.env.example`. Dùng Web API key của đúng project, không cần service account.
Email/Password phải được bật và rules trong `firestore.rules` phải được publish
cho database `(default)` trước khi sử dụng.

Project `scamsheild-momotd` đã bật Email/Password và tạo database `(default)` tại
`asia-southeast1` (Singapore), với rules trong thư mục này đã được publish.
Collection `UserAccount` xuất hiện khi đăng ký tài khoản đầu tiên.

API dòng tiền dùng `GET/PUT/PATCH/DELETE /api/user/cashflow` với Bearer token của người dùng. PUT thay toàn bộ sáu trường, PATCH giữ các trường chưa được gửi và DELETE đặt PersonalCashflow về null. Khi chưa khởi tạo hồ sơ dòng tiền, PATCH cần đủ sáu trường.

PATCH đọc phiên bản hiện tại và gửi `currentDocument.updateTime` tới Firestore. Nếu hồ sơ thay đổi trong lúc xử lý, Firestore từ chối ghi với `FAILED_PRECONDITION`, API trả HTTP 400. Bên gọi cần đọc lại hồ sơ rồi gửi cập nhật mới. Dữ liệu mới hơn được giữ nguyên. Tham khảo [Firestore Precondition](https://docs.cloud.google.com/firestore/docs/reference/rest/v1/Precondition).

Gọi từ thư mục gốc dự án trong hàm async:

```python
from backend.Database import UserAccount

accounts = UserAccount()
session = await accounts.register(
    name="Tên người dùng",
    email="user@example.com",
    password=password_input,
    personal_cashflow=None,
)
session = await accounts.login(email="user@example.com", password=password_input)
session = await accounts.refresh_token(session["refreshToken"])
profile = await accounts.get_profile(session["idToken"])
profile = await accounts.update_personal_cashflow(session["idToken"], cashflow)
profile = await accounts.update_profile(session["idToken"], name="Tên mới")
```

Các hàm đăng ký/đăng nhập/làm mới token trả về `uid`, `idToken`, `refreshToken`,
`expiresIn` (giây, chuỗi theo Firebase), và `account` chứa 3 trường trên. Các hàm
đọc/cập nhật hồ sơ trả về `uid` và `account`. Không ghi log session vì có token.
`FirebaseError` báo lỗi từ Firebase; lỗi dữ liệu đầu vào dùng `ValueError` hoặc
`TypeError`. Đăng ký sẽ hủy Auth user vừa tạo nếu lưu hồ sơ thất bại; nếu cả bước
hủy thất bại, lỗi yêu cầu kiểm tra Authentication trước khi thử lại. Mật khẩu
không được lưu vào Firestore. Rules chỉ cho tạo, đọc và cập nhật `Name`/`PersonalCashflow`
của đúng UID (không đổi `Email`, không mở quyền liệt kê hay xóa hồ sơ). Lưu ý cần
publish lại `firestore.rules` lên Firebase sau khi cập nhật rules.

Kiểm tra không gọi Firebase thật:

```sh
python -m unittest discover -s tests -p 'test_user_account.py' -v
```

## Lịch sử hội thoại bất động sản

Bốn API dưới đây yêu cầu `Authorization: Bearer <Firebase ID token>`. Backend
kiểm tra token qua Firebase Authentication và lấy UID từ kết quả xác thực;
request không nhận UID do client cung cấp.

| Method | Đường dẫn | Kết quả |
| --- | --- | --- |
| POST | `/api/real-estate/conversations` | Tạo hội thoại, HTTP 201 |
| GET | `/api/real-estate/conversations` | Liệt kê hội thoại của người dùng |
| GET | `/api/real-estate/conversations/{id}/messages` | Đọc tin nhắn trong hội thoại |
| GET | `/api/real-estate/conversations/{id}/analyses/{analysis_id}` | Đọc một lần phân tích đã lưu |

POST nhận JSON `{"title": "Hồ sơ đặt cọc"}` hoặc `{}` để dùng tên mặc định.
Tên phải có nội dung sau khi bỏ khoảng trắng đầu/cuối, tối đa 200 ký tự.
ID được backend tạo bằng UUID hex. Các ID trên URL chỉ chấp nhận chữ ASCII,
chữ số, dấu gạch ngang và gạch dưới, dài 1–128 ký tự.

```text
UserAccount/{uid}/RealEstateConversations/{conversation_id}
  title: string
  created_at: Timestamp
  updated_at: Timestamp
  last_message_preview: string = ""
  latest_analysis_id: string | null
  active_analysis_id: string | null
  archived: boolean = false
  schema_version: integer = 1
  Messages/{message_id}
  Analyses/{analysis_id}
```

Response tạo hội thoại gồm các trường metadata trên và `id`. Timestamp được
lưu bằng kiểu Firestore Timestamp và trả qua API dưới dạng chuỗi ISO 8601 UTC.
Hai API danh sách nhận `limit` (1–100, mặc định 20) và `page_token` tùy chọn;
trả `{"items": [...], "next_page_token": "..."}`. Khi không còn trang,
`next_page_token` là `null`. Dùng token trả về cho lần gọi sau trên cùng URL;
không sửa hoặc tự tạo token. Phân trang dùng [Firestore ListDocuments](https://firebase.google.com/docs/firestore/reference/rest/v1/projects.databases.documents/list).
Hội thoại sắp theo `updated_at desc, __name__ desc`; tin nhắn theo
`created_at asc, __name__ asc` để có thứ tự xác định khi thời gian bằng nhau.
Danh sách hội thoại bao gồm cả hội thoại có `archived = true`.

`Messages` dùng schema `RealEstateMessageResponse` trong
`backend/APIs/real_estate_schemas.py`: `role` (`user`/`assistant`), `type`
(`text`/`document_upload`/`analysis_result`), `content`, `attachments`,
`analysis_ids`, `reply_to_message_id`, `request_id`, `status`
(`pending`/`streaming`/`completed`/`failed`) và `created_at`.
Mỗi attachment gồm `attachment_id`, `filename`, `content_type`, `size_bytes`,
`order` (từ 0) và `storage_path` có thể null. Nội dung PDF/ảnh không nằm trong
Firestore; đường dẫn Storage dành cho bước tích hợp lưu tệp sau này.

`Analyses` dùng `RealEstateAnalysisResponse`: `source_message_id`, `request_id`,
`status` (`processing`/`completed`/`failed`), `include_web`, `created_at`,
`completed_at`, `result`, `error` (`code`, `message`) và `schema_version`.
`result` chứa đủ `document`, `risk`, `planning`, `verification_checklist`,
`page_count` như response `/analyze`. Writer phải lưu `coordinates_vn2000`
dưới dạng `[{"x": ..., "y": ...}]`; API đọc đổi lại thành `[[x, y], ...]`.
`id` trong các response được lấy từ ID document, không cần lưu thành field.

API trả 401 khi thiếu/sai/hết hạn token, 404 khi không tìm thấy hội thoại hoặc
báo cáo trong UID đã xác thực, 422 với payload/query/ID không hợp lệ.
Hội thoại có tồn tại nhưng chưa có tin nhắn trả danh sách rỗng. Phản hồi thành
công có `Cache-Control: no-store`.

Cần publish lại `backend/Database/firestore.rules` trước khi dùng trên Firebase.
Rules chỉ cho chủ sở hữu tạo hội thoại với metadata ban đầu và đọc lịch sử;
không cho client sửa metadata hay ghi/sửa/xóa tin nhắn và báo cáo. Bước ghi
kết quả sau này cần dùng backend có quyền IAM và kiểm tra UID đã xác thực.

**Phạm vi hiện tại:** bốn API tạo/đọc lịch sử đã có; `/analyze` vẫn giữ nguyên
contract và chưa tự ghi vào `Messages`/`Analyses`. Chưa có API gửi tin nhắn,
chat liên tục, tải tệp vào Storage, cập nhật/ẩn/xóa hội thoại hoặc publish rules.
Hội thoại mới vì vậy có danh sách tin nhắn rỗng cho đến khi tích hợp bước ghi.

Kiểm thử mô phỏng Firebase, không gọi mạng hoặc LLM thật:

```sh
python -m unittest tests.test_real_estate_history_api -v
```

## Lịch sử hội thoại Fraud Detection

Bốn API yêu cầu `Authorization: Bearer <Firebase ID token>` và lấy UID qua
Firebase Authentication. Client không truyền UID để chọn tài khoản khác.

| Method | Đường dẫn | Chức năng |
| --- | --- | --- |
| POST | `/api/fraud/conversations` | Tạo hội thoại, HTTP 201 |
| GET | `/api/fraud/conversations` | Liệt kê hội thoại của người dùng |
| GET | `/api/fraud/conversations/{id}/messages` | Đọc tin nhắn |
| GET | `/api/fraud/conversations/{id}/analyses/{analysis_id}` | Đọc báo cáo đã lưu |

POST nhận JSON `{"title": "Kiểm tra hợp đồng lao động"}` hoặc `{}` để dùng
tên mặc định. Tên phải có nội dung sau khi bỏ khoảng trắng đầu/cuối, tối đa
200 ký tự. Backend tạo ID bằng UUID hex; các ID trên URL chấp nhận chữ ASCII,
chữ số, gạch ngang, gạch dưới, dài 1–128 ký tự.

```text
UserAccount/{uid}/FraudConversations/{conversation_id}
  title, created_at, updated_at, last_message_preview
  latest_analysis_id, active_analysis_id, archived, schema_version
  Messages/{message_id}
  Analyses/{analysis_id}
```

Response tạo hội thoại gồm `id` và metadata trên. Ban đầu preview rỗng,
hai analysis ID là null, archived là false, schema_version là 1. Thời gian
lưu bằng Firestore Timestamp và trả thành chuỗi ISO 8601 UTC.

Hai API danh sách nhận `limit` (1–100, mặc định 20), `page_token` tùy chọn;
trả `{"items": [...], "next_page_token": "..."}`. Dùng token trả về để đọc
trang tiếp theo trên cùng URL. Trang cuối có `next_page_token: null`.
Hội thoại sắp theo `updated_at desc, __name__ desc`; tin nhắn theo
`created_at asc, __name__ asc`, dùng cơ chế
[Firestore ListDocuments](https://firebase.google.com/docs/firestore/reference/rest/v1/projects.databases.documents/list).
Danh sách bao gồm cả hội thoại đã archived. Hội thoại có tồn tại nhưng chưa
có tin nhắn trả danh sách rỗng; hội thoại/báo cáo không tồn tại trả 404.
Thiếu/sai/hết hạn token trả 401, payload/query/ID không hợp lệ trả 422.
Các response thành công có `Cache-Control: no-store`.

Schema được định nghĩa trong `backend/APIs/fraud_schemas.py`:

- `FraudMessageResponse`: `role` (`user`/`assistant`), `type`
  (`text`/`document_upload`/`structured_input`/`analysis_result`), `content`,
  `attachments`, `analysis_ids`, `reply_to_message_id`, `request_id`, `status`
  (`pending`/`streaming`/`completed`/`failed`), `created_at`, cùng `id` document.
  Mỗi attachment có `attachment_id`, `filename`, `content_type`, `size_bytes`,
  `order` từ 0 và `storage_path` có thể null.
- `FraudAnalysisResponse`: `source_message_id`, `request_id`, `operation`
  (`analyze_file`/`analyze_text`/`evaluate`), `document_type`
  (`investment_contract`/`employment_contract`/`rental_contract`/`real_estate`),
  `status` (`processing`/`completed`/`failed`), `include_web`,
  `verification_origin` (`backend_lookup`/`client_supplied`/`none`),
  `created_at`, `completed_at`, `result`, `error` (`code`, `message`),
  `schema_version`, cùng `id` document.
- `FraudReportResponse`: `document`, `risk`, `company_verification`,
  `verification_checklist`, `file_count` có thể null và `meta`.
  `meta` giữ thông tin như model, latency và `rule_config_hash` nếu writer
  cung cấp. Với operation `evaluate`, `document` lưu bản chụp JSON đầu vào,
  `risk` lưu kết quả chấm điểm. Với hai operation còn lại, `document` là dữ
  liệu trích xuất. Với `real_estate`, writer phải lưu tọa độ bằng các map
  `{"x": ..., "y": ...}`; API đọc khôi phục thành cặp `[[x, y], ...]`.

Cần publish lại `backend/Database/firestore.rules` để dùng các API trên
Firebase. Rules chỉ cho chủ sở hữu tạo hội thoại với metadata ban đầu và
đọc lịch sử. Client không được ghi/sửa/xóa Messages, Analyses hoặc sửa
metadata hội thoại; bước ghi kết quả sau này cần backend dùng IAM và kiểm
tra UID đã xác thực.

**Phạm vi hiện tại:** bốn API tạo/đọc lịch sử, chưa tự lưu kết quả từ
`/contracts/analyze-file`, `/contracts/analyze-text` hoặc `/evaluate`.
Hội thoại mới có danh sách tin nhắn rỗng cho đến khi nối bước ghi.
Chưa có API gửi tin nhắn chat, lưu tệp gốc lên Storage hay publish rules.

Kiểm thử mô phỏng Firebase, không gọi Firebase/OCR/LLM thật:

```sh
python -m unittest tests.test_fraud_history_api tests.test_fraud_api -v
```

## Lịch sử hội thoại VentureAdvisor

Bốn API yêu cầu `Authorization: Bearer <Firebase ID token>`. Backend xác thực
token và lấy UID từ Firebase Authentication, không nhận UID do client cung cấp.

| Method | Đường dẫn | Chức năng |
| --- | --- | --- |
| POST | `/api/market/other/conversations` | Tạo hội thoại, HTTP 201 |
| GET | `/api/market/other/conversations` | Liệt kê hội thoại của người dùng |
| GET | `/api/market/other/conversations/{id}/messages` | Đọc tin nhắn |
| GET | `/api/market/other/conversations/{id}/analyses/{analysis_id}` | Đọc kịch bản phân tích đã lưu |

POST nhận JSON `{"title": "Kịch bản mở xe cà phê"}` hoặc `{}` để dùng tên
mặc định. Tên tối đa 200 ký tự, không được rỗng sau khi bỏ khoảng trắng đầu/cuối.
ID được tạo bằng UUID hex; các ID trên URL chấp nhận chữ ASCII, chữ số,
gạch ngang, gạch dưới, dài 1–128 ký tự.

```text
UserAccount/{uid}/VentureConversations/{conversation_id}
  title, created_at, updated_at, last_message_preview
  latest_analysis_id, active_analysis_id, archived, schema_version
  Messages/{message_id}
  Analyses/{analysis_id}
```

Response tạo hội thoại gồm `id` và metadata trên. Ban đầu preview rỗng,
hai analysis ID là null, archived là false, schema_version là 1.
Thời gian lưu bằng Firestore Timestamp và trả thành chuỗi ISO 8601 UTC.

Hai API danh sách nhận `limit` (1–100, mặc định 20), `page_token` tùy chọn;
trả `{"items": [...], "next_page_token": "..."}`. Dùng token trả về để đọc
trang tiếp theo trên cùng URL; trang cuối có `next_page_token: null`.
Hội thoại sắp theo `updated_at desc, __name__ desc`, bao gồm cả hội thoại
đã archived. Tin nhắn sắp theo `created_at asc, __name__ asc`, dùng
[Firestore ListDocuments](https://firebase.google.com/docs/firestore/reference/rest/v1/projects.databases.documents/list).
Hội thoại có tồn tại nhưng chưa có tin nhắn trả danh sách rỗng.
Không tìm thấy hội thoại/báo cáo trong UID đã xác thực trả 404;
thiếu/sai/hết hạn token trả 401; payload/query/ID không hợp lệ trả 422.
Các response thành công có `Cache-Control: no-store`.

Schema được định nghĩa trong `backend/APIs/venture_schemas.py`:

- `VentureMessageResponse`: `role` (`user`/`assistant`), `type`
  (`text`/`analysis_result`/`memo_result`), `content`, `analysis_ids`,
  `reply_to_message_id`, `request_id`, `status`
  (`pending`/`streaming`/`completed`/`failed`), `created_at` và `id` document.
- `VentureAnalysisResponse`: `source_message_id`, `request_id`,
  `parent_analysis_id` (kịch bản gốc nếu phân tích nối tiếp), `status`
  (`processing`/`completed`/`failed`), `input_snapshot` theo `VentureAnalyzeRequest`,
  `cashflow_snapshot` theo `PersonalCashflowSchema` hoặc null, `cashflow_source`
  (`request`/`saved_profile`/`none`), `created_at`, `completed_at`, `result`,
  `error` (`code`, `message`), `memo_status`
  (`not_requested`/`processing`/`completed`/`failed`), `memo_generated_at`,
  `execution_meta`, `schema_version` và `id` document.
- `VentureReportResponse` giữ các phần của báo cáo hiện có: `verdict`,
  `risk_score`, `ml_classification`, `forensic_analysis`, `market_intelligence`,
  `polymorphic_simulation`, `opportunity_cost_comparison`, `cashflow_stress_test`,
  `triggered_rules`, `validation_playbook`, `ecosystem_links`, `ai_memo`.

Writer sau này cần lưu bản chụp dòng tiền thực tế đã dùng, không chỉ tham chiếu
đến hồ sơ hiện tại. `execution_meta` có thể chứa seed thực tế, phiên bản
benchmark/pipeline. API đọc chỉ trả dữ liệu đã lưu, không chạy lại Monte Carlo
hoặc tải lại dòng tiền hiện tại. `SCAM_BLOCK` là kết quả phân tích hoàn thành
với `polymorphic_simulation: null`, không phải lỗi. Trạng thái memo độc lập:
memo thất bại vẫn có thể đi cùng phân tích `completed` và báo cáo còn nguyên.

Cần publish lại `backend/Database/firestore.rules` để dùng các API trên Firebase.
Rules chỉ cho chủ sở hữu tạo hội thoại với metadata ban đầu và đọc lịch sử;
client không được sửa metadata hoặc ghi/sửa/xóa Messages và Analyses.
Bước ghi kết quả sau này cần backend dùng IAM và kiểm tra UID đã xác thực.

**Phạm vi hiện tại:** bốn API tạo/đọc lịch sử đã được nối với bước ghi nền không chặn
(non-blocking `BackgroundTasks` qua Google IAM sau khi xác thực Firebase ID token) từ
`POST /api/market/other/analyze` (trả header `X-Venture-Conversation-Id`,
`X-Venture-Analysis-Id`) và `POST /api/market/other/memo` (cập nhật `result.ai_memo`,
`memo_status`, `memo_generated_at` và thêm tin nhắn `memo_result` khi có `conversation_id`,
`analysis_id`). Chưa có API cập nhật/xóa hội thoại hoặc publish rules tự động.

Kiểm thử mô phỏng Firebase/LLM, không gọi dịch vụ thật:

```sh
python -m unittest tests.test_venture_history_api tests.test_venture_advisor -v
```

## Thông tin cổ phiếu và vàng theo ngày

```python
from backend.Database import MarketInfo

market = MarketInfo()
stock = await market.get_stock_info("FPT")  # mặc định sàn HOSE
other_stock = await market.get_stock_info("AAPL", exchange="NASDAQ")
gold = await market.get_gold_info()
```

- `StockInfo/HOSE_FPT_2026-11-23`: `stock_name`, `stock_info`, `date`, `updated_at`.
- `GoldInfo/2026-11-23`: `gold_info`, `date`, `updated_at`.

`date` là chuỗi `YYYY-MM-DD` theo `Asia/Ho_Chi_Minh`; `updated_at` là Firestore
Timestamp theo UTC tại thời điểm backend chuẩn bị ghi. Hai hàm trả về đúng dataclass
`StockInfo` và `GoldInfo` hiện có. Ngày của vàng chỉ được lưu dưới dạng metadata,
không thay đổi dataclass. Tên mã/sàn được bỏ khoảng trắng đầu/cuối và viết hoa.

Khi document hôm nay đã có, hàm trả dữ liệu đó. Nếu chưa có, hàm gọi `WebSearch`,
lưu kết quả rồi trả về. Cổ phiếu dùng `search_with_input("HOSE:FPT")`; vàng dùng
`search()`, có yêu cầu giá vàng kèm thị trường, đơn vị, nguồn và thời gian báo giá.
Không lưu kết quả rỗng hoặc kết quả từ request bị lỗi. Bản ghi được tạo ở lần
truy cập đầu tiên mỗi ngày hoặc được tạo trước bởi tác vụ định kỳ bên dưới.
Lịch sử của các ngày trước được giữ lại.
Collection xuất hiện khi có document đầu tiên; không tạo dữ liệu mẫu trên Firebase.

Các request đồng thời có thể cùng gọi tìm kiếm khi cache chưa có. Lệnh tạo document
chỉ cho tạo mới; request thua nhận lại kết quả đã lưu thay vì ghi đè document.

**Xác thực backend:** cài dependencies trong `backend/requirements.txt`. `MarketInfo`
dùng Google Application Default Credentials (ADC), không dùng Firebase Web API key
hay token đăng nhập của user để ghi dữ liệu chung. Local có thể thiết lập bằng
`gcloud auth application-default login`; trên server dùng service account gắn vào
runtime hoặc cấu hình `GOOGLE_APPLICATION_CREDENTIALS` trỏ đến file riêng bên ngoài
repository. Danh tính backend cần quyền Firestore trên project (ví dụ role
`roles/datastore.user`). Không commit file credentials, không cấp quyền ghi cho
user trong Firebase rules. Khi triển khai sang project khác, cần publish lại rules.

User đăng nhập được đọc `StockInfo`/`GoldInfo`, mọi thao tác ghi trực tiếp từ client
đều bị chặn. Backend dùng OAuth/IAM nên không phụ thuộc quyền ghi trong rules.
`FIREBASE_PROJECT_ID` và `LLM_API_KEY` tiếp tục lấy từ `backend/.env`; cache đã có
không cần `LLM_API_KEY`. Thiếu ADC/dependency sẽ báo `FirebaseError` trước khi tìm kiếm.

```sh
python -m unittest discover -s tests -p 'test_market_info.py' -v
```

CI chạy cả test tài khoản và test cache bằng mock, không cần credentials thật và
không gọi Firebase/DeepSeek trong workflow.

### Tác vụ làm mới theo ngày

Chạy từ thư mục gốc của repo trong môi trường backend có ADC và `LLM_API_KEY`:

```sh
python -m backend.Database.refresh_market FPT VCB HPG
```

Lệnh cập nhật GoldInfo và các mã đã chọn. Dùng `--all-stocks` để cập nhật
cả VN50, hoặc bỏ danh sách mã để chỉ cập nhật vàng. Gắn lệnh vào lịch chạy
hằng ngày của môi trường triển khai, ví dụ 08:00 theo giờ Việt Nam (01:00 UTC).
Chạy lại trong ngày sẽ dùng bản ghi đã có. Lệnh tiếp tục với các mã còn lại
khi một nguồn lỗi và trả mã thoát 1 để bộ lập lịch có thể báo lỗi hoặc thử lại.

Trang `/stock` dùng `GET /api/stock/{symbol}/chart` cho lịch sử giá và
`GET /api/market/stock/{symbol}` cho bản tin Firestore. Trang `/gold` dùng
`GET /api/market/gold` cho bản tin thị trường và `GET /api/gold/history` cho
biểu đồ vàng miếng SJC hoặc nhẫn trơn PNJ 9999 do PNJ công bố.
Lịch sử trả giá cuối ngày có dữ liệu, theo VND/lượng tại TP.HCM. API
nhận `product=sjc|pnj-ring` và `days=30|90|180|365`. Ngày thiếu báo giá
không được tự điền. Response báo số ngày thiếu và số ngày lỗi tải.
Kết quả nguồn được cache trong bộ nhớ một giờ.
`POST /api/gold/quant` tiếp tục phục vụ phân tích chuỗi CSV qua API.
