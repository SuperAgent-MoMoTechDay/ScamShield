# Kết quả hoàn thiện task Cashflow và Firebase

Ngày kiểm tra 28/11/2026, múi giờ Asia/Saigon. Nhánh làm việc là `codex/cashflow-completion`, bắt đầu từ origin/main `c736304844b9edf276deb380bf9aee89a9908db1`.

## Issue #10

| Yêu cầu | Kết quả |
| --- | --- |
| Thu nhập/thanh khoản bằng 0 | Phân tích được, tỷ lệ không có mẫu số trả null, đầu tư vượt thanh khoản trả insufficient_liquidity |
| Runway mang hai nghĩa | Không thâm hụt trả null, thâm hụt và hết tiền trả 0.0 |
| Status bỏ qua dòng tiền | Thêm monthly_deficit, stress_deficit và reasons chứa mọi điều kiện vi phạm |
| Định nghĩa chi phí | README quy định rõ chi sinh hoạt, trả nợ, stress và dự phòng thiết yếu |
| Số tháng 6.0 | Python, JSON entry point và schema Stock chấp nhận, bool/chuỗi/số có phần lẻ bị từ chối |
| Overflow | Kiểm tra hữu hạn cho tổng trung gian, tỷ lệ, stress, dự phòng và đầu ra |
| Tiền và kiểu dữ liệu | Tính bằng Decimal, tiền làm tròn half-up thành float VND nguyên, quyết định trước làm tròn |

Stock đã được cập nhật để so sánh, chia và định dạng an toàn khi tỷ lệ hoặc runway là null. Cờ CF-06 cũng diễn giải được trường hợp dòng tiền sau stress không âm, thay vì cố định dạng runway null.

Thứ tự trạng thái được chọn là thiếu thanh khoản, thâm hụt hiện tại, thiếu dự phòng, thâm hụt sau stress, sau đó trong giới hạn dự phòng. reasons giữ tất cả điều kiện để bước diễn giải biết các vấn đề xảy ra đồng thời.

suggested_max_investment tiếp tục là trần thanh khoản sau dự phòng. Khi dòng tiền âm, trần có thể dương, nên bên gọi phải xét cả status và reasons. Công thức dự phòng dùng chi thiết yếu cộng trả nợ, stress tác động cả chi sinh hoạt thiết yếu và không thiết yếu.

## Các ví dụ đã chạy

Hồ sơ gốc có thu nhập 20 triệu, chi thiết yếu 8 triệu, chi không thiết yếu 3 triệu, trả nợ 2 triệu, thanh khoản 70 triệu và dự định đầu tư 20 triệu. Dự phòng tối thiểu 3 tháng. Hai số stress mặc định trong bảng là giảm thu nhập 40% và tăng chi sinh hoạt 10%.

| Trường hợp | Status | Một số đầu ra |
| --- | --- | --- |
| Hồ sơ gốc với stress 0%/0% | within_reserve_limit | Thặng dư 7 triệu/tháng, dư tiền 50 triệu, runway dự phòng 5 tháng, deficit runway null |
| income=0 | monthly_deficit | DTI null, thặng dư hiện tại -13 triệu, sau stress -14,1 triệu |
| liquidity=0, invest=20 triệu | insufficient_liquidity | Tỷ lệ phân bổ null, dư tiền -20 triệu, deficit runway 0.0 |
| income=4,5 triệu | monthly_deficit | Thặng dư hiện tại -8,5 triệu, sau stress -11,4 triệu |
| Hồ sơ gốc với stress 40%/10% | stress_deficit | Sau stress -2,1 triệu/tháng, deficit runway khoảng 23,81 tháng |
| Tất cả số tiền bằng 0 | within_reserve_limit | Các tỷ lệ và runway không xác định trả null, trần đầu tư 0.0 |

Hồ sơ toàn số 0 không vi phạm điều kiện định lượng trong module. Kết quả này cần được diễn giải cùng các trường null và thông tin chưa có về nguồn tiền.

## Test tự động

Các suite đã chạy gồm `test_cashflow_analysis.py`, `test_stock_suitability_and_rules.py`, `test_stock_apis.py`, `test_stock_pipeline.py`, `test_database_apis.py`, `test_user_account.py`, `test_market_info.py` và `test_real_estate_api.py`.

Bộ tích hợp cuối có 112 test pass. Suite có các kiểm tra con unittest cho biến thể đầu vào. Có cảnh báo deprecation từ Starlette TestClient về httpx, không có test thất bại ở lượt này.

Ba test Stock về chart, streaming kèm chart và recompute_live cần file `vn50_ohlcv.parquet`, hiện file này không nằm trong Git. Lượt kiểm tra đầu dừng ở thiếu file. Để kiểm tra các đường chạy này, đã tạo fixture OHLCV tổng hợp tạm có seed 2026, 800 phiên cho VN50 và VNINDEX. Giá cuối từng mã được neo theo JSON snapshot hiện có để kiểm tra thực tế lô cổ phiếu. Sau lượt kiểm tra, fixture đã được xóa.

Các test đó xác minh luồng code với dữ liệu tổng hợp. Cần snapshot OHLCV thật khi vận hành chart/recompute hoặc đánh giá chất lượng định lượng Stock trên giá thị trường. Thay đổi này khai báo thêm pandas, scipy và pyarrow trong requirements để các import và loader liên quan có dependency rõ ràng.

CI được bổ sung test Cashflow và database API. CI trên GitHub chưa chạy cho các commit local của nhánh này.

## Firebase thật

Đã nạp cấu hình backend/.env trong workspace gốc vào tiến trình kiểm tra và sử dụng ADC của máy. Lượt xác minh hoàn chỉnh có 23 checkpoint pass.

- ADC đọc được cache GoldInfo dùng chung.
- Tạo và đăng nhập hai tài khoản tạm của lần chạy.
- Đọc PersonalCashflow ban đầu là null.
- PUT sáu trường, PATCH một trường, đọc lại và đưa hồ sơ lưu vào analyze_cashflow.
- Kiểm tra trực tiếp Firestore bằng token người dùng thứ nhất, thao tác đọc và sửa hồ sơ người dùng thử thứ hai đều bị chặn với H TTP 403.
- API chặn token thiếu hoặc sai với HTTP 401, số âm với HTTP 422.
- Xóa PersonalCashflow, từ chối khởi tạo thiếu trường và chấp nhận khởi tạo sáu trường bằng 0.
- Tạo dữ liệu số theo integerValue trên hồ sơ thử của chính lần chạy, đọc và cập nhật được qua API hiện tại.
- Gửi ghi với updateTime cũ sau một cập nhật mới, Firestore từ chối FAILED_PRECONDITION và dữ liệu mới hơn được giữ.
- Xóa cả hai hồ sơ thử và hai tài khoản Authentication thử sau khi chạy.

Lượt smoke đầu có kỳ vọng trạng thái sai và lỗi trong script dọn tài khoản. Đã sửa kỳ vọng theo phép tính, sửa đường gọi dọn tài khoản, xóa hai tài khoản còn lại bằng quyền quản trị và chạy lại toàn bộ luồng thành công. Hai hồ sơ của lượt đầu cũng đã được xóa. Không còn dữ liệu thử được biết của các lượt này.

Trong backend, PATCH PersonalCashflow giờ gửi currentDocument.updateTime theo bản vừa đọc để tránh ghi đè dữ liệu được request khác cập nhật hoặc xóa trong lúc xử lý. Test mô phỏng và Firebase thật đều xác minh hành vi từ chối ghi cũ. Lỗi này hiện được API map thành HTTP 400 theo cơ chế có sẵn.

## Proposal và khả năng tích hợp

[Proposal ghép module](module_integration_proposal.md) ghi rõ các API đã có, thứ tự lấy hồ sơ, dữ liệu/đơn vị, luồng lỗi và response đề xuất cho bước điều phối. Quant Gold hiện có ở main cục bộ/feat/gold-quant tại 011e6c5 và chưa có trên origin/main c736304.

Đã kiểm tra merge-tree với origin/main c736304844b9edf276deb380bf9aee89a9908db1 và không có conflict. Các commit giữ local theo yêu cầu. Frontend không có thay đổi trong nhánh.

Phần sửa Cashflow và kiểm tra Firebase đã đạt tiêu chí tích hợp của lần này. Proposal đã đủ mô tả để triển khai bộ điều phối trong bước tiếp theo. UI được để lại cho lần sau theo phạm vi đã thống nhất.
