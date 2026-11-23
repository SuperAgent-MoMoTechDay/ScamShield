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
```

Hai hàm trả về `uid`, `idToken`, `refreshToken`, `expiresIn` (giây, chuỗi theo
Firebase), và `account` chứa 3 trường trên. Không ghi log session vì có token.
`FirebaseError` báo lỗi từ Firebase; lỗi dữ liệu đầu vào dùng `ValueError` hoặc
`TypeError`. Đăng ký sẽ hủy Auth user vừa tạo nếu lưu hồ sơ thất bại; nếu cả bước
hủy thất bại, lỗi yêu cầu kiểm tra Authentication trước khi thử lại. Mật khẩu
không được lưu vào Firestore. Rules chỉ cho tạo và đọc hồ sơ đúng UID; không mở
quyền liệt kê, cập nhật hay xóa hồ sơ.

Kiểm tra không gọi Firebase thật:

```sh
python -m unittest discover -s tests -p 'test_user_account.py' -v
```
