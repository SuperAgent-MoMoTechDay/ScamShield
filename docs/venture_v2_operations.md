# Venture Advisor V2 — vận hành và bằng chứng kiểm tra

Ngày 03/12/2026. Đây là bản triển khai local để review, chưa phát hành. Kế hoạch gốc `venture_advisor_v2_implementation_plan.md` và test untracked có sẵn được giữ nguyên.

## Phạm vi có mã chạy

- Route riêng `/venture-advisor-v2`, public `/venture-order/<token>`, API `/api/venture-v2`. V1 giữ endpoint và contract cũ.
- Wizard chung có `mode="v2"`; bản nhập giữ trên thiết bị khi đăng nhập, cập nhật đầu vào có revision và autosave tuần tự vào server. Waiting panel nhận stage server, đóng màn chờ không hủy job.
- Firebase REST/IAM repository: UID ownership, cursor có document-ID tie-breaker, atomic commit và updateTime precondition. Rules V2 từ chối client trực tiếp; worker dùng IAM, không lưu ID token trong job.
- Job Firestore được xử lý nền ngay trong backend hiện có: lease/token/heartbeat, backoff hữu hạn, quota user/ngày, cancellation, phục hồi checkpoint. Lời gọi provider mất kết nối sau gửi là outcome unknown, không tự gọi lại.
- DeepSeek Deep Thinking Search, giữ catalog/citation metadata, chuẩn hóa JSON ở lượt riêng, sửa schema tối đa một lần. Claim dẫn source ID thật trong catalog. Giá/MOQ thiếu là unknown. Chi phí chỉ nhận nguồn hợp lệ hoặc số đầu vào người dùng thực sự cung cấp; lịch tiền không tự bịa.
- Engine xác định cho biên, hòa vốn, mục tiêu thu nhập, lịch tiền và công suất; không chạy Monte Carlo V1. Biến phí thiếu khác 0; thiết bị/cọc nhập vào lịch tiền thực trả, không tính lại giá vốn tồn kho khi bán.
- Sol tạo năm công cụ thành bản đề xuất được lưu; người dùng nạp/chỉnh rồi lưu PlanVersion và bắt đầu thử. Có bài chào bán, form nhiều mẫu, worksheet, chỉ số và task deadlines/status. Mỗi lần lưu tạo lịch sử, giữ trạng thái task cùng tên đã hoàn thành.
- Form draft/edit/preview/publish/close; token ngẫu nhiên 256 bit chỉ lưu hash; public projection không lộ project/UID/contact cũ. Gửi đơn idempotent, rate limit được lưu Firestore, total tính từ giá offer server. Đơn pending/unpaid; chủ dự án xác nhận tiền nhận/hoàn riêng. Contacts tách khỏi dữ liệu AI. Nginx và uvicorn che token trong access log.
- Nhập tay, sửa có supersession, ghi chú Sol thành preview rồi xác nhận; CSV/XLSX map rõ cột, kiểm tra theo dòng, dedup cùng measurement qua manual/notes/import. Số khác cho nguồn đã có là conflict, cần sửa có lịch sử. Import <=5 MB/5.000 dòng, không thực thi công thức/macro, chia staging/commit thành chunk, có checkpoint; xóa staging khi commit xong, không giữ file gốc.
- Theo dõi/check-in đủ năm blockers. Review giữ evidence cutoff, tham chiếu ID, tách quan sát/diễn giải/giới hạn; chưa làm là not_tested. Áp dụng/giữ kế hoạch được lưu; apply kiểm tra version, tiền và quỹ giờ thực tế. Thay ý tưởng tạo dự án mới có source_project_id được kiểm quyền và link về dự án gốc, không ghi đè kế hoạch cũ. Dữ liệu đơn và observations trình bày riêng; chưa có semantics người độc nhất thì không tự tính conversion.

## Cấu hình được duyệt

Prompt nghiệp vụ được đọc từ `backend/VentureAdvisor_V2/prompts/`: `research.md`, `research_normalize.md`, `sol_base.md`, `validation_kit.md`, `notes_extract.md`, `result_review.md` và `blocker_review.md`. Review ghép phần đánh giá kết quả với quy tắc xử lý vướng mắc; schema JSON vẫn được bổ sung từ Pydantic trong adapter chung. Các tệp này là nguồn prompt thực sự được provider/worker sử dụng. Bản nội dung hiện tại là `v2.2`; phát hiện code, cách sửa, tiêu chí và giới hạn kiểm chứng được ghi trong `venture_v2_prompt_review.md`.

V2 là một module trong ứng dụng, không có cờ bật/tắt và không yêu cầu biến môi trường riêng. Dùng cấu hình đã có của dự án:

- `OPENAI_API_KEY`: Sol, endpoint dùng chung với OCR, model giữ đúng `gpt-6.2-sol` người dùng chọn. Không đổi model OCR/chatbot.
- `LLM_API_KEY`: DeepSeek, dùng endpoint và model chung hiện có.
- Firebase dùng account/IAM và project hiện có qua repository chung.

Các giới hạn kỹ thuật nằm trong `config.py`: timeout 600 giây, tối đa 2 job đang hoạt động và 20 job/ngày mỗi user, output tối đa 10.000 token. Không cần khai thêm vào `.env`. Sol dùng `max_completion_tokens`; DeepSeek dùng `max_tokens`. Tính năng JSON ở gateway vẫn cần chứng minh bằng live check.

Backend cần các thư viện hiện có, bổ sung `openpyxl>=3.1,<4` trong requirements để Docker mới có XLSX. DL_Env hiện đã có openpyxl; không cài package hoặc tạo môi trường trong lượt này.

## Khởi chạy cùng dự án

Khởi động backend hoặc Docker bằng cách hiện tại của dự án. FastAPI lifespan tự khởi động bộ xử lý job V2 và hủy tác vụ nền khi backend dừng. Không chạy lệnh worker, container hoặc Compose bổ sung. File Compose riêng đã được loại bỏ; Dockerfile, entrypoint, Compose và lệnh deploy hiện tại không cần đổi.

Khi API nhận job, nó đánh thức bộ xử lý ngay. Khi không có job, bộ xử lý chờ, kiểm tra định kỳ mỗi 30 giây để phục hồi job cũ sau restart. Nhiều process Uvicorn vẫn dùng lease/CAS Firestore để một job chỉ có một bên xử lý. API vẫn phục vụ request khác trong lúc chờ AI. Lỗi cấu hình/lưu trữ của V2 không làm startup hoặc health của toàn ứng dụng thất bại.

Nếu backend dừng giữa lời gọi provider, job không được tự coi là thành công. Khi lease hết hạn, hệ thống không tự gọi lại một yêu cầu trả phí có kết quả chưa rõ; người dùng cần chủ động thử lại. Dữ liệu và lịch sử đã lưu được giữ nguyên.

Vòng đời được gắn trong `backend/APIs/app.py` theo [FastAPI lifespan](https://fastapi.tiangolo.com/advanced/events/); không khởi tác vụ nền khi chỉ import module.

`backend/Database/firestore.venture-v2.indexes.json` có hai composite indexes đúng queue query và exemptions cho nội dung lớn; cần merge vào cấu hình deploy hiện có rồi kiểm bằng emulator/staging. Rules nằm trong `backend/Database/firestore.rules`; chưa publish. Không ghi Firebase live trong kiểm tra local.

Public form chỉ có thể dùng ngoài máy sau khi được duyệt triển khai. Đường dẫn hiển thị không phải bằng chứng đã public/deployed. Rate-limit documents cần retention policy được review trước rollout; không tự xóa dự án/evidence bằng TTL. Thiết lập trusted proxy IP khi triển khai, vì rate limiter mặc định chỉ tin request.client, không tin forwarded header tùy ý.

## Kiểm tra có thể chạy lại

Dùng environment DL_Env đã có:

```sh
MPLCONFIGDIR=/tmp/scamshield-v2-matplotlib PYTHONDONTWRITEBYTECODE=1 /home/nhminh/miniconda3/envs/DL_Env/bin/python -m tests.run_venture_v2_checks
MPLCONFIGDIR=/tmp/scamshield-v2-matplotlib PYTHONDONTWRITEBYTECODE=1 /home/nhminh/miniconda3/envs/DL_Env/bin/python -m tests.run_venture_v2_checks tests.test_database_apis tests.test_venture_history_api tests.test_venture_advisor
cd frontend
npm run build
```

Runner dùng SelectSelector + periodic tick chỉ cho test do sandbox Linux có thể treo vòng lặp mặc định; không thay event loop của ứng dụng. V2 test dùng httpx mock transport, ASGI và Firestore double có CAS/atomicity; các kiểm tra REST shape không phải proof Firebase IAM/rules đã hoạt động live. Bộ workflow kiểm research snapshot, kit → plan → check-in → review → apply, ownership và conflict.

Sau khi thu gọn vận hành: **91 test V2 đạt, 63 test hồi quy API/V1 đạt**, `git diff --check` sạch. Bảy test trong `tests/test_venture_v2_lifespan.py` đi qua lifespan thật của app với repository/provider giả lập: tự xử lý job chờ, đánh thức từ bốn endpoint, health trong lúc chờ AI, dừng/restart, không gọi trùng khi có hai instance và phục hồi lỗi storage. Không chạy lại frontend build vì lượt thu gọn này không sửa frontend.

Live capability có opt-in riêng, hai mẫu synthetic, không Firebase/project data:

```sh
PYTHONDONTWRITEBYTECODE=1 /home/nhminh/miniconda3/envs/DL_Env/bin/python -m scripts.venture_v2_capabilities --live
```

Lượt hiện tại đã thử trong sandbox: `deepseek_search` / `deepseek-flash` và `sol_json` / `gpt-6.2-sol` đều trả `provider_connection`. Không retry ngoài sandbox. Kết luận: **chưa xác minh live**, không kết luận provider unsupported. Không có usage/latency thành công hay chất lượng nguồn thực tế để báo.

## Các bước còn lại trước release / M4

- Chạy lại provider capability trên môi trường mạng được phép, đo usage và latency, kiểm nguồn và JSON mode tại đúng gateway.
- Emulator/staging A/B ownership, rules/index/IAM, atomic commits, worker restart thật và round-trip đọc lại Firebase. Bộ local chưa chứng minh những điều này.
- Browser QA ở desktop, 768/390/320 px và E2E auth/logout/đổi UID/nhanh đổi project; còn **chưa xác minh**. Sandbox chặn tạo socket listener (`PermissionError EPERM`), browser chỉ cho HTTP/HTTPS và từ chối file://; không dùng lối vòng. TypeScript/Vite build không thay thế kiểm tra render.
- 15 tình huống synthetic và rubric có trong `tests/fixtures/venture_v2_evaluation_cases.json`; chưa chấm output AI live, chưa có claim “AI chính xác”. Tự động đối chiếu nội dung claim–source vẫn cần kiểm thêm; chất lượng hiện là sources_need_verification hoặc insufficient_sources.
- Đo read/write/import latency với bảng lớn, queue latency/p50/p95, tỷ lệ lỗi, usage/action; điều chỉnh limits bằng dữ liệu thật. Import mapping hiện kiểm evidence bằng các reads có giới hạn, chưa benchmark 5.000 dòng qua Firestore thật.
- Publish rules/index và deploy public chưa thực hiện. Bản cập nhật chạy theo quy trình deploy hiện tại của dự án, không có bước bật flag hoặc khởi worker riêng. Không coi M4 hoặc toàn bộ Definition of Done là đã xong khi chưa qua các kiểm tra thực tế này.
