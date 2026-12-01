import React, { useEffect, useMemo, useState } from 'react';
import { Package, ArrowUpRight, Download, Plus } from 'lucide-react';
import { Button } from '../button';
import { api, json, download, DataTable, Form, Details, ProductImage, labels, show, type Row, type Field } from '../shared';
import { type UI, useData, Loading, Tabs, Columns, exportTable, copyRows, remove, dayAgo, productKeys, inventoryKeys, marginKeys } from '../pageSupport';
import { usePreference } from '../preferences';
import { matches } from '../tableLogic';
export function Dashboard({ ui, filter }: {
    ui: UI;
    filter: string;
}) {
    const [ack, setAck] = useState(false), [tab, setTab] = useState('products'), [local, setLocal] = useState(filter), [selected, setSelected] = useState<Row[]>([]);
    const { data, error } = useData('dashboard?include_ack=' + ack, ui.revision);
    useEffect(() => { setLocal(filter === 'events' ? 'all' : filter); setTab(filter === 'events' ? 'events' : 'products'); }, [filter]);
    useEffect(() => setSelected([]), [data]);
    const filtered = useMemo(() => (data?.products || []).filter((r: Row) => local === 'all' || (local === 'rocket' ? r.fulfillment_type === '로켓그로스' : local === 'missing' ? !r.exposed_product_id : local === 'model' ? !r.model : local === 'api_errors' ? r.sale_status_error : local === '미확인' ? !r.sale_status || r.sale_status === '미확인' : !r.sale_status_error && r.sale_status === local)), [data, local]);
    if (!data)
        return <Loading error={error}/>;
    return <><div className="cards">{[['total', '전체 옵션', 'all'], ['selling', '판매중', '판매중'], ['soldout', '품절', '품절'], ['rocket', '로켓그로스', 'rocket']].map(([k, n, f], i) => <button key={k} onClick={() => { setLocal(f); setTab('products'); }}><div className="card-head">{n}<span className={'tile tile' + i}><Package size={18}/></span></div><strong>{show(data.counts[k])}<small>개</small></strong><p>목록에서 확인<ArrowUpRight size={14}/></p></button>)}</div><div className="attention"><div><span className="eyebrow">확인할 항목</span><h2>상품의 변화를 확인하세요</h2></div>{[['exposure_alerts', '노출 ID 변경', 'events'], ['status_alerts', '판매상태 변경', 'events'], ['missing_exposure', '노출 ID 미확인', 'missing'], ['missing_model', '모델명 없음', 'model']].map(([k, n, f]) => <button key={k} onClick={() => {
                setTab(f === 'events' ? 'events' : 'products');
                if (f !== 'events')
                    setLocal(f);
            }}><b>{show(data.counts[k])}</b>{n}</button>)}</div><div className="stats">{[['stopped', '판매중지', '판매중지'], ['api_errors', '상태조회 오류', 'api_errors'], ['missing_status', '판매상태 미확인', '미확인']].map(([k, n, f]) => <button key={k} onClick={() => { setLocal(f); setTab('products'); }}>{n} <b>{data.counts[k]}</b></button>)}<span>노출 ID 변경이력 <b>{data.counts.history_changed}</b></span></div><Tabs items={[['products', '상품 목록'], ['events', '변경 알림']]} value={tab} onChange={setTab}/><div className="actionbar">{tab === 'products' ? <select aria-label="현황 필터" value={local} onChange={e => setLocal(e.target.value)}>{[['all', '전체'], ['판매중', '판매중'], ['품절', '품절'], ['판매중지', '판매중지'], ['rocket', '로켓그로스'], ['missing', '노출 ID 미확인'], ['model', '모델명 없음'], ['api_errors', '상태조회 오류'], ['미확인', '판매상태 미확인']].map(([v, n]) => <option key={v} value={v}>{n}</option>)}</select> : <><label><input type="checkbox" checked={ack} onChange={e => setAck(e.target.checked)}/> 확인완료 포함</label><Button disabled={!selected.length} onClick={() => ui.run(() => json('events/acknowledge', { ids: selected.map(r => r.id) }), '확인완료로 표시했습니다.')}>선택 알림 확인완료</Button><Button variant="outline" onClick={() => ui.run(() => json('events/acknowledge', { ids: data.events.filter((r: Row) => !r.acknowledged_at).map((r: Row) => r.id) }), '표시된 알림을 확인완료로 표시했습니다.')}>표시 전체 확인완료</Button><span>최근 500건</span></>}</div>{tab === 'products' ? <DataTable rows={filtered} keys={productKeys} query={ui.query} searchField={ui.searchField} onOpen={ui.history} actions={r => <button onClick={() => ui.history(r)}>이력 확인</button>}/> : <DataTable rows={data.events} keys={['event_type', 'product_name', 'option_name', 'option_id', 'old_value', 'new_value', 'created_at', 'acknowledged_at']} query={ui.query} selected={selected} onSelect={setSelected} onOpen={r => ui.history({ id: r.product_row_id })}/>}<div className="footnote">상품 동기화 {data.product_sync} · 판매상태 확인 {data.status_sync} · 조회 오류 {data.sync_errors}건 · {data.multitap_only ? '멀티탭만 표시' : '전체 상품 표시'}</div></>;
}
