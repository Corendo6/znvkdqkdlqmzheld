import React, { useEffect, useMemo, useState } from 'react';
import { Package, ArrowUpRight, Download, Plus } from 'lucide-react';
import { Button } from '../button';
import { api, json, download, DataTable, Form, Details, ProductImage, labels, show, type Row, type Field } from '../shared';
import { type UI, useData, Loading, Tabs, Columns, exportTable, copyRows, remove, dayAgo, productKeys, inventoryKeys, marginKeys } from '../pageSupport';
import { usePreference, useDatePreference } from '../preferences';
import { SalesKpis, SalesTrend, SalesRankings, OptionActions } from '../components/SalesSummary';
import { matches } from '../tableLogic';
export function Sales({ ui, initialTab }: {
    ui: UI;
    initialTab?: string;
}) {
    const [tab, setTab] = usePreference('sales:daily-tab', 'ledger'), [from, setFrom] = useDatePreference('sales:from', dayAgo(30)), [to, setTo] = useDatePreference('sales:to', dayAgo(1)), [method, setMethod] = usePreference('sales:method', '전체'), [selected, setSelected] = useState<Row[]>([]);
    useEffect(() => { if (['ledger', 'coverage'].includes(initialTab || ''))
        setTab(initialTab!); }, [initialTab, ui.target]);
    const { data, error } = useData('rows/sales', ui.revision);
    useEffect(() => setSelected([]), [data]);
    const rows = useMemo(() => (data || []).filter((r: Row) => r.sale_date >= from && r.sale_date <= to && (method === '전체' || r.method === method)), [data, from, to, method]);
    return <><Tabs value={tab} onChange={setTab} items={[['ledger', '매출 장부'], ['coverage', '수집 상태']]}/>{tab === 'compare' ? <Comparison ui={ui}/> : tab === 'coverage' ? <Coverage ui={ui}/> : !data ? <Loading error={error}/> : <><div className="actionbar"><label>시작일 <input type="date" value={from} onChange={e => setFrom(e.target.value)}/></label><label>종료일 <input type="date" value={to} onChange={e => setTo(e.target.value)}/></label><select aria-label="매출 판매방식" value={method} onChange={e => setMethod(e.target.value)}>{['전체', '로켓그로스', '판매자배송'].map(x => <option key={x}>{x}</option>)}</select><Button onClick={() => ui.form('매출 추가', [['sale_date', '날짜', 'date'], ['model', '모델명'], ['method', '판매방식', 'combo', ['로켓그로스', '판매자배송']], ['revenue', '매출', 'number'], ['orders', '주문 수', 'number'], ['quantity', '판매량', 'number'], ['option_id', '옵션 ID']], { sale_date: dayAgo(1), method: '로켓그로스', orders: 0, quantity: 0, revenue: 0 }, v => json('sales', v))}>매출 추가</Button><Button variant="outline" disabled={!selected.length} onClick={() => remove(ui, 'sales', selected)}>선택 삭제</Button><Button variant="outline" onClick={() => exportTable(ui, 'sales')}>전체 CSV 저장</Button><Button variant="outline" onClick={() => ui.navigate(6)}>자료 가져오기</Button></div><div className="summary-strip">기간 매출 <b>{show(rows.reduce((n: number, r: Row) => n + (r.revenue || 0), 0))} 원</b> 판매량 <b>{show(rows.reduce((n: number, r: Row) => n + (r.quantity || 0), 0))} 개</b> 주문 수 <b>{show(rows.reduce((n: number, r: Row) => n + (r.orders || 0), 0))}</b></div><DataTable tableId="sales-ledger" allRows={data} loadAll={() => json('rows/sales?export=true')} rows={rows} keys={['sale_date', 'product_name', 'option_name', 'model', 'method', 'revenue', 'orders', 'quantity', 'option_id', 'source']} query={ui.query} searchField={ui.searchField} selected={selected} onSelect={setSelected}/></>}</>;
}
export function Comparison({ ui }: {
    ui: UI;
}) {
    const [base, setBase] = useDatePreference('sales:base', dayAgo(1)), [previous, setPrevious] = useDatePreference('sales:previous', dayAgo(2));
    const [direction, setDirection] = usePreference('sales:direction', 'all');
    const { data, error } = useData('sales/compare?' + new URLSearchParams({ base, previous }), ui.revision);
    const comparisonRows = (data?.rows || []).map((r: Row) => ({ ...r, base_quantity: r.quantity, base_revenue: r.revenue }));
    const rows = comparisonRows.filter((r: Row) => direction === 'all' || (direction === 'up' ? r.quantity_delta > 0 : direction === 'down' ? r.quantity_delta < 0 : r.quantity_delta === 0));
    return <><div className="actionbar"><label>기준일 <input type="date" value={base} max={dayAgo(1)} onChange={e => setBase(e.target.value)}/></label><label>비교일 <input type="date" value={previous} max={base} onChange={e => setPrevious(e.target.value)}/></label><Button variant="outline" onClick={() => ui.navigate('settings')}>누락 날짜 수집</Button></div><div className="info">로켓그로스 출고 주문 API · 한국시간 결제일 기준 · 취소·반품 차감 전 잠정치 · 미수집은 0으로 표시하지 않습니다.</div>{error ? <Loading error={error}/> : !data ? <Loading error=""/> : <><SalesKpis data={data} ui={ui}/><SalesTrend data={data} ui={ui}/><SalesRankings data={data} ui={ui}/>{!data.comparable ? <div className="info">기준일: {data.base.complete ? '수집 완료' : '미수집 또는 검증 필요'} · 비교일: {data.previous.complete ? '수집 완료' : '미수집 또는 검증 필요'}</div> : <><div className="actionbar"><label>판매량 변동 <select value={direction} onChange={e => setDirection(e.target.value)}>{[['all', '전체'], ['up', '증가'], ['down', '감소'], ['same', '변동 없음']].map(([id, n]) => <option key={id} value={id}>{n}</option>)}</select><span>옵션 ID 기준 · {rows.length}개</span></label></div><DataTable tableId="sales-comparison" rows={rows} allRows={comparisonRows} keys={['product_name', 'option_name', 'option_id', 'previous_quantity', 'base_quantity', 'quantity_delta', 'previous_revenue', 'base_revenue', 'revenue_delta']} query={ui.query} searchField={ui.searchField} onOpen={ui.openOption} actions={r => <OptionActions row={r} ui={ui}/>}/></>}</>}</>;
}
function Coverage({ ui }: {
    ui: UI;
}) {
    const { data, error } = useData('sales/coverage', ui.revision);
    if (!data)
        return <Loading error={error}/>;
    const rows = [...data.completed_dates.map((d: string) => ({ date: d, collection_state: '수집 완료', fetched_at: data.fetched_at_by_date[d] })), ...data.missing_dates.map((d: string) => ({ date: d, collection_state: data.unverified_dates.includes(d) ? '검증 필요' : '미수집' }))].sort((a, b) => b.date.localeCompare(a.date));
    return <><div className="summary-strip">최근 30일 <b>{data.count} / {data.total}일 수집 완료</b><Button onClick={() => ui.navigate(6)}>API 조회 · 재시도</Button></div>{ui.target?.date && <div className="info">선택 날짜: {ui.target.date}<button onClick={() => ui.navigate('sales.daily', 'coverage')}>30일 전체 보기</button></div>}<DataTable tableId="sales-coverage" rows={ui.target?.date ? rows.filter(r => r.date === ui.target!.date) : rows} allRows={rows} keys={['date', 'collection_state', 'fetched_at']} onOpen={r => ui.window(r.date + ' 수집 상태', <><p>{r.collection_state}</p><p>최근 수집 {r.fetched_at || '없음'}</p><Button onClick={() => ui.navigate('settings')}>API 조회 · 재시도</Button></>)}/></>;
}
