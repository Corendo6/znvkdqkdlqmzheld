import React, { useEffect, useMemo, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { LayoutDashboard, Package, Warehouse, Database, Calculator, ChartNoAxesCombined, Settings, RefreshCw, ShieldCheck, Search, X, ArrowUpRight, Download, Plus, History } from 'lucide-react';
import { Button } from './button';
import { api, json, download, DataTable, Form, FloatWindow, Details, ProductImage, labels, show, type Row, type Field } from './shared';
import './style.css';
import './table.css';
const nav = [['상품 현황', LayoutDashboard], ['상품 관리', Package], ['로켓그로스 재고', Warehouse], ['마스터 데이터', Database], ['그로스 마진', Calculator], ['일일 매출', ChartNoAxesCombined], ['데이터 · 설정', Settings]] as const;
import { type UI } from './pageSupport';
import { Dashboard } from './pages/Dashboard';
import { Products } from './pages/Products';
import { Inventory } from './pages/Inventory';
import { Master } from './pages/MasterData';
import { Margin } from './pages/Margin';
import { Sales } from './pages/Sales';
import { SettingsPage } from './pages/Settings';
import { TableScope } from './shared';
import { SearchDialog } from './components/SearchDialog';
import { ProductEditor } from './components/ProductEditor';
import { ProductDetails } from './components/ProductDetails';
import { readPreference } from './preferences';
function App() {
    const [page, setPage] = useState(0), [revision, setRevision] = useState(0), [search, setSearch] = useState(false), [notice, setNotice] = useState(''), [error, setError] = useState(''), [filter, setFilter] = useState('all'), [windows, setWindows] = useState<{
        id: string;
        title: string;
        node: React.ReactNode;
    }[]>([]), [job, setJob] = useState<Row>({ busy: false, message: '대기 중', errors: [] }), [online, setOnline] = useState(true);
    const [searches, setSearches] = useState<Record<number, {
        query: string;
        field: string;
    }>>(() => readPreference('searches', {}));
    const query = searches[page]?.query || '', searchField = searches[page]?.field || '';
    const setQuery = (query: string) => setSearches(s => ({ ...s, [page]: { field: s[page]?.field || '', query } }));
    const setSearchField = (field: string) => setSearches(s => ({ ...s, [page]: { query: s[page]?.query || '', field } }));
    useEffect(() => { try {
        localStorage.setItem('cm:v062:searches', JSON.stringify(searches));
    }
    catch { } }, [searches]);
    const refresh = () => setRevision(v => v + 1);
    const close = (id: string) => setWindows(w => w.filter(x => x.id !== id));
    const open = (title: string, node: React.ReactNode) => { const id = crypto.randomUUID(); setWindows(w => [...w, { id, title, node }]); return id; };
    const run = async (work: () => Promise<any>, message?: string) => {
        setError('');
        try {
            await work();
            if (message) {
                setNotice(message);
                refresh();
            }
        }
        catch (e) {
            setError((e as Error).message);
        }
    };
    const form = (title: string, fields: Field[], initial: Row, save: (v: Row) => Promise<any>) => { let id = ''; id = open(title, <Form fields={fields} initial={initial} onSubmit={async (v) => { await save(v); close(id); refresh(); setNotice('저장했습니다.'); }}/>); };
    const editProduct = (row?: Row) => run(async () => { const fields: Field[] = await json('products/fields'); let id = ''; id = open(row ? '상품 수정' : '상품 추가', <ProductEditor fields={fields} initial={row || { fulfillment_type: '판매자배송', sale_status: '미확인' }} onCancel={() => close(id)} onSave={async (v) => { await json('products', v); close(id); refresh(); setNotice('상품을 저장했습니다.'); }}/>); });
    const history = (row: Row) => run(async () => { const data = await json(`products/${row.id}/history`); open('상품 상세 · 변경 이력', <ProductDetails data={data} onEdit={editProduct}/>); });
    const profile = (r: Row) => form('원가 · 사이즈형 수정', [['model', '모델명', 'readonly'], ['manual_cost', '원가(원) · 빈칸은 기존 값 유지', 'number'], ['size_type', '사이즈형 · 미선택은 기존 값 유지', 'combo', ['', '극소형', '소형', '중형', '대형 1', '대형 2', '특대형']], ['copied_size', '쿠팡에서 복사한 사이즈 (예: 극소형 - 182*311*49(mm), 455g)']], { model: r.model, manual_cost: r.cost ?? '', size_type: r.size ?? '', _profile_version: r._profile_version }, v => json('margin/profile', v));
    const ui: UI = { revision, query, searchField, run, window: open, close, form, refresh, history, profile, editProduct, navigate: (p, f) => { setPage(p); if (f !== undefined)
            setFilter(f); } };
    useEffect(() => {
        const key = (e: KeyboardEvent) => {
            if (e.key === 'F5') {
                e.preventDefault();
                setSearch(true);
            }
            if (e.key === 'Escape') {
                setSearch(false);
                setQuery('');
            }
        };
        window.addEventListener('keydown', key);
        return () => window.removeEventListener('keydown', key);
    }, [page]);
    useEffect(() => {
        let active = true, wasBusy = false;
        async function poll() {
            try {
                const v = await json('jobs');
                if (!active)
                    return;
                setOnline(true);
                setJob(v);
                if (wasBusy && !v.busy)
                    refresh();
                wasBusy = v.busy;
            }
            catch {
                if (active)
                    setOnline(false);
            }
        }
        poll();
        const timer = setInterval(poll, 2500);
        return () => { active = false; clearInterval(timer); };
    }, []);
    const pages = [<Dashboard ui={ui} filter={filter}/>, <Products ui={ui}/>, <Inventory ui={ui}/>, <Master ui={ui}/>, <Margin ui={ui}/>, <Sales ui={ui}/>, <SettingsPage ui={ui}/>];
    return <div className="shell"><aside><div className="brand"><div>C</div><span>쿠팡 관리<small>WORKSPACE / LOCAL</small></span></div><p className="nav-label">판매 운영</p><nav>{nav.map(([name, Icon], i) => <button key={name} className={i === page ? 'active' : ''} onClick={() => ui.navigate(i)}><Icon size={18}/>{name}</button>)}</nav><div className="local"><ShieldCheck size={19}/><div>내 PC에서 실행<small>localhost · 기존 SQLite 연결</small></div></div><footer>쿠팡 관리 프로그램 <b>0.6.2</b></footer></aside><main><header><span>워크스페이스 <b>/ {nav[page][0]}</b></span><div className="tools"><Button variant="outline" onClick={() => setSearch(true)}><Search size={15}/>F5 검색</Button><span className={'badge ' + (online ? 'green' : 'red')}>{online ? '로컬 연결' : '연결 확인 필요'}</span></div></header><section className="content"><div className="title"><div><p className="eyebrow">COUPANG OPERATIONS</p><h1>{nav[page][0]}</h1><p>저장된 자료로 판매와 재고를 관리하세요.</p></div><Button variant="outline" onClick={refresh}><RefreshCw size={15}/>저장 자료 새로고침</Button></div>{notice && <div className="info" role="status">{notice}<button aria-label="알림 닫기" onClick={() => setNotice('')}><X size={15}/></button></div>}{error && <div className="error" role="alert">{error}<button onClick={() => setError('')}>닫기</button></div>}{(job.busy || job.message !== '대기 중') && <div className="job-status"><RefreshCw size={15} className={job.busy ? 'spin' : ''}/><span>{job.message}</span>{job.busy && <button onClick={() => run(() => json('jobs/cancel', {}))}>취소</button>}{job.errors?.length > 0 && <button onClick={() => open('조회 오류', <pre className="log-text">{job.errors.join('\n')}</pre>)}>오류 {job.errors.length}건 확인</button>}</div>}{query && <div className="query-chip">{searchField ? labels[searchField] : '전체'}: {query}<button onClick={() => setQuery('')}>Esc · 해제 ×</button></div>}<TableScope.Provider value={'page-' + page}>{pages[page]}</TableScope.Provider></section></main>{windows.map((w, i) => <FloatWindow key={w.id} title={w.title} index={i} onClose={() => close(w.id)}>{w.node}</FloatWindow>)}{search && <SearchDialog query={query} field={searchField} onQuery={setQuery} onField={setSearchField} onClose={() => setSearch(false)}/>}</div>;
}
createRoot(document.getElementById('root')!).render(<App />);
