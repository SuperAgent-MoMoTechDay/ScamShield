# Đề xuất Rule-Based Fraud Detection cho ScamShield

Báo cáo này đề xuất bộ quy tắc (Rule Base) phát hiện gian lận và rủi ro dựa trực tiếp trên **2 định dạng JSON** đầu ra từ module `backend/document_extractor/pipeline`:
1. **`RealEstateDocumentAnalysis`** (Hồ sơ bất động sản — `real_estate_pipeline_llm.py` / `real_estate_pipeline_local.py`)
2. **`InvestmentContractAnalysis`** (Hợp đồng đầu tư / tài chính — `investment_contract_pipeline.py`)

---

## 1. Nguyên lý thiết kế Rule Engine từ đặc thù JSON

Qua phân tích code và prompt trích xuất, JSON đầu ra có 3 đặc điểm quan trọng cần lưu ý khi viết rule:
1. **Cơ chế ép `null` khi mâu thuẫn**: Khi hợp đồng/tài liệu có 2 điều khoản đá nhau (VD: Điều 3 ghi lãi 12%, Điều 6 ghi 15%), pipeline **ép trường đó về `null`** và đẩy chi tiết vào `risk_findings`. Do đó, trường `null` ở các mục cốt lõi không chỉ là "thiếu thông tin" mà còn là tín hiệu của **mâu thuẫn dữ kiện**.
2. **`missing_information` là danh sách thô**: Hàm `compute_missing_information()` liệt kê mọi trường `null` / `not_checked` / `unknown` không phân biệt loại tài liệu (VD: Sổ đỏ `land_certificate` luôn thiếu `asking_price_vnd`, Hợp đồng góp vốn luôn có `maturity_date = null`). Rule base **phải lọc theo `document_type` / `contract_type`** để tránh báo động giả.
3. **Kết hợp 3 tầng kiểm tra**:
   - **Tầng 1 (Hard/Structured Rules)**: So sánh trực tiếp các trường số, ngày tháng, boolean, enum, đối chiếu chéo giữa các trường.
   - **Tầng 2 (Contextual Completeness Rules)**: Kiểm tra trường bắt buộc theo từng loại tài liệu.
   - **Tầng 3 (Semantic & Finding Aggregation Rules)**: Tổng hợp `risk_findings` từ LLM kết hợp quét từ khóa chuẩn hóa trên các trường điều khoản (`collateral`, `loss_sharing_terms`, `penalty_terms`, `payout_schedule`).

---

## 2. Bộ Rule cho Format 1: Bất động sản (`RealEstateDocumentAnalysis`)

### 2.1. Nhóm Pháp lý & Quyền sở hữu (`RE-LEGAL`)

| Mã Rule | Điều kiện kích hoạt trên JSON | Mức độ | Ý nghĩa / Rủi ro phát hiện |
| :--- | :--- | :---: | :--- |
| **RE-L01** | Bất kỳ trường nào trong `legal_info.{ownership_verified, mortgage_status, dispute_status, planning_status, transfer_eligibility} == "warning"` | **HIGH** | Hồ sơ ghi nhận trực tiếp tình trạng thế chấp, tranh chấp, kê biên, dính quy hoạch hoặc không đủ điều kiện chuyển nhượng. |
| **RE-L02** | Bất kỳ trường trạng thái nào trong `legal_info.* == "unknown"` | **HIGH** | Theo quy tắc pipeline, `"unknown"` xuất hiện khi thông tin pháp lý có đề cập nhưng thiếu căn cứ hoặc **mâu thuẫn giữa các trang/tài liệu**. |
| **RE-L03** | `document_type in ["land_certificate", "deposit_contract", "sale_contract"]` nhưng `legal_info.owner_name is null` | **HIGH** | Không xác định được chủ sở hữu/người đứng tên hợp pháp (hoặc tên chủ giữa GCN và hợp đồng đặt cọc bị lệch nên bị ép về `null`). |
| **RE-L04** | `document_type in ["deposit_contract", "sale_contract"]` và `legal_info.ownership_verified == "not_checked"` | **MEDIUM** | Giao dịch đặt cọc/mua bán nhưng chưa đối chiếu xác minh chủ sở hữu thực tế với cơ quan đăng ký đất đai. |

### 2.2. Nhóm Thông tin Thửa đất & Thời hạn (`RE-PROP`)

| Mã Rule | Điều kiện kích hoạt trên JSON | Mức độ | Ý nghĩa / Rủi ro phát hiện |
| :--- | :--- | :---: | :--- |
| **RE-P01** | `document_type != "other"` nhưng `parcel_number is null` hoặc `map_sheet_number is null` hoặc `area_m2 is null` | **HIGH** | Thiếu định danh cốt lõi của bất động sản (hoặc số thửa/diện tích bị mâu thuẫn giữa Sổ đỏ và Hợp đồng đặt cọc như `case_007`). |
| **RE-P02** | `area_m2 <= 0` hoặc (`residential_area_m2 is not null` và `residential_area_m2 > area_m2`) | **HIGH** | Dữ liệu diện tích phi lý (diện tích đất ở lớn hơn tổng diện tích thửa đất). |
| **RE-P03** | `residential_area_m2 is not null` và `area_m2 > 0`: tỷ lệ `residential_area_m2 / area_m2 < 0.3` (hoặc `residential_area_m2 == 0` khi mua nhà ở) | **MEDIUM** | Đất hỗn hợp có tỷ trọng đất nông nghiệp/cây lâu năm (CLN, LUK...) lớn, giới hạn diện tích được phép xây dựng. |
| **RE-P04** | `land_use_expiry` có chứa năm/ngày hết hạn `< ngày hiện tại` (đã quá hạn) hoặc còn `< 5 năm` | **HIGH / MEDIUM** | Đất hết hạn sử dụng (`HIGH`) hoặc sắp hết hạn sử dụng (`MEDIUM`), rủi ro khi gia hạn/chuyển nhượng. |

### 2.3. Nhóm Giá trị Giao dịch & Đặt cọc (`RE-INV`)

*(Chỉ áp dụng khi `document_type in ["deposit_contract", "sale_contract"]`)*

| Mã Rule | Điều kiện kích hoạt trên JSON | Mức độ | Ý nghĩa / Rủi ro phát hiện |
| :--- | :--- | :---: | :--- |
| **RE-I01** | `asking_price_vnd is null` hoặc `deposit_vnd is null` | **HIGH** | Hợp đồng đặt cọc/mua bán nhưng không rõ giá chuyển nhượng hoặc số tiền cọc. |
| **RE-I02** | `deposit_vnd > asking_price_vnd` hoặc `asking_price_vnd <= 0` | **HIGH** | Số tiền đặt cọc vượt tổng giá bán hoặc giá trị giao dịch bất hợp lệ. |
| **RE-I03** | `deposit_vnd / asking_price_vnd > 0.30` (30%) | **HIGH** | Tỷ lệ đặt cọc quá cao so với thông lệ (thường 5%–15%), rủi ro chiếm dụng vốn lớn trước khi công chứng. |
| **RE-I04** | `payment_deadline is null` hoặc `notarization_deadline is null` | **MEDIUM** | Không chốt ngày thanh toán hoặc hạn chót ra phòng công chứng, dễ bị kéo dài giam cọc. |
| **RE-I05** | `payment_deadline < notarization_deadline` (cả hai ở định dạng `YYYY-MM-DD`) | **HIGH** | Yêu cầu thanh toán hết tiền trước ngày ký công chứng sang tên. |
| **RE-I06** | `penalty_terms is null` | **MEDIUM** | Hợp đồng đặt cọc không quy định điều khoản phạt cọc/bồi thường khi một bên vi phạm. |

---

## 3. Bộ Rule cho Format 2: Hợp đồng Đầu tư (`InvestmentContractAnalysis`)

### 3.1. Nhóm Chủ thể & Dòng tiền Thanh toán (`IC-PARTY`)

| Mã Rule | Điều kiện kích hoạt trên JSON | Mức độ | Ý nghĩa / Rủi ro phát hiện |
| :--- | :--- | :---: | :--- |
| **IC-P01** | `counterparty_name is null` hoặc `investor_name is null` | **HIGH** | Thiếu thông tin định danh pháp nhân nhận đầu tư hoặc nhà đầu tư. |
| **IC-P02** | `counterparty_tax_id is null` hoặc sai định dạng MST (10 hoặc 13 chữ số ở dữ liệu thật) | **HIGH** | Pháp nhân huy động vốn không có Mã số thuế rõ ràng, không thể tra cứu tư cách pháp nhân. |
| **IC-P03** | `payment_recipient_name is not null` và `normalize(payment_recipient_name) != normalize(counterparty_name)` | **HIGH** | **Chuyển tiền cho bên thứ ba / đơn vị thu hộ hoặc tài khoản cá nhân** khác với pháp nhân ký hợp đồng (như `case_006`), nguy cơ lừa đảo hoặc chiếm dụng vốn rất cao. |

### 3.2. Nhóm Lợi nhuận & Dấu hiệu Ponzi / Huy động vốn trái phép (`IC-RET`)

| Mã Rule | Điều kiện kích hoạt trên JSON | Mức độ | Ý nghĩa / Rủi ro phát hiện |
| :--- | :--- | :---: | :--- |
| **IC-R01** | `annual_return_rate >= 20.0` VÀ (`guaranteed_return == true` HOẶC `principal_guaranteed == true`) | **CRITICAL** | **Dấu hiệu Ponzi / Lừa đảo tài chính kinh điển**: Cam kết chắc chắn lãi suất cao bất thường ($\ge 20\%$/năm) kèm bảo toàn vốn gốc. |
| **IC-R02** | `15.0 <= annual_return_rate < 20.0` VÀ `guaranteed_return == true` | **HIGH** | Cam kết lãi suất cố định cao hơn nhiều mặt bằng lãi suất ngân hàng/trái phiếu chuẩn, cần thẩm định dòng tiền và tài sản đảm bảo. |
| **IC-R03** | `annual_return_rate >= 24.0` VÀ `guaranteed_return == false` (VD: ủy thác lợi nhuận mục tiêu 28%/năm như `case_003`) | **MEDIUM** | Lợi nhuận kỳ vọng/mục tiêu rất cao nhưng không cam kết; dễ gây hiểu nhầm cho nhà đầu tư cá nhân nếu không lượng hóa chiến lược. |
| **IC-R04** | `return_type == "fixed"` (hoặc `guaranteed_return == true`) nhưng `annual_return_rate is null` | **HIGH** | Hợp đồng lãi cố định nhưng trường lãi suất bị `null` — dấu hiệu **mâu thuẫn mức lãi suất giữa các điều khoản** (như `case_005`: Điều 3 ghi 12%, Điều 6 ghi 15%). |
| **IC-R05** | `return_type == "unknown"` hoặc `payout_schedule is null` | **MEDIUM** | Không rõ phương thức phân chia lợi nhuận hoặc không có lịch chi trả cụ thể. |

### 3.3. Nhóm Kỳ hạn, Bảo toàn vốn & Điều khoản Rủi ro (`IC-RISK`)

| Mã Rule | Điều kiện kích hoạt trên JSON | Mức độ | Ý nghĩa / Rủi ro phát hiện |
| :--- | :--- | :---: | :--- |
| **IC-K01** | `signed_date is not null` và `maturity_date is not null` và `maturity_date <= signed_date` | **HIGH** | Ngày đáo hạn nhỏ hơn hoặc bằng ngày ký hợp đồng (lỗi logic thời gian nghiêm trọng). |
| **IC-K02** | Loại hợp đồng có kỳ hạn (`contract_type` thuộc nhóm *vay, trái phiếu, ủy thác, hợp tác có thời hạn* hoặc `return_type == "fixed"`) nhưng `maturity_date is null` hoặc `duration is null` | **HIGH** | Thiếu kỳ hạn hoàn vốn hoặc **hai điều khoản quy định kỳ hạn/ngày đáo hạn mâu thuẫn nhau** nên bị pipeline đặt `null` (như `case_005`). |
| **IC-K03** | `principal_guaranteed == true` nhưng `collateral` là `null` hoặc chứa từ khóa phủ định (`"không có tài sản bảo đảm"`, `"không thiết lập tài sản bảo đảm"`) | **MEDIUM** | Cam kết bảo toàn và hoàn trả 100% vốn gốc nhưng **tín chấp hoàn toàn**, rủi ro mất thanh khoản nếu bên vay vỡ nợ. |
| **IC-K04** | `collateral` có đề cập tài sản bảo đảm nhưng chứa từ khóa treo (`"phụ lục"`, `"bổ sung sau"`, `"chưa được giao"`, `"sẽ thông báo"`) | **MEDIUM** | Tài sản bảo đảm mới ghi trên danh nghĩa, chưa có phụ lục định danh/đăng ký giao dịch bảo đảm tại thời điểm ký (như `case_004`). |
| **IC-K05** | `loss_sharing_terms` có tỷ lệ chịu lỗ `% lỗ > % lợi nhuận` (quét regex hai tỷ lệ % trong `purpose`/`investment_asset`/`loss_sharing_terms` hoặc từ `risk_findings`) | **MEDIUM** | Phân bổ lợi nhuận – rủi ro bất cân xứng (như `case_002`: hưởng 35% lãi nhưng gánh 80% lỗ). |
| **IC-K06** | `payout_schedule` chứa từ khóa trì hoãn đơn phương (`"lùi"`, `"gia hạn"`, `"tự quyết định lùi"`, `"tối đa ... ngày"`) | **MEDIUM** | Đối tác nắm quyền đơn phương trì hoãn chi trả lợi nhuận/gốc mà không cần nhà đầu tư đồng ý (như `case_002`). |
| **IC-K07** | `capital_return_conditions is null` VÀ `early_withdrawal_conditions is null` | **MEDIUM** | Không có cả cơ chế hoàn trả vốn gốc cuối kỳ lẫn quyền rút vốn/thoái vốn trước hạn (rủi ro chôn vốn như `case_006`). |
| **IC-K08** | `investment.amount_vnd is null` hoặc `investment.amount_vnd <= 0` | **HIGH** | Không xác định được số tiền đầu tư/góp vốn. |

---

## 4. Rule Tổng hợp `risk_findings` & Chấm điểm (Scoring Engine)

Ngoài các rule kiểm tra trường cấu trúc ở Mục 2 và Mục 3, module Fraud Detection cần hợp nhất với mảng `risk_findings[]` đã được LLM trích xuất kèm bằng chứng (`evidence` / `evidence_text`):

### 4.1. Quy tắc quy đổi điểm rủi ro (`Risk Score`: 0 – 100)

- **Điểm từ Structured Rules (Mục 2 & 3)**:
  - Mỗi rule `CRITICAL`: **+45 điểm**
  - Mỗi rule `HIGH`: **+25 điểm**
  - Mỗi rule `MEDIUM`: **+12 điểm**
  - Mỗi rule `LOW`: **+5 điểm**
- **Điểm cộng thêm từ `risk_findings[]` của LLM** *(chỉ cộng cho các finding không trùng lắp với rule cấu trúc đã bắt, hoặc dùng cơ chế dedup theo nhóm)*:
  - Mỗi finding `severity == "high"`: **+25 điểm**
  - Mỗi finding `severity == "medium"`: **+12 điểm**
  - Mỗi finding `severity == "low"`: **+5 điểm**
- **Giới hạn trần**: `total_score = min(100, sum_points)`.
- **Quy tắc ghi đè (Hard Override)**:
  - Nếu kích hoạt **IC-R01** (Cam kết lãi $\ge 20\%$/năm + bảo toàn vốn) hoặc có $\ge 2$ lỗi `HIGH` về mâu thuẫn dữ kiện cốt lõi (số thửa, chủ sở hữu, lãi suất, kỳ hạn) $\rightarrow$ Ép thẳng lên mức **CRITICAL** (`score >= 80`).

### 4.2. Phân tầng kết luận (`Verdict`)

| Điểm (`Risk Score`) | Mức độ (`Verdict`) | Hành động khuyến nghị trên UI |
| :---: | :---: | :--- |
| **0 – 14** | `SAFE / LOW` | Hồ sơ minh bạch, cấu trúc chuẩn. Chỉ nhắc kiểm tra thủ tục hành chính thông thường. |
| **15 – 39** | `MEDIUM` | Có điều khoản bất lợi hoặc thiếu tài liệu phụ trợ (Phụ lục tài sản, BCTC, quy hoạch). Cần đàm phán lại hoặc yêu cầu bổ sung hồ sơ trước khi xuống tiền. |
| **40 – 69** | `HIGH` | Rủi ro pháp lý/tài chính lớn (mâu thuẫn điều khoản, chuyển tiền qua bên thứ 3 chưa ủy quyền, cọc quá cao, thiếu định danh dự án/thửa đất). **Khuyến nghị tạm dừng giao dịch**. |
| **70 – 100** | `CRITICAL` | Dấu hiệu lừa đảo/huy động vốn trái phép hoặc sai lệch hồ sơ nghiêm trọng. **Cảnh báo đỏ: Không chuyển tiền / Không ký kết**. |

---

## 5. Đề xuất Cấu trúc Output JSON của Module Fraud Detection

Để dễ dàng nối với Frontend và bước tư vấn dòng tiền (`CashflowAnalysis`), output của Rule Engine nên thống nhất cho cả 2 loại tài liệu:

```json
{
  "pipeline_type": "real_estate | investment_contract",
  "risk_score": 62,
  "verdict": "HIGH",
  "triggered_rules": [
    {
      "rule_id": "IC-P03",
      "severity": "high",
      "title": "Bên nhận thanh toán khác với pháp nhân ký hợp đồng",
      "detail": "Hợp đồng ký với 'Công ty CP Mẫu Thử Phát Triển Bến Xanh' nhưng tiền chuyển cho 'Công ty TNHH Mẫu Thử Dịch Vụ Thu Hộ Bến'.",
      "evidence_fields": ["parties.counterparty_name", "parties.payment_recipient_name"]
    }
  ],
  "llm_risk_findings": [],
  "verification_checklist": [
    "Yêu cầu cung cấp văn bản ủy quyền thu hộ hợp lệ giữa bên ký và đơn vị nhận tiền.",
    "Kiểm tra hồ sơ pháp lý quyền sử dụng đất và quyết định chấp thuận chủ trương đầu tư của dự án."
  ]
}
```
