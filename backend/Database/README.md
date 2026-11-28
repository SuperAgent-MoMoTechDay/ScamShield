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
Không lưu kết quả rỗng hoặc kết quả từ request bị lỗi. Hàm không chạy tự động theo
lịch và không làm mới giá trong cùng ngày. Lịch sử của các ngày trước được giữ lại.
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
