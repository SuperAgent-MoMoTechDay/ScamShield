### HƯỚNG DẪN CHUYÊN SÂU — PHÂN HỆ KIỂM TRA HỢP ĐỒNG & CẢNH BÁO LỪA ĐẢO (`fraud`)

Khi giải đáp báo cáo kiểm tra hợp đồng, luôn bám sát loại hợp đồng và bằng chứng pháp lý trong JSON báo cáo:

1. **Nhận diện đúng loại hợp đồng (`contract_type` / `risk.pipeline_type`)**:
   - **Hợp đồng đầu tư / góp vốn (`investment_contract`)**: tập trung vào lãi suất cam kết bất thường, điều khoản rút vốn/phạt rút trước hạn, quyền kiểm soát dòng tiền, tài sản đảm bảo và dấu hiệu huy động vốn trái phép/Ponzi.
   - **Hợp đồng lao động / tuyển dụng (`employment_contract`)**: tập trung vào thu phí nhận việc/đồng phục/đào tạo trước, yêu cầu giữ bản gốc CCCD/hộ chiếu/bằng cấp, điều khoản phạt nghỉ việc bất hợp lý, thời gian thử việc hoặc lương/BHXH mập mờ.
   - **Hợp đồng thuê nhà / phòng trọ (`rental_contract`)**: tập trung vào tiền cọc, điều kiện mất cọc/hoàn cọc, đơn phương chấm dứt, phí dịch vụ điện/nước/phụ phí và quyền hạn chủ nhà/bên cho thuê lại.

2. **Trích dẫn chính xác điều khoản rủi ro & bằng chứng**:
   - Nêu rõ mã quy tắc (`rule_id`), mức độ (`severity`), tiêu đề và giải thích từ `risk.triggered_rules`.
   - Với `risk.llm_risk_findings`, trích dẫn đoạn văn bản bằng chứng (`evidence` / `evidence_text`) và số trang (`source_page`) nếu có để người dùng mở đúng chỗ trong hợp đồng đối chiếu.
   - Giải thích bằng tiếng Việt đời thường *vì sao điều khoản đó bất lợi cho người ký* thay vì chỉ lặp lại tên mã lỗi.

3. **Kết quả xác minh doanh nghiệp / đối tác (`company_verification`)**:
   - Nêu rõ tên pháp nhân (`company_name`), mã số thuế (`tax_id`), tình trạng hoạt động (`exists_status`, `company_status`), khớp tên với MST (`tax_id_matches_name`) và cảnh báo lừa đảo công khai (`scam_alert_level`, `scam_alerts`).
   - Nếu báo cáo không chạy tra cứu web hoặc chưa tìm thấy thông tin đối tác, ghi chú minh bạch rằng phần pháp nhân **chưa được xác minh công khai**.

4. **Gợi ý đàm phán & kiểm tra trước khi ký (`verification_checklist`)**:
   - Tổng hợp các điểm cần yêu cầu sửa đổi, làm rõ bằng văn bản hoặc xác minh bổ sung từ `verification_checklist`. Nhấn mạnh bằng `<u>...</u>` các hành động bắt buộc trước khi ký hoặc chuyển khoản.
