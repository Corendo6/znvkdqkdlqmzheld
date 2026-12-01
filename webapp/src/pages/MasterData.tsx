import React, { useEffect, useMemo, useState } from 'react';
import { Package, ArrowUpRight, Download, Plus } from 'lucide-react';
import { Button } from '../button';
import { api, json, download, DataTable, Form, Details, ProductImage, labels, show, type Row, type Field } from '../shared';
import { type UI, useData, Loading, Tabs, Columns, exportTable, copyRows, remove, dayAgo, productKeys, inventoryKeys, marginKeys } from '../pageSupport';
import { usePreference } from '../preferences';
import { matches } from '../tableLogic';
const masterColumns: Record<string, string[]> = { model_master: ['model', 'product_name', 'category', 'color', 'package_type', 'pack_qty', 'supply_price', 'coupang_price', 'coupon_price', 'size_mm', 'kc', 'source_file'], option_model_map: ['option_id', 'model', 'source', 'updated_at'], unmatched_options: ['product_name', 'option_name', 'option_id', 'method', 'registered_product_id', 'last_seen'], sales_pending: ['sale_date', 'product_name', 'option_name', 'option_id', 'quantity', 'revenue', 'method'], fulfillment_rates: ['tier_label', 'size_type', 'min_price', 'max_price', 'shipping_current', 'inout_current', 'shipping_regular', 'inout_regular'] };
export function Master({ ui, initialTab }: {
    ui: UI;
    initialTab?: string;
}) {
    const [tab, setTab] = usePreference('master:tab', 'model_master'), [selected, setSelected] = useState<Row[]>([]);
    useEffect(() => { if (initialTab && masterColumns[initialTab])
        setTab(initialTab); }, [initialTab, ui.target]);
    const { data, error } = useData('rows/' + tab, ui.revision);
    useEffect(() => setSelected([]), [data]);
    if (!data)
        return <Loading error={error}/>;
    return <>{ui.target?.option_ids && <div className="info">매출 발생 미매칭 옵션 {ui.target.option_ids.length}개 기준<button onClick={() => ui.navigate('products.models')}>전체로 돌아가기</button></div>}<Tabs value={tab} onChange={v => { setTab(v); ui.navigate('products.models', v); }} items={[['model_master', '모델 마스터'], ['fulfillment_rates', '풀필먼트 요금'], ['option_model_map', '옵션 연결'], ['unmatched_options', '미연결 옵션'], ['sales_pending', '연결 대기 매출']]}/><div className="actionbar"><Button onClick={() => ui.run(() => json('mapping/auto', {}), '모델 자동 연결을 완료했습니다.')}>모델 자동 연결</Button><Button variant="outline" onClick={() => ui.run(() => json('mapping/rebuild', {}), '상품의 모델 연결을 반영했습니다.')}>상품에서 연결 갱신</Button>{!['model_master', 'fulfillment_rates'].includes(tab) && <Button variant="outline" disabled={!selected.length} onClick={() => ui.form('선택 옵션 모델 연결', [['model', '연결할 모델명']], {}, v => json('mapping/assign', { ...v, option_ids: selected.map(r => r.option_id) }))}>선택 모델 연결</Button>}<Button variant="outline" onClick={() => exportTable(ui, tab)}>전체 CSV 저장</Button><Button variant="outline" onClick={() => ui.navigate(6)}>Excel 가져오기</Button></div><DataTable tableId={'master:' + tab} loadAll={() => json('rows/' + tab + '?export=true')} rows={ui.target?.option_ids ? [...data.filter((r: Row) => ui.target!.option_ids.includes(String(r.option_id))), ...(ui.target.rows || []).filter((r: Row) => !data.some((d: Row) => String(d.option_id) === String(r.option_id)))] : data} keys={masterColumns[tab]} query={ui.query} searchField={ui.searchField} selected={selected} onSelect={setSelected} onOpen={r => ui.window('마스터 데이터', <Details value={r}/>)}/></>;
}
