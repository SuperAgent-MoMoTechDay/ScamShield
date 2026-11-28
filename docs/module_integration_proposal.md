# Proposal ghép module của ScamShield

## Mục tiêu và trạng thái triển khai

Tài liệu đáp ứng mục proposal của issue #16, dựa trên origin/main tại commit `c736304` và các sửa Cashflow/Firebase trong nhánh `codex/cashflow-completion`. Luồng ưu tiên dùng dữ liệu và phép tính đã kiểm thử để tạo căn cứ cho phần tư vấn.

| Thành phần | Hiện có | Phần tích hợp tiếp theo |
| --- | --- | --- |
| Tài khoản | Firebase Authentication, UserAccount và API đọc/lưu dòng tiền | Bước điều phối lấy hồ sơ đúng người dùng trước phân tích |
| Cashflow | `calculate_cashflow`, `analyze_cashflow`, `analyze_cashflow_json` và dataclass kết quả | Endpoint phân tích riêng hoặc lời gọi trực tiếp từ bộ điều phối |
| Stock | API từng bước, API phân tích đầy đủ, SSE, suitability và AI memo | Dùng nguyên luồng resolve hồ sơ hiện có, nhận các tỷ lệ null an toàn |
| BĐS | Upload hồ sơ, OCR, bộ quy tắc, nguồn quy hoạch và checklist | Kết hợp chi phí đặt cọc/thanh toán với Cashflow ở bước điều phối |
| Thông tin vàng | API market cache theo ngày | Dữ liệu đầu vào riêng cho Quant Gold vẫn cần lịch sử giá mua/bán |
| Quant Gold | Mã trên `main` cục bộ/`feat/gold-quant` tại `011e6c5` | Chưa xuất hiện trên origin/main ở mốc đối chiếu, cần tích hợp nhánh trước khi gọi API Quant Gold |
| Bộ điều phối chung | Các module đang có entry point riêng | Thiết kế bên dưới, cần một bước triển khai riêng |

## Luồng hoạt động

```mermaid
flowchart TD
    A[Đăng ký hoặc đăng nhập] --> B[Firebase Auth cấp ID token]
    B --> C[Đọc hoặc cập nhật PersonalCashflow theo UID]
    C --> D[Chọn tài sản và số tiền dự định đầu tư]
    D --> E[Cashflow kiểm tra thanh khoản, dự phòng và thâm hụt]
    E --> F{Tài sản}
    F --> S[Stock Quant và scorecard]
    S --> S2[Stock suitability và cờ rủi ro]
    F --> G[Quant Gold sau khi tích hợp nhánh]
    G --> G2[VaR, CVaR và stress theo tiền đầu tư]
    F --> R[BĐS đọc hồ sơ và chấm quy tắc]
    R --> R2[Tra cứu nguồn quy hoạch và doanh nghiệp]
    S2 --> H[Tổng hợp kết quả, phương pháp, nguồn và lỗi từng phần]
    G2 --> H
    R2 --> H
    H --> I[LLM diễn giải dữ kiện và việc cần xác minh]
    I --> J[Trả kết quả cho bên gọi]
```

ID token đi cùng request có hồ sơ đã lưu. Mỗi request xác định UID từ token. PersonalCashflow có thể chưa khởi tạo và trả null. Khi hồ sơ thiếu, phần phân tích tài sản có thể tiếp tục ở chế độ khách nhưng kết quả phải ghi `cashflow_checked=false`.

Đối với Stock hiện tại, thứ tự lấy hồ sơ là request body, hồ sơ Firestore khi `use_saved_cashflow=true` và có Bearer token, sau đó chế độ khách. Khi đã yêu cầu dùng hồ sơ lưu và Firebase trả lỗi xác thực/quyền truy cập, API trả lỗi đó để bên gọi xử lý.

## Entry point và contract hiện có

| Entry point | Đầu vào | Đầu ra và trách nhiệm |
| --- | --- | --- |
| POST /api/auth/register | name, email, password, personal_cashflow tùy chọn | uid, idToken, refreshToken, expiresIn và account |
| POST /api/auth/login | email, password | Phiên và hồ sơ người dùng |
| POST /api/auth/refresh | refresh_token | Phiên mới |
| GET /api/user/me | Bearer token | uid và account |
| GET /api/user/cashflow | Bearer token | uid và personal_cashflow hoặc null |
| PUT /api/user/cashflow | Bearer token và sáu số tiền | Thay toàn bộ PersonalCashflow, trả hồ sơ |
| PATCH /api/user/cashflow | Bearer token và các trường thay đổi | Giữ trường khác, khởi tạo từ null cần đủ sáu trường |
| DELETE /api/user/cashflow | Bearer token | Đặt PersonalCashflow về null, giữ tài khoản |
| analyze_cashflow_json(payload) | Chuỗi JSON gồm sáu số tiền và ba giả định stress | Chuỗi JSON gồm financial_health, investment_impact, stress_test, recommendation |
| POST /api/stock/step/quant | symbol và tùy chọn tính lại/chart | Quant snapshot hoặc phép tính lại từ OHLCV |
| POST /api/stock/step/fundamental | symbol | Scorecard và chỉ số doanh nghiệp |
| POST /api/stock/step/suitability | symbol, số tiền, dòng tiền hoặc token | Cờ rủi ro, kiểm tra lô, stress bằng VND và mức phân bổ |
| POST /api/stock/step/memo | Hồ sơ yêu cầu Stock | Diễn giải AI và ngữ cảnh tin tức |
| POST /api/stock/analyze | Request Stock và các cờ bật bước | Kết quả phân tích tổng hợp |
| POST /api/stock/analyze/stream | Request Stock | SSE từng bước, giữ bước 1–3 khi memo lỗi |
| POST /api/real-estate/analyze | Multipart files, include_web | document, risk, planning, verification_checklist, page_count |
| GET /api/market/stock/{stock_name} | Mã, sàn theo query | Thông tin thị trường dạng văn bản từ cache theo ngày |
| GET /api/market/gold | Request market hiện có | gold_info dạng văn bản từ cache theo ngày |

Quant Gold trên nhánh cục bộ có POST /api/gold/quant, nhận CSV `date,buy_price,sell_price`, thông tin nguồn/đơn vị, horizon, simulations, confidence_level, seed và investment_amount. Kết quả có cửa sổ huấn luyện, selected_risk, mô phỏng, mức lỗ bằng tiền và stress kèm giả định spread. Endpoint này cần được đưa vào origin/main trước khi bộ điều phối sử dụng.

## Quy ước dữ liệu

- PersonalCashflow gồm `income`, `essential_spending`, `non_essential`, `repay`, `liquidity`, `invest`. Bốn trường đầu tính mỗi tháng, hai trường cuối là thanh khoản hiện có và khoản đầu tư một lần. Tất cả tính bằng VND, hữu hạn và không âm.
- Mỗi lần phân tích chỉ có một số tiền đầu tư có hiệu lực. Stock đã cho phép `intended_investment_vnd` ghi đè số tiền trong hồ sơ. Các nhánh tài sản khác phải ghi rõ số tiền đang đánh giá và nguồn của số tiền đó.
- `income_drop_pct=40` và `expense_increase_pct=10` nghĩa là giảm 40% thu nhập và tăng 10% chi sinh hoạt. Tỷ lệ đầu ra có hậu tố `ratio` là tỷ lệ thập phân, ví dụ 0.4 là 40%.
- minimum_reserve_months nhận số nguyên không âm hoặc float nguyên như 6.0. Không dùng bool hoặc chuỗi.
- Cashflow tính nội bộ bằng Decimal, xuất tiền VND nguyên dạng float theo half-up. So sánh trạng thái dùng giá trị trước làm tròn.
- Tỷ lệ nợ/thu nhập và đầu tư/thanh khoản trả null khi mẫu số bằng 0. Số tháng dự phòng trả null khi chi thiết yếu cộng trả nợ bằng 0. Null phải được diễn giải theo trường tương ứng.
- deficit_runway_months là null khi không có thâm hụt sau stress, và 0.0 khi có thâm hụt nhưng hết thanh khoản bù.
- `recommendation.status` ưu tiên insufficient_liquidity, monthly_deficit, below_minimum_reserve, stress_deficit, sau đó within_reserve_limit. `reasons` giữ mọi điều kiện vi phạm. within_reserve_limit chỉ nói về các điều kiện của Cashflow, kể cả hồ sơ toàn số 0.
- suggested_max_investment là trần theo dự phòng thiết yếu cộng trả nợ. Trần vẫn có thể dương khi dòng tiền âm, nên quyết định tài sản phải xét trạng thái và reasons.
- Stock dùng phần trăm và lợi suất âm để biểu diễn đuôi lỗ trong nhiều chỉ số. Gold dùng tỷ lệ thập phân theo quy ước lỗ dương. Bộ điều phối phải gắn đơn vị và quy ước dấu trước khi tổng hợp.
- Kỳ hạn Stock thường là 21 phiên giao dịch. Gold dùng 21 khoảng giữa các quan sát. BĐS có hạn thanh toán/công chứng đọc từ tài liệu. Giữ cả kỳ hạn và ngày dữ liệu trong kết quả.
- Ngày cache MarketInfo theo Asia/Ho_Chi_Minh, updated_at theo UTC. Ngày đủ của hồ sơ dùng YYYY-MM-DD. Dữ kiện chưa rõ giữ null hoặc nguyên văn theo contract hiện có.

## Ghép theo tài sản

### Stock

Tiếp tục dùng `run_stock_pipeline` và các API tương ứng. Chạy quant, scorecard, suitability, rồi memo khi bật. Suitability đọc Cashflow, chuyển lỗ đuôi sang VND, xét lô cổ phiếu và các cờ CF/STK. Hồ sơ tiền mặt bằng 0 phải được phân tích, các tỷ lệ null không được gây lỗi định dạng.

JSON snapshot đủ cho các bước đọc chỉ số đã tính. Chế độ chart hoặc recompute_live cần `backend/stock/data/vn50_ohlcv.parquet`. Cần triển khai quy trình refresh để cung cấp file này trong môi trường chạy thật.

### Gold

Sau khi tích hợp nhánh Gold, truyền số tiền dự định mua cùng nguồn báo giá và CSV mua/bán. Cashflow đánh giá khả năng đáp ứng khoản đầu tư. Gold tính rủi ro tài sản. Bộ điều phối gắn hai kết quả vào cùng báo cáo.

Kết quả Gold phải giữ selected_risk.method/status, cho biết GARCH hay lịch sử đang được dùng, và giữ trạng thái unavailable khi thiếu dữ liệu cả hai. Stress lịch sử phản ánh một kịch bản có giả định, không có xác suất bao phủ cố định.

### BĐS

Giữ pipeline Document Analysis, bộ quy tắc và tra cứu nguồn quy hoạch. Bộ điều phối lấy khoản người dùng định chi trong giai đoạn đang xét, ví dụ tiền cọc hoặc đợt thanh toán kế tiếp, rồi đưa vào Cashflow. Tổng giá tài sản và tiền cọc cần giữ riêng để tránh hiểu nhầm khả năng mua toàn bộ tài sản.

Nếu dự kiến vay, hợp đồng thanh toán nhiều đợt hoặc dòng tiền cho thuê, cần input/contract bổ sung trước khi đánh giá các khoản đó. Trường chưa đọc được từ hồ sơ giữ null. Nguồn có decision_reference_matched chỉ chứng minh nội dung nguồn khớp số, ngày, tên dự án của quyết định. Tình trạng áp dụng cho đúng thửa đất vẫn cần xác minh.

## Request và response để triển khai điều phối

Đây là contract đề xuất cho POST /api/analysis, chưa có trong code. Request có Bearer token khi cần dùng dòng tiền đã lưu. Bộ điều phối tái sử dụng module Python, giảm gọi vòng qua HTTP nội bộ.

```json
{
  "asset_type": "stock",
  "symbol": "VCB",
  "use_saved_cashflow": true,
  "intended_investment_vnd": 20000000,
  "scenario": {
    "income_drop_pct": 40,
    "expense_increase_pct": 10,
    "minimum_reserve_months": 3
  },
  "include_ai_memo": false
}
```

Ví dụ response đề xuất khi hồ sơ lưu có thu nhập 20 triệu, chi thiết yếu 8 triệu, chi không thiết yếu 3 triệu, trả nợ 2 triệu và thanh khoản 70 triệu. Đây là trích đoạn minh họa phần tổng hợp Cashflow, các trường không được triển khai trong lần này ghi rõ bằng stage status.

```json
{
  "status": "partial",
  "cashflow_source": "saved_profile",
  "effective_investment_vnd": 20000000,
  "stages": {
    "cashflow": {"status": "done"},
    "asset_analysis": {"status": "pending"},
    "ai_memo": {"status": "disabled"}
  },
  "cashflow_analysis": {
    "financial_health": {
      "monthly_income": 20000000.0,
      "monthly_expenses": 11000000.0,
      "monthly_debt_payment": 2000000.0,
      "monthly_surplus": 7000000.0,
      "debt_to_income_ratio": 0.1
    },
    "investment_impact": {
      "investment_amount": 20000000.0,
      "remaining_liquidity": 50000000.0,
      "liquidity_allocation_ratio": 0.2857142857142857,
      "emergency_runway_months": 5.0
    },
    "stress_test": {
      "income_drop_pct": 40.0,
      "expense_increase_pct": 10.0,
      "stressed_monthly_surplus": -2100000.0,
      "deficit_runway_months": 23.80952380952381
    },
    "recommendation": {
      "status": "stress_deficit",
      "minimum_reserve_months": 3,
      "suggested_max_investment": 40000000.0,
      "reasons": ["stress_deficit"]
    }
  }
}
```

API có sẵn để thử ngay là POST /api/stock/step/suitability với body gồm symbol, intended_investment_vnd, use_saved_cashflow và ba trường scenario đặt ở cấp ngoài cùng. API này trả data.cashflow_fit cùng các cờ, thay vì response điều phối đề xuất bên trên.

## Lỗi, kết quả từng phần và dữ liệu lưu

| Tình huống | Hành vi hiện có hoặc đề xuất |
| --- | --- |
| Token lỗi, thiếu quyền | API user trả 401/403. Yêu cầu người dùng đăng nhập hoặc giải quyết quyền trước khi dùng hồ sơ lưu |
| Firebase chưa cấu hình | API yêu cầu Firebase báo 503, giữ lỗi riêng với lỗi tài sản |
| PATCH đồng thời | FAILED_PRECONDITION trả HTTP 400. Đọc hồ sơ mới rồi gửi cập nhật lại |
| Cashflow sai kiểu hoặc vượt số hữu hạn | Hàm Python báo ValueError, bộ điều phối đề xuất map thành 422 có tên trường |
| Thiếu PersonalCashflow | Đánh dấu skipped hoặc chưa kiểm tra khả năng chịu tiền, vẫn cho phép phân tích tài sản khi hỗ trợ chế độ khách |
| OCR không cấu hình, timeout hoặc không đọc được | BĐS trả lần lượt 503, 504 hoặc 502. Không có dữ kiện để chạy chấm hồ sơ khi OCR thất bại |
| Web search BĐS lỗi | Vẫn trả document/risk, planning.status=unavailable |
| Không có nguồn quy hoạch | planning.status=no_sources, giữ checklist xác minh |
| LLM memo Stock lỗi | SSE hiện có giữ các bước đã chạy và phát step_error. Bộ điều phối đề xuất tiếp tục giữ kết quả tất định khi LLM lỗi |
| Gold thiếu mô hình/dữ liệu | Trả method/status và null rõ ràng, không thay bằng mức lỗ 0 |
| Bộ điều phối chưa triển khai | Đề xuất mỗi stage có done, failed, skipped hoặc disabled. done cho toàn bộ bước bật thành công, partial khi có bước lỗi nhưng vẫn còn kết quả, failed khi thiếu phần bắt buộc |

Firebase Authentication lưu danh tính đăng nhập. Firestore UserAccount/{UID} lưu Name, Email, PersonalCashflow. Token xác định UID, Firestore rules giới hạn người dùng đọc/sửa hồ sơ của mình. Backend MarketInfo dùng ADC/IAM để ghi cache StockInfo/GoldInfo dùng chung. Khóa/token và ADC nằm ngoài repository.

MarketInfo cache theo ngày và tái sử dụng bản ghi đã có. User client được đọc market cache khi đăng nhập, thao tác ghi trực tiếp bị rules chặn. Snapshot định lượng Stock nằm ở file backend, khác với phần văn bản cache MarketInfo.

BĐS tạo file tạm trong quá trình đọc rồi xóa khi xử lý kết thúc. Luồng hiện tại không lưu bản chụp hồ sơ hoặc báo cáo BĐS vào Firestore. Kết quả Cashflow cũng chỉ được tính trong request, các input PersonalCashflow được lưu qua API user riêng.

LLM diễn giải dữ liệu có nguồn, trạng thái kiểm tra và lý do từ phép tính/rule. Mọi giới hạn thanh khoản, phép tính số tiền, tỷ lệ, lựa chọn trạng thái và cờ có điều kiện được xác định trong code. Bộ điều phối cần truyền nguồn, ngày dữ liệu và những trường null để LLM diễn giải đúng giới hạn của kết quả.

## Kiểm tra trước khi tích hợp

Chạy test Cashflow, các bên gọi Stock, API và Firebase. Bổ sung nguồn OHLCV thật khi chạy chart/recompute. Tích hợp Gold từ nhánh cục bộ rồi giải quyết router trong app.py nếu có. Xác nhận tương thích với origin/main mới nhất trước khi merge. Kết quả kiểm thử của lần hoàn thiện task nằm trong [báo cáo kiểm thử](cashflow_completion_verification.md).
