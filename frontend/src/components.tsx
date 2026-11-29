import { Link } from 'react-router-dom';
import { AlertCircle, ArrowRight, FileDigit, Inbox, LoaderCircle } from 'lucide-react';
import { Bar, BarChart, CartesianGrid, Cell, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import type { Analysis, Explanation, Group } from './types';

export const stateNames: Record<string, string> = { queued: 'Đang chờ', validating: 'Kiểm tra định dạng', extracting: 'Trích xuất', predicting: 'Dự đoán', explaining: 'Giải thích', completed: 'Hoàn thành', failed: 'Lỗi', interrupted: 'Bị gián đoạn', ready: 'Sẵn sàng', invalid: 'Không hợp lệ', no_model: 'Chưa có mô hình', running: 'Đang xử lý' };
export const formatTime = (value?: string) => value ? new Date(value).toLocaleString('vi-VN', { hour12: false }) : '—';
export const fmt = (value: unknown, digits = 4) => typeof value === 'number' && Number.isFinite(value) ? value.toLocaleString('vi-VN', { maximumFractionDigits: digits }) : '—';
export const fileSize = (value?: number) => value === undefined ? 'Không có PE gốc' : value < 1024 ? value + ' B' : value < 1048576 ? fmt(value / 1024, 1) + ' KiB' : fmt(value / 1048576, 2) + ' MiB';

export function Pill({ state, children }: { state: string; children?: React.ReactNode }) {
  return <span className={'pill status-' + state}>{!['completed', 'failed', 'interrupted', 'invalid', 'no_model', 'ready'].includes(state) && <LoaderCircle size={12} className="spin" />}{children || stateNames[state] || state}</span>;
}
export function Empty({ title, children, action }: { title: string; children: React.ReactNode; action?: React.ReactNode }) {
  return <div className="empty"><div className="empty-icon"><Inbox size={30} strokeWidth={1.5} /></div><h3>{title}</h3><div className="muted empty-text">{children}</div>{action && <div className="mt-4">{action}</div>}</div>;
}
export function ErrorBox({ error }: { error: unknown }) {
  const e = error as { message?: string; code?: string };
  return <div role="alert" className="alert error"><AlertCircle size={18} /><div><strong>{e?.code || 'Lỗi xử lý'}</strong><p>{e?.message || 'Không đọc được dữ liệu. Vui lòng kiểm tra dịch vụ local.'}</p></div></div>;
}
export function Loading() { return <div className="loading" role="status"><LoaderCircle className="spin" size={18} /> Đang đọc dữ liệu thực tế…</div>; }
export function PageTitle({ eyebrow, title, children, action }: { eyebrow: string; title: string; children?: React.ReactNode; action?: React.ReactNode }) {
  return <div className="page-title"><div><div className="eyebrow">{eyebrow}</div><h1>{title}</h1>{children && <p className="muted">{children}</p>}</div>{action}</div>;
}
export function JsonBlock({ data }: { data: unknown }) { return <pre className="json-block">{JSON.stringify(data, null, 2)}</pre>; }
export function Source({ children }: { children: React.ReactNode }) { return <p className="source">Nguồn: {children}</p>; }

export function AnalysisCard({ item }: { item: Analysis }) {
  const hash = item.sha256 || item.metadata?.sha256;
  return <article className="analysis-card card">
    <div className="file-symbol"><FileDigit size={28} strokeWidth={1.5} /><span>{item.source_kind === 'pe' ? 'PE' : 'JSON'}</span></div>
    <div className="analysis-main"><div className="row between gap-2"><Link className="file-name" to={'/phan-tich/' + item.id}>{item.display_name}</Link><Pill state={item.error?.code === 'INVALID_PE' ? 'invalid' : item.status} /></div>
      <div className="hash-line mono">{hash ? hash.slice(0, 24) + '…' : 'Nguồn đặc trưng · không có binary PE'}</div>
      <div className="card-meta"><span>{fileSize(item.size ?? item.metadata?.size)}</span><span>{item.model_id || 'Chỉ kiểm tra metadata'}</span><span>{formatTime(item.created_at)}</span></div>
      <div className="row between card-bottom"><span className="caption muted">{item.source_kind === 'pe' ? 'Phân tích tĩnh tệp' : 'Phân tích từ đặc trưng'} · {item.provenance?.environment || '—'}</span><Link className="text-link" to={'/phan-tich/' + item.id}>Chi tiết <ArrowRight size={14} /></Link></div>
    </div>
    {item.prediction && <div className={'card-score ' + (item.prediction.label === 1 ? 'danger-text' : 'green-text')}><strong>{fmt(item.prediction.score)}</strong><span>{item.prediction.label_text}</span><small>Điểm chưa hiệu chuẩn</small></div>}
  </article>;
}

export function GroupChart({ groups, zero, source, isGlobal = false }: { groups: Group[]; zero?: boolean; source: string; isGlobal?: boolean }) {
  if (zero) return <Empty title="Không có đóng góp khác 0">Tổng độ lớn SHAP bằng 0; tỷ trọng nhóm không xác định.</Empty>;
  return <><div className="chart" aria-label="Tỷ trọng độ lớn SHAP theo nhóm"><ResponsiveContainer width="100%" height={230}><BarChart data={groups} layout="vertical" margin={{ left: 0, right: 30, top: 4, bottom: 0 }}><CartesianGrid strokeDasharray="3 3" horizontal={false} stroke="#e5e7eb" /><XAxis type="number" domain={[0, 100]} unit="%" tick={{ fontSize: 11 }} /><YAxis type="category" dataKey="label" width={110} tick={{ fontSize: 12 }} /><Tooltip formatter={(v) => fmt(v, 2) + '% độ lớn'} /><Bar dataKey="magnitude_percent" name="Tỷ trọng độ lớn" fill="#197e25" radius={[0, 4, 4, 0]} barSize={20} isAnimationActive={false} /></BarChart></ResponsiveContainer></div>
    <div className="table-scroll"><table><thead><tr><th>Nhóm</th><th>{isGlobal ? 'Trung bình độ lớn C' : 'Độ lớn A'}</th><th>{isGlobal ? 'Trung bình tổng có hướng S' : 'Tổng có hướng S'}</th></tr></thead><tbody>{groups.map(g => <tr key={g.id}><td>{g.label}</td><td>{fmt(g.mean_absolute_sum)}</td><td className={g.signed_sum > 0 ? 'danger-text' : g.signed_sum < 0 ? 'blue-text' : ''}>{g.signed_sum > 0 ? '+' : ''}{fmt(g.signed_sum)}</td></tr>)}</tbody></table></div><Source>{source}; tỷ trọng độ lớn không phải xác suất, không phải quan hệ nhân quả. S có đơn vị log-odds.</Source></>;
}

export function LocalExplanation({ value, source }: { value?: Explanation; source: string }) {
  if (!value || ['pending', 'processing'].includes(value.status)) return <div className="card"><Loading /></div>;
  if (value.status === 'failed') return <div className="card"><h2>Giải thích chưa có</h2><ErrorBox error={value.error} /><p className="muted">Kết quả prediction đã tính được vẫn được giữ nguyên.</p></div>;
  if (value.status !== 'available') return <div className="card"><Empty title="Chưa có giải thích">{value.reason || 'TreeSHAP chỉ được tính khi có model và prediction hợp lệ.'}</Empty></div>;
  const data = value.top_features?.slice(0, 15).map(f => ({ ...f, short_name: f.name.length > 29 ? f.name.slice(0, 27) + '…' : f.name })) || [];
  return <><section className="card"><div className="section-title"><h2>Vì sao có điểm dự đoán này?</h2><span className="pill neutral">TreeSHAP · log-odds</span></div><p className="muted">Đóng góp dương tăng raw margin mã độc; đóng góp âm giảm raw margin. Mỗi thanh là một chiều đặc trưng.</p>
    <div className="equation"><span>Giá trị cơ sở <b>{fmt(value.base_value)}</b></span><span>+</span><span>Tổng SHAP <b>{fmt(value.sum_shap)}</b></span><span>=</span><span>Raw margin <b>{fmt(value.explained_output)}</b></span></div>
    <p className="caption green-text">{value.additivity_checked ? '✓ Đã kiểm tra additivity với đầu ra model' : 'Chưa kiểm chứng additivity'}</p>
    <div className="chart"><ResponsiveContainer width="100%" height={Math.max(220, data.length * 27)}><BarChart data={data} layout="vertical" margin={{ left: 0, right: 20 }}><CartesianGrid strokeDasharray="3 3" horizontal={false} /><XAxis type="number" tick={{ fontSize: 11 }} /><YAxis type="category" dataKey="short_name" width={202} tick={{ fontSize: 10 }} /><Tooltip labelFormatter={(_, p) => p?.[0]?.payload?.name || ''} formatter={(v) => fmt(v, 6) + ' log-odds'} /><ReferenceLine x={0} stroke="#6b6d70" /><Bar dataKey="shap" name="Đóng góp SHAP" isAnimationActive={false} barSize={16}>{data.map(f => <Cell key={f.index} fill={f.shap >= 0 ? '#ce1736' : '#034eb1'} />)}</Bar></BarChart></ResponsiveContainer></div>
    <div className="legend"><span className="danger-text">● Tăng điểm mã độc</span><span className="blue-text">● Giảm điểm mã độc</span></div><Source>{source}; model_output=raw, đơn vị log-odds. Bin băm có thể va chạm; không suy ngược chắc chắn một API.</Source></section>
    {value.group_shap && <section className="card"><h2>Năm nhóm đóng góp như thế nào?</h2><p className="muted">Tỷ trọng dựa trên tổng trị tuyệt đối SHAP; chiều tác động được trình bày riêng.</p><GroupChart groups={value.group_shap.groups} zero={value.group_shap.status === 'no_nonzero_contribution'} source={source} /></section>}</>;
}
