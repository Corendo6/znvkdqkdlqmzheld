import React, { useMemo, useState } from 'react';
import { useReactTable, getCoreRowModel, getSortedRowModel, getFilteredRowModel, getPaginationRowModel, flexRender, type ColumnDef, type SortingState } from '@tanstack/react-table';
import { ArrowDownUp, ChevronLeft, ChevronRight, X } from 'lucide-react';
import { Button } from './button';
export type Row = Record<string, any>;
export type Field = [
    string,
    string,
    string?,
    string[]?
];
export const labels: Record<string, string> = { effective_price: '실판매가', coupon_state: '쿠폰 확인 상태', coupon_source: '쿠폰가 출처', map_source: '지도가 출처', id: '번호', product_name: '등록상품명', display_name: '노출상품명', option_name: '옵션명', option_id: '옵션 ID', model: '모델명', registered_product_id: '등록상품 ID', exposed_product_id: '노출상품 ID', fulfillment_type: '배송방식', sale_status: '판매상태', sale_price: '판매가', coupon_price: '쿠폰 적용가', map_price: '지도가', price_diff: '가격 차이', api_stock_quantity: '재고', category: '분류', note: '메모', gift: '사은품', link: '상품 링크', created_at: '등록일', updated_at: '수정일', source: '자료 출처', sale_date: '날짜', revenue: '매출', orders: '주문 수', quantity: '판매량', method: '판매방식', stock: '판매가능', pending: '입고중', recommended: '권장입고', yesterday: '어제 판매', last7: '7일 판매', sales_30: '30일 판매', gap7: '7일 기준 부족수량', days: '소진 예상(일)', state: '재고 상태', external_sku_id: 'SKU ID', checked_at: '재고 조회 시각', sale: '판매가', cost: '원가', size: '사이즈형', logistics: '물류비(VAT 포함)', commission: '수수료(%)', settlement: '정산가', margin: '마진', margin_rate: '마진율(%)', missing: '미입력 항목', event_type: '변경 구분', old_value: '이전 값', new_value: '새 값', acknowledged_at: '확인 시각', first_seen: '최초 확인', last_seen: '최근 확인', inbound_date: '입고일', memo: '메모', tier_label: '가격 구간', size_type: '사이즈형', min_price: '가격 하한', max_price: '가격 상한', shipping_current: '배송비', inout_current: '입출고비', shipping_regular: '기본 배송비', inout_regular: '기본 입출고비', supply_price: '공급가', coupang_price: '쿠팡가', color: '색상', pack_qty: '묶음 수량', package_type: '포장 방식', size_mm: '크기(mm)', kc: 'KC 인증', status_note: '상태', source_sheet: '원본 시트', source_file: '원본 파일', previous_quantity: '비교일 판매량', quantity_delta: '판매량 증감', previous_revenue: '비교일 매출', revenue_delta: '매출 증감', cost_source: '원가 출처', sale_source: '판매가 출처', size_source: '사이즈 출처', pending_note: '입고 메모', sales_30_source: '30일 판매 출처', yesterday_status: '어제 수집 상태', last7_status: '7일 수집 상태', sales_30_status: '30일 수집 상태', sales_missing_dates: '미수집 날짜', sales_unverified_dates: '검증 필요 날짜' };
export function show(value: any): string { return value === null || value === undefined || value === '' ? '—' : Array.isArray(value) ? value.join(', ') : typeof value === 'number' ? value.toLocaleString('ko-KR', { maximumFractionDigits: 1 }) : typeof value === 'object' ? JSON.stringify(value) : String(value); }
const hash = new URLSearchParams(location.hash.slice(1));
if (hash.has('session')) {
    sessionStorage.setItem('local-session', hash.get('session')!);
    history.replaceState(null, '', location.pathname);
}
export async function api(path: string, body?: any, raw?: File) {
    const res = await fetch('/api/' + path, { method: body !== undefined || raw ? 'POST' : 'GET', headers: { Authorization: 'Bearer ' + (sessionStorage.getItem('local-session') || ''), ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}) }, body: raw || (body !== undefined ? JSON.stringify(body) : undefined) });
    if (!res.ok) {
        let detail = '요청을 처리하지 못했습니다.';
        try {
            detail = (await res.json()).detail || detail;
        }
        catch { }
        throw new Error(typeof detail === 'string' ? detail : JSON.stringify(detail));
    }
    return res;
}
export async function json(path: string, body?: any) { return (await api(path, body)).json(); }
export async function download(path: string, name: string, body?: any) { const b = await (await api(path, body)).blob(); const url = URL.createObjectURL(b); const a = document.createElement('a'); a.href = url; a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(url), 1000); }
export function ProductImage({ row }: {
    row: Row;
}) { let url = ''; try {
    const u = new URL(row.image_url || row.search_product?.image_url || '');
    if (u.protocol === 'https:' && u.hostname.endsWith('.coupangcdn.com'))
        url = u.href;
}
catch { } return url ? <img className="product-photo" src={url} loading="lazy" referrerPolicy="no-referrer" alt="" onError={e => { e.currentTarget.style.display = 'none'; }}/> : null; }
export function DataTable({ rows, keys, query = '', searchField = '', onOpen, selected = [], onSelect, compact = false, actions }: {
    rows: Row[];
    keys: string[];
    query?: string;
    searchField?: string;
    onOpen?: (r: Row) => void;
    selected?: Row[];
    onSelect?: (r: Row[]) => void;
    compact?: boolean;
    actions?: (r: Row) => React.ReactNode;
}) {
    const [sorting, setSorting] = useState<SortingState>([]);
    const columns = useMemo<ColumnDef<Row>[]>(() => keys.map(key => ({ accessorKey: key, header: labels[key] || key, cell: ({ getValue, row }) => {
            const v = getValue();
            if (key === 'product_name')
                return <div className="product-cell"><ProductImage row={row.original}/><span className="product-title">{show(v)}</span></div>;
            if (['state', 'sale_status', 'event_type'].includes(key))
                return <span className={'badge ' + ((row.original.urgent || String(v).includes('긴급')) ? 'red' : v === '판매중' ? 'green' : '')}>{v === 'exposure_id' ? '노출 ID 변경' : v === 'sale_status' ? '판매상태 변경' : show(v)}</span>;
            if (['yesterday', 'last7', 'sales_30'].includes(key) && v == null)
                return <span className="amber">{row.original[key + '_status'] || '미확인'}</span>;
            return <span className={typeof v === 'number' ? 'number' : ''}>{show(v)}</span>;
        } })), [keys.join('|')]);
    const table = useReactTable({ data: rows, columns, state: { sorting, globalFilter: query }, onSortingChange: setSorting, globalFilterFn: (r, _id, value) => {
            const data = r.original._search_fields || r.original.search_product || r.original;
            const vals = searchField ? [data[searchField]] : Object.values(data);
            return vals.some(v => String(v ?? '').toLowerCase().includes(String(value).toLowerCase()));
        }, getCoreRowModel: getCoreRowModel(), getSortedRowModel: getSortedRowModel(), getFilteredRowModel: getFilteredRowModel(), getPaginationRowModel: getPaginationRowModel(), initialState: { pagination: { pageSize: 25 } } });
    const visible = table.getRowModel().rows.map(r => r.original);
    const choose = (r: Row) => onSelect?.(selected.includes(r) ? selected.filter(v => v !== r) : [...selected, r]);
    return <article className={compact ? 'dense' : ''}><div className="table-wrap"><table><thead>{table.getHeaderGroups().map(g => <tr key={g.id}>{onSelect && <th><input aria-label="현재 페이지 전체 선택" type="checkbox" checked={!!visible.length && visible.every(r => selected.includes(r))} onChange={e => onSelect(e.target.checked ? [...new Set([...selected, ...visible])] : selected.filter(r => !visible.includes(r)))}/></th>}{g.headers.map(h => <th key={h.id}><button onClick={h.column.getToggleSortingHandler()}>{flexRender(h.column.columnDef.header, h.getContext())}<ArrowDownUp size={11}/>{h.column.getIsSorted() === 'asc' ? '↑' : h.column.getIsSorted() === 'desc' ? '↓' : ''}</button></th>)}{actions && <th>작업</th>}</tr>)}</thead><tbody>{table.getRowModel().rows.map(r => <tr key={r.id} className={(selected.includes(r.original) ? 'chosen ' : '') + (r.original.urgent ? 'urgent' : '')} tabIndex={onOpen ? 0 : undefined} onDoubleClick={() => onOpen?.(r.original)} onKeyDown={e => { if (e.key === 'Enter' && (e.target === e.currentTarget || (e.target as HTMLElement).tagName === 'TD')) {
        e.preventDefault();
        onOpen?.(r.original);
    } }}>{onSelect && <td><input aria-label={'선택 ' + show(r.original.option_name || r.original.model || r.original.id)} type="checkbox" checked={selected.includes(r.original)} onChange={() => choose(r.original)}/></td>}{r.getVisibleCells().map(c => <td key={c.id} tabIndex={0} title="Ctrl+C로 셀 복사" onKeyDown={e => { if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'c') {
        e.preventDefault();
        navigator.clipboard.writeText(show(c.getValue())).catch(() => { });
    } }}>{flexRender(c.column.columnDef.cell, c.getContext())}</td>)}{actions && <td className="row-actions">{actions(r.original)}</td>}</tr>)}</tbody></table>{!table.getRowModel().rows.length && <div className="empty">표시할 자료가 없습니다. 검색 조건과 수집 상태를 확인하세요.</div>}</div><div className="pagination"><span>{table.getFilteredRowModel().rows.length.toLocaleString()}건 {selected.length ? `· ${selected.length}건 선택` : ''} {query && `· ${query} · Esc 해제`}</span><div><select aria-label="페이지당 행 수" value={table.getState().pagination.pageSize} onChange={e => table.setPageSize(Number(e.target.value))}>{[25, 50, 100, 250].map(v => <option key={v}>{v}</option>)}</select><Button variant="outline" aria-label="이전 페이지" disabled={!table.getCanPreviousPage()} onClick={() => table.previousPage()}><ChevronLeft size={15}/></Button><span>{table.getState().pagination.pageIndex + 1} / {Math.max(1, table.getPageCount())}</span><Button variant="outline" aria-label="다음 페이지" disabled={!table.getCanNextPage()} onClick={() => table.nextPage()}><ChevronRight size={15}/></Button></div></div></article>;
}
export function Form({ fields, initial = {}, onSubmit, label = '저장' }: {
    fields: Field[];
    initial?: Row;
    onSubmit: (r: Row) => Promise<any>;
    label?: string;
}) {
    const [values, setValues] = useState<Row>(initial), [busy, setBusy] = useState(false), [error, setError] = useState('');
    return <form onSubmit={async (e) => { e.preventDefault(); setBusy(true); setError(''); try {
        await onSubmit(values);
    }
    catch (e) {
        setError((e as Error).message);
    }
    finally {
        setBusy(false);
    } }}><div className="form-grid">{fields.map(([key, name, type, options]) => <label key={key}>{name}{options ? <select value={values[key] ?? options[0]} onChange={e => setValues({ ...values, [key]: e.target.value })}>{options.map(v => <option key={v}>{v}</option>)}</select> : <input type={type === 'number' ? 'number' : type === 'date' ? 'date' : type === 'password' ? 'password' : 'text'} step="any" readOnly={type === 'readonly'} autoComplete="off" value={values[key] ?? ''} onChange={e => setValues({ ...values, [key]: e.target.value })}/>}</label>)}</div>{error && <div role="alert" className="error">{error}</div>}<Button type="submit" disabled={busy}>{busy ? '처리 중…' : label}</Button></form>;
}
let topWindow = 100;
export function FloatWindow({ title, children, onClose, index }: {
    title: string;
    children: React.ReactNode;
    onClose: () => void;
    index: number;
}) {
    const [pos, setPos] = useState({ x: Math.min(280 + index * 24, window.innerWidth - 620), y: 90 + index % 6 * 25 });
    const [front, setFront] = useState(() => ++topWindow);
    return <section className="float-window" role="dialog" aria-label={title} style={{ left: Math.max(8, pos.x), top: pos.y, zIndex: front }} onPointerDown={() => setFront(++topWindow)}><div className="window-title" onPointerDown={e => { if ((e.target as HTMLElement).closest('button'))
        return; const start = { x: e.clientX, y: e.clientY }; const base = pos; const target = e.currentTarget; target.setPointerCapture(e.pointerId); target.onpointermove = ev => setPos({ x: Math.max(0, Math.min(window.innerWidth - 80, base.x + ev.clientX - start.x)), y: Math.max(0, Math.min(window.innerHeight - 60, base.y + ev.clientY - start.y)) }); target.onpointerup = () => { target.onpointermove = null; }; }}><h2>{title}</h2><button aria-label="창 닫기" onClick={onClose}><X size={18}/></button></div><div className="window-body">{children}</div></section>;
}
export function Details({ value }: {
    value: Row;
}) { return <dl className="details">{Object.entries(value).filter(([k]) => !k.startsWith('_') && k !== 'search_product' && k !== 'gross').map(([k, v]) => <React.Fragment key={k}><dt>{labels[k] || k}</dt><dd>{show(v)}</dd></React.Fragment>)}</dl>; }
