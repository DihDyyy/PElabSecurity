import { ChangeEvent, DragEvent, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { ArrowRight, Braces, FileCheck2, FileUp, Info, Upload, X } from 'lucide-react';
import { useReadiness } from '../App';
import { api, ApiError } from '../api';
import { ErrorBox, fileSize, PageTitle, Pill } from '../components';

export default function Analyze() {
  const readiness = useReadiness();
  const r = readiness.data;
  const models = r?.models.filter(m => m.status === 'ready') || [];
  const [kind, setKind] = useState<'pe' | 'features'>('pe');
  const [file, setFile] = useState<File | null>(null);
  const [model, setModel] = useState('');
  const [ack, setAck] = useState(false);
  const [drag, setDrag] = useState(false);
  const [error, setError] = useState<Error | null>(null);
  const navigate = useNavigate();
  const client = useQueryClient();
  const host = r?.environment !== 'vm-isolated';
  const limit = kind === 'features' ? Math.min(r?.max_upload_bytes || 20971520, 2097152) : r?.max_upload_bytes || 20971520;
  function choose(f: File | null) {
    setError(null); setFile(null);
    if (!f) return;
    if (f.size === 0) { setError(new ApiError('INVALID_UPLOAD', 'Tệp rỗng. Chọn dữ liệu do bạn chuẩn bị riêng.', 422)); return; }
    if (f.size > limit) { setError(new ApiError('FILE_TOO_LARGE', 'Tệp vượt giới hạn ' + fileSize(limit) + '.', 413)); return; }
    setFile(f);
  }
  function drop(e: DragEvent) { e.preventDefault(); setDrag(false); if (e.dataTransfer.files.length !== 1) { setError(new Error('Mỗi lần chỉ tiếp nhận một tệp.')); return; } choose(e.dataTransfer.files[0]); }
  function switchKind(value: 'pe' | 'features') { setKind(value); setFile(null); setError(null); }
  const mutation = useMutation({ mutationFn: async () => {
    if (!file) throw new Error('Chưa chọn tệp.');
    if (kind === 'pe') return api<{ id: string }>('/analyses?' + new URLSearchParams({ ...(model ? { model_id: model } : {}), known_benign: String(ack) }), { method: 'POST', headers: { 'Content-Type': 'application/octet-stream', 'X-File-Name': encodeURIComponent(file.name) }, body: file });
    let value: any;
    try { value = JSON.parse(await file.text()); } catch { throw new ApiError('INVALID_FEATURE_JSON', 'JSON không hợp lệ; không dùng NaN/Infinity.', 422); }
    if (!Array.isArray(value.vector) || !value.vector.every((x: unknown) => typeof x === 'number' && Number.isFinite(x))) throw new ApiError('INVALID_FEATURE_JSON', 'vector phải là mảng số hữu hạn.', 422);
    if (r?.schema.dimension && value.vector.length !== r.schema.dimension) throw new ApiError('SCHEMA_MISMATCH', 'Số chiều không khớp schema gốc. Không tự cắt/chèn chiều.', 422);
    return api<{ id: string }>('/analyses/features', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ ...value, model_id: model }) });
  }, onSuccess: result => { client.invalidateQueries({ queryKey: ['readiness'] }); client.invalidateQueries({ queryKey: ['analyses'] }); navigate('/phan-tich/' + result.id); } });
  const disabledReason = !r ? 'Cần kết nối backend.' : kind === 'pe' && !r.metadata_ready ? 'Bộ trích xuất chưa sẵn sàng.' : kind === 'features' && (!r.schema.ready || !model) ? 'Cần schema và mô hình hợp lệ cho vector.' : !file ? 'Chọn một tệp trước.' : kind === 'pe' && host && !ack ? 'Xác nhận tệp đã biết lành tính khi dùng máy thật.' : '';
  return <><PageTitle eyebrow="KHÔNG THỰC THI NỘI DUNG TỆP" title="Phân tích mới">Bắt đầu từ một tệp PE của bạn hoặc dữ liệu đặc trưng có nguồn gốc rõ ràng.</PageTitle>
    <div className="content-grid"><section className="card upload-card"><div className="segmented" role="tablist" aria-label="Loại đầu vào"><button role="tab" aria-selected={kind === 'pe'} className={kind === 'pe' ? 'active' : ''} onClick={() => switchKind('pe')}><FileUp size={17} />Tệp PE</button><button role="tab" aria-selected={kind === 'features'} className={kind === 'features' ? 'active' : ''} onClick={() => switchKind('features')}><Braces size={17} />Vector đặc trưng</button></div>
      <h2 className="mt-6">{kind === 'pe' ? 'Chọn tệp để đọc cấu trúc tĩnh' : 'Nhập JSON đặc trưng đã chuẩn bị'}</h2><p className="muted">{kind === 'pe' ? 'Server kiểm tra bytes, chữ ký và cấu trúc PE bằng parser. Tên hoặc phần mở rộng không quyết định tính hợp lệ.' : 'Chế độ này không đọc PE gốc. Schema, thứ tự và provenance phải khớp; đầu ra vẫn do mô hình tính thật.'}</p>
      <div className={'drop-zone ' + (drag ? 'dragging' : '')} onDragOver={e => { e.preventDefault(); setDrag(true); }} onDragLeave={() => setDrag(false)} onDrop={drop}>
        <div className="upload-symbol"><Upload size={30} strokeWidth={1.5} /></div><h3>Kéo thả {kind === 'pe' ? 'một tệp PE' : 'một tệp JSON'} vào đây</h3><p className="muted">hoặc chọn từ thư mục do bạn quản lý</p><label className="btn primary file-picker">Chọn tệp<input aria-label={kind === 'pe' ? 'Chọn tệp PE' : 'Chọn JSON đặc trưng'} type="file" accept={kind === 'features' ? '.json,application/json' : undefined} onChange={(e: ChangeEvent<HTMLInputElement>) => choose(e.target.files?.[0] || null)} /></label><small>Tối đa {fileSize(limit)} · Không tự tải mẫu</small></div>
      {file && <div className="selected-file"><FileCheck2 size={22} className="green-text" /><div><strong>{file.name}</strong><small>{fileSize(file.size)}</small></div><button className="icon-button" aria-label="Bỏ tệp đã chọn" onClick={() => choose(null)}><X size={18} /></button></div>}
      <label className="field-label mt-6" htmlFor="model">Mô hình sử dụng</label><select id="model" value={model} onChange={e => setModel(e.target.value)}><option value="">{kind === 'pe' ? 'Chỉ kiểm tra metadata · không dự đoán' : 'Chọn mô hình hợp lệ'}</option>{models.map(m => <option key={m.id} value={m.id}>{m.id} · {m.manifest?.input_features} chiều</option>)}</select>
      {!models.length && <div className="inline-note"><Pill state="no_model" /><span><code>MODEL_REQUIRED</code> · {kind === 'pe' ? 'Có thể kiểm tra metadata khi extractor sẵn sàng. Chưa có điểm hoặc nhãn.' : 'Suy luận từ vector cần model native đã huấn luyện.'} Đặt <code>PELAB_MODEL_DIR</code> tới thư mục model nghiên cứu native cùng manifest/schema hợp lệ, rồi khởi động lại backend. Xem hướng dẫn trong README và Kiến thức.</span></div>}
      {kind === 'pe' && host && <label className="checkbox-label"><input type="checkbox" checked={ack} onChange={e => setAck(e.target.checked)} /><span>Tôi chủ động cung cấp tệp đã biết lành tính để kiểm tra trên máy thật. Tệp chưa rõ độ an toàn/mã độc chỉ được xử lý trong VM.</span></label>}
      {error && <ErrorBox error={error} />}{mutation.isError && <ErrorBox error={mutation.error} />}
      <div className="upload-actions"><div><span className="caption muted">{disabledReason || 'Đủ điều kiện gửi tác vụ đến backend local.'}</span></div><button className="btn primary" disabled={!!disabledReason || mutation.isPending} title={disabledReason} onClick={() => mutation.mutate()}>{mutation.isPending ? 'Đang tiếp nhận…' : model ? 'Phân tích & giải thích' : 'Kiểm tra metadata'}<ArrowRight size={16} /></button></div>
    </section><aside className="stack"><section className="card"><h2>Trước khi bắt đầu</h2><div className="method-item"><span>01</span><div><strong>Máy thật để phát triển</strong><p>Kiểm tra UI, build và dùng dữ liệu đã biết lành tính. Không cần VMware để lập trình.</p></div></div><div className="method-item"><span>02</span><div><strong>VM cho tệp chưa rõ an toàn</strong><p>Mọi dịch vụ, model và mẫu cần nằm trong VM. Mở localhost bằng trình duyệt trong VM.</p></div></div><div className="method-item"><span>03</span><div><strong>Không chạy mẫu</strong><p>Tệp tạm được đọc trong worker riêng rồi dọn. Không mở bằng shell hoặc nạp DLL.</p></div></div></section>
      {kind === 'features' ? <section className="card"><h2>Hợp đồng JSON</h2><p className="muted">Các trường bắt buộc:</p><ul className="plain-list"><li><code>source_id</code>, <code>schema_id</code>, <code>schema_hash</code></li><li><code>vector</code>: các số hữu hạn theo toàn bộ schema gốc</li><li><code>feature_names</code> đúng thứ tự hoặc <code>order: "schema"</code></li><li><code>provenance</code>: source, prepared_by, prepared_at, environment, notes</li></ul><p className="caption muted">Mô hình được chọn từ registry ở bên trái. Không thêm nhãn vào JSON để thay đầu ra mô hình. Không có vector mẫu được phát hành.</p></section> : <section className="card"><Info size={20} className="blue-text" /><h3 className="mt-3">Đọc được không có nghĩa đã chạy.</h3><p className="muted">Imports là các hàm được khai báo nhập. Entropy cao có thể xuất hiện trong tệp nén hợp lệ. Kết luận mô hình cần được xem cùng giới hạn dữ liệu.</p></section>}
      {r?.extractor.reason && <div className="alert warning"><Info size={18} /><div><strong>Trạng thái bộ trích xuất</strong><p>{r.extractor.reason}</p></div></div>}</aside></div></>;
}
