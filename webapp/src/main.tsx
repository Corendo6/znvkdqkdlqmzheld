import { closeFrontDialog } from './dialogEscape';
import pkg from '../package.json';
import React, { useEffect, useMemo, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { LayoutDashboard, Package, Warehouse, Database, Calculator, ChartNoAxesCombined, Settings, RefreshCw, ShieldCheck, Search, X, ArrowUpRight, Download, Plus, History } from 'lucide-react';
import { Button } from './button';
import { api, json, download, DataTable, Form, FloatWindow, Details, ProductImage, labels, show, type Row, type Field } from './shared';
import './style.css';
import './table.css';
import './dashboard.css';
import { Sidebar, pageNames } from './components/Sidebar';
import { OperationsDashboard } from './pages/OperationsDashboard';
import { usePreference } from './preferences';
import { type UI } from './pageSupport';
import { Dashboard } from './pages/Dashboard';
import { Products } from './pages/Products';
import { Inventory } from './pages/Inventory';
import { Inbound } from './pages/Inbound';
import { InboundHistory } from './pages/InboundHistory';
import { isDirty, markDirty } from './dirtyWindows';
import './inbound.css';
import './workspace.css';
import { Master } from './pages/MasterData';
import { Margin } from './pages/Margin';
import { Sales, Comparison } from './pages/Sales';
import { SettingsPage } from './pages/Settings';
import { TableScope } from './shared';
import { SearchDialog } from './components/SearchDialog';
import { ProductEditor } from './components/ProductEditor';
import { ProductDetails } from './components/ProductDetails';
function App() {
    const [page, setPage] = usePreference<string>('navigation:page', 'dashboard');
    const [target, setTarget] = useState<Row | null>(null);
    const [revision, setRevision] = useState(0), [search, setSearch] = useState(false), [notice, setNotice] = useState(''), [error, setError] = useState(''), [filter, setFilter] = useState('all'), [windows, setWindows] = useState<{
        id: string;
        title: string;
        node: React.ReactNode;
    }[]>([]), [job, setJob] = useState<Row>({ busy: false, message: '대기 중', errors: [] }), [online, setOnline] = useState(true);
    const [searches, setSearches] = useState<Record<string, {
        query: string;
        field: string;
    }>>(() => {
        // 검색어는 브라우저 탭 단위(sessionStorage)로만 보관합니다. 새로고침에는 남고, 앱을 새로 열면 비어 있습니다.
        // v0.8.2까지 localStorage에 영구 저장하던 검색어는 한 번 지웁니다.
        try { localStorage.removeItem('cm:v062:searches'); } catch { }
        try { return JSON.parse(sessionStorage.getItem('cm:searches') || '{}') || {}; } catch { return {}; }
    });
    const [marginMethod,setMarginMethod]=usePreference('margin:method','로켓그로스');
    const searchKey=page==='margin.growth'?page+':'+marginMethod:page;
    const query = searches[searchKey]?.query || '', searchField = searches[searchKey]?.field || '';
    const setQuery = (query: string) => setSearches(s => ({ ...s, [searchKey]: { field: s[searchKey]?.field || '', query } }));
    const setSearchField = (field: string) => setSearches(s => ({ ...s, [searchKey]: { query: s[searchKey]?.query || '', field } }));
    useEffect(() => {
        try {
            sessionStorage.setItem('cm:searches', JSON.stringify(searches));
        }
        catch { }
    }, [searches]);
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
    const navigate = (p: string | number, f = 'all', target: Row | null = null) => {
        const id = typeof p === 'number' ? ['products.overview', 'products.manage', 'rocket.inventory', 'products.models', 'margin.growth', 'sales.daily', 'settings'][p] : p;
        setPage(id);
        setFilter(f);
        setTarget(target ? { ...target, nonce: Date.now() } : null);
        if (target || f !== 'all')
            setSearches(s => ({ ...s, [id]: { query: '', field: '' } }));
    };
    const openOption = (row: Row) => run(async () => {
        const candidates: Row[] = await json('product-candidates?' + new URLSearchParams({ option_id: String(row.option_id), method: row.fulfillment_type || row.method || '로켓그로스' }));
        if (!candidates.length) {
            setNotice('해당 옵션 ID의 상품관리 자료가 없습니다. API 상품 수집 상태를 확인하세요.');
            return;
        }
        const choose = (r: Row) => navigate('products.manage', 'all', { product: r, row_ids: [r.id], option_id: r.option_id });
        const exact = page === 'margin.growth' ? candidates.find(r => r.id === row.id) : undefined;
        if (exact) { choose(exact); return; }
        if (candidates.length === 1) {
            choose(candidates[0]);
            return;
        }
        let id = '';
        id = open('동일 옵션 ID · 관리 행 선택', <><p>동일한 옵션 ID가 여러 행에 있습니다. 이동할 상품을 선택하세요.</p>{candidates.map(r => <div className="candidate" key={r.id}><b>{r.product_name}</b><p>{r.option_name} · {r.fulfillment_type} · 등록상품 {r.registered_product_id || '미확인'} · 행 {r.id}</p><Button onClick={() => { close(id); choose(r); }}>이 상품 선택</Button>{r.verified_link && <a href={r.verified_link} target="_blank" rel="noopener noreferrer">쿠팡 열기 ↗</a>}</div>)}</>);
    });
    const ui: UI = { target, openOption, revision, query, searchField, run, window: open, close, form, refresh, history, profile, editProduct, navigate };
    useEffect(() => {
        const key = (e: KeyboardEvent) => {
            if (e.key === 'F5') {
                e.preventDefault();
                setSearch(true);
            }
            if (e.key === 'Escape' && !e.defaultPrevented) {
                e.preventDefault();
                e.stopPropagation();
                if (e.repeat) return;
                if (search) { setSearch(false); return; }
                if (closeFrontDialog()) return;
                setQuery('');
            }
        };
        window.addEventListener('keydown', key);
        return () => window.removeEventListener('keydown', key);
    }, [page, search]);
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
    const pages: Record<string, React.ReactNode> = {
        dashboard: <OperationsDashboard ui={ui}/>, 'products.overview': <Dashboard ui={ui} filter={filter}/>,
        'products.manage': <Products ui={ui}/>, 'products.models': <Master ui={ui} initialTab={filter}/>,
        'rocket.inventory': <Inventory key="inventory" ui={ui} initialTab="inventory"/>, 'rocket.inbound': <Inbound ui={ui}/>, 'rocket.history': <InboundHistory ui={ui}/>,
        'sales.daily': <Sales ui={ui} initialTab={filter}/>, 'sales.compare': <Comparison ui={ui}/>,
        'margin.growth': <Margin ui={ui} method={marginMethod} onMethod={setMarginMethod}/>, settings: <SettingsPage ui={ui}/>
    };
    useEffect(() => { if (!pageNames[page])
        setPage('dashboard'); document.title = '쿠팡 관리 · ' + (pageNames[page] || '대시보드'); }, [page]);
    return <div className="shell"><aside><div className="brand"><div>C</div><span>쿠팡 관리<small>WORKSPACE / LOCAL</small></span></div><Sidebar page={page} onNavigate={navigate}/><div className="local"><ShieldCheck size={19}/><div>내 PC에서 실행<small>localhost · 기존 SQLite 연결</small></div></div><footer>쿠팡 관리 프로그램 <b>{pkg.version}</b></footer></aside><main><header><span>워크스페이스 <b>/ {pageNames[page]}</b></span><div className="tools"><Button variant="outline" onClick={() => setSearch(true)}><Search size={15}/>F5 검색</Button><span className={'badge ' + (online ? 'green' : 'red')}>{online ? '로컬 연결' : '연결 확인 필요'}</span></div></header><section className="content"><div className="title"><div><p className="eyebrow">COUPANG OPERATIONS</p><h1>{pageNames[page]}</h1><p>저장된 자료로 판매와 재고를 관리하세요.</p></div><Button variant="outline" onClick={refresh}><RefreshCw size={15}/>저장 자료 새로고침</Button></div>{notice && <div className="info" role="status">{notice}<button aria-label="알림 닫기" onClick={() => setNotice('')}><X size={15}/></button></div>}{error && <div className="error" role="alert">{error}<button onClick={() => setError('')}>닫기</button></div>}{(job.busy || job.message !== '대기 중') && <div className="job-status"><RefreshCw size={15} className={job.busy ? 'spin' : ''}/><span>{job.message}</span>{job.busy && <button onClick={() => run(() => json('jobs/cancel', {}))}>취소</button>}{job.errors?.length > 0 && <button onClick={() => open('조회 오류', <pre className="log-text">{job.errors.join('\n')}</pre>)}>오류 {job.errors.length}건 확인</button>}</div>}{query && <div className="query-chip">{searchField ? labels[searchField] : '전체'}: {query}<button onClick={() => setQuery('')}>Esc · 해제 ×</button></div>}<TableScope.Provider value={'page-' + ({ 'products.overview': 0, 'products.manage': 1, 'rocket.inventory': 2, 'products.models': 3, 'margin.growth': 4, 'sales.daily': 5, 'settings': 6 }[page] ?? page)}>{pages[page] || pages.dashboard}</TableScope.Provider></section></main>{windows.map((w, i) => <FloatWindow key={w.id} title={w.title} index={i} onClose={() => { if (isDirty(w.id) && !confirm('저장하지 않은 변경 내용이 있습니다. 창을 닫을까요?')) return; markDirty(w.id, false); close(w.id); }}>{w.node}</FloatWindow>)}{search && <SearchDialog query={query} field={searchField} onQuery={setQuery} onField={setSearchField} onClose={() => setSearch(false)}/>}</div>;
}
createRoot(document.getElementById('root')!).render(<App />);
