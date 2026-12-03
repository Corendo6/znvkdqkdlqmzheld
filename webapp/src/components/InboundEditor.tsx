import React, { useEffect, useMemo, useState } from 'react';
import { Plus, Trash2, Search } from 'lucide-react';
import { Button } from '../button';
import { json, type Row } from '../shared';
import { STATUSES, expectedBoxes } from '../inboundLogic';
import { markDirty } from '../dirtyWindows';

const HEADER_LABELS: Record<string, string> = { shipment_no: '입고번호', center: '입고센터', expected_date: '도착예정일', arrived_date: '실제 입고일', status: '입고 상태', needs_review: '확인 필요', box_count: '실제 박스 수(전체)', memo: '비고' };
const ITEM_KEYS = ['product_name', 'model', 'option_id', 'planned_qty', 'confirmed_qty', 'units_per_box', 'actual_boxes', 'memo'];
const blankItem = () => ({ product_name: '', model: '', option_id: '', planned_qty: '', confirmed_qty: '', units_per_box: '', actual_boxes: '', memo: '', _key: crypto.randomUUID() });
const value = (v: any) => (v === null || v === undefined ? '' : v);

export function InboundEditor({ initial, rules, centers, windowId, onSaved, onCancel }: {
    initial?: Row;
    rules: Row[];
    centers: string[];
    windowId: () => string;
    onSaved: () => void;
    onCancel: () => void;
}) {
    const start = useMemo<Row>(() => ({
        shipment_no: value(initial?.shipment_no), center: value(initial?.center), expected_date: value(initial?.expected_date), arrived_date: value(initial?.arrived_date),
        status: initial?.status || '입고 예정', needs_review: !!initial?.needs_review, box_count: value(initial?.box_count), memo: value(initial?.memo),
    }), [initial]);
    const startItems = useMemo(() => (initial?.items?.length ? initial.items.map((i: Row) => ({ ...Object.fromEntries(ITEM_KEYS.map(k => [k, value(i[k])])), id: i.id, _key: 'id' + i.id })) : [blankItem()]), [initial]);
    const [header, setHeader] = useState<Row>(start), [items, setItems] = useState<Row[]>(startItems);
    const [options, setOptions] = useState<Row[] | null>(null), [picker, setPicker] = useState<string | null>(null), [term, setTerm] = useState('');
    const [busy, setBusy] = useState(false), [error, setError] = useState(''), [review, setReview] = useState<[string, any, any][] | null>(null);
    const ruleMap = useMemo(() => Object.fromEntries(rules.map(r => [r.model, r.units_per_box])), [rules]);
    const dirty = JSON.stringify([header, items.map(({ _key, ...i }) => i)]) !== JSON.stringify([start, startItems.map(({ _key, ...i }: Row) => i)]);
    useEffect(() => { markDirty(windowId(), dirty); }, [dirty]);
    useEffect(() => () => markDirty(windowId(), false), []);
    useEffect(() => {
        if (!dirty) return;
        const warn = (e: BeforeUnloadEvent) => { e.preventDefault(); };
        window.addEventListener('beforeunload', warn);
        return () => window.removeEventListener('beforeunload', warn);
    }, [dirty]);
    useEffect(() => { if (picker && !options) json('inbound/options').then(setOptions).catch(e => setError(e.message)); }, [picker]);

    const setItem = (key: string, patch: Row) => setItems(list => list.map(i => (i._key === key ? { ...i, ...patch } : i)));
    const found = useMemo(() => {
        const q = term.trim().toLowerCase();
        if (!options) return [];
        return (q ? options.filter(o => [o.option_id, o.product_name, o.option_name, o.model].some(v => String(v || '').toLowerCase().includes(q))) : options).slice(0, 30);
    }, [options, term]);

    function changes(): [string, any, any][] {
        const list: [string, any, any][] = Object.keys(HEADER_LABELS).filter(k => String(header[k]) !== String(start[k])).map(k => [HEADER_LABELS[k], k === 'needs_review' ? (start[k] ? '예' : '아니요') : start[k] || '—', k === 'needs_review' ? (header[k] ? '예' : '아니요') : header[k] || '—']);
        const before = new Map<string, Row>(startItems.map((i: Row) => [i._key, i] as [string, Row]));
        for (const i of items) {
            const old: Row | undefined = before.get(i._key);
            const name = i.option_id || i.model || i.product_name || '새 품목';
            if (!old) list.push(['품목 추가', '—', name]);
            else for (const k of ITEM_KEYS) if (String(old[k]) !== String(i[k])) list.push([`${name} · ${k}`, old[k] === '' ? '—' : old[k], i[k] === '' ? '—' : i[k]]);
            before.delete(i._key);
        }
        for (const old of before.values()) list.push(['품목 삭제', (old as Row).option_id || (old as Row).model || (old as Row).product_name, '—']);
        return list;
    }

    async function save() {
        setBusy(true); setError('');
        try {
            const body = { ...header, id: initial?.id, _version: initial?._version, items: items.map(({ _key, ...i }) => i) };
            await json('inbound/shipments', body);
            markDirty(windowId(), false);
            onSaved();
        } catch (e) { setError((e as Error).message); setReview(null); } finally { setBusy(false); }
    }

    function submit(e: React.FormEvent) {
        e.preventDefault();
        if (!initial) return save();
        const list = changes();
        if (!list.length) { setError('변경된 내용이 없습니다.'); return; }
        setReview(list);
    }

    if (review) return <div className="inbound-editor"><h3>변경 내용 확인</h3><table className="change-table"><thead><tr><th>항목</th><th>변경 전</th><th>변경 후</th></tr></thead><tbody>{review.map(([k, a, b], i) => <tr key={i}><td>{k}</td><td>{String(a)}</td><td><b>{String(b)}</b></td></tr>)}</tbody></table>{error && <div role="alert" className="error">{error}</div>}<div className="actionbar"><Button disabled={busy} onClick={save}>{busy ? '저장 중…' : '이대로 저장'}</Button><Button variant="outline" onClick={() => setReview(null)}>다시 수정</Button></div></div>;

    return <form className="inbound-editor" onSubmit={submit}>
        <fieldset><legend>입고 기본정보</legend><div className="inbound-form-grid">
            <label>입고번호<input value={header.shipment_no} placeholder="미발급이면 비워 두세요" inputMode="numeric" autoComplete="off" onChange={e => setHeader({ ...header, shipment_no: e.target.value })}/></label>
            <label>입고센터<input list="inbound-centers" value={header.center} placeholder="미등록" onChange={e => setHeader({ ...header, center: e.target.value })}/><datalist id="inbound-centers">{centers.map(c => <option key={c} value={c}/>)}</datalist></label>
            <label>도착예정일<input type="date" value={header.expected_date} onChange={e => setHeader({ ...header, expected_date: e.target.value })}/></label>
            <label>실제 입고일<input type="date" value={header.arrived_date} onChange={e => setHeader({ ...header, arrived_date: e.target.value })}/></label>
            <label>입고 상태<select value={header.status} onChange={e => setHeader({ ...header, status: e.target.value })}>{STATUSES.map(s => <option key={s}>{s}</option>)}</select></label>
            <label>실제 박스 수(전체)<input type="number" min={0} step={1} value={header.box_count} placeholder="미입력" onChange={e => setHeader({ ...header, box_count: e.target.value })}/></label>
            <label className="check"><input type="checkbox" checked={header.needs_review} onChange={e => setHeader({ ...header, needs_review: e.target.checked })}/>확인 필요로 표시</label>
            <label className="wide">비고<input value={header.memo} onChange={e => setHeader({ ...header, memo: e.target.value })}/></label>
        </div></fieldset>
        <fieldset><legend>입고 상품 <small>{items.length}개 품목 · 옵션 ID로 정확히 연결합니다(이름 유사도 연결 없음)</small></legend>
            <div className="item-table-wrap"><table className="item-table"><thead><tr><th>상품명</th><th>모델명</th><th>옵션 ID</th><th>예정 수량</th><th>확인 수량</th><th>박스당 수량</th><th>예상 박스</th><th>실제 박스</th><th>메모</th><th/></tr></thead><tbody>{items.map(i => {
                const per = Number(i.units_per_box) || ruleMap[i.model] || null;
                const boxes = expectedBoxes(i.planned_qty === '' ? null : Number(i.planned_qty), per);
                return <tr key={i._key}>
                    <td><div className="picker-cell"><input aria-label="상품명" value={i.product_name} onChange={e => setItem(i._key, { product_name: e.target.value })}/><button type="button" aria-label="상품 검색" title="상품 검색" onClick={() => { setPicker(i._key); setTerm(''); }}><Search size={14}/></button></div></td>
                    <td><input aria-label="모델명" value={i.model} onChange={e => setItem(i._key, { model: e.target.value })}/></td>
                    <td><input aria-label="옵션 ID" inputMode="numeric" value={i.option_id} onChange={e => setItem(i._key, { option_id: e.target.value.trim() })}/></td>
                    <td><input aria-label="입고 예정 수량" type="number" min={0} step={1} value={i.planned_qty} placeholder="미입력" onChange={e => setItem(i._key, { planned_qty: e.target.value })}/></td>
                    <td><input aria-label="실제 확인 수량" type="number" min={0} step={1} value={i.confirmed_qty} placeholder="미확인" onChange={e => setItem(i._key, { confirmed_qty: e.target.value })}/></td>
                    <td><input aria-label="박스당 수량" type="number" min={1} step={1} value={i.units_per_box} placeholder={ruleMap[i.model] ? `기준 ${ruleMap[i.model]}` : '미등록'} onChange={e => setItem(i._key, { units_per_box: e.target.value })}/></td>
                    <td className="num">{boxes ?? <span className="muted">미산정</span>}</td>
                    <td><input aria-label="실제 박스 수" type="number" min={0} step={1} value={i.actual_boxes} placeholder="미입력" onChange={e => setItem(i._key, { actual_boxes: e.target.value })}/></td>
                    <td><input aria-label="품목 메모" value={i.memo} onChange={e => setItem(i._key, { memo: e.target.value })}/></td>
                    <td><button type="button" aria-label="품목 삭제" title="품목 삭제" onClick={() => setItems(list => list.filter(x => x._key !== i._key))}><Trash2 size={15}/></button></td>
                </tr>;
            })}</tbody></table></div>
            <Button type="button" variant="outline" onClick={() => setItems(list => [...list, blankItem()])}><Plus size={14}/>품목 추가</Button>
            <p className="hint">예상 박스 = 올림(예정 수량 ÷ 박스당 수량). 혼합 박스는 품목별 합계와 실제 박스 수가 다를 수 있으므로 실제 박스 수를 따로 입력하세요. 입력한 실제 박스 수는 계산값으로 바뀌지 않습니다.</p>
        </fieldset>
        {picker && <div className="option-picker" role="dialog" aria-label="상품 선택"><div className="picker-head"><input autoFocus placeholder="옵션 ID · 상품명 · 모델명 검색" value={term} onChange={e => setTerm(e.target.value)}/><button type="button" onClick={() => setPicker(null)}>닫기</button></div>{!options ? <p className="muted">상품 목록을 불러오는 중…</p> : !found.length ? <p className="muted">일치하는 상품이 없습니다.</p> : <ul>{found.map(o => <li key={o.option_id}><button type="button" onClick={() => { setItem(picker, { option_id: o.option_id, product_name: [o.product_name, o.option_name].filter(Boolean).join(' '), model: o.model_ambiguous ? '' : o.model || '' }); setPicker(null); }}><b>{o.product_name}</b> {o.option_name}<small>옵션 {o.option_id} · {o.model_ambiguous ? '모델 여러 개(직접 입력)' : o.model || '모델 미등록'} · {o.fulfillment_type}</small></button></li>)}</ul>}</div>}
        {error && <div role="alert" className="error">{error}</div>}
        <div className="actionbar sticky-actions"><Button type="submit" disabled={busy}>{busy ? '저장 중…' : initial ? '변경 내용 확인' : '입고 건 저장'}</Button><Button type="button" variant="outline" onClick={() => { if (!dirty || confirm('저장하지 않은 변경 내용이 있습니다. 닫을까요?')) { markDirty(windowId(), false); onCancel(); } }}>취소</Button>{dirty && <span className="unsaved">저장하지 않은 변경 있음</span>}</div>
    </form>;
}
