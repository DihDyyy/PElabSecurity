import { FormEvent, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { ChevronLeft, ChevronRight, RotateCcw, Search } from 'lucide-react';
import { useReadiness } from '../App';
import { api } from '../api';
import type { Page } from '../types';
import { AnalysisCard, Empty, ErrorBox, Loading, PageTitle } from '../components';

export default function HistoryPage() {
  const [params, setParams] = useSearchParams();
  const [search, setSearch] = useState(params.get('q') || '');
  const ready = useReadiness();
  const page = Number(params.get('page') || 1);
  const current = new URLSearchParams(params); current.set('page_size', '10');
  const query = useQuery({ queryKey: ['analyses', current.toString()], queryFn: () => api<Page>('/analyses?' + current), refetchInterval: 7000 });
  function update(key: string, value: string) { const next = new URLSearchParams(params); value ? next.set(key, value) : next.delete(key); if (key !== 'page') next.set('page', '1'); setParams(next); }
  function submit(e: FormEvent) { e.preventDefault(); update('q', search); }
  const totalPages = Math.max(1, Math.ceil((query.data?.total || 0) / 10));
  return <><PageTitle eyebrow="DỮ LIỆU THỰC TẾ / SQLITE" title="Lịch sử phân tích">Tra cứu kết quả, xem nguồn gốc và xuất báo cáo của từng lần phân tích.</PageTitle><section className="card filters"><form className="filter-search" onSubmit={submit}><Search size={17} /><input aria-label="Tìm tên hoặc SHA-256" placeholder="Tên tệp hoặc SHA-256" value={search} onChange={e => setSearch(e.target.value)} /><button className="btn secondary" type="submit">Tìm</button></form><div className="filter-grid"><label>Mô hình<select aria-label="Lọc mô hình" value={params.get('model_id') || ''} onChange={e => update('model_id', e.target.value)}><option value="">Tất cả mô hình</option>{ready.data?.models.map(m => <option key={m.id} value={m.id}>{m.id}</option>)}</select></label><label>Trạng thái<select aria-label="Lọc trạng thái" value={params.get('status') || ''} onChange={e => update('status', e.target.value)}><option value="">Tất cả trạng thái</option><option value="completed">Hoàn thành</option><option value="queued">Đang chờ</option><option value="extracting">Đang trích xuất</option><option value="predicting">Đang dự đoán</option><option value="explaining">Đang giải thích</option><option value="failed">Lỗi</option><option value="interrupted">Bị gián đoạn</option></select></label><label>Nhãn dự đoán<select aria-label="Lọc nhãn" value={params.get('label') || ''} onChange={e => update('label', e.target.value)}><option value="">Tất cả / chưa có nhãn</option><option value="0">Lành tính</option><option value="1">Mã độc</option></select></label><label>Từ ngày<input aria-label="Từ ngày" type="date" value={params.get('since')?.slice(0, 10) || ''} onChange={e => update('since', e.target.value ? e.target.value + 'T00:00:00+00:00' : '')} /></label><label>Đến ngày<input aria-label="Đến ngày" type="date" value={params.get('until')?.slice(0, 10) || ''} onChange={e => update('until', e.target.value ? e.target.value + 'T23:59:59+00:00' : '')} /></label><button className="btn secondary" onClick={() => { setParams({}); setSearch(''); }}><RotateCcw size={14} />Đặt lại</button></div><small className="muted">Bộ lọc ngày dùng UTC để thống nhất timestamp trong báo cáo.</small></section>
    <div className="section-title mt-6"><h2>{query.data ? query.data.total + ' kết quả' : 'Kết quả'}</h2><span className="caption muted">Mỗi trang tối đa 10 lần phân tích</span></div>{query.isLoading ? <Loading /> : query.isError ? <ErrorBox error={query.error} /> : query.data?.items.length ? <div className="stack tight">{query.data.items.map(item => <AnalysisCard key={item.id} item={item} />)}</div> : <section className="card"><Empty title="Không có kết quả phù hợp">Lịch sử hiện trống hoặc chưa có lần phân tích khớp bộ lọc. Không có dữ liệu được seed.</Empty></section>}
    <div className="pagination"><button className="btn secondary" disabled={page <= 1} onClick={() => update('page', String(page - 1))}><ChevronLeft size={15} />Trước</button><span>Trang {page} / {totalPages}</span><button className="btn secondary" disabled={page >= totalPages} onClick={() => update('page', String(page + 1))}>Sau<ChevronRight size={15} /></button></div></>;
}
