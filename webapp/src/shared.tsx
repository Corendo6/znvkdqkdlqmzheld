import React, { useMemo, useState, useEffect, useRef } from 'react';
import { ArrowDownUp, ChevronLeft, ChevronRight, X } from 'lucide-react';
import { Button } from './button';
import { labels, show, type Row, type Field } from './tableTypes';
export { labels, show, type Row, type Field } from './tableTypes';
export { DataTable, TableScope } from './components/DataTable';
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
export { ProductImage } from './components/ProductImage';
export function Form({ fields, initial = {}, onSubmit, label = '저장' }: {
    fields: Field[];
    initial?: Row;
    onSubmit: (r: Row) => Promise<any>;
    label?: string;
}) {
    const [values, setValues] = useState<Row>(() => ({ ...Object.fromEntries(fields.filter(f => f[3]?.length).map(f => [f[0], f[3]![0]])), ...initial })), [busy, setBusy] = useState(false), [error, setError] = useState('');
    return <form onSubmit={async (e) => {
            e.preventDefault();
            setBusy(true);
            setError('');
            try {
                await onSubmit(values);
            }
            catch (e) {
                setError((e as Error).message);
            }
            finally {
                setBusy(false);
            }
        }}><div className="form-grid">{fields.map(([key, name, type, options]) => <label key={key}>{name}{options ? <select value={values[key] ?? options[0]} onChange={e => setValues({ ...values, [key]: e.target.value })}>{options.map(v => <option key={v}>{v}</option>)}</select> : <input type={type === 'number' ? 'number' : type === 'date' ? 'date' : type === 'password' ? 'password' : 'text'} step="any" readOnly={type === 'readonly'} autoComplete="off" value={values[key] ?? ''} onChange={e => setValues({ ...values, [key]: e.target.value })}/>}</label>)}</div>{error && <div role="alert" className="error">{error}</div>}<Button type="submit" disabled={busy}>{busy ? '처리 중…' : label}</Button></form>;
}
let topWindow = 100;
export function FloatWindow({ title, children, onClose, index }: {
    title: string;
    children: React.ReactNode;
    onClose: () => void;
    index: number;
}) {
    const editing = /수정|추가|입력|변경|가져오기/.test(title);
    const width = Math.min(editing ? 1040 : 880, window.innerWidth - 32);
    const ref = useRef<HTMLElement>(null);
    const [pos, setPos] = useState(() => ({ x: Math.max(16, (window.innerWidth-width)/2 + index%4*16), y: Math.max(16, Math.min(80, window.innerHeight*.08) + index%4*16) }));
    useEffect(() => { const fit = () => { const box=ref.current?.getBoundingClientRect(); setPos(p => ({x:Math.max(8,Math.min(p.x,window.innerWidth-(box?.width||width)-8)),y:Math.max(8,Math.min(p.y,window.innerHeight-180))})); }; window.addEventListener('resize',fit); return () => window.removeEventListener('resize',fit); }, []);
    const [front, setFront] = useState(() => ++topWindow);
    return <section ref={ref} className={"float-window " + (editing ? "editing-window" : "reading-window")} role="dialog" aria-label={title} style={{ width, maxWidth:"calc(100vw - 32px)", left: Math.max(8, pos.x), top: pos.y, maxHeight: `calc(100vh - ${pos.y + 12}px)`, zIndex: front }} onPointerDown={() => setFront(++topWindow)}><div className="window-title" onPointerDown={e => {
            if ((e.target as HTMLElement).closest('button'))
                return;
            const start = { x: e.clientX, y: e.clientY };
            const base = pos;
            const target = e.currentTarget;
            target.setPointerCapture(e.pointerId);
            target.onpointermove = ev => setPos({ x: Math.max(0, Math.min(window.innerWidth - (ref.current?.getBoundingClientRect().width || width) - 8, base.x + ev.clientX - start.x)), y: Math.max(0, Math.min(window.innerHeight - 180, base.y + ev.clientY - start.y)) });
            target.onpointerup = () => { target.onpointermove = null; };
        }}><h2>{title}<small className="window-kind">{editing ? "수정 작업" : "조회 · 도구"}</small></h2><button aria-label="창 닫기" onClick={onClose}><X size={18}/></button></div><div className="window-body">{children}</div></section>;
}
export function Details({ value }: {
    value: Row;
}) { return <dl className="details">{Object.entries(value).filter(([k]) => !k.startsWith('_') && k !== 'search_product' && k !== 'gross').map(([k, v]) => <React.Fragment key={k}><dt>{labels[k] || k}</dt><dd className={["margin", "margin_rate"].includes(k) && typeof v === "number" && v < 0 ? "margin-loss" : undefined}>{show(v)}</dd></React.Fragment>)}</dl>; }
