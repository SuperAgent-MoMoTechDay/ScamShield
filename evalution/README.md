# ScamShield Evaluation

[Báo cáo ngày 13/12/2026](evidence/REPORT.md) · [Số liệu JSON](evidence/summary.json) · [Theo mã cổ phiếu](evidence/by_symbol.csv) · [Dự báo từng phiên](evidence/forecasts.csv.gz)

Bộ đo trả lời ba câu hỏi. API có trả đúng dữ kiện và cảnh báo đã định trước không? Kết quả định lượng có khớp với phép tính lại từ giá gốc không? Khi chỉ biết quá khứ, VaR 95% có phản ánh mức lỗ ở kỳ tiếp theo không?

## Kết quả đáng chú ý

- **258/258 yêu cầu đạt tiêu chí** trên FastAPI chạy cục bộ, gồm 252 phản hồi HTTP 200 và 6 ca từ chối đúng đầu vào. Kiểm tra tính đúng của phép tính và đo chất lượng dự báo là hai bước riêng.
- **550/550 giá trị** khớp phép đối chiếu từ lịch sử giá. Trong 12.600 dự báo một phiên, VaR lịch sử cập nhật giảm pinball loss từ 25,839 xuống 24,802 điểm cơ bản so với ngưỡng cố định. 33/50 mã cải thiện. Tỷ lệ vượt ngưỡng vẫn là 6,12% so với mục tiêu 5%.
- **Nhẫn PNJ** có 7/55 kỳ vượt VaR lịch sử và 9/55 kỳ vượt VaR Monte Carlo. Monte Carlo cho lỗi phân vị trung bình thấp hơn dù vượt ngưỡng thường hơn. Nên kiểm tra riêng các kỳ spread tăng hoặc thiếu ngày báo giá trên lịch sử dài hơn trước khi thay mô hình.
- **AI** trích đúng 25 trường trên 9 đoạn hợp đồng tiếng Việt giả lập, phân loại đúng 6 ý tưởng giả lập. Một lần gọi Venture cho mô hình bán lẻ bị ReadTimeout ở nguồn chính, chuyển sang DeepSeek thành công sau tổng cộng 49,90 giây. Vì mẫu nhỏ, p95 của mỗi nhóm AI chính là lần chậm nhất. Chưa đủ dữ liệu để đặt SLA hay suy rộng độ chính xác trên hợp đồng thực.

## Chạy lại từ gốc repo

Dùng môi trường dự án có sẵn. Lần đo dùng DL_Env, Python 3.12.13, HTTPX 0.28.1, FastAPI 0.136.3, Uvicorn 0.54.0, pandas 3.0.3 và PyArrow 24.0.0 trên Linux.

```bash
# Chạy bộ lõi và backtest tại máy, không yêu cầu gọi LLM
python -m evalution

# Chạy đầy đủ, có thể phát sinh phí API của provider
python -m evalution --live

# Kiểm thử bộ chấm điểm
python -m unittest evalution.test_evalution
```

Lệnh tự mở Uvicorn tại cổng loopback trống trên Linux, tắt lifespan để tránh kích hoạt worker Venture V2, kiểm tra health, chạy tuần tự rồi đóng server. Đầu ra ở `evalution/runs/<UTC>/`. Mã thoát khác 0 nếu có ca trượt. Mỗi lượt lưu HTTP status, thời gian, SHA-256 đầu vào và dữ liệu chấm cần thiết. Không ghi token hay toàn bộ phản hồi. Thư mục `evidence/` lưu bản đã chọn để đọc được sau khi clone.

### Điều kiện dữ liệu

- Cần `backend/stock/data/vn50_ohlcv.parquet` cùng kỳ với `vn50_quant.json`. Lần này có 40.749 dòng từ 28/08/2023 đến 23/11/2026, gồm 50 mã theo danh sách dự án và VNINDEX. Không coi đây là bộ thành phần chỉ số chính thức theo từng ngày.
- Cần `backend/gold/data/pnj_history_cache.json` với hơn 100 báo giá riêng biệt cho mỗi sản phẩm. Lần này dùng 155 báo giá mỗi loại từ 04/06 đến 03/12/2026. Đây là dữ liệu PNJ lưu tại máy. API biểu đồ cổ phiếu là phần kiểm tra dữ liệu thị trường qua mạng.
- Parquet và cache PNJ bị Git bỏ qua. Có thể khôi phục bản gốc và đối chiếu SHA-256 trong JSON của core. Để tạo kỳ mới, xem [quy trình refresh stock](../README.md) và gọi `GET /api/gold/history?product=sjc&days=180` trên backend có mạng để nạp cache PNJ. Hai thao tác này ghi dữ liệu mới và có thể đổi kết quả. Runner giữ nguyên snapshot, dừng nếu thiếu dữ liệu.
- Chế độ live dùng cấu hình provider hiện có của backend. Không gửi token người dùng hay hợp đồng riêng tư. Không cần đăng nhập Firebase. Chỉ các đoạn giả lập trong [ai.py](ai.py) được dùng làm đầu vào LLM của bộ đo.
- Nếu đã có API đang chạy, có thể chọn riêng từng nhóm. Ví dụ dưới đây gọi 15 ca AI, mỗi ca có thể kích hoạt thêm provider dự phòng.

```bash
python -m evalution.run ai --url http://127.0.0.1:8000 --out evalution/runs/ai-only
python -m evalution.report evalution/runs/ai-only/ai-*.json
```

Dùng tên suite `market` cho 5 biểu đồ hoặc `core` cho nhóm xác định. Để dựng lại báo cáo đã lưu, chạy lệnh dưới đây. Không cần gọi provider.

```bash
python -m evalution.report evalution/evidence/core-*.json evalution/evidence/market-*.json evalution/evidence/ai-*.json
```

## Thiết kế phép đo

| Nhóm | Endpoint dưới /api | Tiêu chí |
|---|---|---|
| rules | POST fraud/evaluate | 54 tổ hợp từ bốn mẫu nền của tests/test_fraud_rules.py. So khớp toàn bộ mã luật, trường bằng chứng không rỗng, điểm và mức cảnh báo, mức tối thiểu cho hai cờ nghiêm trọng |
| stock | POST stock/step/quant | 50 mã × 11 giá trị. Kiểm tra thêm mã, ngày và số phiên. Dùng snapshot đã tính sẵn ở phía API |
| cashflow | POST stock/step/suitability | FPT, VCB, HPG × 6 mức dự phòng từ 0 đến 9 tháng. Kiểm tra thặng dư, tiền còn lại, số tháng và cờ CF-03/04 quanh mốc 3 và 6 |
| gold | POST gold/quant | 110 lần gửi CSV tăng dần. Kiểm tra thời điểm cắt, spread, lỗ thoát ngay, VaR và CVaR lịch sử sau spread |
| invalid | Sáu đầu vào sai | Một mã ngoài danh sách phải trả 404, năm payload vi phạm ràng buộc phải trả 422 và có detail |
| market | GET stock/{symbol}/chart | Cần nguồn market, 30 phiên duy nhất tăng dần, đúng mã và ngày cuối, quan hệ OHLC và khối lượng hợp lệ. Snapshot fallback bị tính trượt |
| text | POST fraud/contracts/analyze-text | 3 lao động, 3 thuê nhà, 3 đầu tư. So khớp số và boolean, kiểm tra một mã mục tiêu mỗi đoạn, gồm 5 dương và 4 âm |
| venture | POST market/other/analyze | So nhãn, chặn 2 tình huống lừa đảo, bỏ mô phỏng khi chặn. 4 ca còn lại kiểm tra miền xác suất lỗ và P05 ≤ P50 ≤ P90, seed 42, 500 lượt mô phỏng |

**Cách đọc số liệu.** Tập mã luật dùng micro-F1 trên các cặp tài liệu và mã luật. Điểm trích xuất tính trên toàn bộ trường kỳ vọng. F1 chỉ tính phản hồi chấm được, còn tỷ lệ đạt tính cả lỗi HTTP và timeout. p50 là trung vị, p95 dùng nearest rank trên yêu cầu có phản hồi. Đo bằng đồng hồ monotonic phía client, có tái sử dụng kết nối. Hai nhóm core và market chạy trong khi chờ AI. Cache và mạng có thể ảnh hưởng thời gian. Không đo tải đồng thời hay độ trễ production.

**Kiểm soát nhãn.** Nhãn được khai báo trong code, độc lập với phản hồi. Lượt phát triển đầu có 12 hồ sơ lãi cố định thiếu ngày đáo hạn kích hoạt IC-K02 ngoài dự kiến. Bộ cuối bổ sung ngày đáo hạn cho nhóm kiểm tra lãi suất, tách một cặp có và thiếu ngày để kiểm tra riêng IC-K02. Đây là kiểm thử hồi quy dựa trên đặc tả và fixture đã biết. Không dùng F1 này làm tỷ lệ phát hiện lừa đảo ngoài đời. Phần bất động sản chấm dữ kiện có cấu trúc. Chưa đo OCR từ ảnh, xác minh web, lưu lịch sử Firebase, chatbot hay quy trình Venture V2.

### Đối chiếu số học và backtest

- Cổ phiếu đối chiếu giá đóng cửa, MA20/50/200, lợi suất 21 phiên, biến động năm, drawdown một năm, beta, tương quan VNINDEX, VaR và CVaR ngày 95%. Chấp nhận lệch tối đa 0,005001 theo đơn vị từng chỉ số vì API làm tròn hai chữ số. Lợi suất chỉ ghép hai phiên VNINDEX liên tiếp có giá. Không điền giá cho phiên thiếu.
- Backtest cổ phiếu chạy trực tiếp `compute_historical_var_cvar` của backend vì endpoint snapshot không nhận ngày cắt. Ở mỗi phiên trong 252 phiên cuối, mỗi mã dùng toàn bộ lợi suất hợp lệ trước phiên đó. Baseline giữ nguyên ngưỡng VaR tính đầu kỳ cho từng mã. Cùng danh sách mã hiện tại xuyên suốt kỳ có thể gây thiên lệch chọn mẫu. Dữ liệu lịch sử điều chỉnh chưa được xác nhận là bản có sẵn tại từng thời điểm.
- Khoảng 95% dùng 2.000 lượt circular block bootstrap, khối 10 phiên, seed 42. Mỗi khối giữ cả 50 mã cùng ngày để bảo toàn tương quan. Chênh lệch lỗi tính theo cặp trên cùng quan sát. Kết quả phụ thuộc kỳ và độ dài khối, không phải bảo đảm hiệu quả tương lai.
- Vàng bắt đầu bằng 100 quan sát. Đầu vào kết thúc tại t. Lỗ thực tế bằng 1 trừ giá mua vào kỳ tiếp theo chia giá bán ra tại t. Một kỳ là lần báo giá kế tiếp, có thể cách hơn một ngày. VaR lịch sử dùng nearest rank, CVaR lấy trung bình có trọng số của đuôi 5%. So sánh với VaR đầu kỳ được giữ cố định và Monte Carlo 500 lượt, seed 42.
- Pinball loss cho phân vị 95% bằng trung bình của `max(0.95 × e, -0.05 × e)`, với e là lỗ thực tế trừ VaR. Quy đổi về điểm cơ bản để so sánh. Tỷ lệ vượt ngưỡng đếm kỳ có lỗ lớn hơn VaR. Hai chỉ số đo hai khía cạnh khác nhau.

## Gợi ý cho CV

> Built a 258-request HTTP evaluation suite for ScamShield, independently validated 550 stock metrics, and backtested 12,600 one-session VaR forecasts across 50 Vietnamese equities. Expanding-window VaR achieved 4.01% lower pinball loss than a fixed historical baseline.

Khi phỏng vấn, có thể minh họa bằng một dòng dự báo có ngày cắt, một trường hợp fallback của LLM và kết quả VaR nhẫn PNJ. Mức giảm 4,01% là chênh lệch lỗi dự báo trên kỳ đã đo.
