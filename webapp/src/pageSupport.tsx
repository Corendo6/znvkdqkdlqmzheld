import React, { useEffect, useMemo, useState, useRef } from 'react';
import { Button } from './button';
import { json, download, labels, show, type Row, type Field } from './shared';
export function dayAgo(n: number) { const d = new Date(Date.now() + 9 * 3600000 - n * 86400000); return d.toISOString().slice(0, 10); }
export const productKeys = ['product_name', 'option_name', 'fulfillment_type', 'sale_status', 'sale_price', 'coupon_price', 'effective_price', 'coupon_state', 'coupon_source', 'map_source', 'map_price', 'price_diff', 'api_stock_quantity', 'option_id', 'exposed_product_id'];
export const inventoryKeys = ['product_name', 'option_name', 'stock', 'pending', 'planned_inbound', 'last7', 'gap7', 'recommended', 'days', 'state', 'yesterday', 'sales_30', 'option_id'];
export const marginKeys = ['product_name', 'option_name', 'sale', 'cost', 'size', 'logistics', 'margin', 'margin_rate', 'missing'];
export type UI = {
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
    editProduct: (row?: Row) => void;
    navigate: (page: string | number, filter?: string, target?: Row | null) => void;
    target?: Row | null;
    openOption: (row: Row) => void;
};
const readCache = new Map<string, {
    revision: number;
    data: any;
}>();
export function useData(path: string, revision: number) {
    const [data, setData] = useState<any>(() => readCache.get(path)?.revision === revision ? readCache.get(path)?.data : null), [error, setError] = useState('');
    const previousPath = useRef(path);
    useEffect(() => {
        let active = true;
        if (previousPath.current !== path) {
            setData(null);
            previousPath.current = path;
        }
        setError('');
        json(path).then(v => {
            if (active) {
                if (readCache.size > 25)
                    readCache.delete(readCache.keys().next().value!);
                readCache.set(path, { revision, data: v });
                setData(v);
            }
        }).catch(e => {
            if (active)
                setError(e.message);
        });
        return () => { active = false; };
    }, [path, revision]);
    return { data, error };
}
export function Loading({ error }: {
    error: string;
}) { return error ? <div className="error" role="alert">{error}</div> : <div className="empty">저장된 자료를 불러오고 있습니다…</div>; }
export function Tabs({ items, value, onChange }: {
    items: [
        string,
        string
    ][];
    value: string;
    onChange: (v: string) => void;
}) { return <div className="page-tabs">{items.map(([v, n]) => <button key={v} className={v === value ? 'selected' : ''} onClick={() => onChange(v)}>{n}</button>)}</div>; }
export function Columns({ keys, setKeys, available }: {
    keys: string[];
    setKeys: (v: string[]) => void;
    available: string[];
}) { return <details className="column-menu"><summary>표시 열</summary><div>{available.map(k => <label key={k}><input type="checkbox" checked={keys.includes(k)} onChange={e => setKeys(e.target.checked ? [...keys, k] : keys.filter(v => v !== k))}/>{labels[k] || k}</label>)}</div></details>; }
export function exportTable(ui: UI, table: string) { return ui.run(async () => { const rows = await json(['inventory', 'margin'].includes(table) ? table : 'rows/' + table + '?export=true'); let id = ''; id = ui.window('전체 CSV 내보내기', <><p className="hint">검색·필터를 적용하지 않은 조회 범위 전체를 저장합니다.</p><p>내보낼 자료: <b>{rows.length.toLocaleString()}건</b></p><div className="actionbar"><Button onClick={() => ui.run(async () => { await download('export/' + table, table + '.csv'); ui.close(id); })}>전체 {rows.length}건 CSV 저장</Button><Button variant="outline" onClick={() => ui.close(id)}>취소</Button></div></>); }); }
export function copyRows(ui: UI, rows: Row[], keys: string[]) { return ui.run(() => navigator.clipboard.writeText([keys.map(k => labels[k] || k).join('\t'), ...rows.map(r => keys.map(k => show(r[k]).replace(/[\t\r\n]/g, ' ')).join('\t'))].join('\n')), '선택한 행을 복사했습니다.'); }
export function remove(ui: UI, table: string, rows: Row[]) {
    ui.form(`${rows.length}건 삭제`, [['confirmation', '삭제하려면 “삭제”를 입력하세요']], {}, async (v) => {
        if (v.confirmation !== '삭제')
            throw new Error('삭제를 입력하세요.');
        return json('delete/' + table, { items: rows });
    });
}
