import React, { useEffect, useMemo, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { LayoutDashboard, Package, Warehouse, Database, Calculator, ChartNoAxesCombined, Settings, RefreshCw, ShieldCheck, Search, X, ArrowUpRight, Download, Plus, History } from 'lucide-react';
import { Button } from './button';
import { api, json, download, DataTable, Form, FloatWindow, Details, ProductImage, labels, show, type Row, type Field } from './shared';
import './style.css';
const nav = [['상품 현황', LayoutDashboard], ['상품 관리', Package], ['로켓그로스 재고', Warehouse], ['마스터 데이터', Database], ['그로스 마진', Calculator], ['일일 매출', ChartNoAxesCombined], ['데이터 · 설정', Settings]] as const;
function dayAgo(n: number) { const d = new Date(Date.now() + 9 * 3600000 - n * 86400000); return d.toISOString().slice(0, 10); }
const productKeys = ['product_name', 'option_name', 'fulfillment_type', 'sale_status', 'sale_price', 'coupon_price', 'effective_price', 'coupon_state', 'coupon_source', 'map_source', 'map_price', 'price_diff', 'api_stock_quantity', 'option_id', 'exposed_product_id'];
const inventoryKeys = ['product_name', 'option_name', 'stock', 'pending', 'last7', 'gap7', 'recommended', 'days', 'state', 'yesterday', 'sales_30', 'option_id'];
const marginKeys = ['product_name', 'option_name', 'sale', 'cost', 'size', 'logistics', 'margin', 'margin_rate', 'missing'];
type UI = {
    revision: number;
    query: string;
    searchField: string;
    run: (work: () => Promise<any>, message?: string) => Promise<void>;
    window: (title: string, node: React.ReactNode) => string;
    close: (id: string) => void;
    form: (title: string, fields: Field[], initial: Row, save: (v: Row) => Promise<any>) => void;
    refresh: () => void;
    history: (row: Row) => void;
    profile: (row: Row) => void;
    navigate: (page: number, filter?: string) => void;
};
function useData(path: string, revision: number) { const [data, setData] = useState<any>(null), [error, setError] = useState(''); useEffect(() => { let active = true; setData(null); setError(''); json(path).then(v => { if (active)
    setData(v); }).catch(e => { if (active)
    setError(e.message); }); return () => { active = false; }; }, [path, revision]); return { data, error }; }
function Loading({ error }: {
    error: string;
}) { return error ? <div className="error" role="alert">{error}</div> : <div className="empty">저장된 자료를 불러오고 있습니다…</div>; }
function Tabs({ items, value, onChange }: {
    items: [
        string,
        string
    ][];
    value: string;
    onChange: (v: string) => void;
}) { return <div className="page-tabs">{items.map(([v, n]) => <button key={v} className={v === value ? 'selected' : ''} onClick={() => onChange(v)}>{n}</button>)}</div>; }
function Columns({ keys, setKeys, available }: {
    keys: string[];
    setKeys: (v: string[]) => void;
    available: string[];
}) { return <details className="column-menu"><summary>표시 열</summary><div>{available.map(k => <label key={k}><input type="checkbox" checked={keys.includes(k)} onChange={e => setKeys(e.target.checked ? [...keys, k] : keys.filter(v => v !== k))}/>{labels[k] || k}</label>)}</div></details>; }
function exportTable(ui: UI, table: string) { return ui.run(() => download('export/' + table, table + '.csv')); }
function copyRows(ui: UI, rows: Row[], keys: string[]) { return ui.run(() => navigator.clipboard.writeText([keys.map(k => labels[k] || k).join('\t'), ...rows.map(r => keys.map(k => show(r[k]).replace(/[\t\r\n]/g, ' ')).join('\t'))].join('\n')), '선택한 행을 복사했습니다.'); }
function remove(ui: UI, table: string, rows: Row[]) { ui.form(`${rows.length}건 삭제`, [['confirmation', '삭제하려면 “삭제”를 입력하세요']], {}, async (v) => { if (v.confirmation !== '삭제')
    throw new Error('삭제를 입력하세요.'); return json('delete/' + table, { items: rows }); }); }
function Dashboard({ ui, filter }: {
    ui: UI;
    filter: string;
}) {
    const [ack, setAck] = useState(false), [tab, setTab] = useState('products'), [local, setLocal] = useState(filter), [selected, setSelected] = useState<Row[]>([]);
    const { data, error } = useData('dashboard?include_ack=' + ack, ui.revision);
    useEffect(() => { setLocal(filter); }, [filter]);
    useEffect(() => setSelected([]), [data]);
    const filtered = useMemo(() => (data?.products || []).filter((r: Row) => local === 'all' || (local === 'rocket' ? r.fulfillment_type === '로켓그로스' : local === 'missing' ? !r.exposed_product_id : local === 'model' ? !r.model : local === 'api_errors' ? r.sale_status_error : local === '미확인' ? !r.sale_status || r.sale_status === '미확인' : r.sale_status === local)), [data, local]);
    if (!data)
        return <Loading error={error}/>;
    return <><div className="cards">{[['total', '전체 옵션', 'all'], ['selling', '판매중', '판매중'], ['soldout', '품절', '품절'], ['rocket', '로켓그로스', 'rocket']].map(([k, n, f], i) => <button key={k} onClick={() => { setLocal(f); setTab('products'); }}><div className="card-head">{n}<span className={'tile tile' + i}><Package size={18}/></span></div><strong>{show(data.counts[k])}<small>개</small></strong><p>목록에서 확인<ArrowUpRight size={14}/></p></button>)}</div><div className="attention"><div><span className="eyebrow">확인할 항목</span><h2>상품의 변화를 확인하세요</h2></div>{[['exposure_alerts', '노출 ID 변경', 'events'], ['status_alerts', '판매상태 변경', 'events'], ['missing_exposure', '노출 ID 미확인', 'missing'], ['missing_model', '모델명 없음', 'model']].map(([k, n, f]) => <button key={k} onClick={() => { setTab(f === 'events' ? 'events' : 'products'); if (f !== 'events')
        setLocal(f); }}><b>{show(data.counts[k])}</b>{n}</button>)}</div><div className="stats">{[['stopped', '판매중지', '판매중지'], ['api_errors', '상태조회 오류', 'api_errors'], ['missing_status', '판매상태 미확인', '미확인']].map(([k, n, f]) => <button key={k} onClick={() => { setLocal(f); setTab('products'); }}>{n} <b>{data.counts[k]}</b></button>)}<span>노출 ID 변경이력 <b>{data.counts.history_changed}</b></span></div><Tabs items={[['products', '상품 목록'], ['events', '변경 알림']]} value={tab} onChange={setTab}/><div className="actionbar">{tab === 'products' ? <select aria-label="현황 필터" value={local} onChange={e => setLocal(e.target.value)}>{[['all', '전체'], ['판매중', '판매중'], ['품절', '품절'], ['판매중지', '판매중지'], ['rocket', '로켓그로스'], ['missing', '노출 ID 미확인'], ['model', '모델명 없음'], ['api_errors', '상태조회 오류'], ['미확인', '판매상태 미확인']].map(([v, n]) => <option key={v} value={v}>{n}</option>)}</select> : <><label><input type="checkbox" checked={ack} onChange={e => setAck(e.target.checked)}/> 확인완료 포함</label><Button disabled={!selected.length} onClick={() => ui.run(() => json('events/acknowledge', { ids: selected.map(r => r.id) }), '확인완료로 표시했습니다.')}>선택 알림 확인완료</Button><Button variant="outline" onClick={() => ui.run(() => json('events/acknowledge', { ids: data.events.filter((r: Row) => !r.acknowledged_at).map((r: Row) => r.id) }), '표시된 알림을 확인완료로 표시했습니다.')}>표시 전체 확인완료</Button><span>최근 500건</span></>}</div>{tab === 'products' ? <DataTable rows={filtered} keys={productKeys} query={ui.query} searchField={ui.searchField} onOpen={ui.history} actions={r => <button onClick={() => ui.history(r)}>이력 확인</button>}/> : <DataTable rows={data.events} keys={['event_type', 'product_name', 'option_name', 'option_id', 'old_value', 'new_value', 'created_at', 'acknowledged_at']} query={ui.query} selected={selected} onSelect={setSelected} onOpen={r => ui.history({ id: r.product_row_id })}/>}<div className="footnote">상품 동기화 {data.product_sync} · 판매상태 확인 {data.status_sync} · 조회 오류 {data.sync_errors}건 · {data.multitap_only ? '멀티탭만 표시' : '전체 상품 표시'}</div></>;
}
function Products({ ui }: {
    ui: UI;
}) {
    const { data, error } = useData('rows/products', ui.revision);
    const [keys, setKeys] = useState(productKeys), [selected, setSelected] = useState<Row[]>([]), [status, setStatus] = useState('전체'), [view, setView] = useState(localStorage.getItem('product-view') || 'sheet');
    useEffect(() => setSelected([]), [data]);
    const rows = useMemo(() => (data || []).filter((r: Row) => status === '전체' || r.sale_status === status), [data, status]);
    if (!data)
        return <Loading error={error}/>;
    async function edit(row: Row = {}) { const fields = await json('products/fields'); ui.form(row.id ? '상품 수정' : '상품 추가', fields, { fulfillment_type: '판매자배송', sale_status: '미확인', ...row }, v => json('products', v)); }
    return <><div className="actionbar"><Button onClick={() => ui.run(() => edit())}><Plus size={15}/>상품 추가</Button><Button variant="outline" disabled={selected.length !== 1} onClick={() => ui.run(() => edit(selected[0]))}>선택 수정</Button><Button variant="outline" disabled={!selected.length} onClick={() => remove(ui, 'products', selected)}>선택 삭제</Button><Button variant="outline" onClick={() => exportTable(ui, 'products')}><Download size={15}/>CSV 저장</Button><Button variant="outline" disabled={!selected.length} onClick={() => copyRows(ui, selected, keys)}>행 복사</Button><select aria-label="상품 판매상태" value={status} onChange={e => setStatus(e.target.value)}>{['전체', '판매중', '품절', '판매중지', '미확인'].map(x => <option key={x}>{x}</option>)}</select><select aria-label="상품 보기 방식" value={view} onChange={e => { setView(e.target.value); localStorage.setItem('product-view', e.target.value); }}><option value="sheet">엑셀형 보기</option><option value="group">상품별 묶음 보기</option></select><Columns keys={keys} setKeys={setKeys} available={[...productKeys, 'registered_product_id', 'model', 'display_name', 'category', 'gift', 'note', 'sale_status_checked_at', 'sale_status_error']}/></div><p className="hint">더블클릭 · Enter: 이력 확인 · 로켓그로스 숨김은 데이터 · 설정에서 변경합니다.</p>{view === 'sheet' ? <DataTable rows={rows} keys={keys} query={ui.query} searchField={ui.searchField} selected={selected} onSelect={setSelected} compact onOpen={ui.history} actions={r => <><button onClick={() => ui.history(r)}>이력</button><button onClick={() => ui.run(() => edit(r))}>수정</button></>}/> : <Grouped rows={rows} ui={ui} edit={r => ui.run(() => edit(r))}/>}</>;
}
function Grouped({ rows, ui, edit }: {
    rows: Row[];
    ui: UI;
    edit: (r: Row) => void;
}) {
    const [page, setPage] = useState(0), [all, setAll] = useState(true);
    const groups: Record<string, Row[]> = {};
    for (const r of rows) {
        if (ui.query && !String(ui.searchField ? r[ui.searchField] : Object.values(r).join(' ')).toLowerCase().includes(ui.query.toLowerCase()))
            continue;
        const k = r.registered_product_id || r.product_name || r.id;
        (groups[k] ??= []).push(r);
    }
    const entries = Object.entries(groups);
    useEffect(() => setPage(0), [ui.query, rows]);
    return <><div className="actionbar"><Button variant="outline" onClick={() => setAll(!all)}>{all ? '모두 접기' : '모두 펼치기'}</Button><span>{entries.length}개 상품</span></div>{entries.slice(page * 15, page * 15 + 15).map(([k, v]) => <details className="product-group" key={k + '-' + all} open={all}><summary><strong>{v[0].product_name}</strong><span>등록상품 ID {k} · {v.length}개 옵션</span></summary>{v.map(r => <div key={r.id} className="group-option" tabIndex={0} onDoubleClick={() => ui.history(r)} onKeyDown={e => { if (e.key === 'Enter' && e.target === e.currentTarget)
        ui.history(r); }}><div><b>{r.option_name}</b><small>{r.model} · {r.option_id}</small></div><span className="badge">{r.fulfillment_type}</span><span>{r.sale_status}</span><span>{show(r.sale_price)}원</span><button onClick={() => ui.history(r)}>이력 확인</button><button onClick={() => edit(r)}>수정</button></div>)}</details>)}<div className="pagination"><Button variant="outline" disabled={!page} onClick={() => setPage(page - 1)}>이전</Button><span>{page + 1} / {Math.max(1, Math.ceil(entries.length / 15))}</span><Button variant="outline" disabled={(page + 1) * 15 >= entries.length} onClick={() => setPage(page + 1)}>다음</Button></div></>;
}
function Inventory({ ui }: {
    ui: UI;
}) {
    const [tab, setTab] = useState('inventory'), [view, setView] = useState(localStorage.getItem('inventory-view') || 'sheet'), [state, setState] = useState('전체'), [keys, setKeys] = useState(inventoryKeys), [selected, setSelected] = useState<Row[]>([]);
    const { data, error } = useData(tab === 'inventory' ? 'inventory' : 'rows/inbounds', ui.revision);
    const rows = useMemo(() => tab === 'inventory' ? (data || []).filter((r: Row) => state === '전체' || (state === '긴급' ? r.urgent : r.state === state)) : (data || []), [data, tab, state]);
    useEffect(() => setSelected([]), [data]);
    if (!data)
        return <Loading error={error}/>;
    function pending(rows: Row[]) { ui.form('입고중 수량 입력', [['quantity', '입고중 수량', 'number'], ['pack', '입고 단위', 'number'], ['note', '메모']], { quantity: rows.length === 1 ? rows[0].pending ?? 0 : 0, pack: rows[0]?.pack || 1, note: rows.length === 1 ? rows[0].pending_note || '' : '' }, v => json('inventory/pending', { ...v, option_ids: rows.map(r => r.option_id) })); }
    return <><Tabs value={tab} onChange={setTab} items={[['inventory', '재고 · 입고 판단'], ['inbounds', '입고 기록']]}/><div className="actionbar">{tab === 'inventory' ? <><Button disabled={!selected.length} onClick={() => pending(selected)}>선택 입고중 입력</Button><select aria-label="재고 상태" value={state} onChange={e => setState(e.target.value)}>{['전체', '긴급', ...new Set<string>(data.map((r: Row) => r.state))].map(x => <option key={x}>{x}</option>)}</select><select aria-label="재고 보기 방식" value={view} onChange={e => { setView(e.target.value); localStorage.setItem('inventory-view', e.target.value); }}><option value="sheet">엑셀형 보기</option><option value="basic">기본 보기</option></select><Columns keys={keys} setKeys={setKeys} available={[...inventoryKeys, 'registered_product_id', 'external_sku_id', 'checked_at', 'sales_30_source', 'yesterday_status', 'last7_status', 'sales_30_status', 'sales_missing_dates', 'sales_unverified_dates', 'pending_note']}/></> : <><Button onClick={() => ui.form('입고 기록 추가', [['inbound_date', '입고일', 'date'], ['model', '모델명'], ['category', '분류'], ['quantity', '입고 수량', 'number'], ['memo', '메모']], { inbound_date: dayAgo(0) }, v => json('inbounds', v))}>입고 기록 추가</Button><Button variant="outline" disabled={!selected.length} onClick={() => remove(ui, 'inbounds', selected)}>선택 삭제</Button></>}<Button variant="outline" onClick={() => tab === 'inventory' ? ui.run(() => download('export/inventory', '로켓그로스재고.csv')) : exportTable(ui, 'inbounds')}>CSV 저장</Button><Button variant="outline" disabled={!selected.length} onClick={() => copyRows(ui, selected, tab === 'inventory' ? keys : ['inbound_date', 'model', 'quantity', 'memo'])}>행 복사</Button></div><p className="hint">입고중은 수동 입력값입니다. 미수집 판매량은 0으로 계산하지 않습니다. 붉은 행은 긴급 입고 대상입니다.</p>{tab === 'inventory' && view === 'basic' ? <InventoryCards rows={rows} ui={ui} pending={r => pending([r])}/> : <DataTable compact rows={rows} keys={tab === 'inventory' ? keys : ['inbound_date', 'product_name', 'model', 'quantity', 'category', 'memo']} query={ui.query} searchField={ui.searchField} selected={selected} onSelect={setSelected} onOpen={r => tab === 'inventory' ? ui.profile(r.gross) : ui.window('입고 기록', <Details value={r}/>)} actions={tab === 'inventory' ? r => <><button onClick={() => pending([r])}>입고 입력</button><button onClick={() => ui.profile(r.gross)}>마진 수정</button><button onClick={() => ui.window('재고 · 수집 상세', <Details value={r}/>)}>상세</button></> : undefined}/>}</>;
}
function InventoryCards({ rows, ui, pending }: {
    rows: Row[];
    ui: UI;
    pending: (r: Row) => void;
}) {
    const [page, setPage] = useState(0);
    const filtered = rows.filter(r => !ui.query || String(ui.searchField ? r[ui.searchField] : Object.values(r).join(' ')).toLowerCase().includes(ui.query.toLowerCase()));
    useEffect(() => setPage(0), [ui.query, rows]);
    return <><div className="inventory-cards">{filtered.slice(page * 20, page * 20 + 20).map(r => <article className={'inventory-card ' + (r.urgent ? 'urgent' : '')} key={r.key}><div className="inventory-name"><ProductImage row={r}/><div><h2>{r.product_name}</h2><p>{r.option_name}</p><small>{r.option_id} · {r.model}</small></div></div><div className="metric-list">{[['yesterday', '어제'], ['last7', '7일'], ['sales_30', '30일']].map(([k, n]) => <div key={k}><span>{n}</span><b>{r[k] == null ? r[k + '_status'] || '미확인' : show(r[k])}</b></div>)}</div><div className="metric-list">{[['stock', '판매가능'], ['pending', '입고중'], ['recommended', '권장입고'], ['days', '소진 예상(일)']].map(([k, n]) => <div key={k}><span>{n}</span><b>{show(r[k])}</b></div>)}</div><div className="metric-list" onDoubleClick={() => ui.profile(r.gross)}><b>{show(r.gross.sale)} 원</b><span>예상 마진 {show(r.gross.margin)} 원</span><button onClick={() => ui.profile(r.gross)}>원가 · 사이즈 수정</button></div><div><span className="badge">{r.state}</span><Button variant="outline" onClick={() => pending(r)}>입고 입력</Button><button onClick={() => ui.window('재고 · 수집 상세', <Details value={r}/>)}>상세 확인</button></div></article>)}</div><div className="pagination"><span>{filtered.length}개</span><Button variant="outline" disabled={!page} onClick={() => setPage(page - 1)}>이전</Button><span>{page + 1}</span><Button variant="outline" disabled={(page + 1) * 20 >= filtered.length} onClick={() => setPage(page + 1)}>다음</Button></div></>;
}
const masterColumns: Record<string, string[]> = { model_master: ['model', 'product_name', 'category', 'color', 'package_type', 'pack_qty', 'supply_price', 'coupang_price', 'coupon_price', 'size_mm', 'kc', 'source_file'], option_model_map: ['option_id', 'model', 'source', 'updated_at'], unmatched_options: ['product_name', 'option_name', 'option_id', 'method', 'registered_product_id', 'last_seen'], sales_pending: ['sale_date', 'product_name', 'option_name', 'option_id', 'quantity', 'revenue', 'method'], fulfillment_rates: ['tier_label', 'size_type', 'min_price', 'max_price', 'shipping_current', 'inout_current', 'shipping_regular', 'inout_regular'] };
function Master({ ui }: {
    ui: UI;
}) {
    const [tab, setTab] = useState('model_master'), [selected, setSelected] = useState<Row[]>([]);
    const { data, error } = useData('rows/' + tab, ui.revision);
    useEffect(() => setSelected([]), [data]);
    if (!data)
        return <Loading error={error}/>;
    return <><Tabs value={tab} onChange={setTab} items={[['model_master', '모델 마스터'], ['fulfillment_rates', '풀필먼트 요금'], ['option_model_map', '옵션 연결'], ['unmatched_options', '미연결 옵션'], ['sales_pending', '연결 대기 매출']]}/><div className="actionbar"><Button onClick={() => ui.run(() => json('mapping/auto', {}), '모델 자동 연결을 완료했습니다.')}>모델 자동 연결</Button><Button variant="outline" onClick={() => ui.run(() => json('mapping/rebuild', {}), '상품의 모델 연결을 반영했습니다.')}>상품에서 연결 갱신</Button>{!['model_master', 'fulfillment_rates'].includes(tab) && <Button variant="outline" disabled={!selected.length} onClick={() => ui.form('선택 옵션 모델 연결', [['model', '연결할 모델명']], {}, v => json('mapping/assign', { ...v, option_ids: selected.map(r => r.option_id) }))}>선택 모델 연결</Button>}<Button variant="outline" onClick={() => exportTable(ui, tab)}>CSV 저장</Button><Button variant="outline" onClick={() => ui.navigate(6)}>Excel 가져오기</Button></div><DataTable rows={data} keys={masterColumns[tab]} query={ui.query} searchField={ui.searchField} selected={selected} onSelect={setSelected} onOpen={r => ui.window('마스터 데이터', <Details value={r}/>)}/></>;
}
function Margin({ ui }: {
    ui: UI;
}) {
    const { data, error } = useData('margin', ui.revision);
    if (!data)
        return <Loading error={error}/>;
    return <><div className="actionbar"><Button onClick={() => ui.window('마진 계산기', <CalculatorForm />)}>마진 계산기</Button><Button variant="outline" onClick={() => ui.run(() => download('export/margin', '그로스마진.csv'))}>CSV 저장</Button></div><p className="hint">더블클릭 · Enter: 원가와 사이즈형 수정 · 물류비 VAT 포함 · 보관·반품비 제외 · 미확인 값은 — 표시</p><DataTable rows={data} keys={marginKeys} query={ui.query} searchField={ui.searchField} onOpen={ui.profile} actions={r => <><button onClick={() => ui.profile(r)}>수정</button><button onClick={() => ui.window('마진 산출 근거', <Details value={r}/>)}>산출 근거</button>{r.link && <a href={r.link} target="_blank" rel="noreferrer">쿠팡</a>}</>}/></>;
}
function CalculatorForm() {
    const [result, setResult] = useState<Row | null>(null), [ref, setRef] = useState<Row>({ method: '로켓그로스', commission: 7.8, sale: 0, cost: 0, shipping: 0, inout: 0 }), [key, setKey] = useState(0), [size, setSize] = useState('극소형');
    const refs = useData('rows/margin_refs', 0), rates = useData('rows/fulfillment_rates', 0);
    return <><div className="actionbar"><select aria-label="기존 품목 불러오기" onChange={e => { const r = refs.data.find((r: Row) => String(r.id) === e.target.value); if (r) {
        setRef({ method: r.method, commission: r.commission ?? 7.8, sale: r.sale_price ?? 0, cost: r.cost ?? 0, shipping: r.shipping_fee ?? 0, inout: r.inout_fee ?? 0 });
        setSize(r.size_type || '극소형');
        setKey(key + 1);
    } }}><option value="">기존 품목 불러오기</option>{refs.data?.map((r: Row) => <option key={r.id} value={r.id}>{r.method} · {r.model}</option>)}</select><select aria-label="계산기 사이즈" value={size} onChange={e => setSize(e.target.value)}>{['극소형', '소형', '중형', '대형 1', '대형 2', '특대형'].map(v => <option key={v}>{v}</option>)}</select><Button variant="outline" onClick={() => { const r = rates.data?.find((r: Row) => r.size_type === size && ref.sale >= r.min_price && (r.max_price == null || ref.sale < r.max_price)); if (r) {
        setRef({ ...ref, shipping: r.shipping_current ?? r.shipping_regular, inout: r.inout_current ?? r.inout_regular });
        setKey(key + 1);
    } }}>불러온 가격의 요금 적용</Button></div><Form key={key} initial={ref} fields={[['method', '판매방식', 'combo', ['로켓그로스', '판매자배송']], ['sale', '판매가', 'number'], ['cost', '원가', 'number'], ['shipping', '배송비', 'number'], ['inout', '입출고비', 'number'], ['commission', '수수료(%)', 'number']]} label="계산" onSubmit={async (v) => { setRef(v); setResult(await json('margin/calculate', v)); }}/>{result && <Details value={result}/>}</>;
}
function Sales({ ui }: {
    ui: UI;
}) {
    const [tab, setTab] = useState('compare'), [from, setFrom] = useState(dayAgo(30)), [to, setTo] = useState(dayAgo(1)), [method, setMethod] = useState('전체'), [selected, setSelected] = useState<Row[]>([]);
    const { data, error } = useData('rows/sales', ui.revision);
    useEffect(() => setSelected([]), [data]);
    const rows = useMemo(() => (data || []).filter((r: Row) => r.sale_date >= from && r.sale_date <= to && (method === '전체' || r.method === method)), [data, from, to, method]);
    return <><Tabs value={tab} onChange={setTab} items={[['compare', '일일 비교'], ['ledger', '매출 장부'], ['coverage', '수집 상태']]}/>{tab === 'compare' ? <Comparison ui={ui}/> : tab === 'coverage' ? <Coverage ui={ui}/> : !data ? <Loading error={error}/> : <><div className="actionbar"><label>시작일 <input type="date" value={from} onChange={e => setFrom(e.target.value)}/></label><label>종료일 <input type="date" value={to} onChange={e => setTo(e.target.value)}/></label><select aria-label="매출 판매방식" value={method} onChange={e => setMethod(e.target.value)}>{['전체', '로켓그로스', '판매자배송'].map(x => <option key={x}>{x}</option>)}</select><Button onClick={() => ui.form('매출 추가', [['sale_date', '날짜', 'date'], ['model', '모델명'], ['method', '판매방식', 'combo', ['로켓그로스', '판매자배송']], ['revenue', '매출', 'number'], ['orders', '주문 수', 'number'], ['quantity', '판매량', 'number'], ['option_id', '옵션 ID']], { sale_date: dayAgo(1), method: '로켓그로스', orders: 0, quantity: 0, revenue: 0 }, v => json('sales', v))}>매출 추가</Button><Button variant="outline" disabled={!selected.length} onClick={() => remove(ui, 'sales', selected)}>선택 삭제</Button><Button variant="outline" onClick={() => exportTable(ui, 'sales')}>CSV 저장</Button><Button variant="outline" onClick={() => ui.navigate(6)}>자료 가져오기</Button></div><div className="summary-strip">기간 매출 <b>{show(rows.reduce((n: number, r: Row) => n + (r.revenue || 0), 0))} 원</b> 판매량 <b>{show(rows.reduce((n: number, r: Row) => n + (r.quantity || 0), 0))} 개</b> 주문 수 <b>{show(rows.reduce((n: number, r: Row) => n + (r.orders || 0), 0))}</b></div><DataTable rows={rows} keys={['sale_date', 'product_name', 'option_name', 'model', 'method', 'revenue', 'orders', 'quantity', 'option_id', 'source']} query={ui.query} searchField={ui.searchField} selected={selected} onSelect={setSelected}/></>}</>;
}
function Comparison({ ui }: {
    ui: UI;
}) {
    const [base, setBase] = useState(dayAgo(1)), [previous, setPrevious] = useState(dayAgo(2));
    const { data, error } = useData('sales/compare?' + new URLSearchParams({ base, previous }), ui.revision);
    return <><div className="actionbar"><label>기준일 <input type="date" value={base} onChange={e => setBase(e.target.value)} max={dayAgo(1)}/></label><label>비교일 <input type="date" value={previous} onChange={e => setPrevious(e.target.value)} max={dayAgo(1)}/></label><Button variant="outline" onClick={() => ui.navigate(6)}>누락 날짜 수집</Button></div><div className="info">주문 API 기준 잠정치 · 취소 금액·수량 차감 전 · 미수집 날짜는 0으로 표시하지 않습니다.</div>{!data ? <Loading error={error}/> : <><div className="cards">{[['매출', data.base.revenue, '원'], ['판매량', data.base.quantity, '개'], ['매출 증감', data.revenue_delta, '원'], ['판매량 증감', data.quantity_delta, '개']].map(([n, v, u]) => <button key={n}><div className="card-head">{n}</div><strong>{show(v)}<small>{u}</small></strong><p>{data.comparable ? '비교일 ' + previous : '두 날짜의 수집 완료 여부를 확인하세요.'}</p></button>)}</div><article className="trend"><h2>최근 5일 매출</h2><div className="bars">{data.trend.map((r: Row) => <div key={r.date}><span>{show(r.revenue)}</span><div style={{ height: r.revenue == null ? 2 : Math.max(3, 100 * Number(r.revenue) / Math.max(1, ...data.trend.map((x: Row) => Number(x.revenue)))) + '%' }} className={r.complete ? 'bar' : 'bar missing'}/><small>{r.date.slice(5)}{!r.complete ? ' · 미수집' : ''}</small></div>)}</div></article>{!data.comparable ? <div className="error">기준일: {data.base.complete ? '수집 완료' : '미수집 또는 검증 필요'} · 비교일: {data.previous.complete ? '수집 완료' : '미수집 또는 검증 필요'}</div> : <><div className="ranking-grid">{[['increases', '판매량 증가 TOP 5'], ['decreases', '판매량 감소 TOP 5']].map(([k, n]) => <article key={k}><h2>{n}</h2>{data[k].length ? data[k].map((r: Row) => <div className="rank" key={r.option_id}><span>{r.product_name}<small>{r.option_name}</small></span><b className={r.quantity_delta > 0 ? 'positive' : 'negative'}>{r.quantity_delta > 0 ? '+' : ''}{show(r.quantity_delta)}</b></div>) : <p className="hint">해당하는 옵션이 없습니다.</p>}</article>)}</div><DataTable rows={data.rows} keys={['product_name', 'option_name', 'previous_quantity', 'quantity', 'quantity_delta', 'previous_revenue', 'revenue', 'revenue_delta', 'option_id']} query={ui.query} searchField={ui.searchField}/></>}</>}</>;
}
function Coverage({ ui }: {
    ui: UI;
}) { const { data, error } = useData('sales/coverage', ui.revision); if (!data)
    return <Loading error={error}/>; const rows = [...data.completed_dates.map((d: string) => ({ date: d, state: '수집 완료', checked_at: data.fetched_at_by_date[d] })), ...data.missing_dates.map((d: string) => ({ date: d, state: data.unverified_dates.includes(d) ? '검증 필요' : '미수집' }))].sort((a, b) => b.date.localeCompare(a.date)); return <><div className="summary-strip">최근 30일 <b>{data.count} / {data.total}일 수집 완료</b><Button onClick={() => ui.navigate(6)}>API 조회 · 재시도</Button></div><DataTable rows={rows} keys={['date', 'state', 'checked_at']}/></>; }
function SettingsPage({ ui }: {
    ui: UI;
}) {
    const { data, error } = useData('settings', ui.revision);
    if (!data)
        return <Loading error={error}/>;
    return <div className="settings-grid"><article className="settings-panel"><h2>쿠팡 API 연결</h2><p className="hint">저장된 키: Access {data.access_key_saved ? '있음' : '없음'} · Secret {data.secret_key_saved ? '있음' : '없음'}<br />키 입력란을 비우면 기존 키가 유지됩니다.</p><Form fields={[['api_vendor_id', '판매자 번호'], ['access_key', 'Access Key', 'password'], ['secret_key', 'Secret Key', 'password']]} initial={{ api_vendor_id: data.api_vendor_id }} onSubmit={v => ui.run(() => json('settings', v), 'API 설정을 저장했습니다.')}/></article><article className="settings-panel"><h2>표시 · 재고 · 수수료</h2><DisplaySettings data={data} ui={ui}/></article><article className="settings-panel wide"><h2>API 조회 · 재시도</h2><p className="hint">기존 호출 간격과 429 재시도 처리를 사용합니다. 완료된 날짜는 저장되며 중단 후 다시 이어서 조회할 수 있습니다.</p><SyncForm ui={ui}/></article><article className="settings-panel wide"><h2>파일 가져오기</h2><ImportForm ui={ui}/></article><article className="settings-panel wide"><h2>백업 · 로그</h2><div className="actionbar"><Button variant="outline" onClick={() => ui.run(() => json('local/data', {}))}>DB 폴더 열기</Button><Button variant="outline" onClick={() => ui.run(() => json('local/logs', {}))}>로그 폴더 열기</Button><Button variant="outline" onClick={() => ui.run(() => json('local/today', {}))}>오늘 로그 열기</Button></div><p className="hint">기존 SQLite 파일을 그대로 사용합니다. 가져오기와 삭제 전에는 자동 백업합니다.</p><div className="actionbar"><Button onClick={() => ui.run(() => download('backup', 'coupang_manager_backup.db', {}), '백업 파일을 저장했습니다.')}>DB 백업 다운로드</Button><Button variant="outline" onClick={() => ui.run(async () => { const v = await json('logs'); ui.window('실행 로그', <><Button variant="outline" onClick={() => ui.run(() => navigator.clipboard.writeText(v.text), '로그를 복사했습니다.')}>로그 복사</Button><pre className="log-text">{v.text}</pre></>); })}>최근 로그 보기</Button><Button variant="outline" onClick={() => ui.form('프로그램 종료', [['confirmation', '종료하려면 “종료” 입력']], {}, async (v) => { if (v.confirmation !== '종료')
        throw new Error('종료를 입력하세요.'); await json('shutdown', {}); location.reload(); })}>서버 종료</Button></div></article><article className="settings-panel wide"><h2>원본 데이터로 초기화</h2><p className="hint">현재 수정 내용을 원본 초기 DB로 되돌립니다. 실행 전에 현재 DB를 자동 백업합니다.</p><Button variant="outline" onClick={() => ui.form('원본 데이터로 초기화', [['confirmation', '초기화하려면 “초기화”를 입력하세요']], {}, v => json('reset', v))}>원본 데이터로 초기화</Button></article></div>;
}
function DisplaySettings({ data, ui }: {
    data: Row;
    ui: UI;
}) { const [multitap, setMultitap] = useState(data.display_multitap_only === '1'), [hide, setHide] = useState(data.product_hide_rocket === '1'); return <><label className="check"><input type="checkbox" checked={multitap} onChange={e => setMultitap(e.target.checked)}/>멀티탭 관련 상품만 표시 (재고·마진에도 적용)</label><label className="check"><input type="checkbox" checked={hide} onChange={e => setHide(e.target.checked)}/>상품 관리에서 로켓그로스 숨김</label><Form fields={[['commission_rate', '수수료(%)', 'number'], ['rg_lead_days', '입고 소요일', 'number'], ['rg_target_days', '목표 재고일', 'number'], ['rg_safety_days', '안전 재고일', 'number']]} initial={{ commission_rate: data.commission_rate || 7.8, rg_lead_days: data.rg_lead_days || 5, rg_target_days: data.rg_target_days || 14, rg_safety_days: data.rg_safety_days || 3 }} onSubmit={async (v) => { await json('settings', { ...v, display_multitap_only: multitap ? '1' : '0', product_hide_rocket: hide ? '1' : '0' }); ui.refresh(); }}/></>; }
function SyncForm({ ui }: {
    ui: UI;
}) { const [force, setForce] = useState(false), [days, setDays] = useState(30); return <><div className="actionbar">{[1, 7, 30].map(n => <Button key={n} variant="outline" onClick={() => setDays(n)}>{n === 1 ? '전일' : `최근 ${n}일`}</Button>)}<span>결제일 기준 · 한 번에 최대 30일</span></div><label className="check"><input type="checkbox" checked={force} onChange={e => setForce(e.target.checked)}/>완료 날짜도 다시 수집</label><Form key={days} fields={[['scope', '조회 범위', 'combo', ['전체', '상품 · 판매상태 · 노출 ID', '로켓그로스 재고', '일일 주문 매출', '연결 테스트']], ['start', '매출 시작일', 'date'], ['end', '매출 종료일', 'date']]} initial={{ scope: '전체', start: dayAgo(days), end: dayAgo(1) }} label="조회 시작" onSubmit={async (v) => { const scope = ({ '전체': 'all', '상품 · 판매상태 · 노출 ID': 'products', '로켓그로스 재고': 'inventory', '일일 주문 매출': 'orders', '연결 테스트': 'test' } as Row)[v.scope]; await json('jobs', { ...v, scope, force }); ui.refresh(); }}/><Button variant="outline" onClick={() => ui.run(() => json('jobs/cancel', {}), '조회 취소를 요청했습니다.')}>현재 조회 취소</Button></>; }
function ImportForm({ ui }: {
    ui: UI;
}) { const [kind, setKind] = useState('daily'), [sheets, setSheets] = useState(['등록관리', '그로스 입고 관리', '일일 매출']), [duplicates, setDuplicates] = useState(false), [day, setDay] = useState(dayAgo(1)), [year, setYear] = useState(dayAgo(0).slice(0, 4)), [file, setFile] = useState<File | null>(null), [busy, setBusy] = useState(false), [error, setError] = useState(''); return <form onSubmit={async (e) => { e.preventDefault(); if (!file) {
    setError('파일을 선택하세요.');
    return;
} if (kind === 'workbook' && !sheets.length) {
    setError('가져올 시트를 선택하세요.');
    return;
} setBusy(true); setError(''); try {
    const result = await (await api('import/' + kind + '?' + new URLSearchParams({ filename: file.name, day, year, sheets: kind === 'workbook' ? sheets.join('|') : '', allow_duplicates: String(duplicates) }), undefined, file)).json();
    ui.window('가져오기 결과', <Details value={result}/>);
    ui.refresh();
}
catch (e) {
    setError((e as Error).message);
}
finally {
    setBusy(false);
} }}><div className="form-grid"><label>자료 종류<select value={kind} onChange={e => setKind(e.target.value)}>{[['daily', '쿠팡 일일매출 Excel'], ['csv', '매출 CSV'], ['models', '모델 마스터 Excel'], ['workbook', '기존 관리 통합문서']].map(([v, n]) => <option key={v} value={v}>{n}</option>)}</select></label><label>파일<input type="file" accept={kind === 'csv' ? '.csv' : '.xlsx,.xlsm'} onChange={e => setFile(e.target.files?.[0] || null)}/></label>{kind === 'daily' && <label>매출 날짜<input type="date" value={day} onChange={e => setDay(e.target.value)}/></label>}{kind === 'workbook' && <label>연도 없는 입고일의 기준 연도<input type="number" value={year} onChange={e => setYear(e.target.value)}/></label>}</div>{error && <div className="error">{error}</div>}{kind === 'daily' && <label className="check"><input type="checkbox" checked={duplicates} onChange={e => setDuplicates(e.target.checked)}/>기존 합계 중복 가능성 확인 · 옵션 ID 없는 이전 매출이 있을 때만 필요</label>}{kind === 'workbook' && <div className="actionbar">{['등록관리', '그로스 입고 관리', '일일 매출'].map(n => <label key={n}><input type="checkbox" checked={sheets.includes(n)} onChange={e => setSheets(e.target.checked ? [...sheets, n] : sheets.filter(x => x !== n))}/>{n}</label>)}</div>}<p className="hint">통합문서는 등록관리 · 그로스 입고 관리 · 일일 매출 시트를 읽습니다. 기존 자료와 겹치는 경우 기존 프로그램의 병합 규칙을 적용합니다.</p><Button disabled={busy}>{busy ? '가져오는 중…' : '백업 후 가져오기'}</Button></form>; }
function App() {
    const [page, setPage] = useState(0), [revision, setRevision] = useState(0), [query, setQuery] = useState(''), [searchField, setSearchField] = useState(''), [search, setSearch] = useState(false), [notice, setNotice] = useState(''), [error, setError] = useState(''), [filter, setFilter] = useState('all'), [windows, setWindows] = useState<{
        id: string;
        title: string;
        node: React.ReactNode;
    }[]>([]), [job, setJob] = useState<Row>({ busy: false, message: '대기 중', errors: [] }), [online, setOnline] = useState(true);
    const refresh = () => setRevision(v => v + 1);
    const close = (id: string) => setWindows(w => w.filter(x => x.id !== id));
    const open = (title: string, node: React.ReactNode) => { const id = crypto.randomUUID(); setWindows(w => [...w, { id, title, node }]); return id; };
    const run = async (work: () => Promise<any>, message?: string) => { setError(''); try {
        await work();
        if (message) {
            setNotice(message);
            refresh();
        }
    }
    catch (e) {
        setError((e as Error).message);
    } };
    const form = (title: string, fields: Field[], initial: Row, save: (v: Row) => Promise<any>) => { let id = ''; id = open(title, <Form fields={fields} initial={initial} onSubmit={async (v) => { await save(v); close(id); refresh(); setNotice('저장했습니다.'); }}/>); };
    const history = (row: Row) => run(async () => { const v = await json(`products/${row.id}/history`); open('상품 변경 이력', <><p className="hint">옵션과 연결 관계가 확인된 링크만 사용합니다.</p>{v.link ? <a className="external-link" href={v.link} target="_blank" rel="noreferrer">쿠팡 상품 열기 ↗</a> : <div className="info">링크 확인 필요</div>}<h2>노출상품 ID 이력</h2><DataTable rows={v.exposure} keys={['exposed_product_id', 'source', 'first_seen', 'last_seen']}/><h2>판매상태 · 노출 ID 변경</h2><DataTable rows={v.events} keys={['event_type', 'old_value', 'new_value', 'created_at', 'source']}/></>); });
    const profile = (r: Row) => form('원가 · 사이즈형 수정', [['model', '모델명', 'readonly'], ['manual_cost', '원가(원) · 빈칸은 기존 값 유지', 'number'], ['size_type', '사이즈형 · 미선택은 기존 값 유지', 'combo', ['', '극소형', '소형', '중형', '대형 1', '대형 2', '특대형']], ['copied_size', '쿠팡에서 복사한 사이즈 (예: 극소형 - 182*311*49(mm), 455g)']], { model: r.model, manual_cost: r.cost ?? '', size_type: r.size ?? '', _profile_version: r._profile_version }, v => json('margin/profile', v));
    const ui: UI = { revision, query, searchField, run, window: open, close, form, refresh, history, profile, navigate: (p, f = 'all') => { setPage(p); setFilter(f); setQuery(''); } };
    useEffect(() => { const key = (e: KeyboardEvent) => { if (e.key === 'F5') {
        e.preventDefault();
        setSearch(true);
    } if (e.key === 'Escape') {
        setSearch(false);
        setQuery('');
    } }; window.addEventListener('keydown', key); return () => window.removeEventListener('keydown', key); }, []);
    useEffect(() => { let active = true, wasBusy = false; async function poll() { try {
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
    } } poll(); const timer = setInterval(poll, 2500); return () => { active = false; clearInterval(timer); }; }, []);
    const pages = [<Dashboard ui={ui} filter={filter}/>, <Products ui={ui}/>, <Inventory ui={ui}/>, <Master ui={ui}/>, <Margin ui={ui}/>, <Sales ui={ui}/>, <SettingsPage ui={ui}/>];
    return <div className="shell"><aside><div className="brand"><div>C</div><span>쿠팡 관리<small>WORKSPACE / LOCAL</small></span></div><p className="nav-label">판매 운영</p><nav>{nav.map(([name, Icon], i) => <button key={name} className={i === page ? 'active' : ''} onClick={() => ui.navigate(i)}><Icon size={18}/>{name}</button>)}</nav><div className="local"><ShieldCheck size={19}/><div>내 PC에서 실행<small>localhost · 기존 SQLite 연결</small></div></div><footer>쿠팡 관리 프로그램 <b>0.6.1</b></footer></aside><main><header><span>워크스페이스 <b>/ {nav[page][0]}</b></span><div className="tools"><Button variant="outline" onClick={() => setSearch(true)}><Search size={15}/>F5 검색</Button><span className={'badge ' + (online ? 'green' : 'red')}>{online ? '로컬 연결' : '연결 확인 필요'}</span></div></header><section className="content"><div className="title"><div><p className="eyebrow">COUPANG OPERATIONS</p><h1>{nav[page][0]}</h1><p>저장된 자료로 판매와 재고를 관리하세요.</p></div><Button variant="outline" onClick={refresh}><RefreshCw size={15}/>저장 자료 새로고침</Button></div>{notice && <div className="info" role="status">{notice}<button aria-label="알림 닫기" onClick={() => setNotice('')}><X size={15}/></button></div>}{error && <div className="error" role="alert">{error}<button onClick={() => setError('')}>닫기</button></div>}{(job.busy || job.message !== '대기 중') && <div className="job-status"><RefreshCw size={15} className={job.busy ? 'spin' : ''}/><span>{job.message}</span>{job.busy && <button onClick={() => run(() => json('jobs/cancel', {}))}>취소</button>}{job.errors?.length > 0 && <button onClick={() => open('조회 오류', <pre className="log-text">{job.errors.join('\n')}</pre>)}>오류 {job.errors.length}건 확인</button>}</div>}{query && <div className="query-chip">{searchField ? labels[searchField] : '전체'}: {query}<button onClick={() => setQuery('')}>Esc · 해제 ×</button></div>}{pages[page]}</section></main>{windows.map((w, i) => <FloatWindow key={w.id} title={w.title} index={i} onClose={() => close(w.id)}>{w.node}</FloatWindow>)}{search && <div className="overlay" style={{ zIndex: 2147483647 }} onClick={() => setSearch(false)}><section role="dialog" aria-modal="true" aria-label="F5 검색" onClick={e => e.stopPropagation()}><h2>현재 화면 검색</h2><p>전체 · 노출상품 ID · 옵션 ID · 등록상품 ID · 모델명 · 등록상품명 · 노출상품명</p><select aria-label="검색 범위" value={searchField} onChange={e => setSearchField(e.target.value)}>{['', 'exposed_product_id', 'option_id', 'registered_product_id', 'model', 'product_name', 'display_name'].map(k => <option key={k} value={k}>{k ? labels[k] : '전체'}</option>)}</select><input autoFocus aria-label="검색어" value={query} onChange={e => setQuery(e.target.value)} onKeyDown={e => { if (e.key === 'Enter')
        setSearch(false); }}/><Button onClick={() => setSearch(false)}>검색</Button><Button variant="outline" onClick={() => { setQuery(''); setSearch(false); }}>검색 해제</Button></section></div>}</div>;
}
createRoot(document.getElementById('root')!).render(<App />);
