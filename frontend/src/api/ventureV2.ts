import { AuthApiError, getApiBaseUrl } from './auth';
export type RecordV2 = Record<string, any>;
export interface PageV2<T = RecordV2> {
  items: T[];
  next_cursor?: string | null;
}
export interface ProjectV2 extends RecordV2 {
  id: string;
  title: string;
  current_input: InputV2;
  version: number;
  input_revision: number;
  latest_report_id?: string;
  active_experiment_id?: string;
  active_job_id?: string;
}
export interface InputV2 {
  idea_text: string;
  capital_vnd: number;
  weekly_hours: number;
  minimum_reserve_months: number;
  use_saved_cashflow: boolean;
  user_overrides: Record<string, number>;
  schema_version: 2;
}
export interface JobV2 extends RecordV2 {
  id: string;
  state: string;
  stage: string;
  type: string;
  result_ref?: {
    type: string;
    id: string;
    experiment_id?: string;
  };
  error_message?: string;
}
export type CallV2 = <T = RecordV2>(path: string, body?: unknown, method?: string, key?: string) => Promise<T>;

export const keyV2 = (): string => {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID();
  }
  const bytes = new Uint8Array(16);
  if (typeof crypto !== 'undefined' && typeof crypto.getRandomValues === 'function') {
    crypto.getRandomValues(bytes);
  } else {
    for (let i = 0; i < 16; i += 1) bytes[i] = Math.floor(Math.random() * 256);
  }
  bytes[6] = (bytes[6] & 0x0f) | 0x40;
  bytes[8] = (bytes[8] & 0x3f) | 0x80;
  const hex = Array.from(bytes, b => b.toString(16).padStart(2, '0')).join('');
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
};

export async function hashIntent(input: string): Promise<string> {
  if (typeof crypto !== 'undefined' && crypto.subtle && typeof crypto.subtle.digest === 'function') {
    const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(input));
    return Array.from(new Uint8Array(digest), b => b.toString(16).padStart(2, '0')).join('');
  }
  // Deterministic FNV-1a fallback for non-HTTPS origins where crypto.subtle is unavailable.
  let h1 = 0x811c9dc5;
  let h2 = 0x811c9dc5;
  for (let i = 0; i < input.length; i += 1) {
    const ch = input.charCodeAt(i);
    h1 = Math.imul(h1 ^ ch, 0x01000193);
    h2 = Math.imul(h2 ^ (ch + i), 0x01000193);
  }
  return `${(h1 >>> 0).toString(16).padStart(8, '0')}${(h2 >>> 0).toString(16).padStart(8, '0')}`;
}

export async function requestV2<T = RecordV2>(path: string, token?: string, body?: unknown, method = 'GET', key?: string, signal?: AbortSignal): Promise<T> {
  const form = body instanceof FormData;
  const headers: Record<string, string> = {};
  if (token) headers.Authorization = `Bearer ${token}`;
  if (key) headers['Idempotency-Key'] = key;
  if (body !== undefined && !form) headers['Content-Type'] = 'application/json';
  let response: Response;
  try {
    response = await fetch(`${getApiBaseUrl()}/api/venture-v2${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : form ? body : JSON.stringify(body),
      signal
    });
  } catch (error) {
    if (signal?.aborted) throw error;
    throw new AuthApiError('Mất kết nối. Nội dung bạn đang nhập vẫn được giữ; hãy thử lại.', 0, 'network_error');
  }
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    const message = error.message || (typeof error.detail === 'string' ? error.detail : 'Dữ liệu chưa hợp lệ. Kiểm tra trường nhập và thử lại.');
    throw new AuthApiError(message, response.status, error.code || 'v2_error');
  }
  return response.json();
}

export async function exportV2(path: string, token: string, fallbackFilename = 'venture-results.csv'): Promise<void> {
  const response = await fetch(`${getApiBaseUrl()}/api/venture-v2${path}`, {
    headers: {
      Authorization: `Bearer ${token}`
    }
  });
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    const message = error.message || 'Không xuất được dữ liệu. Vui lòng thử lại.';
    throw new AuthApiError(message, response.status, error.code || 'export_error');
  }
  const disposition = response.headers.get('Content-Disposition') || '';
  const match = disposition.match(/filename="?([^"]+)"?/i);
  const filename = match?.[1] || fallbackFilename;
  const url = URL.createObjectURL(await response.blob());
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = filename;
  anchor.click();
  URL.revokeObjectURL(url);
}
export interface FindingV2 {
  label: string;
  value: string | number | null;
  unit: string | null;
  basis: 'user_input' | 'web_source' | 'calculated' | 'assumption' | 'missing';
  source_ids: string[];
  input_refs: string[];
  assumption_ids: string[];
  limitation: string;
}
export interface SectionV2 {
  summary: string;
  findings: FindingV2[];
  unknowns: string[];
}
export interface SourceV2 {
  id: string;
  url: string;
  title: string;
  domain: string;
  accessed_at: string;
  published_at: string | null;
  roles: string[];
}
export interface CalculationV2 {
  calculation_version: string;
  unit: string;
  period: 'week' | 'month';
  variable_cost_vnd: number | null;
  contribution_vnd: number | null;
  break_even_units: number | null;
  target_units: number | null;
  weekly_capacity: number | null;
  capital_required_vnd: number | null;
  missing: string[];
  limitations: string[];
}
export interface ReportV2 extends RecordV2 {
  id: string;
  headline: string;
  input_revision: number;
  input_snapshot: InputV2;
  sections: Record<string, SectionV2>;
  assumptions: string[];
  missing_information: string[];
  quality_status: string;
  calculation: CalculationV2;
  created_at: string;
}
export interface PlanV2 extends RecordV2 {
  id: string;
  version: number;
  previous_version_id: string | null;
  artifacts: {
    sales_copy: string;
    order_form: RecordV2;
    costs: RecordV2;
    metrics: string[];
    tasks: TaskV2[];
  };
  change_reason: string;
  created_at: string;
}
export interface TaskV2 extends RecordV2 {
  title: string;
  status: 'todo' | 'doing' | 'done' | 'blocked';
  due_at: string | null;
  estimated_minutes: number;
  evidence_refs: string[];
  depends_on: string[];
}
