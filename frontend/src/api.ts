export class ApiError extends Error {
  constructor(public code: string, message: string, public status: number) { super(message); }
}
export async function api<T>(path: string, options?: RequestInit): Promise<T> {
  let response: Response;
  try { response = await fetch('/api' + path, options); }
  catch { throw new ApiError('BACKEND_UNREACHABLE', 'Không kết nối được backend. Kiểm tra dịch vụ tại 127.0.0.1:8000.', 0); }
  if (!response.ok) {
    const value = await response.json().catch(() => null);
    throw new ApiError(value?.error?.code || 'HTTP_ERROR', value?.error?.message || 'Yêu cầu thất bại. Thử lại sau khi kiểm tra backend.', response.status);
  }
  return response.status === 204 ? undefined as T : response.json();
}
export const terminal = (state?: string) => ['completed', 'failed', 'interrupted'].includes(state || '');
