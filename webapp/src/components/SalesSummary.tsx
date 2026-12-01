import React, { useState } from 'react';
import { Button } from '../button';
import { show, type Row } from '../shared';
import { type UI } from '../pageSupport';
export function OptionActions({ row, ui }: {
    row: Row;
    ui: UI;
}) {
    const [message, setMessage] = useState('');
    async function copy() { try {
        await navigator.clipboard.writeText(String(row.option_id));
        setMessage('옵션 ID 복사 완료');
    }
    catch {
        setMessage('복사 실패 · 옵션 ID를 직접 선택해 주세요.');
    } }
    return <div className="option-actions"><Button variant="outline" onClick={() => ui.openOption(row)}>상품관리</Button>{row.verified_link ? <a href={row.verified_link} target="_blank" rel="noopener noreferrer">쿠팡 열기 ↗</a> : <span className="hint">{row.candidate_count > 1 ? '상품 선택 필요' : '링크 확인 필요'}</span>}<button onClick={copy} aria-label={'옵션 ' + row.option_id + ' 복사'}>ID 복사</button>{message && <small role="status">{message}</small>}</div>;
}
export function SalesKpis({ data, ui }: {
    data: Row;
    ui: UI;
}) {
    return <div className="cards sales-kpis">{[['어제 잠정 매출', data.base.revenue, '원', null], ['어제 판매량', data.base.quantity, '개', null], ['매출 증감', data.revenue_delta, '원', data.revenue_percent], ['판매량 증감', data.quantity_delta, '개', data.quantity_percent]].map(([label, value, unit, percent], i) => <button key={label} onClick={() => ui.navigate('sales.compare')}><div className="card-head">{String(label).replace('어제', data.base.date === new Date(Date.now() + 9 * 3600000 - 86400000).toISOString().slice(0, 10) ? '어제' : '기준일')}</div><strong className={i > 1 && value != null ? (Number(value) > 0 ? 'positive' : Number(value) < 0 ? 'negative' : '') : ''}>{value == null ? (i>1?'비교 불가':data.base.state==='unverified'?'검증 필요':'미수집') : (i > 1 && Number(value) > 0 ? '+' : '') + show(value)}<small>{value != null ? unit : ''}</small></strong><p>{i > 1 ? (percent == null ? (data.comparable ? '비교일 0 · 증감률 산정 불가' : '두 날짜의 수집 상태 확인 필요') : show(Math.round(Number(percent) * 10) / 10) + '%') : '기준일 ' + data.base.date}</p>{i > 1 && <small>비교일 {data.previous.date}</small>}</button>)}</div>;
}
export function SalesTrend({ data, ui }: {
    data: Row;
    ui: UI;
}) {
    const max = Math.max(1, ...data.trend.map((r: Row) => Number(r.revenue) || 0));
    return <article className="trend sales-trend"><div className="section-title"><h2>최근 5일 잠정 매출</h2><button onClick={() => ui.navigate('sales.daily')}>일일 매출 보기 →</button></div><div className="trend-columns">{data.trend.map((r: Row) => <button key={r.date} title={`${r.date} · 판매량 ${show(r.quantity)}개`} onClick={() => ui.navigate('sales.daily', 'coverage', { date: r.date })}><b>{r.complete ? show(r.revenue) + '원' : r.state === 'unverified' ? '검증 필요' : '미수집'}</b><div className="trend-track"><div className={'trend-fill ' + (!r.complete ? 'missing' : '')} style={{ height: r.complete ? Math.max(2, Number(r.revenue) / max * 100) + '%' : '100%' }}/></div><strong>{r.date.slice(5)}</strong><small>{r.complete ? show(r.quantity) + '개' : '확인 필요'}</small></button>)}</div></article>;
}
export function SalesRankings({ data, ui }: {
    data: Row;
    ui: UI;
}) {
    return <div className="ranking-grid sales-rankings">{[['increases', '판매량 증가 TOP 5'], ['decreases', '판매량 감소 TOP 5']].map(([key, label]) => <article key={key}><h2>{label}</h2>{!data.comparable ? <p className="empty">두 날짜의 수집이 완료되면 표시됩니다.</p> : !data[key].length ? <p className="empty">판매량이 {key === 'increases' ? '증가' : '감소'}한 옵션이 없습니다.</p> : data[key].map((r: Row) => <div className="sales-rank" key={r.option_id}><div><button className="rank-title" onClick={() => ui.openOption(r)}>{r.product_name}</button><small>{r.option_name || '옵션명 확인 필요'} · 옵션 {r.option_id}</small></div><div className="rank-numbers"><span>비교일 {show(r.previous_quantity)} → 기준일 {show(r.quantity)}</span><b className={r.quantity_delta > 0 ? 'positive' : 'negative'}>{r.quantity_delta > 0 ? '+' : ''}{show(r.quantity_delta)}개</b></div><OptionActions row={r} ui={ui}/></div>)}</article>)}</div>;
}
