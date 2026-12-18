import React, { useEffect, useMemo, useState } from 'react';
import { Package, ArrowUpRight, Download, Plus } from 'lucide-react';
import { Button } from '../button';
import { api, json, download, DataTable, Form, Details, ProductImage, labels, show, type Row, type Field } from '../shared';
import { type UI, useData, Loading, Tabs, Columns, exportTable, copyRows, remove, dayAgo, productKeys, inventoryKeys, marginKeys } from '../pageSupport';
import { usePreference } from '../preferences';
import { InventoryRowActions } from '../components/InventoryRowActions';
import { inventoryPrimary, inventorySecondary, inventoryCaptions, inventoryWidths, inventoryLayoutId, inventoryDisplayRows } from '../inventoryLayout';
import '../inventorySheet.css';
import { matches } from '../tableLogic';
export function Inventory({ ui, initialTab }: {
    ui: UI;
    initialTab?: string;
}) {
    const [tab, setTab] = useState(initialTab || 'inventory'), [view, setView] = usePreference('inventory:view', localStorage.getItem('inventory-view') || 'sheet'), [state, setState] = usePreference('inventory:state', '전체'), [keys] = useState(inventoryKeys), [selected, setSelected] = useState<Row[]>([]);
    const [layout,setLayout]=usePreference('inventory:layout:v086','recommended');
    const { data, error } = useData(tab === 'inventory' ? 'inventory' : 'rows/inbounds', ui.revision);
    const rows = useMemo(() => tab === 'inventory' ? (data || []).filter((r: Row) => state === '전체' || (state === '긴급' ? r.urgent : r.state === state)) : (data || []), [data, tab, state]);
    useEffect(() => setSelected([]), [data]);
    const displayRows=useMemo(()=>inventoryDisplayRows(rows),[rows]);
    const displayAll=useMemo(()=>inventoryDisplayRows(data || []),[data]);
    const recommended=tab==='inventory' && layout==='recommended';
    if (!data)
        return <Loading error={error}/>;
    function pending(rows: Row[]) { ui.form('입고중 수량 입력', [['quantity', '입고중 수량', 'number'], ['pack', '입고 단위', 'number'], ['note', '메모']], { quantity: rows.length === 1 ? rows[0].pending ?? 0 : 0, pack: rows[0]?.pack || 1, note: rows.length === 1 ? rows[0].pending_note || '' : '' }, v => json('inventory/pending', { ...v, option_ids: rows.map(r => r.option_id) })); }
    return <><div className="actionbar"><Button variant="outline" onClick={() => ui.navigate(tab === 'inventory' ? 'rocket.inbound' : 'rocket.inventory')}>{tab === 'inventory' ? '입고 관리 열기' : '재고 · 입고중 수량 관리'}</Button>{tab === 'inventory' ? <><Button disabled={!selected.length} onClick={() => pending(selected)}>선택 입고중 입력</Button><select aria-label="재고 상태" value={state} onChange={e => setState(e.target.value)}>{['전체', '긴급', ...new Set<string>(data.map((r: Row) => r.state))].map(x => <option key={x}>{x}</option>)}</select><select aria-label="재고 보기 방식" value={view} onChange={e => { setView(e.target.value); localStorage.setItem('inventory-view', e.target.value); }}><option value="sheet">엑셀형 보기</option><option value="basic">기본 보기</option></select></> : <><Button onClick={() => ui.form('입고 기록 추가', [['inbound_date', '입고일', 'date'], ['model', '모델명'], ['category', '분류'], ['quantity', '입고 수량', 'number'], ['memo', '메모']], { inbound_date: dayAgo(0) }, v => json('inbounds', v))}>입고 기록 추가</Button><Button variant="outline" disabled={!selected.length} onClick={() => remove(ui, 'inbounds', selected)}>선택 삭제</Button></>}{(tab!=='inventory'||view==='basic')&&<><Button variant="outline" onClick={() => exportTable(ui, tab)}>전체 CSV 저장</Button><Button variant="outline" disabled={!selected.length} onClick={() => copyRows(ui, selected, tab === 'inventory' ? keys : ['inbound_date', 'model', 'quantity', 'memo'])}>행 복사</Button></>}</div><details className="inventory-help"><summary>입고 수량 · 수집 기준 안내</summary><p className="hint">입고중은 수동 입력값입니다. ‘입고 예정(관리)’은 입고 관리에 등록된 예정·진행 입고 건의 수량으로, 입고중·판매가능·권장입고에 더하지 않고 따로 표시합니다(같은 실제 입고 건일 수 있음). 미수집 판매량은 0으로 계산하지 않습니다. 긴급 상태와 붉게 표시한 수치부터 확인하세요.</p></details>{tab==='inventory' && view==='sheet' && <div className="inventory-layout-note"><span>{recommended?'재고 판단용 권장 배치':'이전 열 설정 사용 중'}</span><button onClick={()=>setLayout(recommended?'previous':'recommended')}>{recommended?'이전 열 설정 불러오기':'권장 배치로 전환'}</button><span>이전 설정은 보존됩니다. 열 설정에서 기본 배치를 복원할 수 있습니다.</span></div>}{tab === 'inventory' && view === 'basic' ? <InventoryCards rows={rows} ui={ui} pending={r => pending([r])}/> : <div className={recommended ? "inventory-sheet" : undefined}><DataTable tableId={recommended?inventoryLayoutId:tab} columnLabels={recommended?inventoryCaptions:undefined} defaultWidths={recommended?inventoryWidths:undefined} pinnedColumns={recommended?['product_identity']:undefined} fluidColumn={recommended?'product_identity':undefined} renderCell={recommended?inventoryCell:undefined} actionsWidth={recommended?116:undefined} available={recommended?inventorySecondary:tab === 'inventory' ? [...inventoryKeys, 'model', 'registered_product_id', 'external_sku_id', 'checked_at', 'sales_30_source', 'yesterday_status', 'last7_status', 'sales_30_status', 'sales_missing_dates', 'sales_unverified_dates', 'pending_note', 'planned_inbound_state', 'planned_inbound_date'] : []} allRows={recommended?displayAll:data} compact rows={recommended?displayRows:rows} keys={recommended?inventoryPrimary:tab === 'inventory' ? keys : ['inbound_date', 'product_name', 'model', 'quantity', 'category', 'memo']} query={ui.query} searchField={ui.searchField} selected={selected} onSelect={setSelected} onOpen={r => tab === 'inventory' ? ui.profile(r.gross) : ui.window('입고 기록', <Details value={r}/>)} actions={tab === 'inventory' ? r => <InventoryRowActions onPending={()=>pending([r])} onInbound={()=>ui.navigate("rocket.inbound")} onMargin={()=>ui.profile(r.gross)} onDetails={()=>ui.window('재고 · 수집 상세', <Details value={r}/>)} /> : undefined}/></div>}</>;
}
export function inventoryCell(key:string,row:Row) {
    if(key==='product_identity')return <div className="inventory-identity" title={[row.product_name,row.option_name].filter(Boolean).join(' · ')}><strong>{row.product_name || '상품명 미등록'}</strong><span>{row.option_name || '옵션명 미등록'}</span></div>;
    if(['stock','last7','recommended','days'].includes(key)) {
        const value=row[key];
        if(value==null || value==='')return <span className="stock-unknown">{key==='last7' ? row.last7_status || '미수집' : key==='days' ? '미산정' : '미수집'}</span>;
        const risk=row.urgent && (key==='stock'||key==='days'||(key==='recommended'&&Number(value)>0));
        return <span className={risk?'stock-risk':'stock-number'}>{show(value)}</span>;
    }
    return undefined;
}
function InventoryCards({ rows, ui, pending }: {
    rows: Row[];
    ui: UI;
    pending: (r: Row) => void;
}) {
    const [page, setPage] = useState(0);
    const filtered = rows.filter(r => matches(r, ui.query, ui.searchField));
    useEffect(() => setPage(0), [ui.query, rows]);
    return <><div className="inventory-cards">{filtered.slice(page * 20, page * 20 + 20).map(r => <article className={'inventory-card ' + (r.urgent ? 'urgent' : '')} key={r.key}><div className="inventory-name"><ProductImage row={r}/><div><h2>{r.product_name}</h2><p>{r.option_name}</p><small>{r.option_id} · {r.model}</small></div></div><div className="metric-list">{[['yesterday', '어제'], ['last7', '7일'], ['sales_30', '30일']].map(([k, n]) => <div key={k}><span>{n}</span><b>{r[k] == null ? r[k + '_status'] || '미확인' : show(r[k])}</b></div>)}</div><div className="metric-list">{[['stock', '판매가능'], ['pending', '입고중'], ['planned_inbound', '입고 예정(관리)'], ['recommended', '권장입고'], ['days', '소진 예상(일)']].map(([k, n]) => <div key={k}><span>{n}</span><b>{show(r[k])}</b></div>)}</div><div className="metric-list" onDoubleClick={() => ui.profile(r.gross)}><b>{show(r.gross.sale)} 원</b><span>예상 마진 {show(r.gross.margin)} 원</span><button onClick={() => ui.profile(r.gross)}>원가 · 사이즈 수정</button></div><div><span className="badge">{r.state}</span><Button variant="outline" onClick={() => pending(r)}>입고 입력</Button><button onClick={() => ui.window('재고 · 수집 상세', <Details value={r}/>)}>상세 확인</button></div></article>)}</div><div className="pagination"><span>{filtered.length}개</span><Button variant="outline" disabled={!page} onClick={() => setPage(page - 1)}>이전</Button><span>{page + 1}</span><Button variant="outline" disabled={(page + 1) * 20 >= filtered.length} onClick={() => setPage(page + 1)}>다음</Button></div></>;
}
