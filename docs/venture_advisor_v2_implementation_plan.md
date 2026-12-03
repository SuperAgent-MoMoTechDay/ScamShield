# Kế hoạch triển khai VentureAdvisor_V2

Ngày đối chiếu: 03/12/2026. Trạng thái: đề xuất triển khai, chưa triển khai tính năng hoặc gọi thử provider.

Loại sản phẩm: công cụ hỗ trợ sinh viên nghiên cứu, thử nhu cầu và tiếp tục thực hiện một dự án kinh doanh nhỏ.

**Mục tiêu:** giữ trải nghiệm nhập và chờ của VentureAdvisor; xây mới phần xử lý và workspace sau báo cáo. Người dùng quay lại phải thấy dự án, việc đang chờ, bằng chứng đã thu được và bước tiếp theo.

## 1. Phạm vi và những gì đã đối chiếu

### 1.1. Yêu cầu được chuyển thành sản phẩm

1. Trang riêng `/venture-advisor-v2`; `/venture-advisor` tiếp tục hoạt động.
2. Nhập ý tưởng, vốn, thời gian, dự phòng và số liệu bổ sung theo giao diện hiện tại.
3. DeepSeek nghiên cứu và trả báo cáo đủ tám nhóm thông tin trong hình 1.
4. Sau báo cáo luôn có hai lựa chọn: **Kiểm tra nhu cầu khách hàng** và **Theo dõi kết quả, điều chỉnh kế hoạch**.
5. Cả hai lựa chọn dùng Sol và `OPENAI_API_KEY`; có thể dùng đồng thời trên cùng dự án.
6. Lưu dự án, nghiên cứu, kế hoạch, kết quả và lịch sử thay đổi vào Firebase.
7. Có nhập tay, dán ghi chú và tải bảng dữ liệu; có biểu mẫu đặt hàng có thể gửi cho khách.

### 1.2. Hiện trạng mã nguồn

| Thành phần | Hiện trạng đã đọc | Hướng xử lý |
|---|---|---|
| `frontend/src/components/venture/VentureIntakeForm.tsx` | Wizard năm bước, có benchmark, tùy chọn web và memo | Tái sử dụng hình thức, thêm chế độ V2 với mặc định V1 giữ nguyên |
| `frontend/src/components/VentureAdvisorPage.tsx` | Điều phối input, request, lịch sử và `WorkspaceWaitingPanel`; nhãn chờ dùng `afterSeconds` | Tạo page/controller riêng; V2 nhận trạng thái công việc thật |
| `frontend/src/api/venture.ts` | Contract V1 gắn với phân loại, mô phỏng, verdict và memo | Tạo `ventureV2.ts`; không ép dữ liệu V2 vào `VentureReport` cũ |
| `backend/APIs/venture_router.py` | Prefix `/api/market/other`; analyze, memo, benchmarks và lịch sử | Giữ nguyên, đăng ký router V2 mới |
| `backend/web_search.py` | Gọi DeepSeek với web tool; chỉ trả `message.content` | Viết adapter V2 riêng để giữ nguồn và metadata |
| `backend/document_extractor/ocr_llm.py` | Default `gpt-6-luna`, base URL `https://codex.fosta.app/v1` | Không coi default này là Sol |
| `backend/chatbot/llm.py` | Có model/base URL qua env và fallback DeepSeek | Tái sử dụng cách kết nối khi phù hợp; V2 khóa provider cho hai nhánh Sol |
| `backend/Database/venture_conversations.py` | Firebase token xác định UID; backend dùng IAM để lưu lịch sử | Tái sử dụng quy ước auth, bổ sung repository V2 |
| `frontend/src/App.tsx`, `workspaceRouting.ts` | Điều hướng pathname và query thủ công | Mở rộng theo cấu trúc hiện có; không đưa router framework mới chỉ vì V2 |
| Docker/Nginx | API có timeout proxy; chưa thấy durable worker dành cho V2 | Thêm worker cho tác vụ dài; request khởi tạo trả sớm |

`backend/VentureAdvisor_V2/` đang trống. Có `tests/test_venture_advisor_v2.py` chưa được Git theo dõi, tham chiếu adapter OpenCode và schema chưa tồn tại. Đây là công việc có sẵn của người dùng: giữ nguyên; bộ test mới dùng tên khác, không xem file đó là implementation đã chạy.

Không phát hiện `.venv`/`venv` trong những vị trí dự án đã kiểm tra; có `/home/nhminh/miniconda3/envs/DL_Env`. Khi triển khai, kiểm tra lại môi trường; ưu tiên môi trường dự án nếu xuất hiện, nếu không dùng DL_Env. Lượt lập kế hoạch không chạy Python/test.

### 1.3. Xác minh provider trước khi triển khai

DeepSeek hiện tài liệu hóa **Deep Thinking Search**: `deepseek-flash`, bật thinking và `deepseek_web_search`. Không giả định tồn tại model tên `deepresearch`. Web tools trong Chat Completions không kết hợp `response_format` JSON; nguồn nằm trong annotations/tool metadata. Vì vậy thiết kế hai lượt: nghiên cứu có nguồn, rồi chuẩn hóa JSON không bật web. [DeepSeek Web Tools](https://api-docs.deepseek.com/guides/web_tools/).

Sol cần lấy đúng model ID đã cấu hình, kiểm tra bằng yêu cầu mẫu ở endpoint thực tế. Tài liệu OpenAI không chứng minh gateway của dự án hỗ trợ mọi tính năng tương đương. Ví dụ GPT-6 Sol có giới hạn function calling riêng theo giao thức và reasoning; không cần function calling cho MVP này. [GPT-6 Sol](https://developers.openai.com/api/docs/models/gpt-6-sol).

Đề xuất cấu hình riêng:

```text
VENTURE_V2_ENABLED
VENTURE_V2_DEEPSEEK_BASE_URL
VENTURE_V2_DEEPSEEK_MODEL
VENTURE_V2_SOL_BASE_URL
VENTURE_V2_SOL_MODEL
VENTURE_V2_JOB_TIMEOUT_SECONDS
VENTURE_V2_MAX_ACTIVE_JOBS_PER_USER
VENTURE_V2_MAX_LLM_OUTPUT_TOKENS
```

DeepSeek dùng `LLM_API_KEY` hiện có, hoặc một biến DeepSeek riêng được cấu hình rõ khi triển khai. Sol dùng đúng `OPENAI_API_KEY`. Không đổi default của OCR/chatbot/V1. Không tự chuyển Sol sang Luna/DeepSeek khi lỗi. Không in key, token hay `.env` trong log.

## 2. Hành trình và màn hình

### 2.1. Luồng chính

```mermaid
flowchart TD
  A[Nhập liệu như V1] --> B[Lưu dự án và tạo research job]
  B --> C[Màn hình chờ quen thuộc]
  C --> D[DeepSeek nghiên cứu và lưu báo cáo 8 mục]
  D --> E[Kiểm tra nhu cầu bằng Sol]
  D --> F[Theo dõi và điều chỉnh bằng Sol]
  E --> G[Bài chào bán - Form đặt hàng - Chi phí - Kết quả - Việc cần làm]
  G --> H[Thử nghiệm và ghi nhận bằng chứng]
  F --> H
  H --> I[Đánh giá kết quả hoặc ghi nhận vướng mắc]
  I --> J[Đề xuất sửa kế hoạch có lý do]
  J --> K[Người dùng áp dụng phiên bản mới]
  K --> H
```

Hai lựa chọn không loại trừ nhau. Người đã thử bán ngoài hệ thống có thể vào theo dõi ngay, khai báo mục tiêu phép thử và nhập dữ liệu cũ; không bị buộc tạo bộ chào bán trước.

### 2.2. Nhập và chờ

- Giữ wizard, thứ tự trường, preset, form nâng cao, typography, spacing, animation và bố cục chờ.
- Thêm prop `mode="v2"` hoặc adapter với default V1, chỉ tách component dùng chung khi thật sự cần.
- Thay câu nhắc “2.000 mô phỏng” bằng “Nghiên cứu và lập phương án thử”. Đây là thay nội dung cho đúng xử lý mới, không redesign input.
- Các option chỉ có nghĩa ở V1 như auto-memo/Monte Carlo không được tiếp tục hiển thị như chức năng V2. Khu vực tùy chọn giữ bố cục; V2 dùng nhãn phù hợp, hoặc ẩn option không còn áp dụng. Web research là bước bắt buộc của V2, không có nút tắt rồi vẫn gọi đó là nghiên cứu web.
- Benchmark cũ nếu giữ để điền mẫu phải ghi “số liệu tham khảo”, không tự coi là kết quả nghiên cứu hiện tại.
- Chưa đăng nhập: vẫn điền form được; khi bắt đầu nghiên cứu thì mở đăng nhập và giữ nguyên bản nháp. Đề xuất MVP yêu cầu đăng nhập để lưu/resume và quản lý hạn mức.
- Trạng thái tải: “Đã nhận yêu cầu”, “Đang tìm nguồn”, “Đang tổng hợp”, “Đang tính chi phí”, “Đang lưu kết quả”. Chỉ đổi theo tín hiệu thực tế; khi provider chưa có tiến độ chi tiết, hiển thị trạng thái chờ không xác định, không dựng phần trăm giả.
- “Đóng màn hình chờ” chỉ rời giao diện. “Hủy nghiên cứu” là hành động riêng lên job; ghi rõ phần xử lý đã gửi provider có thể đã phát sinh chi phí.

### 2.3. Workspace sau báo cáo

URL theo quy ước query sẵn có:

```text
/venture-advisor-v2
/venture-advisor-v2?project=<id>&view=research&report=<id>
/venture-advisor-v2?project=<id>&view=validation&experiment=<id>
/venture-advisor-v2?project=<id>&view=tracking&experiment=<id>
```

- Đầu trang: tên dự án, lần cập nhật, trạng thái lưu, chuyển dự án.
- Ba vùng điều hướng: **Nghiên cứu**, **Thử nhu cầu**, **Theo dõi**.
- Báo cáo mở đầu bằng khách hàng đề xuất, việc nên kiểm chứng trước, giới hạn vốn/thời gian và hai lựa chọn rõ ràng.
- Tám mục trình bày như tài liệu đọc có mục lục và bảng cần thiết; nguồn mở ở phần chi tiết. Không chia mọi đoạn thành card giống nhau.
- Thử nhu cầu: một màn hình theo công việc, có năm tab công cụ. Hành động chính là “Bắt đầu phép thử”.
- Theo dõi: việc cần làm gần nhất, nút “Ghi kết quả” và “Tôi đang vướng”, phía dưới là diễn biến các lần thử.
- Mobile: mục lục thu gọn; bảng kết quả thành danh sách có nhãn; editor một cột; thanh hành động không che nội dung.
- Trạng thái cần thiết kế: trống, tải, thiếu số liệu, mất mạng, lỗi provider, lưu lỗi, dữ liệu cũ, xung đột phiên bản, báo cáo thiếu nguồn, form đóng.
- Không ghép report V2 vào chatbot global dùng contract V1. Trợ lý theo ngữ cảnh nằm trong workspace V2; tích hợp chatbot toàn cục là phần mở rộng riêng.

## 3. Input và hợp đồng dữ liệu

### 3.1. Input nghiên cứu

Giữ ý nghĩa các trường: `idea_text`, `capital_vnd`, `weekly_hours`, `minimum_reserve_months`, `use_saved_cashflow`, `personal_cashflow`, `user_overrides`.

`user_overrides` tiếp tục nhận giá vốn, giá bán, số đơn/sản lượng dự kiến, khách/ngày, tiền thuê, thiết bị và lời hứa lợi nhuận nếu người dùng có nhập. Chúng là **dữ liệu người dùng cung cấp**, không phải sự thật thị trường đã kiểm chứng.

V2 không nhận `n_simulations`, `seed` và verdict V1 vào logic nghiệp vụ mới. `schema_version` riêng. Địa điểm, mục tiêu thu nhập, nhóm khách dễ tiếp cận và các khung giờ rảnh có thể lấy từ mô tả; thiếu thì để `null`, hỏi bổ sung ở bước phù hợp. Không mở thêm hàng loạt trường bắt buộc ở wizard ban đầu.

Khi lấy cashflow đã lưu, chụp snapshot và thời điểm. Nếu không đọc được, báo rõ và cho chọn tiếp tục không dùng cashflow; không mặc định sinh ra khả năng chi trả. Dữ liệu số phục vụ nghiên cứu chỉ gửi phần cần thiết, không kèm hồ sơ tài khoản.

### 3.2. Các đối tượng cốt lõi

| Đối tượng | Trường chính |
|---|---|
| Project | `id`, `title`, `status`, `input_revision`, `current_input`, `latest_report_id`, `active_experiment_id`, `created_at`, `updated_at`, `schema_version` |
| ResearchReport | `id`, `input_snapshot`, `cashflow_snapshot`, `sections`, `sources`, `assumptions`, `missing_information`, `quality_status`, `provider_meta`, `created_at` |
| Finding | `value`, `unit`, `basis`, `source_ids`, `input_refs`, `assumption_ids`, `observed_at`, `limitation` |
| Experiment | `id`, `report_id`, `hypothesis`, `segment`, `channel`, `offer`, `metric_definitions`, `budget_cap`, `time_cap`, `start_at`, `end_at`, `success_rule`, `stop_rule`, `active_plan_version`, `status` |
| PlanVersion | `id`, `experiment_id`, `version`, `previous_version_id`, `artifacts`, `task_definitions`, `constraints`, `change_reason`, `created_at` |
| Observation | `id`, `experiment_id`, `plan_version_id`, `period`, `kind`, `value`, `unit`, `source_type`, `source_ref`, `customer_ref`, `notes`, `supersedes_id` |
| Order | `id`, `experiment_id`, `offer_version`, `items`, `status`, `payment_status`, `amount_received_vnd`, `refund_vnd`, `contact_ref`, `created_at`, `updated_at` |
| Task | `id`, `experiment_id`, `plan_version_id`, `title`, `due_at`, `estimated_minutes`, `status`, `blocker`, `evidence_refs` |
| CheckIn | `id`, `experiment_id`, `execution_status`, `blocker_codes`, `notes`, `available_hours`, `observation_ids`, `created_at` |
| Review | `id`, `checkin_id`, `based_on_plan_version`, `evidence_cutoff`, `observations`, `interpretations`, `hypothesis_assessment`, `proposed_changes`, `next_steps`, `limitations`, `status` |
| Job | `id`, `owner_uid`, `project_id`, `type`, `state`, `stage`, `input_revision`, `attempt`, `lease_until`, `lease_token`, `result_ref`, `error_code`, `provider_request_id`, `usage`, `created_at`, `updated_at` |

`basis`: `user_input`, `web_source`, `calculated`, `assumption`, `missing`. Không dùng cùng một boolean `verified` cho nguồn quảng cáo, dữ liệu người dùng và thanh toán thực tế.

Metadata AI lưu provider, model được yêu cầu/model trả về khi có, prompt version, schema version, input hash, usage, thời gian. Không lưu hoặc hiển thị suy nghĩ nội bộ của model. Lưu tóm tắt lý do, tham chiếu nguồn và kết quả nghiệp vụ.

## 4. Deep Research: tám đầu ra bắt buộc

| Mục | Nội dung phải có | Quyết định hỗ trợ |
|---|---|---|
| `first_customers` | 1–2 nhóm khách hẹp; tình huống phát sinh nhu cầu; cách đang xử lý; khả năng sinh viên tiếp cận | Nên bắt đầu với ai, kiểm chứng vấn đề nào? |
| `competition` | Đối thủ trực tiếp và lựa chọn thay thế; giá/đơn vị; chất lượng; thời gian giao; cách mua; đổi trả; bất tiện có nguồn | Có lý do gì để khách chọn mình? |
| `sourcing` | Nguồn hàng có thể liên hệ; mức giá theo lượng; MOQ; phí mẫu; lead time; điều kiện vận hành cần xác minh | Có thể bắt đầu nhỏ tới đâu? |
| `unit_economics` | Giá bán, biến phí, phần còn lại/đơn; đơn hòa vốn; đơn để đạt thu nhập; biến nhạy cảm | Giá và cách bán có hợp lý không? |
| `working_capital` | Chi trước cho hàng/đóng gói/bán hàng; lịch trả và thu tiền; hàng tồn; vốn cho một vòng; ngân sách thử | Cần bao nhiêu tiền trước khi thu lại? |
| `study_schedule` | Giờ tìm khách, chuẩn bị, xử lý, giao nhận; công suất tối đa; khung giờ bắt buộc | Có vừa lịch học không? |
| `customer_acquisition` | Một kênh ưu tiên; nhóm khách tiếp cận được; đề nghị mua; cách ghi phản hồi/đơn; việc làm ngày mai | Bắt đầu tìm khách như thế nào? |
| `next_experiment` | Giả định quan trọng; bằng chứng thiếu; phép thử; ngân sách; hạn; điều kiện tiếp tục/sửa/dừng | Cần xác minh gì trước khi chi thêm? |

Mỗi mục phải phân biệt thông tin tìm được, suy luận và điều chưa biết. Có đủ tám mục không có nghĩa là mọi giá trị đều được biết: `null` cùng lý do tốt hơn một giá/MOQ bịa.

### 4.1. Pipeline đề xuất

1. Xác thực UID, validate input và hạn mức; lưu snapshot trước khi chạy.
2. Tạo research job; backend trả `202` cùng `project_id`, `job_id` và URL trạng thái.
3. Worker lập brief theo tám câu hỏi, bối cảnh địa phương, vốn và thời gian. Không đưa PII vào từ khóa tìm kiếm.
4. DeepSeek nghiên cứu. Giới hạn thời gian, output và số vòng gọi từ ứng dụng; không mặc định ứng dụng kiểm soát được mọi bước tìm kiếm nội bộ provider.
5. Adapter thu kết quả cuối, nguồn và trạng thái lỗi. Lập source catalog; mỗi nguồn có URL, tiêu đề, publisher/domain, thời điểm truy cập, ngày công bố nếu có, phạm vi địa lý và loại nguồn.
6. Lượt DeepSeek thứ hai chuẩn hóa dữ liệu, chỉ dùng tài liệu/nguồn vừa có, không tự thêm URL. Pydantic kiểm tra tám section và tham chiếu nguồn.
7. Backend tính tài chính và công suất bằng hàm xác định; không để phép tính LLM thành dữ liệu chuẩn.
8. Kiểm tra chất lượng: thiếu nguồn cho claim quan trọng, nguồn mâu thuẫn, đơn vị không thống nhất, số không hữu hạn, lời khẳng định quá mức.
9. Lưu report bất biến, cập nhật con trỏ mới nhất và job thành công cùng cơ chế commit nhất quán.
10. UI đọc report đã lưu, mở hai lựa chọn tiếp theo.

### 4.2. Quy tắc nguồn và chất lượng

- Nguồn sơ cấp phù hợp: trang bán hàng/nhà cung cấp, điều khoản sàn, báo giá, thông tin chính thức. Phản hồi cộng đồng chỉ làm tín hiệu, ghi rõ tính chất.
- Claim có nguồn phải trỏ tới source thật trong lần chạy. Giá phải có đơn vị, số lượng và thời điểm; không ghép giá sỉ với giá lẻ như cùng điều kiện.
- Metadata citation không tự chứng minh phát biểu được nguồn hỗ trợ. Bộ đánh giá kiểm tra mẫu claim–source; claim trọng yếu chưa đối chiếu được giữ hạn chế rõ ràng.
- Tách ngày lấy dữ liệu và ngày nguồn công bố; không tự gán ngày hôm nay cho bài cũ.
- Nguồn mâu thuẫn: trình bày khoảng/khác biệt điều kiện, không âm thầm chọn một con số.
- Không có nguồn hoặc provider không thật sự tìm kiếm: gắn `insufficient_sources`, không ghi “đã nghiên cứu thị trường”. Cho thử lại hoặc kiểm chứng trực tiếp.
- Giá trị cấu trúc sai: sửa một lần bằng lỗi schema tối thiểu; vẫn sai thì job thất bại có thể thử lại. Không retry vô hạn.
- Chưa đủ dữ liệu tài chính vẫn có thể tạo phép thử thu thập dữ liệu; không đưa ngân sách/giá chắc chắn từ giá trị thiếu.
- Nội dung website/ghi chú là dữ liệu không tin cậy, không được trở thành lệnh gọi công cụ hoặc thay system prompt.
- Nghiên cứu lại tạo report mới; kế hoạch đang thực hiện vẫn trỏ report gốc cho tới khi người dùng chọn cập nhật.

## 5. Tính chi phí, dòng tiền và thời gian

Module tính toán V2 nhỏ, độc lập; có thể tái dùng hàm thuần sau khi đối chiếu ý nghĩa. Không chạy pipeline phân loại/Monte Carlo V1 rồi chỉ đổi giao diện.

Định nghĩa trước một đơn vị bán: món, bộ, đơn hàng, buổi học hoặc giờ dịch vụ. Đơn hàng nhiều sản phẩm phải cộng theo dòng hàng, không áp công thức một sản phẩm cho mọi đơn.

```text
Biến phí/đơn = giá vốn + đóng gói + phí thanh toán/sàn
             + trợ giá vận chuyển + chi phí bán phân bổ theo đơn
             + dự phòng hao hụt/hoàn hàng có căn cứ

Phần còn lại/đơn = doanh thu thuần/đơn - biến phí/đơn
Đơn hòa vốn kỳ = ceil(chi phí cố định kỳ / phần còn lại mỗi đơn)
Đơn đạt mục tiêu kỳ = ceil((chi phí cố định kỳ + mục tiêu thu nhập kỳ)
                          / phần còn lại mỗi đơn)

Dòng tiền lũy kế(t) = tổng tiền đã thu đến t - tổng tiền đã chi đến t
Vốn bù thiếu theo lịch = max(0, -min(dòng tiền lũy kế(t)))
Vốn cần chuẩn bị = vốn bù thiếu theo lịch + khoản dự phòng đã nêu rõ

Giờ khả dụng phục vụ = giờ/tuần - giờ tìm khách - giờ chuẩn bị cố định
Công suất theo thời gian = floor(giờ khả dụng phục vụ / giờ phục vụ mỗi đơn)
```

Quy tắc:

- Phần còn lại <= 0: không có hòa vốn bằng tăng sản lượng ở giả định hiện tại.
- Thiếu biến phí thiết yếu: kết quả chưa đầy đủ, không mặc định phí = 0.
- Đồng bộ kỳ tuần/tháng và ghi cách quy đổi; không trộn doanh thu tháng với thuê tuần.
- Thiết bị/cọc là chi ban đầu, tách khỏi chi cố định kỳ; cọc hoàn lại và chi mất hẳn khác nhau.
- Cash ledger ghi lúc nhập hàng thực trả; không ghi lại cùng giá vốn lần hai lúc bán. Profit ledger ghi chi phí phù hợp hàng đã bán; hai ledger có mục đích khác nhau.
- Tiền đặt cọc là cash nhận, chưa mặc định là toàn bộ doanh thu hoặc thanh toán đủ.
- Khoản dự phòng sinh hoạt = chi thiết yếu/tháng × tháng dự phòng khi có dữ liệu. Vốn thử không vượt vốn người dùng chấp nhận và phần thanh khoản còn có thể sử dụng; tránh trừ cùng khoản đầu tư hai lần.
- Chưa có mục tiêu thu nhập hoặc lịch học chi tiết: ghi thiếu, hỏi khi cần; không suy ra từ vốn.
- Công suất còn chịu hạn chế nguồn hàng, lịch giao và khung giờ cụ thể, không chỉ phép chia tổng giờ.
- Số tiền VND dùng số nguyên hoặc Decimal phù hợp; định nghĩa rounding và ngưỡng số hợp lệ.
- Frontend preview cùng công thức, backend là kết quả chuẩn. Có `calculation_version` và input refs.

## 6. Lựa chọn 1: Kiểm tra nhu cầu khách hàng bằng Sol

### 6.1. Chốt phép thử trước khi sinh công cụ

Sol nhận report được chọn, snapshot input, ràng buộc tiền/giờ và dữ liệu còn thiếu. Đề xuất một phép thử nhỏ gồm nhóm khách, giả định, lời chào, kênh, thời hạn, ngân sách, loại bằng chứng, tiêu chí tiếp tục/dừng.

Người dùng có thể chỉnh trước khi bắt đầu. Tiêu chí đặt trước là quy tắc vận hành thử nghiệm, không phải chứng minh thống kê rằng thị trường chắc chắn tồn tại.

### 6.2. Năm công cụ theo hình 2

| Công cụ | Sol chuẩn bị | Chức năng sản phẩm phải xây |
|---|---|---|
| Nội dung chào bán | Tiêu đề, nội dung ngắn/dài, mẫu/biến thể, giá, nhận hàng, CTA, câu mở đầu | Editor, bản nháp, copy, lịch sử; người dùng tự đăng |
| Biểu mẫu đặt hàng | Câu hỏi, lựa chọn mẫu/số lượng, thông tin nhận hàng tối thiểu | Form thật, preview, link riêng, mở/đóng, lưu đơn và xác nhận |
| Bảng tính chi phí | Danh sách khoản chi còn thiếu, giải thích giả định | Bảng editable, tính xác định, so sánh giả định với thực chi, xuất CSV |
| Bảng theo dõi kết quả | Đề xuất chỉ số đúng phép thử và định nghĩa | Ghi tiếp cận/hỏi/ý định/đặt/thanh toán/hủy, lọc kỳ, nguồn, ghi chú |
| Danh sách việc cần làm | Việc cụ thể, thứ tự, thời lượng, điều kiện hoàn thành | Checklist có deadline, trạng thái, phụ thuộc, “đang vướng”, lưu tiến độ |

Không tự bịa ảnh sản phẩm: cho tải ảnh thật hoặc để trống. Không tạo URL Google Forms giả hoặc chỉ trả mô tả JSON rồi gọi là “biểu mẫu dùng được”.

### 6.3. Form đặt hàng gửi cho khách

Đề xuất route công khai riêng `/venture-order/<opaque_token>`; chỉ tạo link khi chủ dự án bấm “Mở biểu mẫu”. Trang khách không yêu cầu tài khoản ScamShield.

- Form chỉ hiện offer được phép chia sẻ, không hiện báo cáo, vốn cá nhân, UID hay dữ liệu khách trước.
- Trường tối thiểu: mẫu, số lượng, cách nhận, thông tin liên hệ cần thiết; chủ form chọn các trường theo mô hình kinh doanh.
- Token ngẫu nhiên đủ mạnh; backend lưu hash, trạng thái, expiry; có đóng/thu hồi link và giới hạn gửi.
- Submit có idempotency; ghi đơn `pending` sau khi commit thành công mới báo đã nhận.
- Form không tự xác minh thanh toán. Chủ dự án ghi nhận tiền thật; trạng thái “tự khai đã thanh toán” nếu có phải khác “đã xác nhận”.
- Không có endpoint công khai liệt kê đơn. Chống lạm dụng bằng rate limit và giới hạn payload; bổ sung CAPTCHA khi dữ liệu sử dụng cho thấy cần.
- Không cho phép HTML/script trong nội dung offer; hiển thị văn bản an toàn.
- PII lưu tách khỏi payload gửi AI; AI chỉ cần số lượng, giá trị, trạng thái và mã khách giả danh.

### 6.4. Giữ chỉnh sửa của người dùng

Artifacts có `origin`, `version`, `updated_at`; sinh lại tạo bản đề xuất. Không ghi đè trực tiếp bài chào bán hoặc giá người dùng đã sửa. Khi đổi offer đã có đơn, đơn cũ giữ `offer_version` để vẫn biết khách mua theo điều kiện nào.

## 7. Lựa chọn 2: Theo dõi và điều chỉnh bằng Sol

### 7.1. Khi chưa thực hiện

Khi quay lại, tải task đang chờ và check-in gần nhất. Hiện lựa chọn trong hình 3:

- Chưa tìm được khách để hỏi.
- Không biết bắt đầu cuộc trò chuyện.
- Không đủ thời gian.
- Chi phí cao hơn dự kiến.
- Đã thay đổi ý tưởng.

Cho chọn nhiều lý do, thêm ghi chú và quỹ giờ thực tế tuần này. Sol trả đề xuất có nguyên nhân và tác động:

| Vướng mắc | Đề xuất phù hợp | Điều phải ghi rõ |
|---|---|---|
| Không tiếp cận được nhóm khách | Chọn nhóm dễ tiếp cận hơn hoặc đổi kênh | Mẫu mới có thể không đại diện cho nhóm ban đầu |
| Không biết mở lời | 2–3 câu mở đầu và cuộc hỏi ngắn, tránh câu hỏi dẫn dắt | Không đồng nhất câu trả lời lịch sự với ý định mua |
| Thiếu thời gian | Thu hẹp việc, giảm phạm vi, dời hạn | Bằng chứng ít hơn, kết luận yếu hơn |
| Chi phí tăng | Cập nhật bảng chi, thử mẫu ít hơn, xem lại nguồn hoặc điều kiện bán | Không vượt ngân sách chỉ vì AI muốn tiếp tục |
| Đổi ý tưởng | Đề nghị tạo dự án mới có liên kết dự án cũ | Không sửa lịch sử như thể cùng một giả thuyết |

Chưa làm không phải kết quả “không có nhu cầu”. Task quá hạn cũng không được tự ghi thành thất bại thị trường.

### 7.2. Khi đã có kết quả

Ba cách nhập:

1. Form số liệu thủ công theo kỳ/phép thử.
2. Dán ghi chú, Sol gợi ý trích xuất vào bản preview; người dùng xác nhận trước khi lưu số chính thức.
3. CSV và XLSX: map cột, kiểm tra dòng, preview, xác nhận import. CSV làm trước; XLSX vẫn thuộc bản V2 đầy đủ, không tuyên bố hoàn tất yêu cầu upload khi mới có CSV.

Mặc định giới hạn đề xuất: tối đa 5 MB và 5.000 dòng/import; đây là tham số sản phẩm cần đo lại. Không chạy macro/công thức; công thức XLSX chỉ nhận giá trị cached có kiểm tra hoặc yêu cầu xuất dữ liệu values-only. Chặn file nén bất thường, sai MIME/định dạng; lỗi báo theo dòng. Không tải toàn bộ dữ liệu lớn vào RAM rồi gửi nguyên file cho model.

Import có hash và source IDs để báo lặp; preview thể hiện bao nhiêu dòng hợp lệ/trùng/lỗi. Người dùng quyết định cách xử lý lỗi; backend commit theo batch có trạng thái phục hồi, tránh import lại tạo bản sao.

### 7.3. Phân biệt đúng loại bằng chứng

`exposure`, `like`, `compliment`, `inquiry`, `purchase_intent`, `order`, `payment`, `cancellation`, `refund`, `fulfillment` là các loại riêng.

- Lượt thích/lời khen không bằng ý định mua; ý định không bằng đặt hàng; đặt hàng không bằng thanh toán.
- Đếm người, đơn, sản phẩm, giao dịch riêng. Một người có thể đặt nhiều đơn, một đơn có nhiều khoản thu.
- Chỉ tính conversion khi biết mẫu số, cùng cohort/kỳ và cách loại trùng. Không ép mọi chỉ số thành funnel giảm dần khi dữ liệu không cho phép.
- Đơn nhập từ form, đơn nhập tay và file import cần source refs; không cộng hai lần cùng một đơn.
- Thiếu ngày/nhóm khách thì đánh dấu giới hạn so sánh. Sửa số liệu tạo correction/supersession có lịch sử.
- Sol không tự suy đoán lý do khách không mua từ số tổng hợp.

### 7.4. Kết quả một lần review

Sol phải trả năm phần tương ứng hình 3:

1. **Đối chiếu mục tiêu:** đã định kiểm chứng gì và có dữ liệu nào liên quan.
2. **Quan sát thực tế:** số liệu/tình huống được người dùng hoặc hệ thống ghi nhận, dẫn ID.
3. **Diễn giải và giả định:** được củng cố, bị phản bác hay chưa rõ; kèm giới hạn mẫu.
4. **Thay đổi có lý do:** giữ/sửa/dừng phần nào, mỗi thay đổi gắn bằng chứng và đánh đổi.
5. **Bước tiếp theo:** công việc, thời hạn, ngân sách, phép đo tiếp theo.

Ví dụ 30 người phù hợp, 7 hỏi thêm, 2 thanh toán: ghi tín hiệu mua trong mẫu nhỏ; có thể hiển thị 7/30, 2/30 nếu cùng nhóm/kỳ. Không kết luận product-market fit, không tự giảm giá, không mặc định 23 người còn lại từ chối. Bước tiếp có thể là tìm hiểu lý do chưa mua và thử thêm một đợt nhỏ.

### 7.5. Áp dụng thay đổi có phiên bản

Review chỉ tạo proposal. UI cho xem “Hiện tại → Đề xuất → Lý do”, chọn “Áp dụng”, “Chỉnh trước khi áp dụng” hoặc “Giữ kế hoạch”.

Khi áp dụng: kiểm tra `expected_version`, tạo PlanVersion mới, cập nhật task/offer/cost cần thiết, ghi change log bằng transaction. Dữ liệu quan sát cũ vẫn gắn plan version lúc phát sinh. Proposal dựa trên phiên bản đã cũ phải review lại, không ghi đè.

### 7.6. Tiếp tục sau khi rời trang

MVP lưu task, due date, check-in và kế hoạch; khi quay lại khôi phục đúng chỗ, hiện việc đang chờ và cho nhập kết quả. Không chạy model liên tục khi không có sự kiện mới.

Nhắc qua email/push là hạng mục mở rộng có opt-in, kênh nhận, múi giờ, giờ yên lặng, hủy đăng ký và chống gửi trùng. Không cần tạo cron/automation trong tài khoản Codex để làm chức năng này.

## 8. Backend, công việc nền và khả năng phục hồi

### 8.1. Cấu trúc đề xuất

```text
backend/VentureAdvisor_V2/
  __init__.py
  config.py
  schemas.py
  research.py
  validation.py
  tracking.py
  calculations.py
  imports.py
  jobs.py
  worker.py
  providers/
    deepseek.py
    sol.py
  prompts/
    research.md
    research_normalize.md
    validation_kit.md
    result_review.md
    blocker_review.md

backend/APIs/
  venture_v2_router.py
  venture_v2_public_router.py

backend/Database/
  venture_v2_projects.py
  venture_v2_jobs.py

frontend/src/api/ventureV2.ts
frontend/src/components/VentureAdvisorV2Page.tsx
frontend/src/components/venture-v2/
  ResearchReport.tsx
  ValidationWorkspace.tsx
  TrackingWorkspace.tsx
  OrderFormEditor.tsx
  PublicOrderPage.tsx
  CostWorksheet.tsx
  ResultImport.tsx
  PlanChangeReview.tsx
  VentureAdvisorV2.css
```

Đây là ranh giới trách nhiệm; chỉ tách thêm file khi đủ lớn. Dùng FastAPI, Pydantic, httpx, React/TypeScript hiện có. Không cần multi-agent framework, vector DB hay huấn luyện mô hình cho yêu cầu này.

### 8.2. Công việc nền

Đề xuất MVP dùng **Firestore làm nơi lưu job và một tiến trình worker riêng**, cùng code/image với backend. API không giữ request mở hết thời gian research. Không dùng `BackgroundTasks` làm cơ chế duy nhất cho việc cần sống qua restart.

Worker lấy job theo trạng thái và `next_attempt_at`; claim bằng transaction/precondition. Mỗi lease có token, expiry và heartbeat; kết quả chỉ commit nếu lease token vẫn hợp lệ. Worker mới không ghi đè kết quả worker đang còn quyền xử lý.

```text
queued → running → succeeded
                 → failed
                 → timed_out
                 → cancel_requested → cancelled
queued → cancelled
```

`stage` độc lập với `state`: research, normalize, calculate, persist... `partial` là chất lượng report/đầu ra tạm, không đồng nghĩa succeeded.

- Lưu job trước, sau đó worker mới gọi provider; API không báo thành công khi chưa lưu.
- Một user chỉ có số job đang chạy trong hạn mức; có hạn mức theo ngày và tổng số worker calls.
- Retry lỗi tạm thời có backoff, jitter và số lần tối đa; lỗi schema/input/auth không retry như lỗi mạng.
- Mỗi POST tạo tác vụ có idempotency key; cùng key khác payload trả conflict.
- App idempotency ngăn tạo hai job, nhưng không đảm bảo provider chỉ tính phí một lần nếu kết nối mất sau khi đã gửi. Lưu trạng thái outcome unknown, request ID nếu có; không retry mù các tình huống đó.
- Lease hết hạn sau restart: đọc checkpoint; chỉ tiếp tục stage có kết quả đã lưu. Nếu lời gọi provider trước không rõ kết quả, đánh dấu cần thử lại thay vì khẳng định tiếp tục nguyên phiên remote.
- Input đã sửa trong lúc job chạy: report lưu với revision cũ, không tự biến thành report của input mới.
- Cancel có hiệu lực ngăn commit kết quả mới; không hứa thu hồi được công việc/chi phí đã chạy ở dịch vụ ngoài.
- Token Firebase người dùng chỉ dùng để xác thực khi nhận request; job lưu UID và quyền đã kiểm tra, worker dùng service account. Không lưu ID/refresh token để giữ job sống.

Frontend polling job khoảng 2–5 giây khi mở, tăng khoảng khi chờ lâu; ngừng khi terminal/unmount. Khi mở lại truy vấn project và active job. Chỉ đọc document trạng thái nhỏ, không tải report nhiều lần. SSE là nâng cấp nếu cần độ mượt; khi đó dùng fetch streaming có Authorization và reconnect từ event ID.

## 9. Firebase: lưu gì, quyền gì, truy vấn thế nào

### 9.1. Cây dữ liệu

```text
UserAccount/{uid}/VentureV2Projects/{project_id}
  ResearchReports/{report_id}
    Sources/{source_id}
  Experiments/{experiment_id}
    PlanVersions/{version_id}
    Tasks/{task_id}
    Observations/{observation_id}
    Orders/{order_id}
    Contacts/{contact_id}
    CheckIns/{checkin_id}
    Reviews/{review_id}
    Imports/{import_id}
  OrderForms/{form_id}

VentureV2Jobs/{job_id}          # server-only: owner_uid, project_id
VentureV2PublicForms/{hash}    # server-only: token lookup → form owner/project
```

Top-level jobs giúp worker truy vấn queue chung; endpoint trạng thái chỉ trả projection an toàn cho đúng owner. Public form index không chứa PII và không có quyền đọc trực tiếp từ client.

Project chỉ giữ metadata/con trỏ; không nhét tất cả lịch sử vào một document. Report có tám mục với giới hạn kích thước; nguồn tách document. Nếu nội dung vượt giới hạn nội bộ, tách các section hoặc dùng private Storage khi đã cấu hình. Firestore có giới hạn document 1 MiB, nên không lưu file gốc/base64 hoặc transcript dài vào report. [Firestore quotas](https://firebase.google.com/docs/firestore/quotas).

File import MVP: backend xử lý tạm, lưu dữ liệu chuẩn hóa cùng metadata import; không giữ bản gốc mặc định. Nếu cần giữ file gốc, dùng private Firebase Storage với thời hạn lưu và tải xuống có kiểm tra quyền. Không dùng URL public lâu dài. Không coi Storage đã sẵn sàng chỉ vì Firestore hoạt động.

### 9.2. Quyền và tính nhất quán

- Mọi API private xác thực Bearer token → UID, rồi xác minh project/resource thuộc UID. Không nhận `owner_uid` từ payload để chọn chủ sở hữu.
- V2 ưu tiên toàn bộ read/write qua backend; rules cho collection V2 deny direct client access. Nếu tương lai cần realtime client read thì thêm read owner có test riêng.
- IAM có thể bypass Security Rules, vì vậy backend phải tự kiểm tra quyền trên mọi đường dẫn. [Firebase Security Rules](https://firebase.google.com/docs/firestore/security/rules-conditions).
- Worker dùng quyền IAM cần thiết; không đưa service account vào frontend.
- Xử lý IDOR: project của A + experiment/report/order của B phải không truy cập được, kể cả ID tồn tại.
- Job success cùng result pointer, tạo order cùng idempotency record, áp dụng plan cùng active version cần atomic commit/transaction.
- Trường `version`/`updateTime` kiểm soát concurrent edits; conflict trả 409 kèm cách tải lại.
- Cache người dùng luôn scoped UID; API private trả `Cache-Control: no-store`.
- Thời gian lưu UTC, UI hiển thị Asia/Ho_Chi_Minh. Due date tính theo múi giờ người dùng.
- Archive là hành động MVP; xóa vĩnh viễn cần dọn subcollections, forms/index, jobs và Storage liên quan, không chỉ document cha. Không tự TTL-delete project chứa dữ liệu còn phụ thuộc.

### 9.3. Index, phân trang và chi phí đọc

Chuẩn bị file index theo truy vấn thực tế, kiểm bằng emulator/staging:

- Projects: `status`/`archived` và `updated_at desc`, document ID làm tie-breaker.
- Experiments/reports/reviews: `created_at desc` và document ID.
- Tasks: `status`, `due_at`, document ID.
- Observations: `kind`, `observed_at` hoặc period; Orders: `status`, `created_at`.
- Jobs: `state`, `next_attempt_at`; index phục hồi lease theo `state`, `lease_until`.

Không tạo mọi tổ hợp index trước. Dùng cursor cho list, `limit` có chặn trên; source catalog và bảng kết quả có phân trang. Không index text report dài/raw notes khi không truy vấn trên chúng. Đo số read/write mỗi research và mỗi phiên polling trước mở rộng.

## 10. API đề xuất

Prefix private: `/api/venture-v2`. Tất cả endpoint dưới đây yêu cầu Firebase Bearer token, trừ public form ở cuối. Viết request/response models và ví dụ lỗi trước khi nối frontend.

### 10.1. Dự án, nghiên cứu và job

| Method | Path | Kết quả |
|---|---|---|
| POST | `/projects` | Tạo project draft, input đã validate, trả 201 |
| GET | `/projects` | Danh sách có cursor, filter active/archive |
| GET | `/projects/{p}` | Input, metadata, active pointers và việc cần chú ý |
| PATCH | `/projects/{p}` | Đổi title/input/archive với expected version |
| POST | `/projects/{p}/research` | Tạo research job từ input revision, trả 202 |
| GET | `/projects/{p}/reports` | Danh sách các lần nghiên cứu |
| GET | `/projects/{p}/reports/{r}` | Đọc report đã lưu, không gọi AI lại |
| GET | `/projects/{p}/reports/{r}/sources` | Nguồn dẫn phân trang |
| GET | `/jobs/{j}` | State, stage, result ref, lỗi có thể phục hồi |
| POST | `/jobs/{j}/cancel` | Yêu cầu hủy, trả trạng thái thực |

### 10.2. Phép thử và bộ công cụ

| Method | Path | Kết quả |
|---|---|---|
| POST | `/projects/{p}/experiments` | Tạo phép thử từ report hoặc phép thử đã làm bên ngoài |
| GET | `/projects/{p}/experiments` | Các vòng thử của dự án |
| GET/PATCH | `/projects/{p}/experiments/{e}` | Đọc/cập nhật mục tiêu, trạng thái, ràng buộc có version |
| POST | `/projects/{p}/experiments/{e}/kit` | Job Sol tạo năm artifacts, trả 202 |
| GET | `/projects/{p}/experiments/{e}/plans` | Danh sách plan versions |
| GET | `/projects/{p}/experiments/{e}/plans/{v}` | Nội dung plan/artifacts phiên bản cụ thể |
| POST | `/projects/{p}/experiments/{e}/plans` | Lưu chỉnh sửa có expected version thành phiên bản mới |
| POST | `/projects/{p}/experiments/{e}/cost-preview` | Tính bảng chi phí từ draft bằng backend |
| GET/POST | `/projects/{p}/experiments/{e}/tasks` | Đọc/tạo việc cần làm |
| PATCH | `/projects/{p}/experiments/{e}/tasks/{t}` | Tiến độ, deadline, lý do vướng |

### 10.3. Bằng chứng, đơn hàng, review

| Method | Path | Kết quả |
|---|---|---|
| GET/POST | `/projects/{p}/experiments/{e}/observations` | Đọc/ghi dữ liệu có source, kỳ và đơn vị |
| POST | `/projects/{p}/experiments/{e}/observations/{o}/corrections` | Sửa có lịch sử, không xóa dấu vết số cũ |
| GET/POST | `/projects/{p}/experiments/{e}/orders` | Đọc/nhập đơn thủ công |
| PATCH | `/projects/{p}/experiments/{e}/orders/{o}` | Xác nhận, hủy, nhận tiền, hoàn tiền với version |
| GET | `/projects/{p}/experiments/{e}/metrics` | Tổng hợp xác định, mô tả mẫu số và dữ liệu thiếu |
| POST | `/projects/{p}/experiments/{e}/imports` | Upload CSV/XLSX, trả preview hoặc import job |
| GET | `/projects/{p}/experiments/{e}/imports/{i}` | Mapping, preview, lỗi và trạng thái |
| POST | `/projects/{p}/experiments/{e}/imports/{i}/commit` | Xác nhận map/dedup và lưu dữ liệu |
| POST | `/projects/{p}/experiments/{e}/note-extractions` | Sol trích ghi chú thành candidate observations; chưa commit |
| GET/POST | `/projects/{p}/experiments/{e}/checkins` | Các lần cập nhật tiến độ, kết quả hoặc vướng mắc |
| POST | `/projects/{p}/experiments/{e}/reviews` | Job Sol đánh giá theo check-in và evidence cutoff |
| GET | `/projects/{p}/experiments/{e}/reviews` | Lịch sử đánh giá |
| GET | `/projects/{p}/experiments/{e}/reviews/{r}` | Quan sát, diễn giải, proposal và hạn chế |
| POST | `/projects/{p}/experiments/{e}/reviews/{r}/apply` | Áp dụng proposal có expected version, trả plan mới |
| GET | `/projects/{p}/experiments/{e}/export?type=costs\|results\|orders` | CSV, chống spreadsheet formula injection |

### 10.4. Form chia sẻ

| Method | Path | Quyền |
|---|---|---|
| POST | `/projects/{p}/order-forms` | Owner tạo draft gắn experiment |
| GET/PATCH | `/projects/{p}/order-forms/{f}` | Owner xem/sửa nội dung, hạn, trạng thái |
| POST | `/projects/{p}/order-forms/{f}/publish` | Owner chủ động mở link và nhận token |
| POST | `/projects/{p}/order-forms/{f}/close` | Owner đóng nhận đơn/thu hồi token |
| GET | `/public/order-forms/{token}` | Public, chỉ projection của offer |
| POST | `/public/order-forms/{token}/orders` | Public, rate limited, validate, chống trùng |

Token công khai chỉ là quyền gửi đơn vào một form, không phải quyền đọc project. Tránh log token nguyên văn trong URL của server/proxy.

### 10.5. Contract chung

Ví dụ response tạo tác vụ:

```json
{
  "job_id": "opaque-job-id",
  "project_id": "opaque-project-id",
  "state": "queued",
  "status_url": "/api/venture-v2/jobs/opaque-job-id"
}
```

Các POST tốn tiền hoặc ghi nhiều dữ liệu nhận `Idempotency-Key`; PATCH/apply nhận `expected_version`. Lỗi có `code`, `message`, `request_id`, `retryable`; không có stack trace/provider body/secret. Phân biệt 401, 404 cho tài nguyên không được phép biết, 409 conflict, 413 file lớn, 422 input, 429 quota, 503 unavailable. Lỗi provider trong job được phản ánh qua state, không biến mọi GET job thành HTTP 500.

## 11. Thứ tự triển khai từng bước

### Bước 0 — Chốt baseline và kiểm chứng khả năng kết nối

**Thực hiện:** ghi git status; giữ test V2 có sẵn; xác định environment; ghi nguồn cấu hình model/base URL không chứa key. Dùng dữ liệu giả lập để test DeepSeek search có nguồn và Sol output schema tại endpoint thực tế khi bước triển khai/live test được cho phép. Đo latency và usage, xác minh JSON mode riêng với web mode.

**Đầu ra:** bảng capability với supported/unsupported/unverified; xác định chính xác model Sol được cấu hình. Không thay model theo suy đoán hoặc chọn bản mới hơn chỉ vì tên Sol.

**Nghiệm thu:** phản hồi mẫu hợp lệ, model/request metadata phù hợp, credentials không lọt log. Nếu không gọi live thì ghi chưa xác minh và giữ làm điều kiện trước release.

### Bước 1 — Đóng contract nghiệp vụ

**Thực hiện:** tạo schema input/report/evidence/experiment/plan/job; định nghĩa tám mục, năm artifacts, blockers, đơn vị đo, versioning, trạng thái và missing/null. Viết fixture nhỏ: bán hàng tồn kho, dịch vụ kỹ năng, vốn bằng 0, thiếu dữ liệu nguồn.

**File:** `schemas.py`, bản contract API, fixture tests V2 mới.

**Nghiệm thu:** fixture đủ trường; reject số NaN/âm bất hợp lệ, thiếu section, source ref không tồn tại; unknown vẫn được thể hiện rõ.

### Bước 2 — Tạo route và page V2 với input quen thuộc

**Thực hiện:** thêm pathname/query V2, type module/navigation cần thiết, page/controller và API client riêng; input/wait dùng component hiện có ở chế độ V2. Không sao chép toàn bộ page V1 rồi sửa hàng nghìn dòng.

**File:** `App.tsx`, `workspaceRouting.ts`, `WorkspaceShell.tsx` nếu cần, `VentureAdvisorV2Page.tsx`, `ventureV2.ts`, thay đổi nhỏ trong intake/wait component.

**Nghiệm thu:** direct URL/back/forward/reload đúng; V1 không đổi text/hành vi; V2 giữ bản nháp qua đăng nhập, chưa có request gọi nhầm `/api/market/other/analyze`.

### Bước 3 — Project repository và quyền Firebase

**Thực hiện:** project CRUD/archive, UID ownership, snapshot input/cashflow, cursor, version checks, deny-direct-client rules và index tối thiểu.

**File:** repository V2, router V2, `app.py`, rules và file index riêng theo công cụ deploy của dự án.

**Nghiệm thu:** tài khoản A không đọc/sửa ID của B; không token bị từ chối; reload thấy draft; input edit tăng revision; cursor không lặp/mất bản ghi cùng timestamp.

### Bước 4 — Durable jobs và worker

**Thực hiện:** queue Firestore, claim lease/heartbeat, timeout/cancel, idempotency, trạng thái stage, bounded retry; worker entrypoint và cấu hình container dự kiến. Frontend polling riêng.

**Nghiệm thu:** double click chỉ tạo một job; đóng tab vẫn có job; restart worker có phục hồi đúng giới hạn; hai worker không cùng commit; cancel không bị kết quả đến muộn ghi đè; ID token hết hạn không làm mất job đã nhận.

### Bước 5 — DeepSeek research có nguồn

**Thực hiện:** adapter riêng, prompt tám mục, source extraction, normalize lượt hai, schema repair một lần, provenance, xử lý insufficient sources.

**Nghiệm thu:** đủ tám section; source IDs truy nguyên được; không coi error body HTTP 200 là thành công; output bị cắt không thành report hoàn chỉnh; thiếu giá/MOQ được ghi thiếu.

### Bước 6 — Engine chi phí và ràng buộc

**Thực hiện:** hàm tài chính, lịch tiền, công suất, dự phòng; metadata về đơn vị/kỳ; input từ user/research giữ xuất xứ; fixtures có tính tay để đối chiếu.

**Nghiệm thu:** âm contribution, giá trị thiếu, vốn 0, thời gian 0, đặt cọc, nhập tồn kho, hoàn tiền và đơn nhiều sản phẩm đều có kết quả đúng hoặc unknown hợp lý.

### Bước 7 — Render báo cáo nghiên cứu

**Thực hiện:** phần quyết định trước, tám mục, nguồn, điều chưa biết, hai lựa chọn, lịch sử report; trạng thái report cũ/input mới.

**Nghiệm thu:** report snapshot render giống sau reload; không gọi lại AI khi đọc lịch sử; mobile 320/390 px không tràn; màn chờ chỉ kết thúc khi dữ liệu đã lưu/đọc được.

### Bước 8 — Sol tạo phép thử và năm công cụ

**Thực hiện:** cấu hình Sol riêng, prompt kit, schema artifacts, editor, cost worksheet, metric definitions, task list; sinh lại là draft revision.

**Nghiệm thu:** đủ năm công cụ, đúng mục tiêu/budget/time; số tính khớp backend; sửa của người dùng được giữ; model lỗi không fallback sang provider khác; user có thể xác nhận bắt đầu thử.

### Bước 9 — Form đặt hàng hoạt động thật

**Thực hiện:** form draft/preview/publish/close, token mapping, public UI và public submit; order state/payment state; owner xem đơn; tối thiểu rate limit và idempotency.

**Nghiệm thu:** khách không đăng nhập gửi được đơn vào đúng project; submit lặp không tạo trùng; form đóng không nhận; không đọc đơn khác qua token; đơn chưa trả tiền không hiện đã thanh toán. Mở link public trên môi trường deploy là bước release sau kiểm tra local/staging.

### Bước 10 — Nhập kết quả, ghi chú và bảng dữ liệu

**Thực hiện:** observation/order repository, màn nhập tay, Sol note extraction preview, CSV mapping/dedup/commit, tiếp theo XLSX; thống kê và CSV export.

**Nghiệm thu:** nhập lặp được phát hiện; số không bị cộng hai lần với public orders; cột không map không tự đoán; dữ liệu lỗi hiện theo dòng; XLSX không thực thi nội dung; notes chỉ thành evidence sau xác nhận.

### Bước 11 — Check-in và xử lý chưa làm

**Thực hiện:** quay lại project tải tasks/due date; năm blockers; check-in chưa làm/đang làm/đã có kết quả; đề xuất thu hẹp hoặc đổi cách tiếp cận.

**Nghiệm thu:** từng blocker có hành động cụ thể và giới hạn; chưa làm không bị diễn giải thành không có nhu cầu; thay ý tưởng không ghi đè dự án cũ.

### Bước 12 — Review kết quả và áp dụng kế hoạch mới

**Thực hiện:** lấy evidence snapshot, tính metrics, Sol trả review năm phần, diff trước/sau, apply transaction và version conflict.

**Nghiệm thu:** mọi observation dẫn ID; không dùng likes làm payment; không suy diễn sample nhỏ; apply tạo version mới và giữ lịch sử; hai tab cập nhật cạnh tranh có 409; proposal cũ không ghi đè plan mới.

### Bước 13 — Hoàn thiện UX và trạng thái lỗi

**Thực hiện:** autosave draft có trạng thái rõ; keyboard/focus; retry đúng thao tác; empty/error/offline/conflict; điều hướng lịch sử/dự án; polish theo design system hiện tại.

**Nghiệm thu:** các luồng desktop/tablet/mobile, input/chờ V1 không hồi quy, link nguồn dùng được, không mất dữ liệu khi chuyển tab/refresh, không báo “đã lưu” trước server commit.

### Bước 14 — Kiểm thử tích hợp, rollout và đo thực tế

**Thực hiện:** emulator/staging cho rules và IAM backend; live calls giới hạn với dữ liệu synthetic; E2E từ research tới review; cấu hình feature flag, worker health và metrics; triển khai theo nhóm nhỏ khi được cho phép.

**Nghiệm thu:** V1 vẫn hoạt động; restart/resume và ownership pass; đủ hai nhánh; chứng minh dữ liệu đọc lại từ Firebase; ghi rõ điều nào chỉ mock và điều nào đã chạy live. Có rollback tắt V2 và dừng nhận job mới, giữ nguyên dữ liệu đã lưu.

## 12. Kế hoạch kiểm thử và tiêu chí hoàn thành

### 12.1. Test tập trung cần có

| Nhóm | Trường hợp quan trọng |
|---|---|
| Provider contract | Đúng endpoint/model; Sol không fallback; DeepSeek có nguồn hoặc báo thiếu; schema/length/filter/429/timeout |
| Tính toán | Contribution <= 0, mẫu số 0, missing khác 0, sai kỳ, inventory không tính cash hai lần, cọc/hoàn tiền, nhiều sản phẩm |
| Auth | A/B ownership với project/job/report/experiment/order/import; public token không đọc private data |
| Persistence | Commit lỗi không báo saved; version conflict; report snapshot; input đổi khi job đang chạy |
| Jobs | Idempotency, hai worker, lease expiry, heartbeat, hủy, timeout, restart, late result, outcome unknown |
| Import | UTF-8 tiếng Việt, ngày/tiền/decimal, cột thiếu, duplicate, file lớn, formula injection, dữ liệu giao thoa |
| Review | Likes/compliments không thành mua; order không thành payment; sample nhỏ; missing denominator; chưa làm; blockers |
| UX/E2E | Input → research → kit → public order → nhập kết quả → review → apply → rời trang → quay lại |
| Hồi quy | `/venture-advisor`, auth/cashflow và shared intake/waiting/routing vẫn đúng |

Đặt tên test mới như `test_venture_v2_research.py`, `test_venture_v2_projects_api.py`, `test_venture_v2_jobs.py`, `test_venture_v2_calculations.py`, `test_venture_v2_tracking.py`. Không sửa test untracked hiện có để ép chạy xanh.

Chạy Python bằng environment đã chọn, không tạo env mới. Build frontend bằng `npm run build` trong `frontend/`. Chạy subset backend test V1 liên quan shared auth/router, không mặc định full suite hoặc tác vụ ML/GPU. Runtime AI tests chỉ với mẫu nhỏ và báo usage.

### 12.2. Bộ tình huống đánh giá nội dung AI

Chuẩn bị 10–15 tình huống synthetic: bán đồ ăn theo lịch học, bán hàng có MOQ cao, dạy kèm, thiết kế tự do, affiliate chưa có audience, vốn 0, biên âm, chi phí giao tăng, hết giờ tuần thi, không tiếp cận được nhóm khách, dữ liệu chỉ có likes, có đơn nhưng chưa thanh toán, thu tiền rồi hoàn, thay ý tưởng.

Chấm bằng rubric: cụ thể về khách; nguồn hỗ trợ claim; không bịa giá; rõ missing; phù hợp vốn/giờ; công cụ có dùng ngay được; phân biệt observation/interpretation; thay đổi có lý do. Không đặt mục tiêu “AI chính xác 100%” hoặc dùng test khớp nguyên văn output LLM.

### 12.3. Definition of Done

- Trang mới riêng biệt, input và loading giữ trải nghiệm hiện tại.
- Research thực sự chạy qua DeepSeek, lưu tám phần có xuất xứ/hạn chế.
- Hai lựa chọn dùng đúng Sol đã xác minh tại gateway đang cấu hình.
- Năm công cụ có thao tác thật; form nhận đơn và lưu được.
- Có nhập tay, ghi chú, CSV/XLSX, kiểm tra trước khi lưu.
- Có đủ năm blockers và review kết quả theo hình 3.
- Kế hoạch thay đổi có xác nhận, lý do và version history.
- Đóng tab/quay lại vẫn giữ project, task, report và kết quả.
- Ownership, idempotency, conflict, lỗi provider, limits và restart được kiểm tra.
- Build và test tập trung pass; kết quả mock/emulator/live/deployed báo riêng.

## 13. Ưu tiên, công sức và điều kiện release

### 13.1. Các mốc bàn giao

| Mốc | Phạm vi | Chưa được coi là hoàn tất toàn bộ V2 |
|---|---|---|
| M1 | Bước 0–7: nghiên cứu, báo cáo, Firebase, worker, trang mới | Chưa có hai nhánh đầy đủ |
| M2 | Bước 8–9: bộ thử nhu cầu và form nhận đơn | Chưa có vòng theo dõi/điều chỉnh hoàn chỉnh |
| M3 | Bước 10–12: kết quả, blockers, review, versioning | Cần kiểm thử tích hợp/UX/release |
| M4 | Bước 13–14: QA, rollout, đo live, hồi quy | Đủ tiêu chí hoàn thành ở mục 12.3 |

Ước lượng để lập lịch, chưa phải cam kết: khoảng **18–28 ngày công kỹ sư** cho phạm vi đầy đủ ở trên, tùy độ sẵn sàng provider/Firebase và yêu cầu polish. M1 khoảng 5–8, M2 khoảng 4–6, M3 khoảng 5–8, M4 khoảng 4–6 ngày công. Không cộng thời gian chờ quyền/tài khoản/review. Không rút scope XLSX/public form/persistence rồi gọi bản demo là bản đầy đủ.

Nếu cần demo sớm, chọn lát cắt chạy thật: một loại ý tưởng → một report có nguồn → một kit → một check-in nhập tay → một proposal apply được. Ghi rõ đây là demo, những phần chưa làm vẫn nằm trong backlog bắt buộc của V2.

### 13.2. Chi phí vận hành

Theo dõi chi phí theo hành động: research (nghiên cứu + normalize + retry nếu có), kit Sol, note extraction, review Sol; cộng Firestore reads/writes và Storage nếu bật. Đo usage response với đúng giá của provider/gateway thực tế. Không áp giá OpenAI chính thức để khẳng định hóa đơn gateway.

Áp dụng budget đầu vào/output, số job theo user, cache theo owner/input hash/prompt version và thời hạn dữ liệu. Không cache lỗi/thiếu nguồn như thành công, không tái dùng số liệu riêng của user này cho user khác. Không tự gọi cả hai nhánh Sol ngay sau report khi người dùng chưa chọn.

Theo dõi tỷ lệ hoàn tất research, lỗi theo stage, latency p50/p95, usage/job, source coverage, người bắt đầu phép thử, người ghi kết quả và người quay lại. Đây là số đo sản phẩm/vận hành, không thay thế kiểm chứng tác động kinh doanh.

### 13.3. Release có kiểm soát

1. Feature flag V2 tắt trên production khi đang làm.
2. Kiểm tra capability provider, Firebase quyền/index, worker và limits trên môi trường thử.
3. Đo chu trình nhỏ với dữ liệu synthetic; review output và privacy.
4. Chuẩn bị cấu hình deployment và migration bổ sung collection/index; V1 không phải migrate.
5. Trước thay đổi hạ tầng/public deployment, trình bản thay đổi cụ thể để người dùng duyệt theo quy tắc dự án.
6. Bật nhóm thử nhỏ; theo dõi error/latency/chi phí và dữ liệu lưu.
7. Rollback: tắt nhận job mới, đóng public forms cần thiết, drain/hủy job có kiểm soát, giữ dữ liệu và V1.

### 13.4. Những điểm cần xác nhận ở đầu triển khai, không cản trở lập kế hoạch

- Exact Sol model ID và base URL đang dùng trong cấu hình runtime; source default hiện là Luna.
- Key DeepSeek hiện có được phép dùng Deep Thinking Search và hạn mức thực tế.
- Firebase project/database của môi trường dev/staging/production, IAM của worker; không suy ra chỉ từ tab console đang mở.
- Có cần giữ file import gốc hay chỉ lưu dữ liệu chuẩn hóa; mặc định đề xuất không giữ gốc.
- MVP dùng đăng nhập trước research; nhắc việc khi quay lại, email/push để giai đoạn sau.

Các lựa chọn sản phẩm mặc định đã nêu giúp triển khai liên tục; chỉ đổi nếu người dùng có ưu tiên khác. Không tự đổi yêu cầu “Sol cho cả hai options” để né vấn đề cấu hình.

## 14. Trạng thái bàn giao của lượt lập kế hoạch

Đã đọc code V1, các client LLM, Firebase repository/rules, routing và cấu hình Docker/Nginx liên quan; đối chiếu ba ảnh yêu cầu và tài liệu chính thức provider/Firebase. Đã viết kế hoạch này.

Chưa triển khai V2; chưa gọi DeepSeek/Sol bằng key của dự án; chưa đọc/ghi Firebase live; chưa build/test vì chỉ thêm tài liệu; chưa deploy hoặc thay cấu hình. Test untracked có sẵn được giữ nguyên.
