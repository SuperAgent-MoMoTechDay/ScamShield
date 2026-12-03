import { useState, type ReactNode } from 'react';
import { WarningCircle } from '@phosphor-icons/react';
import type { CallV2, RecordV2 } from '../../api/ventureV2';
import type { BadgeTone } from '../workspace/StatusBadge';

export const money = (value: unknown) =>
  typeof value === 'number' && Number.isFinite(value)
    ? `${Math.round(value).toLocaleString('vi-VN')} ₫`
    : 'Chưa rõ';

export const labels: Record<string, string> = {
  first_customers: 'Khách hàng đầu tiên và nhu cầu',
  competition: 'Đối thủ và lựa chọn thay thế',
  sourcing: 'Nguồn hàng và điều kiện bắt đầu',
  unit_economics: 'Hiệu quả mỗi đơn và ngưỡng đạt',
  working_capital: 'Vốn ứng trước và dòng tiền',
  study_schedule: 'Khả năng làm trong lịch học',
  customer_acquisition: 'Cách tiếp cận khách đầu tiên',
  next_experiment: 'Điều chưa biết và phép thử tiếp theo',
};

export const kindLabels: Record<string, string> = {
  exposure: 'Tiếp cận',
  like: 'Lượt thích',
  compliment: 'Lời khen',
  inquiry: 'Hỏi thêm',
  purchase_intent: 'Ý định mua',
  order: 'Đặt hàng',
  payment: 'Thanh toán',
  cancellation: 'Hủy đơn',
  refund: 'Hoàn tiền',
  fulfillment: 'Đã giao xong',
};

export const blockers: Record<string, string> = {
  cannot_reach_customers: 'Chưa tìm được khách để hỏi',
  cannot_start_conversation: 'Không biết bắt đầu cuộc trò chuyện',
  not_enough_time: 'Không đủ thời gian thực hiện',
  cost_increase: 'Chi phí cao hơn dự kiến',
  changed_idea: 'Đã thay đổi ý tưởng kinh doanh',
};

export const orderStatusLabels: Record<string, { label: string; tone: BadgeTone }> = {
  pending: { label: 'Chờ xác nhận', tone: 'warning' },
  confirmed: { label: 'Đã xác nhận', tone: 'accent' },
  fulfilled: { label: 'Đã giao xong', tone: 'positive' },
  cancelled: { label: 'Đã hủy', tone: 'danger' },
};

export const paymentStatusLabels: Record<string, { label: string; tone: BadgeTone }> = {
  unpaid: { label: 'Chưa thanh toán', tone: 'neutral' },
  partial: { label: 'Thanh toán một phần', tone: 'warning' },
  paid: { label: 'Đã thanh toán đủ', tone: 'positive' },
  refunded: { label: 'Đã hoàn tiền', tone: 'danger' },
};

export const executionStatusLabels: Record<string, string> = {
  not_started: 'Chưa bắt đầu thực hiện',
  in_progress: 'Đang thực hiện',
  has_results: 'Đã có kết quả thực tế',
};

export const hypothesisLabels: Record<string, { label: string; tone: BadgeTone }> = {
  supported: { label: 'Được củng cố trong mẫu thử', tone: 'positive' },
  contradicted: { label: 'Có bằng chứng ngược lại', tone: 'danger' },
  unclear: { label: 'Tín hiệu chưa đủ rõ', tone: 'warning' },
  not_tested: { label: 'Chưa được kiểm chứng', tone: 'neutral' },
};

export const basisMeta: Record<string, { label: string; tone: BadgeTone }> = {
  user_input: { label: 'Bạn cung cấp', tone: 'accent' },
  web_source: { label: 'Nguồn web', tone: 'positive' },
  calculated: { label: 'Hệ thống tính', tone: 'accent' },
  assumption: { label: 'Giả định cần thử', tone: 'warning' },
  missing: { label: 'Chưa đủ dữ liệu', tone: 'neutral' },
};

export interface ToolProps {
  call: CallV2;
  base: string;
  experiment: RecordV2;
  plan: RecordV2 | null;
  onReload: () => Promise<void>;
  onJob: (job: RecordV2) => void;
}

export function useAction() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  async function run(action: () => Promise<unknown>) {
    setBusy(true);
    setError('');
    try {
      await action();
    } catch (e) {
      if (!(e instanceof Error && e.name === 'AbortError')) {
        setError(e instanceof Error ? e.message : 'Không hoàn tất thao tác.');
      }
    } finally {
      setBusy(false);
    }
  }

  return {
    busy,
    error,
    clearError: () => setError(''),
    run,
    status: error ? (
      <div className="ws-callout is-danger" role="alert">
        <WarningCircle size={18} weight="fill" aria-hidden="true" />
        <div className="ws-callout-body">
          <span>{error}</span>
        </div>
      </div>
    ) : null,
  };
}

export function Notice({ children }: { children: ReactNode }) {
  return (
    <div className="ws-callout is-accent" role="status">
      <div className="ws-callout-body">{children}</div>
    </div>
  );
}

export function localDateTime(value: string | null | undefined) {
  if (!value) return '';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return '';
  return new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
}

export const costLabels: Record<string, string> = {
  price_vnd: 'Giá bán / đơn',
  unit_cost_vnd: 'Giá vốn / đơn',
  packaging_vnd: 'Đóng gói / đơn',
  fees_vnd: 'Phí thanh toán / sàn',
  shipping_vnd: 'Trợ giá giao hàng',
  acquisition_vnd: 'Tìm khách / đơn',
  loss_vnd: 'Hao hụt / đơn',
  fixed_cost_vnd: 'Chi cố định / kỳ',
  income_target_vnd: 'Thu nhập mục tiêu',
  reserve_vnd: 'Dự phòng kinh doanh',
  weekly_hours: 'Giờ mỗi tuần',
  acquisition_hours: 'Giờ tìm khách',
  preparation_hours: 'Giờ chuẩn bị',
  hours_per_unit: 'Giờ phục vụ / đơn',
};
