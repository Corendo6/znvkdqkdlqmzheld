import React, { useMemo, useState } from 'react';
import { Plus } from 'lucide-react';
import { Button } from '../button';
import { json, DataTable, Details, type Row } from '../shared';
import { type UI, useData, Loading, dayAgo, remove } from '../pageSupport';
import { usePreference } from '../preferences';

const KEYS = ['date', 'date_kind', 'record_type', 'model', 'product_name', 'option_id', 'quantity', 'shipment_no', 'center', 'category', 'memo'];

export function InboundHistory({ ui }: { ui: UI }) {
    const { data, error } = useData('inbound/history', ui.revision);
    const [source, setSource] = usePreference<string>('inbound-history:source', '');
    const [from, setFrom] = useState(''), [to, setTo] = useState(''), [model, setModel] = useState('');
    const [selected, setSelected] = useState<Row[]>([]);
    const rows = useMemo(() => (data || []).filter((r: Row) => (!source || r.record_type === source) && (!from || (r.date || '') >= from) && (!to || (r.date || '') <= to) && (!model || String(r.model || '').toLowerCase().includes(model.toLowerCase()))), [data, source, from, to, model]);
    if (!data) return <Loading error={error}/>;
    const legacySelected = selected.filter(r => r.record_type === '기존 수동 입고 기록');
    const counts = { legacy: data.filter((r: Row) => r.record_type === '기존 수동 입고 기록').length, done: data.filter((r: Row) => r.record_type === '입고 완료').length };
    return <div className="inbound-page">
        <div className="inbound-filters">
            <label>자료<select value={source} onChange={e => setSource(e.target.value)}><option value="">전체 ({data.length})</option><option value="기존 수동 입고 기록">기존 수동 입고 기록 ({counts.legacy})</option><option value="입고 완료">신규 입고 완료 ({counts.done})</option></select></label>
            <label>날짜<input type="date" value={from} onChange={e => setFrom(e.target.value)}/></label><span>~</span><input aria-label="날짜 끝" type="date" value={to} onChange={e => setTo(e.target.value)}/>
            <label>모델<input value={model} placeholder="모델명" onChange={e => setModel(e.target.value)}/></label>
            {(source || from || to || model) && <button className="link" onClick={() => { setSource(''); setFrom(''); setTo(''); setModel(''); }}>필터 초기화</button>}
            <span className="count">{rows.length.toLocaleString()}건</span>
        </div>
        <div className="actionbar">
            <Button variant="outline" onClick={() => ui.form('기존 방식 입고 기록 추가', [['inbound_date', '입고일', 'date'], ['model', '모델명'], ['category', '분류'], ['quantity', '입고 수량', 'number'], ['memo', '메모']], { inbound_date: dayAgo(0) }, v => json('inbounds', v))}><Plus size={14}/>기존 방식 기록 추가</Button>
            <Button variant="outline" disabled={!legacySelected.length} onClick={() => remove(ui, 'inbounds', legacySelected.map(r => ({ id: r.legacy_id, _version: r._legacy_version })))}>선택한 기존 기록 삭제</Button>
            <Button variant="outline" onClick={() => ui.navigate('rocket.inbound')}>입고 관리로 이동</Button>
        </div>
        <p className="hint">기존 수동 입고 기록은 원래의 <b>입고일</b>로 보관하며 도착예정일로 바꾸지 않습니다. 신규 입고 완료 건은 실제 입고일(미입력 시 도착예정일, 날짜 종류에 표시)과 실제 확인 수량(미입력 시 예정 수량)을 표시합니다. 기존 기록은 신규 입고 건으로 자동 변환하지 않습니다.</p>
        <DataTable tableId="inbound-history" rows={rows} keys={KEYS} available={['quantity_kind', 'legacy_id']} query={ui.query} searchField={ui.searchField} selected={selected} onSelect={setSelected} allRows={data} onOpen={r => ui.window('입고 이력 상세', <Details value={r}/>)}/>
    </div>;
}
