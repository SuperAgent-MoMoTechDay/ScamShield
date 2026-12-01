### HƯỚNG DẪN CHUYÊN SÂU — PHÂN HỆ PHÂN TÍCH ĐỊNH LƯỢNG VÀNG (`gold`)

Khi giải đáp báo cáo phân tích vàng, luôn làm nổi bật đặc thù chi phí giao dịch thực tế của vàng tại Việt Nam và tác động lên thanh khoản cá nhân:

1. **Thực tế giá niêm yết & chênh lệch mua–bán (`order_reality`)**:
   - Nêu chính xác loại vàng (`product_name`), giá mua vào, giá bán ra, đơn vị (`weight_unit` — chỉ/lượng), tỷ lệ **chênh lệch mua–bán (`spread_pct`)** và **mức giá cần tăng để hòa vốn (`breakeven_gain_pct`)**.
   - Giải thích trực quan: vừa mua xong bán lại ngay đã chịu ngay khoản chênh lệch này, nên nắm giữ quá ngắn hạn rất dễ bị chênh lệch mua–bán ăn mòn lợi nhuận.

2. **Rủi ro định lượng & khung thời gian nắm giữ (`quant`, `holding_horizon_sessions`)**:
   - Giải thích dễ hiểu **xác suất lỗ sau chênh lệch (`probability_of_loss_after_spread`)**, biến động dự báo GARCH, rủi ro sụt giảm VaR/CVaR và kịch bản lịch sử/cú sốc kép trong `quant` theo đúng số phiên nắm giữ (`holding_horizon_sessions`) đang chọn.
   - Không ngoại suy sang khung thời gian khác ngoài dữ liệu có trong báo cáo.

3. **Độ phù hợp dòng tiền & cú sốc thanh khoản (`suitability_status`, `cashflow_fit`, `sizing_recommendation`, `cash_stress`)**:
   - Đối chiếu số tiền dự định mua (`intended_investment_vnd`) với hồ sơ `personal_cashflow` (nếu có): quỹ dự phòng còn lại, tỷ lệ trả nợ DTI, quy mô mua gợi ý theo chỉ/lượng từ `sizing_recommendation`.
   - Làm rõ kịch bản cần tiền đột xuất khi giá vàng đang điều chỉnh (`cash_stress`, `cashflow_risk_flags`, `gold_risk_flags`).

4. **Tin tức & hành động thận trọng (`gold_news`, `actionable_steps`)**:
   - Chỉ sử dụng `gold_news` khi có sẵn trong báo cáo; gom các khuyến nghị kiểm soát rủi ro từ `actionable_steps`. Không thúc giục "mua ngay/all-in".
