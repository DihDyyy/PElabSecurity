import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import App from './App';
import { api, ApiError } from './api';

// Chỉ mock hợp đồng phần mềm; không seed/history/model dùng trong ứng dụng.
const readiness = { service_ready: true, status: 'degraded', mode: 'development', environment: 'host-known-benign', extractor: { ready: false, reason: 'Thiếu thư viện trích xuất.' }, schema: { ready: false, id: null, hash: null, dimension: null }, models: [], inference_ready: false, metadata_ready: false, analyses: { total: 0, by_status: {} }, experiment_count: 0, frontend: { built: true, mode: 'development' }, max_upload_bytes: 20971520, next_step: 'Cần huấn luyện bằng dữ liệu riêng.' };
function response(value: unknown, status = 200) { return new Response(JSON.stringify(value), { status, headers: { 'Content-Type': 'application/json' } }); }
function mount(path = '/') { return render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })}><MemoryRouter initialEntries={[path]}><App /></MemoryRouter></QueryClientProvider>); }
beforeEach(() => { vi.restoreAllMocks(); vi.stubGlobal('fetch', vi.fn(async (url: string) => url.endsWith('/readiness') ? response(readiness) : url.includes('/analyses') ? response({ items: [], total: 0, page: 1, page_size: 10 }) : response({ items: [] }))); });
describe('Trạng thái trống và lỗi', () => {
  it('shows real zero counts and no invented history or scores', async () => {
    mount();
    expect(await screen.findByText('Chưa có lần phân tích nào')).toBeTruthy();
    expect(screen.getByText('Chưa có mô hình')).toBeTruthy();
    expect(screen.queryByText('0,99')).toBeNull();
    expect(screen.getAllByText('0').length).toBeGreaterThan(0);
  });
  it('disables upload inference without extractor/model with an explanation', async () => {
    mount('/phan-tich');
    await screen.findByText('Thiếu thư viện trích xuất.');
    const button = screen.getByRole('button', { name: /Kiểm tra metadata/ }) as HTMLButtonElement;
    expect(button.disabled).toBe(true);
    expect(screen.getByText('Bộ trích xuất chưa sẵn sàng.')).toBeTruthy();
    expect(screen.getByText('MODEL_REQUIRED')).toBeTruthy();
    expect(screen.getByText('PELAB_MODEL_DIR')).toBeTruthy();
  });
  it('validates file size before transmitting', async () => {
    mount('/phan-tich');
    const input = screen.getByLabelText('Chọn tệp PE');
    const file = new File(['plain non-PE software test'], 'khong-phai-pe.txt');
    Object.defineProperty(file, 'size', { value: 30 * 1048576 });
    fireEvent.change(input, { target: { files: [file] } });
    expect(await screen.findByRole('alert')).toBeTruthy();
    expect(screen.getByText('FILE_TOO_LARGE')).toBeTruthy();
    expect(vi.mocked(fetch).mock.calls.every(([, options]) => !options || (options as RequestInit).method !== 'POST')).toBe(true);
  });
  it('shows backend errors in Vietnamese', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('network')));
    mount('/lich-su');
    expect((await screen.findAllByText(/Không kết nối được backend/)).length).toBeGreaterThan(0);
  });
  it('keeps evaluation empty until pipeline results exist', async () => {
    mount('/danh-gia');
    expect(await screen.findByText('Chưa có kết quả đánh giá')).toBeTruthy();
    expect(screen.queryByText('Confusion matrix')).toBeNull();
  });
});
it('uploads text as a software-only input, polls real API states and links reports', async () => {
  let polled = 0;
  const contract = { id: 'software-only', display_name: '<script>name</script>', source_kind: 'pe', created_at: '2025-01-01T00:00:00Z', updated_at: '2025-01-01T00:00:00Z', model_id: null, prediction: null, provenance: { environment: 'software-test' }, explanation: { status: 'not_requested', reason: 'Không chọn model.' }, events: [{ state: 'queued', at: '2025-01-01T00:00:00Z' }] };
  vi.stubGlobal('fetch', vi.fn(async (url: string, options?: RequestInit) => {
    if (url.endsWith('/readiness')) return response({ ...readiness, metadata_ready: true, extractor: { ready: true } });
    if (options?.method === 'POST') return response({ id: 'software-only', status: 'queued' }, 202);
    if (url.includes('/analyses/software-only')) { polled++; return response({ ...contract, status: polled === 1 ? 'extracting' : 'completed', metadata: polled === 1 ? undefined : { parser_status: 'software-check', feature_count: 10 } }); }
    return response({ items: [], total: 0 });
  }));
  mount('/phan-tich');
  await screen.findByText('Backend hoạt động');
  fireEvent.change(screen.getByLabelText('Chọn tệp PE'), { target: { files: [new File(['non-PE contract test only'], 'test.txt')] } });
  fireEvent.click(screen.getByRole('checkbox'));
  await waitFor(() => expect((screen.getByRole('button', { name: /Kiểm tra metadata/ }) as HTMLButtonElement).disabled).toBe(false));
  fireEvent.click(screen.getByRole('button', { name: /Kiểm tra metadata/ }));
  await screen.findByText('<script>name</script>');
  await waitFor(() => expect(screen.getByText('Hoàn thành')).toBeTruthy(), { timeout: 4000 });
  expect(polled).toBeGreaterThanOrEqual(2);
  expect(screen.getByRole('link', { name: 'HTML' }).getAttribute('href')).toContain('format=html');
  expect(document.querySelector('script')?.textContent || '').not.toContain('name');
  expect(screen.getByText('Chưa có kết quả dự đoán')).toBeTruthy();
});
it('maps structured backend errors to stable codes', async () => {
  vi.stubGlobal('fetch', vi.fn(async () => response({ error: { code: 'SCHEMA_MISMATCH', message: 'Schema không khớp.' } }, 409)));
  await expect(api('/analyses/features', { method: 'POST' })).rejects.toMatchObject({ code: 'SCHEMA_MISMATCH', status: 409 });
});

it('reads reduction criteria and measured baseline from the run contract', async () => {
  // Chỉ spy hợp đồng trong RAM, không lưu artifact thực nghiệm hoặc seed vào app.
  const run = { run_id: 'software-contract-reduction', kind: 'reduction', status: 'completed', created_at: '2025-01-01T00:00:00Z',
    dataset: 'RAM software contract only', model_id: 'RAM-only', achieved: false, notice: 'Kiểm tra hợp đồng giao diện.', rows: [],
    criteria: { reduction_range: [.2, .4], maximum_f1_drop: .02, maximum_validation_fpr: .025 },
    baseline: { model_id: 'RAM-only-baseline', feature_count: 10, f1: .5, threshold: .5 } };
  vi.stubGlobal('fetch', vi.fn(async (url: string) => url.endsWith('/readiness') ? response(readiness)
    : url.endsWith('/experiments') ? response({ items: [run] }) : url.includes('/experiments/') ? response(run) : response({ items: [] })));
  mount('/thuc-nghiem');
  const criteria = await screen.findByText(/Tiêu chí run:/);
  expect(criteria.textContent).toContain('20–40%');
  expect(criteria.textContent).toContain('0,02');
  expect(criteria.textContent).toContain('2,5%');
  expect(screen.getByText('Đối chứng cùng ngân sách')).toBeTruthy();
});
