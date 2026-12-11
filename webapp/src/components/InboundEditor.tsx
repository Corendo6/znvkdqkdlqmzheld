import React, { useEffect, useMemo, useState, useRef } from 'react';
import { Plus, Trash2, Search } from 'lucide-react';
import { Button } from '../button';
import { json, type Row } from '../shared';
import { STATUSES, expectedBoxes } from '../inboundLogic';
import { findInboundOptions, applyInboundOption, completeInboundItem, unresolvedInboundRows } from '../inboundMatching';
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
    const [lookup, setLookup] = useState<{key:string;query:string;field:string}|null>(null);
    const [lookupError, setLookupError] = useState('');
    const [matched, setMatched] = useState<Record<string,string>>({});
    const autoUnits = useRef(new Map<string,unknown>());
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
    const loadOptions = () => { setLookupError(''); json('inbound/options').then(setOptions).catch(e => setLookupError(e.message)); };
    useEffect(loadOptions, []);
    useEffect(() => {
        if (!options) return;
        setItems(list => list.map(item => {
            const filled = completeInboundItem(item, options, ruleMap);
            if (!item.units_per_box && filled.units_per_box) autoUnits.current.set(item._key, filled.units_per_box);
            return filled;
        }));
    }, [options]);
    const result = useMemo(() => findInboundOptions(options || [], lookup?.query || ''), [options, lookup]);
    function choose(key:string, option:Row, automatic=false) {
        setItems(list => list.map(item => {
            if (item._key !== key) return item;
            const next = applyInboundOption(item, option, ruleMap, autoUnits.current.get(key));
            if (!item.units_per_box || item.units_per_box === autoUnits.current.get(key)) autoUnits.current.set(key, next.units_per_box);
            return next;
        }));
        setMatched(old => ({...old,[key]:`${automatic ? '자동 연결' : '선택 완료'} · 옵션 ${option.option_id}${option.model_ambiguous ? ' · 모델 확인 필요' : ''}`}));
        setLookup(null); setPicker(null); setError('');
    }
    useEffect(() => {
        if (!lookup || !result.automatic) return;
        const timer = setTimeout(() => choose(lookup.key, result.automatic!, true), 350);
        return () => clearTimeout(timer);
    }, [lookup, options]);
    function identityInput(item:Row, field:string, input:string, composing=false) {
        const next = field === 'option_id' ? input.trim() : input;
        const patch:Row = {[field]:next};
        const linked = options?.find(o=>String(o.option_id)===String(item.option_id));
        if (field==='model' && linked && (linked.model_ambiguous || !linked.model)) {
            setItem(item._key,patch);setLookup(null);return;
        }
        // Changing an already linked identity must not retain an old option ID.
        if (item.option_id && next !== item[field]) {
            for (const k of ['product_name','model','option_id']) if (k !== field) patch[k]='';
            if (item.units_per_box === autoUnits.current.get(item._key)) patch.units_per_box='';
        }
        setItem(item._key,patch);
        setMatched(old=>({...old,[item._key]:''}));
        setLookup(composing ? null : {key:item._key,field,query:next}); setPicker(null);
    }
    function lookupKey(e:React.KeyboardEvent<HTMLInputElement>, key:string) {
        if (e.nativeEvent.isComposing || !lookup || lookup.key!==key) return;
        if (e.key==='Escape') { e.preventDefault();e.stopPropagation();setLookup(null); }
        if (e.key==='Enter') { e.preventDefault();e.stopPropagation();if(result.automatic)choose(key,result.automatic,true); }
    }

    const setItem = (key: string, patch: Row) => setItems(list => list.map(i => (i._key === key ? { ...i, ...patch } : i)));
    const found = useMemo(() => {
        const q = term.trim().toLowerCase();
        if (!options) return [];
        return (q ? options.filter(o => [o.option_id, o.product_name, o.option_name, o.model].some(v => String(v || '').toLowerCase().includes(q))) : options).slice(0, 30);
    }, [options, term]);

    function changes(current:Row[]=items): [string, any, any][] {
        const list: [string, any, any][] = Object.keys(HEADER_LABELS).filter(k => String(header[k]) !== String(start[k])).map(k => [HEADER_LABELS[k], k === 'needs_review' ? (start[k] ? '예' : '아니요') : start[k] || '—', k === 'needs_review' ? (header[k] ? '예' : '아니요') : header[k] || '—']);
        const before = new Map<string, Row>(startItems.map((i: Row) => [i._key, i] as [string, Row]));
        for (const i of current) {
            const old: Row | undefined = before.get(i._key);
            const name = i.option_id || i.model || i.product_name || '새 품목';
            if (!old) list.push(['품목 추가', '—', name]);
            else for (const k of ITEM_KEYS) if (String(old[k]) !== String(i[k])) list.push([`${name} · ${k}`, old[k] === '' ? '—' : old[k], i[k] === '' ? '—' : i[k]]);
            before.delete(i._key);
        }
        for (const old of before.values()) list.push(['품목 삭제', (old as Row).option_id || (old as Row).model || (old as Row).product_name, '—']);
        return list;
    }

    async function save(current:Row[]=items) {
        setBusy(true); setError('');
        try {
            const body = { ...header, id: initial?.id, _version: initial?._version, items: current.map(({ _key, ...i }) => i) };
            await json('inbound/shipments', body);
            markDirty(windowId(), false);
            onSaved();
        } catch (e) { setError((e as Error).message); setReview(null); } finally { setBusy(false); }
    }

    function submit(e: React.FormEvent) {
        e.preventDefault();
        if (!options) { setError('상품 목록을 불러온 뒤 다시 저장하세요.'); return; }
        let current = items;
        if (lookup && result.automatic) {
            current = items.map(item => item._key===lookup.key ? applyInboundOption(item,result.automatic!,ruleMap,autoUnits.current.get(item._key)) : item);
            setItems(current); setLookup(null);
        }
        const unresolved = unresolvedInboundRows(current,startItems,options);
        if (unresolved.length) { setError(`${unresolved.join(', ')}번째 품목의 상품을 검색 결과에서 선택하세요. 옵션이 확인되기 전에는 저장하지 않습니다.`); return; }
        if (!initial) return save(current);
        const list = changes(current);
        if (!list.length) { setError('변경된 내용이 없습니다.'); return; }
        setReview(list);
    }

    if (review) return <div className="inbound-editor"><h3>변경 내용 확인</h3><table className="change-table"><thead><tr><th>항목</th><th>변경 전</th><th>변경 후</th></tr></thead><tbody>{review.map(([k, a, b], i) => <tr key={i}><td>{k}</td><td>{String(a)}</td><td><b>{String(b)}</b></td></tr>)}</tbody></table>{error && <div role="alert" className="error">{error}</div>}<div className="actionbar"><Button disabled={busy} onClick={() => save()}>{busy ? '저장 중…' : '이대로 저장'}</Button><Button variant="outline" onClick={() => setReview(null)}>다시 수정</Button></div></div>;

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
        <fieldset><legend>입고 상품 <small>{items.length}개 품목 · 로켓그로스 상품명 · 모델명 · 옵션 ID 입력 시 자동 검색 · 여러 후보는 직접 선택</small></legend>
            <div className="item-table-wrap"><table className="item-table"><thead><tr><th>상품명</th><th>모델명</th><th>옵션 ID</th><th>예정 수량</th><th>확인 수량</th><th>박스당 수량</th><th>예상 박스</th><th>실제 박스</th><th>메모</th><th/></tr></thead><tbody>{items.map(i => {
                const per = Number(i.units_per_box) || ruleMap[i.model] || null;
                const boxes = expectedBoxes(i.planned_qty === '' ? null : Number(i.planned_qty), per);
                return <React.Fragment key={i._key}><tr>
                    <td><div className="picker-cell"><input aria-label="상품명" value={i.product_name} onFocus={() => setLookup({key:i._key,field:'product_name',query:i.product_name})} onChange={e => identityInput(i,'product_name',e.target.value,(e.nativeEvent as InputEvent).isComposing)} onCompositionEnd={e=>setLookup({key:i._key,field:'product_name',query:e.currentTarget.value})} onKeyDown={e=>lookupKey(e,i._key)}/><button type="button" aria-label="상품 검색" title="상품 검색" onClick={() => { setLookup(null); setPicker(i._key); setTerm(i.model || i.product_name || i.option_id || ''); }}><Search size={14}/></button></div></td>
                    <td><input aria-label="모델명" value={i.model} onFocus={() => setLookup({key:i._key,field:'model',query:i.model})} onChange={e => identityInput(i,'model',e.target.value,(e.nativeEvent as InputEvent).isComposing)} onCompositionEnd={e=>setLookup({key:i._key,field:'model',query:e.currentTarget.value})} onKeyDown={e=>lookupKey(e,i._key)}/></td>
                    <td><input aria-label="옵션 ID" inputMode="numeric" value={i.option_id} onFocus={() => setLookup({key:i._key,field:'option_id',query:i.option_id})} onChange={e => identityInput(i,'option_id',e.target.value)} onKeyDown={e=>lookupKey(e,i._key)}/></td>
                    <td><input aria-label="입고 예정 수량" type="number" min={0} step={1} value={i.planned_qty} placeholder="미입력" onChange={e => setItem(i._key, { planned_qty: e.target.value })}/></td>
                    <td><input aria-label="실제 확인 수량" type="number" min={0} step={1} value={i.confirmed_qty} placeholder="미확인" onChange={e => setItem(i._key, { confirmed_qty: e.target.value })}/></td>
                    <td><input aria-label="박스당 수량" type="number" min={1} step={1} value={i.units_per_box} placeholder={ruleMap[i.model] ? `기준 ${ruleMap[i.model]}` : '미등록'} onChange={e => {autoUnits.current.delete(i._key);setItem(i._key, { units_per_box: e.target.value });}}/></td>
                    <td className="num">{boxes ?? <span className="muted">미산정</span>}</td>
                    <td><input aria-label="실제 박스 수" type="number" min={0} step={1} value={i.actual_boxes} placeholder="미입력" onChange={e => setItem(i._key, { actual_boxes: e.target.value })}/></td>
                    <td><input aria-label="품목 메모" value={i.memo} onChange={e => setItem(i._key, { memo: e.target.value })}/></td>
                    <td><button type="button" aria-label="품목 삭제" title="품목 삭제" onClick={() => {setLookup(null);setItems(list => list.filter(x => x._key !== i._key));}}><Trash2 size={15}/></button></td>
                </tr>
                {lookup?.key===i._key && lookup?.query.trim() && <tr className="inline-options-row"><td colSpan={10}><div className="inline-options" role="region" aria-label="자동 상품 검색 결과">
                    <div className="picker-head"><strong>{!options ? '상품 목록을 불러오는 중…' : result.automatic ? '정확한 옵션 확인 · 자동 연결 중…' : result.candidates.length ? `후보 ${result.candidates.length}개 · 옵션을 선택하세요` : '일치하는 로켓그로스 상품이 없습니다. 입력 내용을 확인하세요.'}</strong><button type="button" onClick={()=>setLookup(null)}>검색 닫기</button></div>
                    <ul>{result.candidates.slice(0,30).map(o=><li key={o.option_id}><button type="button" onClick={()=>choose(i._key,o)}><b>{o.product_name}</b> {o.option_name}<small>옵션 {o.option_id} · {o.model_ambiguous?'모델 여러 개':o.model||'모델 미등록'} · {o.fulfillment_type}</small></button></li>)}</ul>
                    {result.candidates.length>30 && <p>앞의 30개만 표시합니다. 모델명이나 옵션 ID를 더 입력하세요.</p>}
                </div></td></tr>}
                {matched[i._key] && <tr className="match-notice"><td colSpan={10} role="status">✓ {matched[i._key]}</td></tr>}
                </React.Fragment>;
            })}</tbody></table></div>
            <Button type="button" variant="outline" onClick={() => setItems(list => [...list, blankItem()])}><Plus size={14}/>품목 추가</Button>
            <p className="hint">예상 박스 = 올림(예정 수량 ÷ 박스당 수량). 혼합 박스는 품목별 합계와 실제 박스 수가 다를 수 있으므로 실제 박스 수를 따로 입력하세요. 입력한 실제 박스 수는 계산값으로 바뀌지 않습니다.</p>
        </fieldset>
        {picker && <div className="option-picker" role="dialog" aria-label="상품 선택"><div className="picker-head"><input autoFocus placeholder="옵션 ID · 상품명 · 모델명 검색" value={term} onChange={e => setTerm(e.target.value)}/><button type="button" onClick={() => setPicker(null)}>닫기</button></div>{!options ? <p className="muted">상품 목록을 불러오는 중…</p> : !found.length ? <p className="muted">일치하는 로켓그로스 상품이 없습니다.</p> : <ul>{found.map(o => <li key={o.option_id}><button type="button" onClick={() => { choose(picker,o); }}><b>{o.product_name}</b> {o.option_name}<small>옵션 {o.option_id} · {o.model_ambiguous ? '모델 여러 개(직접 입력)' : o.model || '모델 미등록'} · {o.fulfillment_type}</small></button></li>)}</ul>}</div>}
        {lookupError && <div role="alert" className="error">상품 목록 조회 실패: {lookupError} <button type="button" onClick={loadOptions}>다시 불러오기</button></div>}
        {error && <div role="alert" className="error">{error}</div>}
        <div className="actionbar sticky-actions"><Button type="submit" disabled={busy}>{busy ? '저장 중…' : initial ? '변경 내용 확인' : '입고 건 저장'}</Button><Button type="button" variant="outline" onClick={() => { if (!dirty || confirm('저장하지 않은 변경 내용이 있습니다. 닫을까요?')) { markDirty(windowId(), false); onCancel(); } }}>취소</Button>{dirty && <span className="unsaved">저장하지 않은 변경 있음</span>}</div>
    </form>;
}
