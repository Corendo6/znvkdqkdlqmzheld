import React, { useEffect, useMemo, useState } from 'react';
import { Package, ArrowUpRight, Download, Plus } from 'lucide-react';
import { Button } from '../button';
import { api, json, download, DataTable, Form, Details, ProductImage, labels, show, type Row, type Field } from '../shared';
import { type UI, useData, Loading, Tabs, Columns, exportTable, copyRows, remove, dayAgo, productKeys, inventoryKeys, marginKeys } from '../pageSupport';
import { usePreference } from '../preferences';
import { markDirty } from '../dirtyWindows';
import { matches } from '../tableLogic';
export function Margin({ ui, method, onMethod }: { ui: UI; method: string; onMethod: (v: string) => void }) {
    return <><Tabs value={method} onChange={onMethod} items={[["로켓그로스","로켓그로스"],["판매자배송","판매자배송"]]}/><MarginTable key={method} ui={ui} method={method}/></>;
}
function MarginTable({ui,method}:{ui:UI;method:string}) {
    const {data,error}=useData('margin?method='+encodeURIComponent(method),ui.revision);
    const [savedFilter,setFilter]=usePreference('margin:'+method+':missing','전체');
    const filters=['전체','원가','판매가',...(method==='로켓그로스'?['사이즈','요금']:['배송비','수수료']),'마진 적자','마진율 낮은 순'];
    // 예전에 저장된 필터(포장비 등)가 목록에서 빠졌으면 전체를 보여 줍니다.
    const filter=filters.includes(savedFilter)?savedFilter:'전체';
    if(!data) return <Loading error={error}/>;
    const rows=data.filter((r:Row)=>filter==='전체'||filter==='마진율 낮은 순'||(filter==='마진 적자'?r.margin!=null&&r.margin<0:r.missing.includes(filter)));
    if(filter==='마진율 낮은 순') rows.sort((a:Row,b:Row)=>(a.margin_rate??Infinity)-(b.margin_rate??Infinity));
    const edit=(row:Row)=>{let id='';id=ui.window('판매가 · 마진 수정',<MarginEditor row={row} windowId={()=>id} onCancel={()=>ui.close(id)} onSaved={()=>{markDirty(id,false);ui.close(id);ui.run(async()=>{},'저장했습니다.');}}/>);};
    // 기본 순서: 판단에 쓰는 값(적용가·원가·마진·마진율·미입력)을 앞에, 계산 근거는 뒤에, 참고용 값은 열 설정에서 켜도록 숨김.
    const keys=['product_name','option_name','model','sale','cost','margin','margin_rate','missing','settlement','logistics',...(method==='판매자배송'?['shipping','received_shipping','order_quantity','packaging','commission']:['size']),'coupon_price','sale_price'];
    const hiddenByDefault=['option_id','sale_source',...(method==='판매자배송'?[]:['commission']),'price_checked_at','observed_sale_price','shipping','inout','commission_fee'].filter(k=>!keys.includes(k));
    return <><div className="actionbar"><Button onClick={()=>ui.window('마진 계산기',<CalculatorForm/>)}>마진 계산기</Button><label>미입력·손익 <select value={filter} onChange={e=>setFilter(e.target.value)}>{filters.map(v=><option key={v}>{v}</option>)}</select></label></div>
    <p className="hint">프로그램 내부 관리 가격입니다. 쿠팡 WING 판매가는 변경하지 않습니다. 유효한 쿠폰가 우선 · 미입력은 — · 더블클릭/Enter로 수정{method==='판매자배송'&&' · 수취 배송비·주문당 수량·포장비는 선택 입력(미입력 시 0원·1개·0원으로 계산)'}</p>
    <DataTable tableId={'margin:v081:'+method} rows={rows} allRows={data} keys={keys} available={hiddenByDefault} query={ui.query} searchField={ui.searchField} onOpen={edit} actions={r=><><button onClick={()=>edit(r)}>수정</button><button onClick={()=>ui.openOption(r)}>상품 관리</button><button onClick={()=>ui.window('계산 근거',<Details value={r}/>)}>산출 근거</button></>}/></>;
}
export function MarginEditor({row,windowId,onSaved,onCancel}:{row:Row;windowId:()=>string;onSaved:()=>void;onCancel?:()=>void}) {
    const [changes,setChanges]=useState<Row>({}),[preview,setPreview]=useState<Row|null>(null),[error,setError]=useState(''),[busy,setBusy]=useState(false),[confirm,setConfirm]=useState(false);
    const request=JSON.stringify(changes);
    useEffect(()=>{markDirty(windowId(),Object.keys(changes).length>0);return ()=>markDirty(windowId(),false);},[request]);
    useEffect(()=>{let active=true;setPreview(null);setError('');setConfirm(false);const timer=setTimeout(()=>{json('margin/preview',{id:row.id,_version:row._version,changes}).then(v=>{if(active)setPreview(v);}).catch(e=>{if(active)setError(e.message);});},250);return()=>{active=false;clearTimeout(timer);};},[request]);
    const change=(key:string,value:string)=>setChanges(old=>{const next={...old};if(value==='')delete next[key];else next[key]=value;return next;});
    const fields=[['sale_price','변경할 판매가',row.sale_price],['manual_cost','변경할 모델 원가',row.cost],...(row.fulfillment_type==='판매자배송'?[['shipping','주문당 배송비 지출 (VAT 포함)',row.seller_costs?.shipping],['commission','판매 수수료 % (VAT 별도)',row.seller_costs?.commission]]:[])];
    const optional=row.fulfillment_type==='판매자배송'?[['received_shipping','주문당 배송비 수취액 (수수료 차감 후)',row.seller_costs?.received_shipping,'미입력 · 0원으로 계산'],['order_quantity','배송비를 나눌 주문당 상품 수량',row.seller_costs?.order_quantity,'미입력 · 1개로 계산'],['packaging','상품당 추가 포장비 (VAT 포함)',row.seller_costs?.packaging,'미입력 · 0원으로 계산']]:[];
    const input=([k,label,value,empty]:any[])=><label key={k}>{label}<input type="number" min="0" value={changes[k]??''} placeholder={value==null?empty||'미입력':String(value)} onChange={e=>change(k,e.target.value)}/></label>;
    return <div className="margin-editor"><h3>{row.product_name} · {row.option_name}</h3><p>상품 행 #{row.id} · 옵션 {row.option_id} · 모델 {row.model||'미매칭'} · {row.fulfillment_type}</p><p>현재 판매가 {show(row.sale_price)}원 / 쿠폰가 {show(row.coupon_price)}원 · 가격 출처 {row.sale_source} · 확인 {row.price_checked_at||'기록 없음'}</p>
    <p className="info">수동 판매가는 이 상품 행에만 적용하며 API/Excel 가격을 별도로 보존합니다. 원가·사이즈는 같은 모델에 적용됩니다. 빈칸은 기존 값 유지.</p>
    <h4>가격 · 원가 · 배송 비용</h4><div className="form-grid">{fields.map(input)}{row.fulfillment_type==='로켓그로스'&&<><label>사이즈형<select value={changes.size_type??''} onChange={e=>change('size_type',e.target.value)}>{['','극소형','소형','중형','대형 1','대형 2','특대형'].map(v=><option key={v} value={v}>{v||'기존 값 유지 ('+(row.size||'미등록')+')'}</option>)}</select></label><label>쿠팡에서 복사한 사이즈<input value={changes.copied_size??''} onChange={e=>change('copied_size',e.target.value)}/></label></>}</div>
    {optional.length>0&&<><h4>선택 입력 (비워 둬도 마진이 계산됩니다)</h4><div className="form-grid">{optional.map(input)}</div></>}
    {row.coupon_price>0&&<p className="info">유효한 쿠폰가가 우선 적용됩니다. 일반 판매가만 변경하면 마진이 같을 수 있습니다. 쿠폰가는 상품관리에서 수정하세요.</p>}
    {preview&&<h4>저장 전 손익 비교</h4>}{preview&&<table className="change-table"><thead><tr><th>항목</th><th>현재</th><th>변경 예상</th><th>차이</th></tr></thead><tbody>{[['sale_price','일반 판매가'],['sale','계산 적용가'],['cost','원가'],['commission','수수료 %'],['logistics','물류비'],['settlement','예상 정산액'],['margin','마진'],['margin_rate','마진율 %']].map(([k,label])=><tr key={k}><td>{label}</td><td><span className={["margin","margin_rate"].includes(k)&&preview.before[k]!=null&&preview.before[k]<0?"margin-loss":undefined}>{show(preview.before[k])}</span></td><td><span className={["margin","margin_rate"].includes(k)&&preview.after[k]!=null&&preview.after[k]<0?"margin-loss":undefined}>{show(preview.after[k])}</span></td><td>{preview.before[k]!=null&&preview.after[k]!=null?show(preview.after[k]-preview.before[k]):'—'}</td></tr>)}</tbody></table>}
    {preview&&preview.after.missing.length>0&&<p>마진 계산에 필요한 값: {preview.after.missing.join(', ')}</p>}{error&&<div role="alert" className="error">{error}</div>}
    {confirm&&<p className="info">위 변경 전후 값으로 저장합니다. 쿠팡 판매가는 변경하지 않습니다.</p>}
    <div className="editor-actions"><Button variant="outline" disabled={busy} onClick={onCancel}>취소</Button><Button disabled={!preview||busy||!Object.keys(changes).length} onClick={async()=>{if(!confirm){setConfirm(true);return;}setBusy(true);try{await json('margin/save',{id:row.id,_version:row._version,changes});onSaved();}catch(e){setError((e as Error).message);}finally{setBusy(false);}}}>{busy?'저장 중…':confirm?'변경 확인 · 저장':'저장 전 비교 확인'}</Button></div></div>;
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
