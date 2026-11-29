import { FormEvent, useState } from 'react';
import { NavLink, Route, Routes, useNavigate } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { Activity, ArrowUpRight, BookOpen, FlaskConical, History, LayoutDashboard, Search, ShieldCheck, Upload } from 'lucide-react';
import { api } from './api';
import type { Readiness } from './types';
import Overview from './pages/Overview';
import Analyze from './pages/Analyze';
import AnalysisDetail from './pages/AnalysisDetail';
import HistoryPage from './pages/HistoryPage';
import Evaluation from './pages/Evaluation';
import Experiments from './pages/Experiments';
import Knowledge from './pages/Knowledge';
import { Empty } from './components';

const links = [{ to: '/', label: 'Tổng quan', icon: LayoutDashboard }, { to: '/phan-tich', label: 'Phân tích PE', icon: Upload }, { to: '/lich-su', label: 'Lịch sử', icon: History }, { to: '/danh-gia', label: 'Đánh giá', icon: Activity }, { to: '/thuc-nghiem', label: 'Thực nghiệm', icon: FlaskConical }, { to: '/kien-thuc', label: 'Kiến thức', icon: BookOpen }];
export function useReadiness() { return useQuery({ queryKey: ['readiness'], queryFn: () => api<Readiness>('/readiness'), refetchInterval: 10000 }); }
export default function App() {
  const readiness = useReadiness();
  const [search, setSearch] = useState('');
  const navigate = useNavigate();
  function submit(e: FormEvent) { e.preventDefault(); navigate('/lich-su?q=' + encodeURIComponent(search)); }
  return <><header className="site-header"><div className="header-inner"><NavLink to="/" className="brand"><div className="brand-symbol"><span>PE</span><i /></div><div>PE Insight <b>Lab</b><small>PHÂN TÍCH TĨNH · AI GIẢI THÍCH ĐƯỢC</small></div></NavLink>
    <form onSubmit={submit} className="header-search"><Search size={17} /><input aria-label="Tìm lịch sử theo SHA-256 hoặc tên" placeholder="Tìm SHA-256 hoặc tên tệp…" value={search} onChange={e => setSearch(e.target.value)} /><button aria-label="Tìm kiếm" type="submit"><ArrowUpRight size={16} /></button></form>
    <div className="system-state"><span className={'status-dot ' + (readiness.isError ? 'offline' : readiness.data ? 'online' : '')} /><div><strong>{readiness.isError ? 'Mất kết nối backend' : readiness.data ? 'Backend hoạt động' : 'Đang kết nối'}</strong><small>{readiness.data?.inference_ready ? 'Mô hình sẵn sàng' : 'Chưa sẵn sàng suy luận'}</small></div></div></div>
    <nav className="main-nav" aria-label="Điều hướng chính"><div>{links.map(({ to, label, icon: Icon }) => <NavLink key={to} to={to} end={to === '/'}><Icon size={16} />{label}</NavLink>)}<span className="local-tag"><ShieldCheck size={14} /> Chạy tại localhost</span></div></nav></header>
    <main className="container"><Routes><Route path="/" element={<Overview />} /><Route path="/phan-tich" element={<Analyze />} /><Route path="/phan-tich/:id" element={<AnalysisDetail />} /><Route path="/lich-su" element={<HistoryPage />} /><Route path="/danh-gia" element={<Evaluation />} /><Route path="/thuc-nghiem" element={<Experiments />} /><Route path="/kien-thuc" element={<Knowledge />} /><Route path="*" element={<section className="card"><Empty title="Không tìm thấy trang">Chọn một mục điều hướng để tiếp tục.</Empty></section>} /></Routes></main>
    <footer><div className="container row between"><span>PE Insight Lab <span className="muted">/ Phòng thực nghiệm An toàn thông tin</span></span><span className="caption">Phân tích tĩnh · CPU · Offline sau cài đặt</span></div></footer></>;
}
