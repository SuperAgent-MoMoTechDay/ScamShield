# VeriVest AI

## Rà soát hồ sơ bất động sản

Mở `/#ra-soat-bds` trên frontend để tải sổ đỏ, hợp đồng đặt cọc, hợp đồng mua bán hoặc hồ sơ dự án. Backend trả thông tin đọc được, dấu hiệu rủi ro, nguồn quy hoạch và các việc cần xác minh trước khi đặt cọc.

Chạy backend từ thư mục gốc bằng `python -m uvicorn backend.APIs.app:app`. Đặt `OCR_API_KEY` trong `backend/.env` để đọc hồ sơ và `LLM_API_KEY` để tra cứu web. Frontend chạy bằng `npm run dev` từ thư mục `frontend` và chuyển tiếp API tới cổng 8000 theo mặc định.

`POST /api/real-estate/analyze` nhận multipart `files` lặp lại theo thứ tự trang, hỗ trợ PDF/PNG/JPEG với giới hạn 12 trang và 20 MB, và cờ `include_web` mặc định bật. Trạng thái `decision_reference_matched` cho biết số, ngày và tên dự án khớp với nội dung nguồn chính thức. Phạm vi áp dụng cho thửa đất vẫn cần xác minh với cơ quan có thẩm quyền.

## Contract phân tích dòng tiền và khả năng chịu lỗ

Bước AI tư vấn gọi `backend.cashflow_analysis.analyze_cashflow_json(payload)` với một chuỗi JSON và nhận lại một chuỗi JSON theo `CashflowAnalysis` trong [data_contracts.py](backend/DataContract/data_contracts.py).

### Đầu vào

Cả chín trường nằm ở cấp ngoài cùng. Tiền tính bằng VND và phải là số hữu hạn, không âm.

- `income`, `essential_spending`, `non_essential` và `repay` là thu nhập, chi thiết yếu, chi không thiết yếu và khoản trả nợ mỗi tháng.
- `liquidity` là tiền sẵn có trước đầu tư. `invest` là khoản đầu tư dự kiến một lần.
- `income_drop_pct` nằm trong khoảng 0–100. `expense_increase_pct` là số hữu hạn từ 0 trở lên. Giá trị `40.0` nghĩa là 40%.
- `minimum_reserve_months` là số nguyên không âm.
- `income`, `liquidity` và `essential_spending + repay` phải lớn hơn 0.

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

`recommendation.status` được xét theo thứ tự sau:

1. `insufficient_liquidity` khi `invest > liquidity`.
2. `below_minimum_reserve` khi thanh khoản sau đầu tư thấp hơn tiền dự phòng yêu cầu.
3. `within_reserve_limit` khi còn đủ dự phòng, kể cả vừa đúng ngưỡng.

`status` chỉ phản ánh điều kiện thanh khoản và dự phòng. Bước tư vấn cần xét thêm dòng tiền hiện tại, kết quả stress test và rủi ro của khoản đầu tư.

Khi `stressed_monthly_surplus >= 0`, hàm trả `deficit_runway_months = 0.0` vì không phát sinh thâm hụt. Khi `stressed_monthly_surplus < 0`, giá trị runway bằng `0.0` nghĩa là không còn thanh khoản để bù thâm hụt. Bên gọi cần đọc hai trường cùng nhau.

JSON lỗi, thiếu trường, sai kiểu, mẫu số bằng 0 hoặc phép tính vượt phạm vi số hữu hạn đều phát sinh `ValueError`. Bên gọi dùng lỗi để yêu cầu sửa đầu vào trước khi tư vấn. Các trường đầu vào bổ sung được bỏ qua.
