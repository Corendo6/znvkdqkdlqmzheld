import React, { useEffect, useMemo, useState } from 'react';
import { Package, ArrowUpRight, Download, Plus } from 'lucide-react';
import { Button } from '../button';
import { api, json, download, DataTable, Form, Details, ProductImage, labels, show, type Row, type Field } from '../shared';
import { type UI, useData, Loading, Tabs, Columns, exportTable, copyRows, remove, dayAgo, productKeys, inventoryKeys, marginKeys } from '../pageSupport';
import { usePreference } from '../preferences';
import { matches } from '../tableLogic';
export function Sales({ ui }: {
    ui: UI;
}) {
    const [tab, setTab] = usePreference('sales:tab', 'compare'), [from, setFrom] = usePreference('sales:from', dayAgo(30)), [to, setTo] = usePreference('sales:to', dayAgo(1)), [method, setMethod] = usePreference('sales:method', '전체'), [selected, setSelected] = useState<Row[]>([]);
    const { data, error } = useData('rows/sales', ui.revision);
    useEffect(() => setSelected([]), [data]);
    const rows = useMemo(() => (data || []).filter((r: Row) => r.sale_date >= from && r.sale_date <= to && (method === '전체' || r.method === method)), [data, from, to, method]);
    return <><Tabs value={tab} onChange={setTab} items={[['compare', '일일 비교'], ['ledger', '매출 장부'], ['coverage', '수집 상태']]}/>{tab === 'compare' ? <Comparison ui={ui}/> : tab === 'coverage' ? <Coverage ui={ui}/> : !data ? <Loading error={error}/> : <><div className="actionbar"><label>시작일 <input type="date" value={from} onChange={e => setFrom(e.target.value)}/></label><label>종료일 <input type="date" value={to} onChange={e => setTo(e.target.value)}/></label><select aria-label="매출 판매방식" value={method} onChange={e => setMethod(e.target.value)}>{['전체', '로켓그로스', '판매자배송'].map(x => <option key={x}>{x}</option>)}</select><Button onClick={() => ui.form('매출 추가', [['sale_date', '날짜', 'date'], ['model', '모델명'], ['method', '판매방식', 'combo', ['로켓그로스', '판매자배송']], ['revenue', '매출', 'number'], ['orders', '주문 수', 'number'], ['quantity', '판매량', 'number'], ['option_id', '옵션 ID']], { sale_date: dayAgo(1), method: '로켓그로스', orders: 0, quantity: 0, revenue: 0 }, v => json('sales', v))}>매출 추가</Button><Button variant="outline" disabled={!selected.length} onClick={() => remove(ui, 'sales', selected)}>선택 삭제</Button><Button variant="outline" onClick={() => exportTable(ui, 'sales')}>전체 CSV 저장</Button><Button variant="outline" onClick={() => ui.navigate(6)}>자료 가져오기</Button></div><div className="summary-strip">기간 매출 <b>{show(rows.reduce((n: number, r: Row) => n + (r.revenue || 0), 0))} 원</b> 판매량 <b>{show(rows.reduce((n: number, r: Row) => n + (r.quantity || 0), 0))} 개</b> 주문 수 <b>{show(rows.reduce((n: number, r: Row) => n + (r.orders || 0), 0))}</b></div><DataTable tableId="sales-ledger" allRows={data} loadAll={() => json('rows/sales?export=true')} rows={rows} keys={['sale_date', 'product_name', 'option_name', 'model', 'method', 'revenue', 'orders', 'quantity', 'option_id', 'source']} query={ui.query} searchField={ui.searchField} selected={selected} onSelect={setSelected}/></>}</>;
}
function Comparison({ ui }: {
    ui: UI;
}) {
    const [base, setBase] = usePreference('sales:base', dayAgo(1)), [previous, setPrevious] = usePreference('sales:previous', dayAgo(2));
    const { data, error } = useData('sales/compare?' + new URLSearchParams({ base, previous }), ui.revision);
    return <><div className="actionbar"><label>기준일 <input type="date" value={base} onChange={e => setBase(e.target.value)} max={dayAgo(1)}/></label><label>비교일 <input type="date" value={previous} onChange={e => setPrevious(e.target.value)} max={dayAgo(1)}/></label><Button variant="outline" onClick={() => ui.navigate(6)}>누락 날짜 수집</Button></div><div className="info">주문 API 기준 잠정치 · 취소 금액·수량 차감 전 · 미수집 날짜는 0으로 표시하지 않습니다.</div>{!data ? <Loading error={error}/> : <><div className="cards">{[['매출', data.base.revenue, '원'], ['판매량', data.base.quantity, '개'], ['매출 증감', data.revenue_delta, '원'], ['판매량 증감', data.quantity_delta, '개']].map(([n, v, u]) => <button key={n}><div className="card-head">{n}</div><strong>{show(v)}<small>{u}</small></strong><p>{data.comparable ? '비교일 ' + previous : '두 날짜의 수집 완료 여부를 확인하세요.'}</p></button>)}</div><article className="trend"><h2>최근 5일 매출</h2><div className="bars">{data.trend.map((r: Row) => <div key={r.date}><span>{show(r.revenue)}</span><div style={{ height: r.revenue == null ? 2 : Math.max(3, 100 * Number(r.revenue) / Math.max(1, ...data.trend.map((x: Row) => Number(x.revenue)))) + '%' }} className={r.complete ? 'bar' : 'bar missing'}/><small>{r.date.slice(5)}{!r.complete ? ' · 미수집' : ''}</small></div>)}</div></article>{!data.comparable ? <div className="error">기준일: {data.base.complete ? '수집 완료' : '미수집 또는 검증 필요'} · 비교일: {data.previous.complete ? '수집 완료' : '미수집 또는 검증 필요'}</div> : <><div className="ranking-grid">{[['increases', '판매량 증가 TOP 5'], ['decreases', '판매량 감소 TOP 5']].map(([k, n]) => <article key={k}><h2>{n}</h2>{data[k].length ? data[k].map((r: Row) => <div className="rank" key={r.option_id}><span>{r.product_name}<small>{r.option_name}</small></span><b className={r.quantity_delta > 0 ? 'positive' : 'negative'}>{r.quantity_delta > 0 ? '+' : ''}{show(r.quantity_delta)}</b></div>) : <p className="hint">해당하는 옵션이 없습니다.</p>}</article>)}</div><DataTable rows={data.rows} keys={['product_name', 'option_name', 'previous_quantity', 'quantity', 'quantity_delta', 'previous_revenue', 'revenue', 'revenue_delta', 'option_id']} query={ui.query} searchField={ui.searchField}/></>}</>}</>;
}
function Coverage({ ui }: {
    ui: UI;
}) {
    const { data, error } = useData('sales/coverage', ui.revision);
    if (!data)
        return <Loading error={error}/>;
    const rows = [...data.completed_dates.map((d: string) => ({ date: d, state: '수집 완료', checked_at: data.fetched_at_by_date[d] })), ...data.missing_dates.map((d: string) => ({ date: d, state: data.unverified_dates.includes(d) ? '검증 필요' : '미수집' }))].sort((a, b) => b.date.localeCompare(a.date));
    return <><div className="summary-strip">최근 30일 <b>{data.count} / {data.total}일 수집 완료</b><Button onClick={() => ui.navigate(6)}>API 조회 · 재시도</Button></div><DataTable tableId="sales-ledger" allRows={data} loadAll={() => json('rows/sales?export=true')} rows={rows} keys={['date', 'state', 'checked_at']}/></>;
}
