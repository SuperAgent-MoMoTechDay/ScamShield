# VeriVest AI

[Proposal ghép module](docs/module_integration_proposal.md) và [kết quả kiểm thử Cashflow/Firebase](docs/cashflow_completion_verification.md) mô tả luồng tích hợp backend và các giới hạn dữ liệu hiện tại.

## Rà soát hồ sơ bất động sản

Mở `/#ra-soat-bds` trên frontend để tải sổ đỏ, hợp đồng đặt cọc, hợp đồng mua bán hoặc hồ sơ dự án. Backend trả thông tin đọc được, dấu hiệu rủi ro, nguồn quy hoạch và các việc cần xác minh trước khi đặt cọc.

Chạy backend từ thư mục gốc bằng `python -m uvicorn backend.APIs.app:app`. Đặt `OPENAI_API_KEY` trong `backend/.env` để đọc hồ sơ và `LLM_API_KEY` để tra cứu web. Frontend chạy bằng `npm run dev` từ thư mục `frontend` và chuyển tiếp API tới cổng 8000 theo mặc định.

`POST /api/real-estate/analyze` nhận multipart `files` lặp lại theo thứ tự trang, hỗ trợ PDF/PNG/JPEG với giới hạn 12 trang và 20 MB, và cờ `include_web` mặc định bật. Trạng thái `decision_reference_matched` cho biết số, ngày và tên dự án khớp với nội dung nguồn chính thức. Phạm vi áp dụng cho thửa đất vẫn cần xác minh với cơ quan có thẩm quyền.

API lịch sử có `POST/GET /api/real-estate/conversations`,
`GET /api/real-estate/conversations/{id}/messages` và
`GET /api/real-estate/conversations/{id}/analyses/{analysis_id}`, yêu cầu Firebase
Bearer token. Xem [schema, phân trang và rules](backend/Database/README.md#lịch-sử-hội-thoại-bất-động-sản).
Hiện `/analyze` chưa tự ghi lịch sử; phần lưu tin nhắn/báo cáo và chat tiếp nối
sẽ được tích hợp riêng.

## Lịch sử Fraud Detection

API lịch sử gồm `POST/GET /api/fraud/conversations`,
`GET /api/fraud/conversations/{id}/messages` và
`GET /api/fraud/conversations/{id}/analyses/{analysis_id}`, yêu cầu Firebase
Bearer token. Xem [schema, phân trang và rules](backend/Database/README.md#lịch-sử-hội-thoại-fraud-detection).
Ba endpoint phân tích Fraud hiện tại chưa tự ghi lịch sử; bước ghi báo cáo
và chat tiếp nối sẽ được tích hợp riêng.

## Lịch sử VentureAdvisor

API lịch sử gồm `POST/GET /api/market/other/conversations`,
`GET /api/market/other/conversations/{id}/messages` và
`GET /api/market/other/conversations/{id}/analyses/{analysis_id}`, yêu cầu
Firebase Bearer token. Xem [schema, phân trang và rules](backend/Database/README.md#lịch-sử-hội-thoại-ventureadvisor).
`/api/market/other/analyze` và `/memo` chưa tự ghi lịch sử; phần lưu kịch bản,
memo và chat tiếp nối sẽ được tích hợp riêng.

## Contract phân tích dòng tiền và khả năng chịu lỗ

Bước AI tư vấn gọi `backend.cashflow_analysis.analyze_cashflow_json(payload)` với một chuỗi JSON và nhận lại một chuỗi JSON theo `CashflowAnalysis` trong [data_contracts.py](backend/DataContract/data_contracts.py).

### Đầu vào

Cả chín trường nằm ở cấp ngoài cùng. Tiền tính bằng VND và phải là số hữu hạn, không âm.

- `income`, `essential_spending`, `non_essential` và `repay` là thu nhập, chi thiết yếu, chi không thiết yếu và khoản trả nợ mỗi tháng.
- `liquidity` là tiền sẵn có trước đầu tư. `invest` là khoản đầu tư dự kiến một lần.
- `income_drop_pct` nằm trong khoảng 0–100. `expense_increase_pct` là số hữu hạn từ 0 trở lên. Giá trị `40.0` nghĩa là 40%.
- `minimum_reserve_months` là số nguyên không âm, chấp nhận cả `6` và `6.0`, từ chối bool, chuỗi và số có phần lẻ.
- Thu nhập, thanh khoản và chi thiết yếu cộng trả nợ có thể bằng 0.

```json
{
  "income": 20000000,
  "essential_spending": 8000000,
  "non_essential": 3000000,
  "repay": 2000000,
  "liquidity": 70000000,
  "invest": 20000000,
  "income_drop_pct": 40.0,
  "expense_increase_pct": 10.0,
  "minimum_reserve_months": 3
}
```

### Đầu ra

| Nhóm | Quy ước |
| --- | --- |
| `financial_health` | `monthly_expenses` gồm chi thiết yếu và chi không thiết yếu. `monthly_surplus` trừ thêm khoản trả nợ. `debt_to_income_ratio` bằng tiền trả nợ chia thu nhập. |
| `investment_impact` | `remaining_liquidity` có thể âm khi đầu tư vượt tiền sẵn có. `liquidity_allocation_ratio` bằng `invest / liquidity`. `emergency_runway_months` dùng thanh khoản còn lại, tối thiểu 0, chia cho chi thiết yếu cộng trả nợ mỗi tháng. |
| `stress_test` | Áp dụng tỷ lệ giảm thu nhập và tăng chi phí đã nhập, giữ nguyên tiền trả nợ. Khi thặng dư sau stress âm, số tháng chịu thâm hụt bằng thanh khoản còn lại, tối thiểu 0, chia cho mức thâm hụt mỗi tháng. |
| `recommendation` | Tiền dự phòng yêu cầu bằng số tháng dự phòng tối thiểu nhân chi thiết yếu cộng trả nợ mỗi tháng. `suggested_max_investment` bằng thanh khoản ban đầu trừ tiền dự phòng yêu cầu, với mức sàn 0 VND. |

Các trường `*_ratio` dùng tỷ lệ thập phân, ví dụ `0.1` nghĩa là 10%. Các trường `*_months` tính theo tháng.

Tỷ lệ nợ/thu nhập, tỷ lệ đầu tư/thanh khoản và số tháng dự phòng trả `null` khi mẫu số bằng 0. Trạng thái toàn bộ số tiền bằng 0 là `within_reserve_limit` vì hồ sơ không vi phạm các điều kiện kiểm tra. Bên tư vấn cần nhận biết các tỷ lệ chưa xác định trong trường hợp này.

Tiền đầu ra luôn là float theo VND nguyên, làm tròn half-up (0,5 ra xa 0). Phép tính dùng Decimal và quyết định trạng thái dùng giá trị trước làm tròn. Chi phí sinh hoạt gồm thiết yếu và không thiết yếu, stress tăng cả hai phần, giữ nguyên khoản trả nợ. Dự phòng bảo vệ chi thiết yếu cộng trả nợ vì chi không thiết yếu có thể cắt giảm trong thời gian khó khăn.

`recommendation.status` được xét theo thứ tự sau:

1. `insufficient_liquidity` khi `invest > liquidity`.
2. `monthly_deficit` khi thu nhập hiện tại thấp hơn tổng chi sinh hoạt cộng trả nợ.
3. `below_minimum_reserve` khi thanh khoản sau đầu tư thấp hơn tiền dự phòng yêu cầu.
4. `stress_deficit` khi dòng tiền sau stress âm.
5. `within_reserve_limit` khi không có điều kiện nào ở trên, kể cả vừa đúng ngưỡng.

`recommendation.reasons` chứa tất cả điều kiện đang vi phạm theo cùng thứ tự ưu tiên. `suggested_max_investment` là trần theo dự phòng thanh khoản. Nếu dòng tiền âm, giá trị trần vẫn có thể dương. Bước tư vấn cần đọc trạng thái, reasons và rủi ro tài sản trước khi đề xuất giải ngân.

Khi dòng tiền sau stress không âm, `deficit_runway_months` là `null`. Khi dòng tiền sau stress âm, giá trị `0.0` nghĩa là không còn thanh khoản để bù thâm hụt. Với khoản thâm hụt dưới 0,5 VND, tiền hiển thị có thể làm tròn về 0, trong khi reasons và runway vẫn phản ánh thâm hụt trước làm tròn.

JSON lỗi, thiếu trường, sai kiểu, số âm hoặc phép tính vượt phạm vi float hữu hạn đều phát sinh `ValueError`. Bên gọi dùng lỗi để yêu cầu sửa đầu vào trước khi tư vấn. Các trường đầu vào bổ sung được bỏ qua.
