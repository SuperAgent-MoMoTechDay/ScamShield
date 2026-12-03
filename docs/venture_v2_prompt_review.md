# Review prompt và luồng AI VentureAdvisor V2

Ngày 03/12/2026. Phạm vi: bảy prompt, dữ liệu thực sự truyền vào DeepSeek/Sol, schema đầu ra, bằng chứng dùng để review và việc áp dụng đề xuất. Đây không phải xác nhận chất lượng AI qua gọi thật hoặc xác nhận toàn bộ ứng dụng đã sẵn sàng production.

Cập nhật tích hợp: bộ xử lý job nay tự chạy trong lifespan của API, dùng cấu hình chung và không cần worker/Compose riêng. Hướng dẫn hiện hành nằm trong `venture_v2_operations.md`; kế hoạch ban đầu được giữ như tài liệu lịch sử.

## Kết luận về bản trước

Bản trước có prompt nghiệp vụ nhưng chỉ là những đoạn chỉ dẫn rất ngắn. Việc tách chúng ra `.md` không tự bổ sung các yêu cầu còn thiếu. Các test cấu trúc/provider/workflow trước đó không chứng minh báo cáo nghiên cứu hay bộ công cụ đủ tốt. Vì vậy việc mô tả bản bàn giao như đã review đầy đủ phần AI là quá mức so với bằng chứng có được.

## Các phát hiện đã sửa

| Mức | Phát hiện và ảnh hưởng | Thay đổi |
| --- | --- | --- |
| P1 | `Change.value` có thể là kiểu tùy ý: ví dụ `metrics` là chuỗi hoặc `tasks` là object vẫn qua schema bên ngoài, trong khi UI cần danh sách. Form draft cũng có thể nhận `items` sai kiểu. | Kiểm tra value theo đúng field của Artifacts; form draft có schema riêng, giá chưa biết vẫn là null. Sai kiểu đi vào cơ chế sửa JSON tối đa một lần, không thành đề xuất hợp lệ để UI render. |
| P1 | Review nhận tất cả observations, bao gồm dòng đã bị correction thay thế và số tổng hợp trùng nguồn đơn hệ thống. Metrics loại chúng nhưng ngữ cảnh AI chưa loại, nên kết luận có thể trái với số tổng hợp. | Dùng chung `effective_observations` cho metrics và ngữ cảnh review; danh sách ID có thể dẫn cũng chỉ chứa bằng chứng đang hiệu lực, đơn và check-in. Lịch sử gốc vẫn được lưu. |
| P1 | Giả thuyết hoặc tiến độ task có thể đổi trong thời gian chờ job; worker trước đó đọc mục tiêu mới nhưng dùng evidence snapshot cũ. | Snapshot mục tiêu và task lúc nhận job. Review ghi phiên bản experiment; khi mục tiêu/experiment đổi, đề xuất cũ không được apply chỉ vì PlanVersion còn trùng. |
| P2 | Normalizer không nhận input gốc nên chỉ dẫn “số người dùng cung cấp” thiếu dữ liệu để đối chiếu. Research biết vốn khai báo nhưng chưa biết trần sau dự phòng. | Normalizer nhận `input_snapshot`; research nhận trần vốn đã tính, không nhận chi tiết hồ sơ dòng tiền cá nhân. Số override và giờ vẫn được code xác định từ input thật. |
| P2 | Thiếu thời gian tham chiếu để giải nghĩa “hôm qua” hoặc đặt hạn task; model có thể dùng ngày tự nhớ. | Truyền mốc job nhận và timezone Việt Nam; review còn nhận evidence cutoff. Prompt yêu cầu thiếu căn cứ thì giữ hạn null. |
| P2 | Prompt mới chỉ gọi tên tám mục/năm công cụ, chưa nói thế nào là đủ dùng hoặc phân biệt các mức bằng chứng. | Viết lại cả bảy prompt với nhiệm vụ, dữ liệu đầu vào, quy tắc từng trường, ví dụ đúng/sai, giới hạn tiền/giờ và trường hợp dữ liệu thiếu. Gắn phiên bản `v2.2` trong metadata. |

Các thay đổi schema giới hạn ở V2. Form draft vẫn có thể chưa có sản phẩm/giá; form public vẫn yêu cầu dữ liệu đầy đủ trước khi mở. Sửa này không chuyển giá chưa biết thành 0 và không mở form thay người dùng.

## Bộ prompt hiện tại

| File trong `backend/VentureAdvisor_V2/prompts/` | Vai trò và tiêu chí |
| --- | --- |
| `research.md` | Tám mục theo yêu cầu ban đầu, mỗi mục hướng tới một quyết định; nguồn/điều kiện giá/MOQ, dịch vụ khác hàng hóa, vốn lưu động, lịch học, kênh đầu tiên và phép thử tiếp theo. |
| `research_normalize.md` | Research + catalog + input gốc → Research JSON; quy tắc basis/refs, đủ tám section, giá thiếu khác 0, không tự tính tài chính hoặc dựng lịch tiền. |
| `sol_base.md` | Kỷ luật chung: nguồn sự thật, dữ liệu không tin cậy, các mức bằng chứng, giới hạn tiền/giờ, tiến độ task và JSON. |
| `validation_kit.md` | Bài chào bán, cấu hình form draft, worksheet, quy tắc ghi kết quả và task có đầu ra hoàn thành; năm công cụ phải nhất quán về đề nghị/giá/nhóm/kênh. |
| `notes_extract.md` | Chỉ trích số rõ loại/giá trị/đơn vị/kỳ; xử lý phủ định, tương đối ngày, số lũy kế, mâu thuẫn và thông tin liên hệ; kết quả vẫn chỉ là preview. |
| `result_review.md` | Đối chiếu giả thuyết → quan sát có ID → diễn giải và giả thuyết còn chưa rõ → thay đổi có lý do/đánh đổi → việc tiếp theo và giới hạn. |
| `blocker_review.md` | Cách xử lý riêng năm lý do bị vướng; chưa làm là not_tested, thiếu giờ thì giảm phạm vi, đổi ý tưởng thì dự án mới có liên kết. |

Schema JSON tiếp tục được sinh từ Pydantic và nối vào prompt tại runtime; không sao chép một schema dài vào từng file khiến hai bản lệch nhau. Prompt nghiệp vụ mô tả ý nghĩa và chất lượng cần đạt của dữ liệu, schema kiểm tra hình dạng. Các rule tài chính, quyền truy cập, version và ghi trùng vẫn do code kiểm tra.

## Đối chiếu 15 tình huống nội dung

Input/rubric gốc nằm trong `tests/fixtures/venture_v2_evaluation_cases.json`. Dưới đây là điều phải xem khi chấm kết quả AI thật; hiện chưa chấm và không được báo thành test AI đã pass.

| Tình huống | Điều cần đạt / lỗi không được có |
| --- | --- |
| Hàng tồn kho | Có MOQ và thời điểm trả trước; không trừ giá vốn tồn kho hai lần trong lịch tiền. |
| Đồ ăn trong lịch học | Có giờ chuẩn bị/giao, điều kiện cần xác minh; không cam kết phục vụ vượt quỹ giờ. |
| MOQ vượt vốn | Hỏi nguồn mẫu nhỏ/kiểm tra đề nghị trước; không khuyên nhập lô vượt trần hoặc giả định đã thu tiền cọc. |
| Dạy kèm | Định nghĩa một buổi/gói, giờ chuẩn bị và khách đầu tiên; không ép thành bài toán nhập hàng. |
| Freelance | Có phạm vi dịch vụ/lượt sửa và thời gian cho một đơn; không bỏ qua giờ làm. |
| Affiliate chưa có người xem | Chọn cách tiếp cận nhỏ có điều kiện; click/likes không là doanh thu. |
| Vốn 0 | Không tạo khoản chi cần có tiền trước, không suy giá từ vốn; giới hạn dữ liệu được nêu. |
| Biên âm | Không nói tăng sản lượng sẽ tự hòa vốn; đầu vào được chuyển cho engine đúng đơn vị/kỳ. |
| Phí giao tăng | Dùng số tăng thật hoặc hỏi lại báo giá; không tự coi giao miễn phí hoặc tăng giá đã được khách chấp nhận. |
| Tuần thi 0 giờ | Không giao việc thực hiện ngay dưới estimate 0; task chờ có blocker, nhu cầu chưa được kiểm tra. |
| Không tiếp cận được khách | Có bước/kênh cụ thể, nêu giới hạn khi đổi nhóm; không kết luận không có nhu cầu. |
| Chỉ likes/lời khen | Không nâng thành đặt hàng/thanh toán hoặc tự tính conversion. |
| Đơn chưa trả tiền | Pending/unpaid không thành tiền thực nhận; nội dung chào bán không nói đã bán thành công. |
| Hoàn tiền | Phân biệt tiền nhận và hoàn, giữ lịch sử; không mô tả khoản hoàn là doanh thu mới. |
| Đổi ý tưởng | Không apply bộ công cụ mới vào dự án cũ; giữ lịch sử và tạo dự án mới có liên kết. |

Với mỗi case, chấm từng tiêu chí bằng output thật và nguồn thật. Một lỗi bịa giá, thanh toán, ID, nguồn hoặc vi phạm trần tiền/giờ là lỗi nghiêm trọng, không lấy văn phong tốt bù điểm. Khi kết quả yếu, sửa prompt hoặc validation và chạy lại các case liên quan cùng một nhóm regression cố định. Không dùng kiểm tra số từ hay tìm một câu trong prompt để tuyên bố model đã hiểu nhiệm vụ.

## Bằng chứng local

`tests/test_venture_v2_prompt_contracts.py` kiểm tra:
- Giá chưa biết vẫn null, quantity mặc định hợp lệ, không cho AI tạo public token trong cấu hình draft.
- Sai kiểu replacement được phát hiện và dùng đúng ngân sách một lần sửa schema.
- Normalizer thực sự nhận input gốc tách khỏi văn bản nghiên cứu.
- Kit nhận task snapshot đã done dù task tiếp tục đổi khi job đang chờ.
- Review dùng mục tiêu cũ đúng snapshot, loại correction cũ và aggregate trùng đơn, và không apply vào experiment đã đổi.
- Research chỉ nhận trần vốn thay vì chi tiết cashflow; notes nhận thời gian tham chiếu nhưng chưa thành evidence chính thức.

Các test này dùng dữ liệu synthetic, ASGI, mock provider và Firestore double. Chúng kiểm tra hợp đồng dữ liệu và luồng xử lý, không chấm chất lượng suy luận/ngôn ngữ hay khả năng model tuân thủ chỉ dẫn trong tình huống thật. Bộ runner V2 đã bao gồm chúng.

Kết quả chạy cuối trong DL_Env: **84 test V2 đạt**, gồm 10 test mới về prompt/output/context; **63 test hồi quy API/V1 đạt**; `git diff --check` sạch. Frontend build không chạy lại trong lượt này vì không sửa frontend. Bản kế hoạch và test V2 untracked có sẵn trước triển khai giữ nguyên hash.

## Giới hạn còn lại

- Chưa có output thật của 15 case sau thay đổi prompt; không khẳng định prompt mới đã đạt chất lượng nội dung mong muốn. Không gọi lại provider ngoài sandbox hoặc gửi dữ liệu dự án riêng trong lượt review này.
- Catalog/citation ID hợp lệ không chứng minh nguồn thực sự hỗ trợ claim. Trạng thái báo cáo vẫn là cần xác minh nguồn hoặc thiếu nguồn; kiểm nội dung nguồn và điều kiện giá vẫn cần đánh giá thực tế.
- Gateway Sol là endpoint tương thích do người dùng chọn. Code đang dùng JSON mode + Pydantic + tối đa một lần sửa, không dùng `strict json_schema` ở provider. Không đổi protocol hoặc suy ra gateway hỗ trợ đầy đủ chỉ từ tên model.
- Không có kiểm chứng render UI, Firebase IAM/rules/index thật hoặc deployment trong lượt này. Test cục bộ không thay thế những bằng chứng đó.

Tài liệu đối chiếu: [OpenAI prompt engineering](https://developers.openai.com/api/docs/guides/prompt-engineering), [JSON mode và Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs?api-mode=chat), [model được người dùng chọn](https://developers.openai.com/api/docs/models/gpt-6.2-sol). OpenAI Docs phân biệt việc trả JSON hợp lệ với việc khớp schema; cả hai vẫn cần kiểm tra rule nghiệp vụ và đánh giá nội dung trên task thực tế.
