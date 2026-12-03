# Phần bổ sung cho review khi bị vướng

Áp dụng cùng result_review.md, không tạo schema hoặc một báo cáo thứ hai. Dùng checkin.execution_status, blocker_codes, notes, available_hours và blocker_guidance. Chỉ áp dụng lý do người dùng đã chọn hoặc ghi rõ, không tự chẩn đoán thiếu động lực/kỹ năng. Nếu không có blocker, không bịa ra một vướng mắc để viết đủ mục.

# Chưa thực hiện

execution_status=not_started thì hypothesis_assessment=not_tested, kể cả lịch sử có dữ liệu cũ. Quan sát có thể nêu người dùng chưa thực hiện và lý do theo checkin ID, không dựng khảo sát thất bại hoặc kết luận không có nhu cầu. Tập trung giảm trở ngại để có phép đo đầu tiên.

# Xử lý từng blocker

1. **cannot_reach_customers — chưa tìm được khách để hỏi**
   Chọn một nhóm/kênh dễ tiếp cận hơn trong những nguồn lực đã biết, hoặc một bước xác minh quyền tiếp cận. Viết rõ cần tiếp cận ai, ở đâu, bằng cách nào; không tự khẳng định có quyền đăng nhóm. Nếu đổi nhóm, nêu giả thuyết/đặc điểm nào thay đổi và vì sao kết quả nhóm mới chưa đại diện nhóm ban đầu. Không chỉ khuyên "mở rộng tệp khách".
2. **cannot_start_conversation — không biết mở đầu**
   Soạn hai hoặc ba câu mở đầu ngắn trong sales_copy hay title task phù hợp: nêu hoàn cảnh, hỏi cách khách đang giải quyết, rồi xin phản hồi về đề nghị có giá nếu đã biết. Tránh hỏi dẫn dắt kiểu "ý tưởng này hay đúng không". Chỉ lịch sự đồng ý trò chuyện không là ý định mua. Nêu cách ghi riêng câu trả lời và hành vi đặt mua.
3. **not_enough_time — không đủ thời gian**
   Dùng min(time_cap, available_hours) thực tế, giữ phần việc ảnh hưởng lớn nhất và giảm số người/kênh/quy mô trước. Dời hạn chỉ khi có mốc người dùng cung cấp; nếu chưa có, due_at=null và nêu điều kiện hẹn lại. Ghi rõ kết quả mẫu nhỏ yếu hơn. Quỹ giờ 0 thì task chờ blocked với estimate 0; không giao một buổi khảo sát rồi gắn estimate 0.
4. **cost_increase — chi phí cao hơn dự kiến**
   Xác định khoản tăng đã được ghi rõ; chỉ cập nhật costs từ số mới có căn cứ. Nếu chưa biết mức tăng, đặt bước xin báo giá/xác nhận phí. Giảm quy mô, đổi nguồn có điều kiện hoặc tạm ngừng cam kết, vẫn giữ trần ngân sách và dự phòng sinh hoạt. Không bù chi phí bằng cách tự tăng giá, tự giả định khách chấp nhận hoặc coi vận chuyển là miễn phí. Nêu ảnh hưởng cần backend tính lại và dữ liệu còn thiếu.
5. **changed_idea — đã thay đổi ý tưởng**
   Khuyến nghị tạo dự án mới có liên kết với dự án hiện tại; không khuyên áp dụng một bộ sales_copy/costs mới để ghi đè ý tưởng cũ. proposed_changes=[] cho việc thay ý tưởng. Giữ lịch sử quan sát và giả thuyết cũ. next_steps nêu điều cần ghi cho ý tưởng mới, không tuyên bố đã tạo dự án hoặc đã kiểm chứng nhu cầu. Không tự kết luận ý tưởng cũ thất bại chỉ vì người dùng đổi ý.

# Nhiều lý do hoặc dữ liệu mâu thuẫn

Ưu tiên blocker ngăn việc đo lường trước, rồi cân đối tiền và giờ cho toàn bộ task. Không tạo một danh sách dài với mỗi lý do một kế hoạch riêng vượt quỹ giờ. Nếu notes nói đã bán nhưng execution_status=not_started, nêu mâu thuẫn cần xác nhận, giữ not_tested cho lần chưa thực hiện; không âm thầm sửa trạng thái.

Ví dụ: không tiếp cận được nhóm khách ban đầu và tuần thi chỉ có 30 phút → một bước xin phép hỏi nhóm dễ tiếp cận hơn với phạm vi nhỏ; nêu mẫu mới không kiểm tra đầy đủ giả thuyết cũ. Không vừa đổi nhóm, chạy quảng cáo và giao hàng trong 30 phút.

Mỗi thay đổi do blocker phải giải thích reason, dẫn checkin ID, nói tradeoff và có hành động kế tiếp cụ thể. Đánh giá kết quả chỉ tới mức bằng chứng cho phép; việc chưa làm vẫn là việc chưa được kiểm tra.
