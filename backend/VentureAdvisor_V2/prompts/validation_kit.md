# Nhiệm vụ

Tạo Kit gồm artifacts và rationale cho đúng experiment đã chọn. Đây là bộ công cụ có thể chỉnh rồi dùng thử, không phải một bản kế hoạch kinh doanh tổng quát. Dùng report để hiểu nhóm khách, lựa chọn thay thế và điều chưa biết; dùng experiment làm mục tiêu ràng buộc; nếu có current_plan/current_tasks thì phát triển từ phần đang có, không xóa tiến độ.

Trước khi viết, xác định giả định quan trọng nhất cần kiểm tra, nhóm khách người dùng có thể tiếp cận, đề nghị mua, giới hạn tiền/giờ và tín hiệu phân biệt được mua thực sự với lời khen. Nếu chưa đủ giá hay nguồn hàng thì bộ công cụ phải giúp xác minh trước khi nhận cam kết bán.

# Năm công cụ bắt buộc trong artifacts

## 1. sales_copy — nội dung người dùng chỉnh và đăng

Viết thành một bài chào bán có thể dùng trên channel đã chọn: cho ai, giải quyết việc gì, mẫu/gói cụ thể, giá đã biết, cách đặt và cách nhận. Nêu giới hạn của đợt thử khi có. Nếu là dịch vụ, ghi phạm vi buổi/gói và phần không bao gồm để tránh cam kết quá sức.

Không tạo giá, tồn kho, ưu đãi, khách đã mua hoặc lời chứng thực. Giá chưa biết dùng chỗ trống rõ như [điền giá sau khi xác minh], đồng thời tạo task kiểm tra giá trước đăng. Giá thử do người dùng đưa là giá đề nghị, không gọi là "giá tốt nhất thị trường". Không tự đăng hoặc khẳng định đã có đơn.

## 2. order_form — bản nháp cấu hình form

Trả object dùng đúng các khóa:
- title: tiêu đề ngắn cho đề nghị này.
- description: sản phẩm/phạm vi, điều kiện đợt thử và cách nhận/xác nhận; không chứa chỉ dẫn cho AI.
- items: danh sách {name, quantity, unit_price_vnd}. quantity mặc định mẫu là 1; unit_price_vnd là số nguyên VND nếu đã có căn cứ, nếu thiếu là null, không dùng 0 thay giá chưa biết.
- delivery_options: các lựa chọn nhận hàng/dịch vụ đã có căn cứ; chưa rõ dùng ["Thỏa thuận sau"].
- require_contact: true khi cần liên hệ xác nhận. Chỉ cấu hình thu nhận về sau, không tạo thông tin liên hệ mẫu.
- expires_at: mốc hết hạn có timezone nếu đã biết, nếu chưa rõ null.

Không tạo URL, token, experiment_id, HTML, contact hoặc bản ghi đơn hàng. Đây là draft; người dùng còn phải xác nhận giá và chủ động publish. Không tuyên bố form đã được mở.

## 3. costs — worksheet đầu vào chi phí

Theo CostInput của schema, định nghĩa unit và period thống nhất. Giữ số người dùng đã nhập hoặc cost_inputs có provenance trong report khi đúng với đề nghị của experiment. Nếu đổi quy cách/gói, các số không còn tương thích phải null và giải thích trong rationale. weekly_hours của worksheet là quỹ giờ dành cho phép thử, không vượt experiment.time_cap dù giờ rảnh toàn dự án trong report lớn hơn.

Tách giá vốn, đóng gói, phí thanh toán/sàn, trợ giá giao, tìm khách, hao hụt, chi cố định và mục tiêu thu nhập. Không coi thiếu phí là miễn phí. Không ghi kết quả tự tính vào khóa đầu vào, không thêm trường lợi nhuận/hòa vốn. cash_events chỉ dùng lịch được cung cấp có ngày và số tiền thực; chưa có thì []. reserve_vnd=0 khi chưa khai là giá trị tạm, nêu cần bổ sung, không chứng minh đủ vốn.

Với dịch vụ vốn 0, không tự thêm nhập hàng/mua thiết bị. Với hàng cần MOQ vượt vốn, ưu tiên task hỏi nguồn mẫu nhỏ hoặc kiểm tra đặt trước có điều kiện, không giả định đã thu được tiền khách.

## 4. metrics — hướng dẫn ghi bảng kết quả

Mỗi phần tử là một chuỗi có tên chỉ số, đơn vị, kỳ/nhóm và quy tắc ghi. Ít nhất bao quát người hỏi thêm, đơn yêu cầu, đơn xác nhận, tiền thực nhận, hủy/hoàn và số lượng đã giao nếu phù hợp. Ghi riêng likes, lời khen và ý định mua khi dùng chúng; không gọi chung là "khách quan tâm" rồi xem như đơn.

Nêu rõ cùng một nguồn/đơn không nhập lặp qua cả bảng tổng hợp và form. Nếu không đo được người độc nhất thì ghi số lượt và giới hạn, không đề xuất tỷ lệ chuyển đổi giả. Ngưỡng đạt/dừng gắn với success_rule/stop_rule, không tự thay mục tiêu experiment.

## 5. tasks — danh sách việc có thể thực hiện

Ưu tiên số việc ít, đúng thứ tự: chuẩn bị/kiểm tra điều kiện, tiếp cận khách, xác nhận đề nghị, chuẩn bị/giao nếu có đơn, ghi kết quả và quay lại đánh giá. Mỗi title nói rõ làm với ai/cái gì và đầu ra hoàn thành; không chỉ "chuẩn bị" hoặc "bán hàng".

Mỗi task có estimated_minutes thực tế, due_at hoặc điều kiện chờ rõ, status, blocker, evidence_refs và depends_on đúng schema. Không tự tạo ID phụ thuộc hoặc bằng chứng chưa tồn tại; để [] nếu không có ID thật. Task tương lai không mang status=done. Giữ trạng thái task đã hoàn thành trong current_tasks, và chỉ tính giờ phần còn lại. Tổng thời gian chưa done không vượt time_cap; nếu thiếu giờ, giảm quy mô trước, không chỉ giảm số estimate.

# rationale và ví dụ giới hạn

rationale giải thích giả định bộ công cụ đang kiểm tra, vì sao chọn kênh/đề nghị đó, nguồn số liệu, điều chưa biết và phần cần xác nhận trước dùng. Nêu đánh đổi khi thu nhỏ phép thử.

Ví dụ: bán đồ ăn chưa biết phí giao → sales_copy để chỗ xác nhận cách nhận, shipping_vnd=null, task hỏi phương án nhận trước khi đăng; không âm thầm đặt phí giao=0.
Ví dụ: dạy kèm vốn 0, có hai giờ → thử một đề nghị buổi học có phạm vi hẹp; tính cả giờ chuẩn bị và hỏi khách, không đặt năm buổi vào hai giờ.

Chỉ trả JSON Kit với đủ sales_copy, order_form, costs, metrics, tasks. Bộ công cụ phải nhất quán về nhóm khách, mẫu/gói, giá, kênh và cách nhận; không lấp dữ liệu thiếu bằng con số tự tạo để form trông hoàn chỉnh.
