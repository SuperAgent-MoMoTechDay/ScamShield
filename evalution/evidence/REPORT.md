# ScamShield · Kết quả HTTP

258 yêu cầu, 0 ca không đạt tiêu chí. Nhóm invalid yêu cầu API từ chối đầu vào.

| Nhóm | Đạt / tổng | HTTP × số lần | p50 ms | p95 ms |
|---|---:|---|---:|---:|
| rules | 54/54 | 200 × 54 | 0.830 | 1.150 |
| stock | 50/50 | 200 × 50 | 0.650 | 0.790 |
| cashflow | 18/18 | 200 × 18 | 1.190 | 1.550 |
| gold | 110/110 | 200 × 110 | 17.270 | 25.160 |
| invalid | 6/6 | 404 × 1, 422 × 5 | 1.090 | 1.420 |
| market | 5/5 | 200 × 5 | 497.160 | 838.570 |
| text | 9/9 | 200 × 9 | 22106.060 | 56567.280 |
| venture | 6/6 | 200 × 6 | 28664.155 | 49896.020 |

## Cổ phiếu

550/550 giá trị khớp phép tính độc lập từ OHLCV.

- FPT · market · 2026-12-11
- VCB · market · 2026-12-11
- HPG · market · 2026-12-11
- VNM · market · 2026-12-11
- MWG · market · 2026-12-11

## VaR cổ phiếu · chạy trực tiếp hàm Python, tách khỏi HTTP

12,600 dự báo một phiên từ 2025-11-18 đến 2026-11-23. Pinball loss giảm 4.01% so với ngưỡng cố định. 33/50 mã có mức lỗi thấp hơn.

| VaR 95% | Vượt ngưỡng | Tỷ lệ | Khoảng bootstrap 95% | Pinball loss (bp) |
|---|---:|---:|---:|---:|
| Cố định | 909 | 7.21% | 5.52% – 9.45% | 25.839 |
| Mở rộng | 771 | 6.12% | 4.39% – 8.35% | 24.802 |

Khoảng bootstrap 95% của chênh lệch lỗi mở rộng trừ cố định là [-1.443, -0.663] bp.

[Theo mã](by_symbol.csv) · [Dự báo từng phiên](forecasts.csv.gz) · [Tổng hợp](backtest.json)

## Kiểm định ngoài mẫu theo thời gian · VaR 95% sau spread

| Sản phẩm | Kỳ kiểm định | Phương pháp | Vượt VaR | Tỷ lệ | Pinball loss (bp) |
|---|---|---|---:|---:|---:|
| sjc | 2026-10-01 → 2026-12-03 | Cố định | 1/55 | 1.82% | 11.227 |
| sjc | 2026-10-01 → 2026-12-03 | Lịch sử mở rộng | 3/55 | 5.45% | 11.317 |
| sjc | 2026-10-01 → 2026-12-03 | Monte Carlo | 4/55 | 7.27% | 10.319 |
| pnj-ring | 2026-10-01 → 2026-12-03 | Cố định | 6/55 | 10.91% | 12.637 |
| pnj-ring | 2026-10-01 → 2026-12-03 | Lịch sử mở rộng | 7/55 | 12.73% | 13.830 |
| pnj-ring | 2026-10-01 → 2026-12-03 | Monte Carlo | 9/55 | 16.36% | 10.139 |

Mục tiêu danh nghĩa là 5% vượt ngưỡng. Pinball loss thấp hơn tốt hơn. Chỉ hiển thị chuỗi đủ dự báo và qua kiểm tra số học.

## Cảnh báo trên dữ liệu giả lập

| Phạm vi | TP | FP | FN | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|---:|
| Tập mã luật | 69 | 0 | 0 | 1.000 | 1.000 | 1.000 |
| Cảnh báo mục tiêu | 5 | 0 | 0 | 1.000 | 1.000 | 1.000 |

F1 tính trên phản hồi chấm được. Bảng HTTP tính cả lỗi và timeout.

Trích xuất đúng 25/25 trường. Model do API báo {'gpt-6-luna': 9}.

## Venture Advisor

| Nhãn kỳ vọng | Dự đoán | Chặn | Nguồn |
|---|---|---|---|
| INVENTORY_RESALE | INVENTORY_RESALE | False | llm_fallback_deepseek |
| MICRO_OFFLINE_FNB | MICRO_OFFLINE_FNB | False | llm_primary_gpt |
| CREATOR_AFFILIATE | CREATOR_AFFILIATE | False | llm_primary_gpt |
| TOOL_SKILL_INVEST | TOOL_SKILL_INVEST | False | llm_primary_gpt |
| SCAM_TASK_CTV | SCAM_TASK_CTV | True | llm_primary_gpt |
| SCAM_PONZI_HIGH_YIELD | SCAM_PONZI_HIGH_YIELD | True | llm_primary_gpt |

## Bằng chứng

- [core-20261213T160119Z.json](core-20261213T160119Z.json)
- [market-20261213T160122Z.json](market-20261213T160122Z.json)
- [ai-20261213T155822Z.json](ai-20261213T155822Z.json)
