import React, { useEffect, useMemo, useState } from 'react';
import { Package, ArrowUpRight, Download, Plus } from 'lucide-react';
import { Button } from '../button';
import { api, json, download, DataTable, Form, Details, ProductImage, labels, show, type Row, type Field } from '../shared';
import { type UI, useData, Loading, Tabs, Columns, exportTable, copyRows, remove, dayAgo, productKeys, inventoryKeys, marginKeys } from '../pageSupport';
import { usePreference } from '../preferences';
import { matches } from '../tableLogic';
export function Margin({ ui }: {
    ui: UI;
}) {
    const { data, error } = useData('margin', ui.revision);
    if (!data)
        return <Loading error={error}/>;
    return <><div className="actionbar"><Button onClick={() => ui.window('마진 계산기', <CalculatorForm />)}>마진 계산기</Button><Button variant="outline" onClick={() => exportTable(ui, 'margin')}>전체 CSV 저장</Button></div><p className="hint">더블클릭 · Enter: 원가와 사이즈형 수정 · 물류비 VAT 포함 · 보관·반품비 제외 · 미확인 값은 — 표시</p><DataTable rows={data} keys={marginKeys} query={ui.query} searchField={ui.searchField} onOpen={ui.profile} actions={r => <><button onClick={() => ui.profile(r)}>수정</button><button onClick={() => ui.window('마진 산출 근거', <Details value={r}/>)}>산출 근거</button>{r.link && <a href={r.link} target="_blank" rel="noreferrer">쿠팡</a>}</>}/></>;
}
function CalculatorForm() {
    const [result, setResult] = useState<Row | null>(null), [ref, setRef] = useState<Row>({ method: '로켓그로스', commission: 7.8, sale: 0, cost: 0, shipping: 0, inout: 0 }), [key, setKey] = useState(0), [size, setSize] = useState('극소형');
    const refs = useData('rows/margin_refs', 0), rates = useData('rows/fulfillment_rates', 0);
    return <><div className="actionbar"><select aria-label="기존 품목 불러오기" onChange={e => {
            const r = refs.data.find((r: Row) => String(r.id) === e.target.value);
            if (r) {
                setRef({ method: r.method, commission: r.commission ?? 7.8, sale: r.sale_price ?? 0, cost: r.cost ?? 0, shipping: r.shipping_fee ?? 0, inout: r.inout_fee ?? 0 });
                setSize(r.size_type || '극소형');
                setKey(key + 1);
            }
        }}><option value="">기존 품목 불러오기</option>{refs.data?.map((r: Row) => <option key={r.id} value={r.id}>{r.method} · {r.model}</option>)}</select><select aria-label="계산기 사이즈" value={size} onChange={e => setSize(e.target.value)}>{['극소형', '소형', '중형', '대형 1', '대형 2', '특대형'].map(v => <option key={v}>{v}</option>)}</select><Button variant="outline" onClick={() => {
            const r = rates.data?.find((r: Row) => r.size_type === size && ref.sale >= r.min_price && (r.max_price == null || ref.sale < r.max_price));
            if (r) {
                setRef({ ...ref, shipping: r.shipping_current ?? r.shipping_regular, inout: r.inout_current ?? r.inout_regular });
                setKey(key + 1);
            }
        }}>불러온 가격의 요금 적용</Button></div><Form key={key} initial={ref} fields={[['method', '판매방식', 'combo', ['로켓그로스', '판매자배송']], ['sale', '판매가', 'number'], ['cost', '원가', 'number'], ['shipping', '배송비', 'number'], ['inout', '입출고비', 'number'], ['commission', '수수료(%)', 'number']]} label="계산" onSubmit={async (v) => { setRef(v); setResult(await json('margin/calculate', v)); }}/>{result && <Details value={result}/>}</>;
}
