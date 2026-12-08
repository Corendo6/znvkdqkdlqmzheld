import React, { useMemo, useState, useRef } from 'react';
import { Plus, Upload, CalendarDays, Table2, Boxes, ChevronLeft, ChevronRight, AlertTriangle, Truck, PackageCheck, CalendarClock, X, Download } from 'lucide-react';
import { Button } from '../button';
import { api, json, DataTable, type Row } from '../shared';
import { type UI, useData, Loading } from '../pageSupport';
import { usePreference } from '../preferences';
import { InboundEditor } from '../components/InboundEditor';
import { STATUSES, WEEKDAYS, emptyFilters, type Filters, matchesFilters, daySummaries, monthGrid, monthSummary, shiftMonth, monthKey, weekRange, tableRow, statusTone } from '../inboundLogic';

const TABLE_KEYS = ['shipment_label', 'inbound_status', 'expected_date', 'center_label', 'product_label', 'models_label', 'item_count', 'planned_label', 'boxes_label', 'box_count_label', 'checks_label', 'memo'];
const TABLE_MORE = ['option_label', 'arrived_date', 'source_label', 'updated_at', 'created_at'];

export function Inbound({ ui }: { ui: UI }) {
    const { data, error } = useData('inbound/overview', ui.revision);
    const [dragging, setDragging] = useState(false);
    const dragDepth = useRef(0);
    const [view, setView] = usePreference<string>('inbound:view', 'table');
    const [filters, setFilters] = useState<Filters>(() => ({ ...emptyFilters }));
    const [month, setMonth] = useState<string>('');
    const [selectedDay, setSelectedDay] = useState<string>('');
    const [selected, setSelected] = useState<Row[]>([]);
    const shipments: Row[] = data?.shipments || [];
    const filtered = useMemo(() => shipments.filter(s => matchesFilters(s, { ...emptyFilters, ...filters })), [shipments, filters]);
    // The calendar is its own date navigator: only status/center/attention filters apply there.
    const calendarRows = useMemo(() => shipments.filter(s => matchesFilters(s, { ...emptyFilters, ...filters, date: '', from: '', to: '' })), [shipments, filters]);
    const rows = useMemo(() => filtered.map(tableRow), [filtered]);
    if (!data) return <Loading error={error}/>;
    const today: string = data.today, summary = data.summary, shownMonth = month || monthKey(today);
    const f = { ...emptyFilters, ...filters };
    const apply = (patch: Partial<Filters>, toTable = true) => { setFilters({ ...emptyFilters, ...patch }); if (toTable) setView('table'); };
    const active = f.status || f.center || f.attention || f.from || f.to || f.date;

    function edit(row?: Row) {
        const original = row ? shipments.find(s => s.id === row.id) : undefined;
        let id = '';
        id = ui.window(original ? `입고 건 수정 · ${original.shipment_no || '입고번호 미발급'}` : '입고 건 추가', <InboundEditor initial={original} rules={data.rules} centers={data.centers} windowId={() => id} onCancel={() => ui.close(id)} onSaved={() => { ui.close(id); ui.refresh(); }}/>);
    }
    function history(row: Row) {
        ui.run(async () => {
            const events: Row[] = await json(`inbound/shipments/${row.id}/events`);
            ui.window(`변경 이력 · ${row.shipment_no || '입고번호 미발급'}`, <table className="change-table"><thead><tr><th>시각</th><th>항목</th><th>이전</th><th>이후</th><th>출처</th></tr></thead><tbody>{events.map(e => <tr key={e.id}><td>{e.changed_at.replace('T', ' ').slice(0, 19)}</td><td>{fieldName(e.field)}</td><td>{e.old_value ?? '—'}</td><td>{e.new_value ?? '—'}</td><td>{e.source === 'file' ? '파일' : e.source === 'manual' ? '수동' : e.source}</td></tr>)}</tbody></table>);
        });
    }
    function changeStatus(targets: Row[], status: string) {
        const chosen = targets.map(t => shipments.find(s => s.id === t.id)).filter(Boolean) as Row[];
        if (!chosen.length) return;
        let id = '';
        id = ui.window(`입고 상태 변경 · ${chosen.length}건 → ${status}`, <StatusDialog shipments={chosen} status={status} today={today} onCancel={() => ui.close(id)} onDone={message => { ui.close(id); setSelected([]); ui.run(async () => undefined, message); }}/>);
    }
    function remove(row: Row) {
        ui.form('입고 건 삭제', [['confirmation', `입고번호 ${row.shipment_no || '미발급'} 삭제 · “삭제” 입력`]], {}, async v => {
            if (v.confirmation !== '삭제') throw new Error('삭제를 입력하세요.');
            const original = shipments.find(s => s.id === row.id);
            return json('inbound/shipments/delete', { id: row.id, _version: original?._version });
        });
    }

    return <div className="inbound-page" onDragEnter={e => { if (e.dataTransfer.types.includes('Files')) { e.preventDefault(); dragDepth.current++; setDragging(true); } }} onDragOver={e => { if (e.dataTransfer.types.includes('Files')) { e.preventDefault(); e.dataTransfer.dropEffect = 'copy'; } }} onDragLeave={() => { dragDepth.current = Math.max(0, dragDepth.current - 1); if (!dragDepth.current) setDragging(false); }} onDrop={e => { e.preventDefault(); dragDepth.current = 0; setDragging(false); const files = Array.from(e.dataTransfer.files); if (!files.length) return; if (files.length !== 1) { ui.run(async () => { throw new Error('파일은 한 번에 하나씩 가져오세요.'); }); return; } importFile(ui, files[0]); }}>
        <div role="status" style={{padding:'14px 18px', marginBottom:16, border:'2px dashed ' + (dragging ? '#2563eb' : '#cbd5e1'), borderRadius:12, background:dragging ? '#eff6ff' : '#f8fafc', color:'#475569', pointerEvents:'none'}}> {dragging ? '여기에 놓으면 가져오기 미리보기가 열립니다' : 'CSV · Excel 파일을 이 화면에 끌어다 놓으세요 · 미리보기 확인 후 저장됩니다'} </div>
        <div className="inbound-toolbar">
            <div className="segmented" role="tablist" aria-label="보기 방식">
                <button role="tab" aria-selected={view === 'table'} className={view === 'table' ? 'on' : ''} onClick={() => setView('table')}><Table2 size={15}/>표 보기</button>
                <button role="tab" aria-selected={view === 'calendar'} className={view === 'calendar' ? 'on' : ''} onClick={() => setView('calendar')}><CalendarDays size={15}/>달력 보기</button>
                <button role="tab" aria-selected={view === 'rules'} className={view === 'rules' ? 'on' : ''} onClick={() => setView('rules')}><Boxes size={15}/>포장 기준</button>
            </div>
            <div className="toolbar-actions">
                <Button onClick={() => edit()}><Plus size={15}/>입고 건 추가</Button>
                <Button variant="outline" onClick={() => importFile(ui)}><Upload size={15}/>파일 가져오기</Button>
                <Button variant="outline" onClick={downloadTemplate} title="파일 가져오기용 CSV 양식(UTF-8)을 내려받습니다"><Download size={15}/>양식 받기</Button>
                <Button variant="outline" onClick={() => ui.navigate('rocket.history')}>입고 이력</Button>
            </div>
        </div>

        <div className="inbound-cards">
            <button onClick={() => apply({ date: today })}><span><CalendarClock size={16}/>오늘 입고 예정</span><strong>{summary.today_count}<small>건</small></strong><p>총 {summary.today_quantity.toLocaleString()}개 · {today}</p></button>
            <button onClick={() => { const [from, to] = weekRange(today); apply({ from, to, status: '진행 중' }); }}><span><Truck size={16}/>이번 주 입고 예정</span><strong>{summary.week_count}<small>건</small></strong><p>총 {summary.week_quantity.toLocaleString()}개 · {summary.week_start.slice(5)}~{summary.week_end.slice(5)}</p></button>
            <button onClick={() => apply({ status: '입고 진행' })}><span><PackageCheck size={16}/>진행 중 입고</span><strong>{summary.in_progress}<small>건</small></strong><p>입고 진행 상태</p></button>
            <button className={summary.attention ? 'warn' : ''} onClick={() => apply({ attention: true })}><span><AlertTriangle size={16}/>확인 필요</span><strong>{summary.attention}<small>건</small></strong><p>예정일 경과 {summary.overdue}건 · 날짜 미지정 {summary.undated}건</p></button>
        </div>
        {summary.week_centers.length > 0 && <div className="center-chips"><span>이번 주 센터별</span>{summary.week_centers.map((c: Row) => <button key={c.center} onClick={() => { const [from, to] = weekRange(today); apply({ center: c.center, from, to, status: '진행 중' }); }}>{c.center} <b>{c.count}건</b> · {c.quantity.toLocaleString()}개</button>)}</div>}

        {view === 'rules' ? <PackRules ui={ui} rules={data.rules}/> : <>
            <div className="inbound-filters">
                <label>상태<select value={f.status} onChange={e => setFilters({ ...f, status: e.target.value })}><option value="">전체</option><option>진행 중</option>{STATUSES.map(s => <option key={s}>{s}</option>)}</select></label>
                <label>센터<select value={f.center} onChange={e => setFilters({ ...f, center: e.target.value })}><option value="">전체</option><option>센터 미확인</option>{data.centers.map((c: string) => <option key={c}>{c}</option>)}</select></label>
                {view === 'table' && <><label>도착예정일<input type="date" value={f.from} onChange={e => setFilters({ ...f, from: e.target.value, date: '' })}/></label><span>~</span><input aria-label="도착예정일 끝" type="date" value={f.to} onChange={e => setFilters({ ...f, to: e.target.value, date: '' })}/></>}
                <label className="check"><input type="checkbox" checked={f.attention} onChange={e => setFilters({ ...f, attention: e.target.checked })}/>확인 필요만</label>
                {f.date && view === 'table' && <span className="filter-chip">{f.date === '__none__' ? '날짜 미지정' : f.date}<button aria-label="날짜 필터 해제" onClick={() => setFilters({ ...f, date: '' })}><X size={13}/></button></span>}
                {active && <button className="link" onClick={() => setFilters(emptyFilters)}>필터 초기화</button>}
                <span className="count">{filtered.length.toLocaleString()} / {shipments.length.toLocaleString()}건</span>
            </div>
            {view === 'table' && selected.length > 0 && <div className="bulk-status" role="region" aria-label="선택한 입고 건 상태 변경">
                <span>선택 <b>{selected.length}</b>건 상태 변경</span>
                {STATUSES.map(s => <button key={s} className={'inbound-status ' + statusTone(s)} onClick={() => changeStatus(selected, s)}>{s}</button>)}
                <button className="link" onClick={() => setSelected([])}>선택 해제</button>
            </div>}
            {view === 'table'
                ? (shipments.length ? <DataTable tableId="inbound-shipments" rows={rows} keys={TABLE_KEYS} available={TABLE_MORE} query={ui.query} searchField={ui.searchField} selected={selected} onSelect={setSelected} onOpen={edit} actions={r => <><button onClick={() => edit(r)}>수정</button><button onClick={() => history(r)}>이력</button><button onClick={() => remove(r)}>삭제</button></>}/> : <EmptyState onAdd={() => edit()}/>)
                : <Calendar month={shownMonth} today={today} shipments={calendarRows} all={shipments} selectedDay={selectedDay} onMonth={m => { setMonth(m); setSelectedDay(''); }} onDay={setSelectedDay} onOpen={edit} onStatus={changeStatus} onTable={day => apply({ ...f, from: '', to: '', date: day })}/>}
        </>}
    </div>;
}

function EmptyState({ onAdd }: { onAdd: () => void }) {
    return <div className="inbound-empty"><Truck size={28}/><h2>등록된 입고 건이 없습니다</h2><p>입고 건 추가 또는 파일 가져오기로 입고번호·센터·도착예정일·상품을 등록하세요. 기존 수동 입고 기록은 ‘입고 이력’에 그대로 보관되어 있습니다.</p><Button onClick={onAdd}><Plus size={15}/>입고 건 추가</Button></div>;
}

function fieldName(field: string) {
    const names: Record<string, string> = { created: '생성', deleted: '삭제', shipment_no: '입고번호', center: '입고센터', expected_date: '도착예정일', arrived_date: '실제 입고일', status: '입고 상태', needs_review: '확인 필요', box_count: '실제 박스 수', memo: '비고', item_added: '품목 추가', item_removed: '품목 삭제' };
    const item: Record<string, string> = { planned_qty: '예정 수량', confirmed_qty: '확인 수량', units_per_box: '박스당 수량', actual_boxes: '실제 박스', product_name: '상품명', model: '모델명', option_id: '옵션 ID', memo: '메모' };
    const m = field.match(/^item:(\d+):(.+)$/);
    return m ? `품목 #${m[1]} ${item[m[2]] || m[2]}` : names[field] || field;
}

function StatusDialog({ shipments, status, today, onCancel, onDone }: { shipments: Row[]; status: string; today: string; onCancel: () => void; onDone: (message: string) => void }) {
    const [arrived, setArrived] = useState('');
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState('');
    const completing = status === '입고 완료';
    const unchanged = shipments.filter(s => s.status === status && !(completing && arrived && !s.arrived_date)).length;
    async function save() {
        setBusy(true); setError('');
        try {
            const r: Row = await json('inbound/shipments/status', { status, arrived_date: completing ? arrived : '', shipments: shipments.map(s => ({ id: s.id, _version: s._version })) });
            onDone(`${r.changed.length}건을 ${status}(으)로 변경했습니다.` + (r.unchanged.length ? ` 이미 같은 상태 ${r.unchanged.length}건은 그대로 두었습니다.` : '') + (r.arrived_filled.length ? ` 실제 입고일 ${r.arrived_filled.length}건 입력.` : ''));
        }
        catch (e) { setError((e as Error).message); setBusy(false); }
    }
    return <div className="status-dialog">
        <table className="change-table"><thead><tr><th>입고번호</th><th>센터</th><th>도착예정일</th><th>현재 상태</th><th>변경 후</th>{completing && <th>실제 입고일</th>}</tr></thead>
            <tbody>{shipments.map(s => <tr key={s.id}><td>{s.shipment_no || '미발급'}</td><td>{s.center || '센터 미확인'}</td><td>{s.expected_date || '날짜 미지정'}</td><td><span className={'inbound-status ' + statusTone(s.status)}>{s.status}</span></td><td>{s.status === status ? <span className="muted">변경 없음</span> : <span className={'inbound-status ' + statusTone(status)}>{status}</span>}</td>{completing && <td>{s.arrived_date || (arrived ? <b>{arrived} (입력)</b> : <span className="muted">미입력</span>)}</td>}</tr>)}</tbody></table>
        {completing && <label className="arrived-input">실제 입고일 (선택 · 비어 있는 건에만 입력, 이미 입력된 날짜는 바꾸지 않음)<span><input type="date" value={arrived} onChange={e => setArrived(e.target.value)}/><Button variant="outline" onClick={() => setArrived(today)}>오늘</Button>{arrived && <Button variant="outline" onClick={() => setArrived('')}>지우기</Button>}</span></label>}
        <p className="hint">상태만 바꿉니다. 수량·재고는 바뀌지 않으며, 변경 내용은 각 입고 건의 이력에 남습니다.{unchanged ? ` 이미 ${status}인 ${unchanged}건은 그대로 둡니다.` : ''}</p>
        {error && <p className="error-text" role="alert">{error}</p>}
        <div className="dialog-actions"><Button disabled={busy || unchanged === shipments.length} onClick={save}>{shipments.length - unchanged}건 변경</Button><Button variant="outline" onClick={onCancel}>취소</Button></div>
    </div>;
}

export function Calendar({ month, today, shipments, all, selectedDay, onMonth, onDay, onOpen, onStatus, onTable }: {
    month: string; today: string; shipments: Row[]; all: Row[]; selectedDay: string;
    onMonth: (m: string) => void; onDay: (d: string) => void; onOpen: (r: Row) => void; onStatus?: (rows: Row[], status: string) => void; onTable: (day: string) => void;
}) {
    const days = useMemo(() => daySummaries(shipments), [shipments]);
    const stats = useMemo(() => monthSummary(shipments, month, today), [shipments, month, today]);
    const undated = shipments.filter(s => !s.expected_date && s.status !== '입고 취소');
    const panel = selectedDay ? (selectedDay === '__none__' ? undated : shipments.filter(s => s.expected_date === selectedDay)) : [];
    const [y, m] = month.split('-');
    return <div className="calendar-layout">
        <section className="calendar">
            <div className="calendar-head">
                <div className="month-nav"><button aria-label="이전 달" onClick={() => onMonth(shiftMonth(month, -1))}><ChevronLeft size={18}/></button><h2>{y}년 {Number(m)}월</h2><button aria-label="다음 달" onClick={() => onMonth(shiftMonth(month, 1))}><ChevronRight size={18}/></button></div>
                <div className="month-actions"><Button variant="outline" onClick={() => onMonth(monthKey(today))}>이번 달</Button><Button variant="outline" onClick={() => { onMonth(monthKey(today)); onDay(today); }}>오늘</Button></div>
            </div>
            <div className="month-stats">
                <div><span>이번 달 입고 예정</span><b>{stats.scheduledCount}건</b><small>{stats.scheduledQuantity.toLocaleString()}개{stats.quantityComplete ? '' : ' · 일부 수량 미입력'}</small></div>
                <div><span>이번 달 완료</span><b>{stats.completedCount}건</b></div>
                <div><span>이번 주 입고 예정</span><b>{stats.weekCount}건</b></div>
                <div className={stats.attention ? 'warn' : ''}><span>이번 달 확인 필요</span><b>{stats.attention}건</b></div>
                <div><span>날짜 미지정</span><b>{stats.undated}건</b></div>
            </div>
            <p className="hint">달력은 <b>도착예정일</b> 기준으로 표시합니다(실제 입고일 아님). 취소된 입고 건은 제외합니다. 필터가 적용된 경우 필터 결과만 표시합니다.</p>
            <div className="calendar-grid" role="grid" aria-label={`${y}년 ${Number(m)}월 입고 달력`}>
                {WEEKDAYS.map((d, i) => <div key={d} className={'weekday' + (i === 0 ? ' sun' : i === 6 ? ' sat' : '')} role="columnheader">{d}</div>)}
                {monthGrid(month).flat().map(cell => {
                    const d = days.get(cell.date), dayNum = Number(cell.date.slice(8));
                    const cls = ['day', cell.inMonth ? '' : 'outside', cell.date === today ? 'today' : '', cell.date === selectedDay ? 'selected' : '', d?.attention ? 'has-attention' : '', d ? 'has-items' : ''].filter(Boolean).join(' ');
                    return <button key={cell.date} role="gridcell" className={cls} aria-label={`${cell.date}${d ? ` 입고 ${d.count}건 ${d.quantity}개` : ' 입고 없음'}`} onClick={() => onDay(cell.date)}>
                        <span className="day-num">{dayNum}{cell.date === today && <em>오늘</em>}</span>
                        {d && <div className="day-body">
                            <b>입고 {d.count}건</b>
                            <span>총 {d.quantity.toLocaleString()}개{d.quantityComplete ? '' : '+'}</span>
                            {d.models.slice(0, 2).map(model => <i key={model}>{model}</i>)}
                            {d.more > 0 && <i className="more">외 {d.more}건</i>}
                            <div className="status-dots">{Object.entries(d.statuses).map(([s, n]) => <span key={s} className={'dot-' + statusTone(s)} title={`${s} ${n}건`}>{n}</span>)}{d.attention > 0 && <span className="dot-warn" title={`확인 필요 ${d.attention}건`}>!{d.attention}</span>}</div>
                        </div>}
                    </button>;
                })}
            </div>
            <div className="legend">{STATUSES.slice(0, 3).map(s => <span key={s}><i className={'dot-' + statusTone(s)}/>{s}</span>)}<span><i className="dot-warn"/>확인 필요</span><span>‘+’는 일부 품목 수량 미입력</span></div>
            {undated.length > 0 && <button className="undated" onClick={() => onDay('__none__')}>날짜 미지정 입고 건 {undated.length}건 보기</button>}
        </section>
        <aside className="day-panel" aria-label="선택한 날짜의 입고 목록">
            {!selectedDay ? <p className="muted">날짜를 선택하면 해당 날짜의 입고 목록을 표시합니다.</p> : <>
                <div className="panel-head"><h3>{selectedDay === '__none__' ? '날짜 미지정' : selectedDay}</h3><span>{panel.length}건</span></div>
                {selectedDay !== '__none__' && <Button variant="outline" onClick={() => onTable(selectedDay)}>표 보기에서 이 날짜 보기</Button>}
                {selectedDay === '__none__' && <Button variant="outline" onClick={() => onTable('__none__')}>표 보기에서 보기</Button>}
                {onStatus && panel.length > 1 && <div className="panel-bulk"><span>이 날짜 {panel.length}건 모두</span>{STATUSES.slice(1, 3).map(st => <button key={st} className={'inbound-status ' + statusTone(st)} onClick={() => onStatus(panel, st)}>{st}</button>)}</div>}
                {!panel.length ? <p className="muted">이 날짜에 도착 예정인 입고 건이 없습니다.</p> : panel.map(s => <article key={s.id} className="panel-card" onDoubleClick={() => onOpen(s)}>
                    <div className="panel-card-head"><b>{s.shipment_no || '입고번호 미발급'}</b><span className={'inbound-status ' + statusTone(s.status)}>{s.status}</span></div>
                    <p>{s.center || '센터 미확인'} · 품목 {s.item_count}개 · 예정 {s.planned_total ?? 0}개{s.planned_complete ? '' : '(일부 미입력)'} · 박스 {s.box_count ?? (s.expected_boxes != null ? `예상 ${s.expected_boxes}` : '미산정')}</p>
                    <ul>{s.items.map((i: Row) => <li key={i.id}><span>{i.model || '모델 미등록'}</span><small>옵션 {i.option_id || '미입력'}</small><b>{i.planned_qty == null ? '수량 미입력' : `${i.planned_qty.toLocaleString()}개`}</b></li>)}</ul>
                    {s.checks.length > 0 && <p className="checks"><AlertTriangle size={13}/>{s.checks.join(', ')}</p>}
                    {s.memo && <p className="memo">비고: {s.memo}</p>}
                    <div className="panel-card-actions">
                        {onStatus && STATUSES.filter(st => st !== s.status && st !== '입고 취소').map(st => <button key={st} className={'inbound-status ' + statusTone(st)} title={`${st}(으)로 변경`} onClick={() => onStatus([s], st)}>→ {st}</button>)}
                        <Button variant="outline" onClick={() => onOpen(s)}>상세 · 수정</Button>
                    </div>
                </article>)}
            </>}
            {all.length !== shipments.length && <p className="muted small">필터로 {all.length - shipments.length}건이 숨겨져 있습니다.</p>}
        </aside>
    </div>;
}

function PackRules({ ui, rules }: { ui: UI; rules: Row[] }) {
    const save = (initial: Row = {}) => ui.form(initial.model ? '포장 기준 수정' : '포장 기준 추가', [['model', '모델명', initial.model ? 'readonly' : 'text'], ['units_per_box', '1박스 포장 수량', 'number'], ['memo', '메모']], initial, v => json('inbound/rules', v));
    return <div className="pack-rules">
        <div className="actionbar"><Button onClick={() => save()}><Plus size={15}/>포장 기준 추가</Button><span className="hint">모델별 1박스 수량입니다. 등록하지 않은 모델은 예상 박스를 ‘미산정’으로 표시하며 임의 기준을 적용하지 않습니다. 모델 마스터의 ‘묶음 수량’과는 별개입니다.</span></div>
        <DataTable tableId="inbound-pack-rules" rows={rules.map(r => ({ ...r, key: r.model }))} keys={['model', 'units_per_box', 'memo', 'updated_at']} onOpen={save} actions={r => <><button onClick={() => save(r)}>수정</button><button onClick={() => ui.run(() => json('inbound/rules', { model: r.model, delete: true }), '포장 기준을 삭제했습니다.')}>삭제</button></>}/>
    </div>;
}

// Header names must stay in inbound_core.IMPORT_COLUMNS. 입고번호 is required; one of 옵션 ID·모델명·상품명 per row.
const IMPORT_TEMPLATE_HEADERS = ['입고번호', '입고센터', '도착예정일', '입고 상태', '옵션 ID', '모델명', '상품명', '입고 수량', '박스 수', '비고'];

function downloadTemplate() {
    const blob = new Blob(['﻿' + IMPORT_TEMPLATE_HEADERS.join(',') + '\r\n'], { type: 'text/csv;charset=utf-8' });
    const link = document.createElement('a');
    link.href = URL.createObjectURL(blob);
    link.download = '입고_가져오기_양식.csv';
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

function importFile(ui: UI, droppedFile?: File) {
    const preview = (file: File) => ui.run(async () => {
        if (!/\.(csv|xlsx|xlsm)$/i.test(file.name)) throw new Error('CSV 또는 Excel(.xlsx, .xlsm) 파일을 선택하세요.');
        const data = await (await api(`inbound/import/preview?filename=${encodeURIComponent(file.name)}`, undefined, file)).json();
        let id = '';
        id = ui.window('입고 파일 가져오기 · 미리보기', <ImportPreview ui={ui} file={file} data={data} onDone={() => { ui.close(id); ui.refresh(); }} onCancel={() => ui.close(id)}/>);
    });
    if (droppedFile) { preview(droppedFile); return; }
    const input = document.createElement('input');
    input.type = 'file';
    input.accept = '.csv,.xlsx,.xlsm';
    input.onchange = () => {
        const file = input.files?.[0];
        if (!file) return;
        preview(file);
    };
    input.click();
}

function ImportPreview({ ui, file, data, onDone, onCancel }: { ui: UI; file: File; data: Row; onDone: () => void; onCancel: () => void }) {
    const [decisions, setDecisions] = useState<Record<string, string>>(() => Object.fromEntries(data.groups.map((g: Row) => [g.shipment_no, g.existing_id ? 'skip' : 'create'])));
    const [result, setResult] = useState<Row | null>(null), [busy, setBusy] = useState(false), [error, setError] = useState('');
    async function commit() {
        setBusy(true); setError('');
        try {
            const r = await (await api(`inbound/import/commit?filename=${encodeURIComponent(file.name)}&decisions=${encodeURIComponent(JSON.stringify(decisions))}`, undefined, file)).json();
            setResult(r);
        } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
    }
    if (result) return <div className="import-result"><p>새 입고 건 <b>{result.created}</b>건 · 기존 건 보완 <b>{result.updated.length}</b>건 · 건너뜀 <b>{result.skipped.length}</b>건</p>{result.conflicts.length > 0 && <><h3>기존 값과 다른 항목 (기존 값 유지)</h3><table className="change-table"><thead><tr><th>입고번호</th><th>항목</th><th>저장된 값</th><th>파일 값</th></tr></thead><tbody>{result.conflicts.map((c: Row, i: number) => <tr key={i}><td>{c.shipment_no}</td><td>{c.field}</td><td>{String(c.stored)}</td><td>{String(c.file)}</td></tr>)}</tbody></table></>}<Button onClick={onDone}>닫기</Button></div>;
    return <div className="import-preview">
        <p className="hint">파일: <b>{file.name}</b> · 입고번호별 {data.counts.groups}건 (신규 {data.counts.new} · 기존 {data.counts.existing}) · 오류 {data.counts.errors}건. 파일에 없는 값은 만들지 않습니다. 기존 건은 기본으로 건너뛰며, ‘빈 값만 보완’은 비어 있는 항목만 채우고 이미 입력된 값은 바꾸지 않습니다.</p>
        {(data.ignored_columns || []).length > 0 && <p className="hint">인식하지 못해 가져오지 않는 열: <b>{data.ignored_columns.join(', ')}</b></p>}
        {data.errors.length > 0 && <details open className="import-errors"><summary>오류 {data.errors.length}건 — 오류가 있는 입고번호 전체를 가져오지 않습니다</summary><ul>{data.errors.map((e: Row, i: number) => <li key={i}>{e.line}행: {e.error}</li>)}</ul></details>}
        <table className="change-table"><thead><tr><th>입고번호</th><th>도착예정일</th><th>센터</th><th>품목</th><th>예정 수량</th><th>확인</th><th>처리</th></tr></thead><tbody>{data.groups.map((g: Row) => <tr key={g.shipment_no} className={g.invalid ? 'invalid' : ''}>
            <td>{g.shipment_no}</td><td>{g.expected_date || '미지정'}</td><td>{g.center || '미등록'}</td><td>{g.item_count}</td><td>{g.planned_total.toLocaleString()}</td>
            <td>{g.invalid ? '오류' : g.existing_id ? `기존 건 #${g.existing_id}` : '신규'}{g.unknown_options.length > 0 && <small> · 미확인 옵션 {g.unknown_options.length}</small>}</td>
            <td>{g.invalid ? '가져오지 않음' : <select value={decisions[g.shipment_no]} onChange={e => setDecisions({ ...decisions, [g.shipment_no]: e.target.value })}>{g.existing_id ? <><option value="skip">건너뛰기</option><option value="update">빈 값만 보완</option></> : <><option value="create">신규 추가</option><option value="skip">건너뛰기</option></>}</select>}</td>
        </tr>)}</tbody></table>
        {error && <div role="alert" className="error">{error}</div>}
        <div className="actionbar"><Button disabled={busy || !data.groups.length} onClick={commit}>{busy ? '가져오는 중…' : '선택대로 가져오기'}</Button><Button variant="outline" onClick={onCancel}>취소</Button></div>
    </div>;
}
