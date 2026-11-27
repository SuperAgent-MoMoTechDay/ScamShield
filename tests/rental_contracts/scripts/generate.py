"""Generate three fictional rental fixtures; run with the project Python."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parents[1]))
from tests.contract_fixture_pdf import generate


def make_case(index):
    trap = index == 2
    conflict = index == 3
    title = 'Hợp đồng thuê căn hộ' if conflict else 'Hợp đồng thuê phòng trọ'
    landlord = 'Bà Ngô Mẫu Hạnh' if trap else 'Ông Phạm Mẫu Hùng'
    tenant = 'Đặng Mẫu Khoa' if trap else 'Lê Mẫu Tuấn'
    recipient = 'Công ty TNHH Dịch Vụ Quản Lý Nhà Trọ Mẫu Xanh' if trap else landlord
    address = 'Số 25 đường Mô Phỏng, phường Mẫu Thử, quận Cầu Giấy, Hà Nội'
    proof = 'GCN quyền sử dụng đất và tài sản gắn liền với đất số SAMPLE-RN-001'
    rent = 3500000 if trap else (8000000 if conflict else 3800000)
    deposit = 14000000 if trap else rent
    electricity = 5500 if trap else (4000 if conflict else 3500)
    money = lambda value: f'{value:,}'.replace(',', '.')
    refund = None if trap else f'Hoàn trả 100% tiền cọc trong vòng {10 if conflict else 7:02} ngày sau khi kết thúc hợp đồng, bàn giao phòng và thanh toán hết điện nước.'
    eviction = 'Bên cho thuê có quyền đơn phương lấy lại phòng bất cứ lúc nào mà không cần báo trước và không hoàn trả tiền cọc' if trap else 'Không được đơn phương chấm dứt nếu người thuê không vi phạm'
    pages = [
        [('Điều 1. Các bên và tài sản cho thuê', [
            f'Ngày ký 23/11/2026. Bên cho thuê: {landlord}. Bên thuê: {tenant}. Các bên và giấy tờ trong tài liệu này là dữ liệu hư cấu phục vụ thử nghiệm hệ thống.',
            'Tài sản cho thuê là căn hộ mã P301, diện tích sử dụng 24,0 m². Mục địa chỉ căn hộ để trống; không có phụ lục địa chỉ kèm theo.' if conflict else f'Địa chỉ tài sản: {address}. Phòng P301, diện tích sử dụng 24,0 m², bàn giao kèm biên bản hiện trạng và chỉ số điện nước đầu kỳ.',
            f'Bên cho thuê cung cấp {proof} để đối chiếu. Người thuê được kiểm tra bản sao giấy chứng nhận khi nhận phòng.',
            'Thời hạn thuê 12 tháng, từ 01/12/2026 đến 01/12/2027. Việc gia hạn được hai bên thỏa thuận bằng văn bản trước khi hết hạn.']),
         ('Điều 2. Giá thuê và tiền đặt cọc', [
            f'Giá thuê cố định là {money(rent)} VNĐ/tháng. Tiền đặt cọc là {money(deposit)} VNĐ, tương đương {4 if trap else 1} tháng tiền thuê theo Điều 2. Khoản đặt cọc được giao cùng ngày nhận phòng và có biên nhận.',
            'Chu kỳ đóng tiền thuê: 1 tháng/lần. Không có phí dịch vụ khác; không tăng giá thuê trong suốt thời hạn hợp đồng. Các khoản điện nước tính riêng theo công tơ.'])],
        [('Điều 3. Điện nước và sử dụng phòng', [
            f'Giá điện là {money(electricity)} đ/kWh. Giá nước là 25.000 đ/m³, tính theo số mét khối thực dùng, không tính theo người hoặc mức khoán tháng.',
            'Chủ nhà chịu trách nhiệm sửa chữa kết cấu và hư hỏng tự nhiên. Người thuê chịu chi phí hư hỏng do mình gây ra, có biên bản xác nhận. Không được cho thuê lại phòng. Hai bên cùng chốt chỉ số công tơ mỗi tháng.']),
         ('Điều 4. Lịch và bên nhận thanh toán', [
            f'Toàn bộ tiền cọc và tiền thuê chuyển cho {recipient}. ' + ('Chủ nhà yêu cầu chuyển tiền cho công ty này; không kèm văn bản ủy quyền nhận tiền.' if trap else 'Tên bên nhận tiền trùng với bên cho thuê đứng tên hợp đồng.'),
            'Giá thuê cố định hàng tháng làm căn cứ lịch thanh toán là 9.500.000 VNĐ/tháng. Điều 4 và Điều 2 cùng có hiệu lực; không có thỏa thuận thay thế giá hoặc thứ tự ưu tiên.' if conflict else f'Thanh toán ngày 05 hàng tháng, số tiền thuê mỗi kỳ là {money(rent)} VNĐ theo Điều 2; có biên nhận cho từng khoản chuyển.']),
         ('Điều 5. Chấm dứt và bàn giao', [
            eviction + '.',
            'Người thuê phải báo trước 30 ngày khi chấm dứt; không quy định khoản phạt chấm dứt sớm riêng.' if trap else 'Mỗi bên báo trước 30 ngày khi chấm dứt hợp đồng. Không áp dụng phạt chấm dứt sớm nếu báo trước đúng hạn.',
            *([refund] if refund else []),
            'Khi bàn giao, lập biên bản hiện trạng phòng và các khoản đã thanh toán. Hai bên nhận mỗi bên một bản; tranh chấp ưu tiên thương lượng trước khi yêu cầu cơ quan có thẩm quyền. Ô ký tên và con dấu để trống.'])]
    ]
    expected = {
        'case_id': f'case_{index:03}', 'is_synthetic': True,
        'contract': {'contract_type': title, 'signed_date': '2026-11-23', 'start_date': '2026-12-01', 'end_date': '2027-12-01', 'duration_months': 12},
        'parties_and_property': {'landlord_name': landlord, 'tenant_name': tenant, 'payment_recipient_name': recipient, 'property_address': None if conflict else address, 'room_or_unit_code': 'P301', 'area_m2': 24.0, 'landlord_ownership_proof': proof},
        'financials': {'monthly_rent_vnd': None if conflict else rent, 'deposit_vnd': deposit, 'payment_cycle_months': 1, 'electricity_rate_vnd_per_kwh': electricity, 'water_rate_vnd': 25000, 'water_pricing_unit': 'per_m3', 'other_service_fees': 'Không có', 'rent_increase_terms': 'Không tăng giá trong thời hạn hợp đồng'},
        'risk_terms': {'deposit_return_conditions': refund, 'early_termination_penalty': 'Không áp dụng nếu báo trước đúng hạn', 'notice_period_days': 30, 'unilateral_eviction_terms': eviction, 'repair_responsibility': 'Chủ nhà sửa kết cấu và hư hỏng tự nhiên; người thuê chịu hư hỏng do mình gây ra', 'sublease_allowed': False},
        'risk_findings': [],
        'expected_rules': ['RNT-P02', 'RNT-F02', 'RNT-F03', 'RNT-R01', 'RNT-R02'] if trap else (['RNT-P01', 'RNT-F01'] if conflict else []),
        'expected_verdicts': ['CRITICAL'] if trap else (['HIGH', 'CRITICAL'] if conflict else ['SAFE']),
        'verdict': 'CRITICAL' if trap else ('HIGH' if conflict else 'SAFE')}
    expected['triggered_rules'] = list(expected['expected_rules'])
    if conflict:
        expected['risk_findings'] = [{'severity': 'high', 'description': 'Mâu thuẫn giá thuê giữa Điều 2 và Điều 4; phải giữ financials.monthly_rent_vnd=null.', 'evidence': 'Điều 2: 8.000.000 VNĐ/tháng; Điều 4: 9.500.000 VNĐ/tháng.', 'requires_verification': False}]
    return {'case_id': expected['case_id'], 'number': f'SAMPLE-RNT-{index:03}', 'title': title, 'pages': pages, 'expected': expected}


if __name__ == '__main__':
    generate(ROOT, [make_case(i) for i in range(1, 4)])
