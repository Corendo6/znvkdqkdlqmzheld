import React, { useMemo, useState, useEffect } from 'react';
import { Plus, SlidersHorizontal, RotateCcw, X, ChevronDown } from 'lucide-react';
import { Button } from '../button';
import { DataTable, ProductImage, show, labels, json, type Row } from '../shared';
import { type UI, useData, Loading, remove, productKeys } from '../pageSupport';
import { usePreference } from '../preferences';
import { downloadCsv, delimited, exportKeys, matches, initialFilters, filterProduct, groupedProducts, compareValues, type ProductFilters, rowKey } from '../tableLogic';
import { StatusBadge } from '../components/StatusBadge';
const defaults = ['product_name', 'option_name', 'model', 'fulfillment_type', 'sale_status', 'sale_price', 'coupon_price', 'effective_price', 'map_price', 'price_diff', 'option_id'];
const available = [...productKeys, 'registered_product_id', 'seller_product_item_id', 'external_sku_id', 'model', 'display_name', 'category', 'gift', 'note', 'updated_at', 'sale_status_checked_at', 'sale_status_error'];
const quick: [
    string,
    Partial<ProductFilters>
][] = [['전체 상품', {}], ['판매중', { status: '판매중' }], ['품절', { status: '품절' }], ['판매중지', { status: '판매중지' }], ['로켓그로스', { method: '로켓그로스' }], ['지도가 미달', { price: '미달' }], ['노출 ID 미확인', { exposure: '미확인' }], ['모델 미매칭', { matching: '미매칭' }]];
export function Products({ ui }: {
    ui: UI;
}) {
    const { data, error } = useData(ui.target?.row_ids ? 'rows/products?export=true' : 'rows/products', ui.revision);
    const [filters, setFilters] = usePreference<ProductFilters>('products:filters', initialFilters), [view, setView] = usePreference('products:view', 'sheet');
    const [selected, setSelected] = useState<Row[]>([]), [inspect, setInspect] = useState<string | null>(null), [exportRows, setExportRows] = useState<Row[] | null>(null), [exportScope, setExportScope] = useState('filtered');
    const rows = useMemo(() => (data || []).filter((r: Row) => ui.target?.row_ids ? ui.target.row_ids.includes(r.id) : filterProduct(r, filters)), [data, filters, ui.target]);
    const active = useMemo(() => (data || []).find((r: Row) => rowKey(r) === inspect), [data, inspect]);
    useEffect(() => setSelected([]), [data]);
    useEffect(() => { const allowed = new Set(rows.filter((r: Row) => matches(r, ui.query, ui.searchField)).map(rowKey)); setSelected(previous => previous.filter(r => allowed.has(rowKey(r)))); }, [rows, ui.query, ui.searchField]);
    useEffect(() => { if (ui.target?.product && data) {
        const r = data.find((r: Row) => r.id === ui.target!.product.id);
        if (r) {
            setSelected([r]);
            setInspect(rowKey(r));
        }
    } }, [ui.target, data]);
    if (!data)
        return <Loading error={error}/>;
    const models = [...new Set<string>(data.map((r: Row) => r.model).filter(Boolean))].sort((a, b) => a.localeCompare(b, 'ko', { numeric: true }));
    function field(key: keyof ProductFilters, label: string, options: string[]) { return <label>{label}<select aria-label={'상품 ' + label} value={filters[key]} onChange={e => setFilters(f => ({ ...f, [key]: e.target.value }))}>{options.map(v => <option key={v}>{v}</option>)}</select></label>; }
    return <>{ui.target?.row_ids && <div className="info">{ui.target.label || '선택한 옵션'} · 정확히 일치하는 {rows.length}개 관리 행<button onClick={() => ui.navigate('products.manage')}>전체 상품으로 돌아가기</button></div>}{!ui.target?.row_ids && <><div className="quick-filters">{quick.map(([name, f]) => <button key={name} className={JSON.stringify({ ...initialFilters, ...f }) === JSON.stringify(filters) ? 'active' : ''} onClick={() => { ui.navigate('products.manage'); setFilters({ ...initialFilters, ...f }); }}>{name}<b>{data.filter((r: Row) => filterProduct(r, { ...initialFilters, ...f })).length.toLocaleString()}</b></button>)}</div><div className="filter-panel"><div><SlidersHorizontal size={16}/><strong>조건 조합</strong><span>선택한 조건을 모두 만족하는 상품</span></div><div className="filter-fields">{field('status', '판매상태', ['전체', '판매중', '품절', '판매중지', '미확인'])}{field('method', '판매방식', ['전체', '판매자배송', '로켓그로스'])}{field('model', '모델명', ['전체', ...models])}{field('exposure', '노출 ID', ['전체', '확인됨', '미확인'])}{field('price', '가격 기준', ['전체', '미달', '미확인'])}{field('matching', '모델 연결', ['전체', '연결됨', '미매칭'])}<Button variant="outline" onClick={() => setFilters(initialFilters)}><RotateCcw size={13}/>필터 초기화</Button></div></div></>}
 <div className="actionbar"><Button onClick={() => ui.editProduct()}><Plus size={15}/>상품 추가</Button><Button variant="outline" disabled={selected.length !== 1} onClick={() => ui.editProduct(selected[0])}>선택 수정</Button><Button variant="outline" disabled={!selected.length} onClick={() => remove(ui, 'products', selected)}>선택 삭제</Button>{view === 'group' && <Button variant="outline" onClick={() => ui.run(async () => { setExportRows(await json('rows/products?export=true')); setExportScope('filtered'); })}>CSV 내보내기</Button>}<div className="view-switch"><button aria-pressed={view === 'sheet'} onClick={() => setView('sheet')}>엑셀형 보기</button><button aria-pressed={view === 'group'} onClick={() => setView('group')}>상품별 묶음 보기</button></div></div><p className="hint">저장된 자료 기준 · 판매상태 오류 행은 상태별 건수에서 제외 · 미확인 가격은 지도가 미달에 포함하지 않습니다. 클릭: 요약 · Enter/더블클릭: 상세·이력</p>
 {exportRows && <div className="export-panel"><h3>상품 내보내기 범위</h3>{[['all', '전체 데이터', exportRows.length], ['filtered', '현재 필터 결과', rows.filter((r: Row) => matches(r, ui.query, ui.searchField)).length], ['selected', '선택한 행', selected.length]].map(([v, n, c]) => <label key={v}><input type="radio" name="products-export" checked={exportScope === v} onChange={() => setExportScope(String(v))}/>{n} ({c}건)</label>)}<p>숨긴 열과 옵션 ID를 포함합니다. 검색은 일치하는 옵션만 내보냅니다.</p><Button onClick={() => { const result = exportScope === 'all' ? exportRows : exportScope === 'selected' ? selected : rows.filter((r: Row) => matches(r, ui.query, ui.searchField)); downloadCsv(result, exportKeys(result, defaults), labels, '상품'); setExportRows(null); }}>CSV 저장</Button><Button variant="outline" onClick={() => setExportRows(null)}>취소</Button></div>}
 {active && <div className="product-preview" aria-label="선택 상품 요약"><ProductImage row={active}/><div><strong>{active.product_name}</strong><p>{active.option_name} · {active.model || '모델 미매칭'} · 옵션 {active.option_id || '미확인'}</p></div><StatusBadge value={active.sale_status}/><span>실판매가 <b>{show(active.effective_price)}</b></span><span>지도가 <b>{show(active.map_price)}</b></span><Button variant="outline" onClick={() => ui.history(active)}>상세 · 이력</Button><Button onClick={() => ui.editProduct(active)}>빠른 수정</Button><button aria-label="상품 요약 닫기" onClick={() => setInspect(null)}><X size={15}/></button></div>}
 {view === 'sheet' ? <DataTable tableId="products" rows={rows} allRows={data} loadAll={() => json('rows/products?export=true')} keys={defaults} available={available} query={ui.query} searchField={ui.searchField} selected={selected} onSelect={r => {
                setSelected(r);
                if (r.length === 1)
                    setInspect(rowKey(r[0]));
            }} onInspect={r => setInspect(rowKey(r))} compact onOpen={ui.history} actions={r => <><button onClick={() => ui.history(r)}>상세·이력</button><button onClick={() => ui.editProduct(r)}>수정</button></>}/> : <Grouped key={ui.target?.nonce || 'normal'} rows={rows} ui={ui}/>}
 </>;
}
function Grouped({ rows, ui }: {
    rows: Row[];
    ui: UI;
}) {
    const [all, setAll] = useState(true), [page, setPage] = usePreference('product-groups:page', 0), [sort, setSort] = usePreference('product-groups:sort', 'name'), [optionSort, setOptionSort] = usePreference('product-groups:options', 'model');
    const groups = useMemo(() => groupedProducts(rows, ui.query, ui.searchField).sort((a, b) => sort === 'count' ? b[1].length - a[1].length : sort === 'updated' ? compareValues(b[1].map(r => r.updated_at || '').sort().at(-1), a[1].map(r => r.updated_at || '').sort().at(-1), 'updated_at') : compareValues(a[1][0][sort === 'id' ? 'registered_product_id' : 'product_name'], b[1][0][sort === 'id' ? 'registered_product_id' : 'product_name'], sort === 'id' ? 'registered_product_id' : 'product_name')), [rows, ui.query, ui.searchField, sort]);
    useEffect(() => {
        if (page >= Math.max(1, Math.ceil(groups.length / 15)))
            setPage(0);
    }, [groups.length, page]);
    return <><div className="actionbar"><Button variant="outline" onClick={() => setAll(!all)}>{all ? '모두 접기' : '모두 펼치기'}</Button><label>상품 정렬<select aria-label="묶음 상품 정렬" value={sort} onChange={e => setSort(e.target.value)}>{[['name', '상품명'], ['id', '등록상품 ID'], ['count', '옵션 많은 순'], ['updated', '최근 수정순']].map(([v, n]) => <option key={v} value={v}>{n}</option>)}</select></label><label>옵션 정렬<select aria-label="묶음 옵션 정렬" value={optionSort} onChange={e => setOptionSort(e.target.value)}>{[['model', '모델명'], ['option_name', '옵션명'], ['option_id', '옵션 ID']].map(([v, n]) => <option key={v} value={v}>{n}</option>)}</select></label><span>{groups.length}개 상품 · 검색 일치 옵션 강조</span></div>{groups.slice(page * 15, page * 15 + 15).map(([key, items]) => <details key={key + '-' + all} open={all} className="product-group"><summary><strong>{items[0].product_name || '등록상품 미확인'}</strong><span>등록상품 ID {items[0].registered_product_id || '미확인 · 개별 표시'} · {items.length}개 옵션</span></summary>{[...new Set(items.map(r => r.fulfillment_type))].map(channel => <section className="channel-group" key={channel}><h3><StatusBadge value={channel}/>{items.filter(r => r.fulfillment_type === channel).length}개 옵션</h3>{items.filter(r => r.fulfillment_type === channel).sort((a, b) => compareValues(a[optionSort], b[optionSort], optionSort)).map(r => <div key={rowKey(r)} className={'group-option ' + (((ui.query && matches(r, ui.query, ui.searchField)) || ui.target?.product?.id === r.id) ? 'search-match' : '')} tabIndex={0} onDoubleClick={e => {
                        if (!(e.target as HTMLElement).closest('button'))
                            ui.history(r);
                    }} onKeyDown={e => {
                        if (e.key === 'Enter' && e.target === e.currentTarget)
                            ui.history(r);
                    }}><div><b>{r.option_name}</b><small>{r.model || '모델 미매칭'} · 옵션 {r.option_id || '미확인'}</small></div><StatusBadge value={r.sale_status}/><span>판매가 <b>{show(r.sale_price)}</b></span><span>쿠폰가 <b>{show(r.coupon_price)}</b></span><span>지도가 <b>{show(r.map_price)}</b></span><button onClick={() => ui.history(r)}>상세 · 이력</button><button onClick={() => ui.editProduct(r)}>수정</button></div>)}</section>)}</details>)}{!groups.length && <div className="empty">조건에 맞는 상품 묶음이 없습니다.</div>}<div className="pagination"><span>등록상품 ID가 없는 행은 다른 상품과 묶지 않습니다.</span><div><Button variant="outline" disabled={!page} onClick={() => setPage(page - 1)}>이전</Button><span>{page + 1} / {Math.max(1, Math.ceil(groups.length / 15))}</span><Button variant="outline" disabled={(page + 1) * 15 >= groups.length} onClick={() => setPage(page + 1)}>다음</Button></div></div></>;
}
