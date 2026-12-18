import React, { createContext, useContext, useEffect, useMemo, useState } from 'react';
import { useReactTable, getCoreRowModel, getSortedRowModel, getFilteredRowModel, getPaginationRowModel, flexRender, type ColumnDef, type SortingState, type ColumnSizingState, type PaginationState } from '@tanstack/react-table';
import { ArrowDown, ArrowUp, ArrowUpDown, ChevronLeft, ChevronRight, GripVertical, Columns3, Download, Copy, RotateCcw } from 'lucide-react';
import { Button } from '../button';
import { labels, show, type Row } from '../tableTypes';
import { ProductImage } from './ProductImage';
import { StatusBadge } from './StatusBadge';
import { compareValues, empty, numericKeys, rowKey, matches, delimited, exportKeys, downloadCsv } from '../tableLogic';
import { usePreference } from '../preferences';
import { statusTone } from '../inboundLogic';
export const TableScope = createContext('shared');
type Props = {
    rows: Row[];
    keys: string[];
    available?: string[];
    tableId?: string;
    query?: string;
    searchField?: string;
    onOpen?: (r: Row) => void;
    onInspect?: (r: Row) => void;
    selected?: Row[];
    onSelect?: (r: Row[]) => void;
    compact?: boolean;
    actions?: (r: Row) => React.ReactNode;
    allRows?: Row[];
    loadAll?: () => Promise<Row[]>;
    columnLabels?: Record<string,string>;
    defaultWidths?: Record<string,number>;
    pinnedColumns?: string[];
    renderCell?: (key:string,row:Row)=>React.ReactNode | undefined;
    actionsWidth?: number;
    fluidColumn?: string;
};
export function DataTable(props: Props) { const scope = useContext(TableScope); const id = props.tableId || scope + ':' + props.keys.join('|'); return <TableInner key={id} {...props} tableId={id}/>; }
function TableInner({ rows, keys, available = [], tableId = '', query = '', searchField = '', onOpen, onInspect, selected, onSelect, compact = false, actions, allRows, loadAll, columnLabels, defaultWidths, pinnedColumns, renderCell, actionsWidth=190, fluidColumn }: Props) {
    const captions = {...labels,...columnLabels};
    const universe = [...new Set([...keys, ...available])];
    const [settings, setSettings] = usePreference<{
        order: string[];
        hidden: string[];
    }>('columns:' + tableId, { order: universe, hidden: available.filter(k => !keys.includes(k)) });
    const [sizing, setSizing] = usePreference<ColumnSizingState>('widths:' + tableId, {});
    const [sorting, setSorting] = usePreference<SortingState>('sort:' + tableId, []);
    const [pagination, setPagination] = usePreference<PaginationState>('page:' + tableId, { pageIndex: 0, pageSize: 25 });
    const [ownSelected, setOwnSelected] = useState<Row[]>([]), [cell, setCell] = useState(''), [notice, setNotice] = useState(''), [exports, setExports] = useState<Row[] | null>(null), [scope, setScope] = useState('filtered'), [exportOpen, setExportOpen] = useState(false), [exportBusy, setExportBusy] = useState(false);
    const chosen = selected ?? ownSelected;
    const changeSelection = onSelect ?? setOwnSelected;
    const ordered = [...new Set([...settings.order, ...universe])].filter(k => universe.includes(k) && !settings.hidden.includes(k));
    const pins = pinnedColumns ? pinnedColumns.filter(k=>ordered.includes(k)) : [ordered.includes('product_name') ? 'product_name' : ordered.includes('option_name') ? 'option_name' : '', ordered.includes('model') ? 'model' : ''].filter(Boolean);
    const visibleKeys = [...pins, ...ordered.filter(k => !pins.includes(k))];
    const ids = new Set(chosen.map(rowKey));
    const filtered = useMemo(() => rows.filter(r => matches(r, query, searchField)), [rows, query, searchField]);
    const selectedRows = filtered.filter(r => ids.has(rowKey(r)));
    const initialWidth = (k: string) => defaultWidths?.[k] ?? (k === 'shipment_label' || k === 'shipment_no' ? 185 : k === 'product_label' ? 260 : k === 'checks_label' || k === 'missing' ? 220 : k === 'product_name' ? (tableId.startsWith('margin:') ? 240 : 280) : k === 'option_name' ? 150 : k === 'model' ? 85 : k.endsWith('_id') ? 150 : ['coupon_state', 'map_source', 'note', 'memo'].includes(k) ? 180 : 112);
    const columns = useMemo<ColumnDef<Row>[]>(() => visibleKeys.map(k => ({ accessorKey: k, header: captions[k] || k, size: initialWidth(k), minSize: 70, maxSize: 700, sortDescFirst: false, sortUndefined: false,
        sortingFn: (a, b) => { const av = a.original[k], bv = b.original[k]; const c = compareValues(av, bv, k); return (empty(av) || empty(bv)) && sorting.find(x => x.id === k)?.desc ? -c : c; },
        cell: ({ getValue, row }) => {
            const value = getValue();
            const custom = renderCell?.(k,row.original);
            if(custom !== undefined) return custom;
            if (k === 'product_name')
                return <div className="product-cell"><ProductImage row={row.original}/><span className="product-title">{show(value)}</span></div>;
            if (['state', 'sale_status', 'event_type'].includes(k))
                return <StatusBadge value={value === 'exposure_id' ? '노출 ID 변경' : value === 'sale_status' ? '판매상태 변경' : value === 'sale_price' ? '판매가 변경' : value} urgent={row.original.urgent}/>;
            if (['yesterday', 'last7', 'sales_30'].includes(k) && value == null)
                return <StatusBadge value={row.original[k + '_status'] || '미수집'}/>;
            if (k === 'inbound_status')
                return <span className={'inbound-status ' + statusTone(String(value))}>{show(value)}</span>;
            if (k === 'checks_label' && value !== '정상')
                return <button className="check-text reason-action" title={String(value)} onClick={e=>{e.stopPropagation();onOpen?.(row.original);}}>{show(value)}{onOpen && ' · 수정 →'}</button>;
            if (k === 'missing' && Array.isArray(value) && value.length) return <button className="reason-action" title={value.join(', ')} onClick={e=>{e.stopPropagation();onOpen?.(row.original);}}>{value.join(', ')} · 입력 →</button>;
            if (['margin', 'margin_rate'].includes(k) && typeof value === 'number' && value < 0)
                return <span className="margin-loss">{show(value)}</span>;
            if (k === 'price_diff' && value != null && Number(value) < 0)
                return <span className="negative">▼ {show(value)}</span>;
            return k.endsWith('_id') && value != null && value !== '' ? String(value) : show(value);
        }
    })), [visibleKeys.join('|'), JSON.stringify(sorting), tableId, onOpen, renderCell, JSON.stringify(defaultWidths), JSON.stringify(columnLabels)]);
    const table = useReactTable({ data: filtered, columns, getRowId: rowKey, state: { sorting, columnSizing: sizing, pagination }, onSortingChange: setSorting, onColumnSizingChange: setSizing, onPaginationChange: setPagination, columnResizeMode: 'onChange', autoResetPageIndex: false, enableMultiSort: false, getCoreRowModel: getCoreRowModel(), getSortedRowModel: getSortedRowModel(), getFilteredRowModel: getFilteredRowModel(), getPaginationRowModel: getPaginationRowModel() });
    useEffect(() => { const valid = new Set(filtered.map(rowKey)); if (chosen.some(r => !valid.has(rowKey(r))))
        changeSelection(chosen.filter(r => valid.has(rowKey(r)))); }, [filtered]);
    useEffect(() => { const max = Math.max(0, Math.ceil(filtered.length / pagination.pageSize) - 1); if (pagination.pageIndex > max)
        setPagination(p => ({ ...p, pageIndex: max })); }, [filtered.length, pagination.pageSize, pagination.pageIndex]);
    const pageRows = table.getRowModel().rows;
    const isAll = !!pageRows.length && pageRows.every(r => ids.has(r.id));
    function choose(r: Row) { const next = new Set(ids); next.has(rowKey(r)) ? next.delete(rowKey(r)) : next.add(rowKey(r)); changeSelection(filtered.filter(x => next.has(rowKey(x)))); }
    function pinStyle(k: string): React.CSSProperties { return pins.includes(k) ? { position: 'sticky', left: 42 + pins.slice(0, pins.indexOf(k)).reduce((sum, id) => sum + (table.getColumn(id)?.getSize() || initialWidth(id)), 0) } : {}; }
    function reset() { setSettings({ order: universe, hidden: available.filter(k => !keys.includes(k)) }); setSizing({}); setSorting([]); setPagination({ pageIndex: 0, pageSize: 25 }); changeSelection([]); setNotice('표 설정을 기본값으로 복원했습니다.'); }
    function move(k: string, delta: number) { const list = [...new Set([...settings.order, ...universe])].filter(x => universe.includes(x)); const from = list.indexOf(k), to = from + delta; if (to < 0 || to >= list.length)
        return; [list[from], list[to]] = [list[to], list[from]]; setSettings(s => ({ ...s, order: list })); }
    async function copy() { try {
        await navigator.clipboard.writeText(delimited(selectedRows, visibleKeys, captions));
        setNotice(selectedRows.length + '개 행을 TSV로 복사했습니다.');
    }
    catch {
        setNotice('복사하지 못했습니다. 브라우저 클립보드 권한을 확인하세요.');
    } }
    async function prepareExport() { setExportOpen(true); setScope('filtered'); setExportBusy(true); try {
        setExports(loadAll ? await loadAll() : allRows || rows);
    }
    catch (e) {
        setNotice('전체 자료 조회 실패: ' + (e as Error).message);
        setExports(null);
    }
    finally {
        setExportBusy(false);
    } }
    const exportRows = scope === 'selected' ? selectedRows : scope === 'all' ? exports || [] : table.getSortedRowModel().rows.map(r => r.original);
    return <div className="data-grid" data-table-id={tableId}><div className="grid-tools"><span><b>{filtered.length.toLocaleString()}</b>건 · 선택 <b>{selectedRows.length}</b>건</span><div><Button variant="outline" disabled={!selectedRows.length} onClick={copy}><Copy size={14}/>선택 행 복사</Button><Button variant="outline" onClick={prepareExport}><Download size={14}/>CSV 내보내기</Button><details className="column-menu"><summary><Columns3 size={14}/>열 설정</summary><div><p>고정 열은 왼쪽에 유지됩니다.</p>{[...new Set([...settings.order, ...universe])].filter(k => universe.includes(k)).map((k, i, list) => <div className="column-choice" key={k}><label><input type="checkbox" checked={!settings.hidden.includes(k)} disabled={visibleKeys.length === 1 && !settings.hidden.includes(k)} onChange={e => setSettings(s => ({ ...s, hidden: e.target.checked ? s.hidden.filter(x => x !== k) : [...s.hidden, k] }))}/>{captions[k] || k}{pins.includes(k) ? ' · 고정' : ''}</label><button aria-label={(captions[k] || k) + ' 왼쪽 이동'} disabled={!i} onClick={() => move(k, -1)}>↑</button><button aria-label={(captions[k] || k) + ' 오른쪽 이동'} disabled={i === list.length - 1} onClick={() => move(k, 1)}>↓</button></div>)}<Button variant="outline" onClick={reset}><RotateCcw size={13}/>권장 기본 열 · 설정 복원</Button></div></details></div></div>
 {exportOpen && <div className="export-panel" role="region" aria-label="CSV 내보내기 범위"><h3>내보낼 범위</h3>{[['all', '전체 데이터', exports?.length], ['filtered', '현재 필터 결과', filtered.length], ['selected', '선택한 행', selectedRows.length]].map(([value, label, count]) => <label key={value as string}><input type="radio" name={'export-' + tableId} value={value} checked={scope === value} onChange={() => setScope(String(value))}/>{label} ({count == null ? '조회 중' : count}건)</label>)}<p>숨긴 열과 상품·옵션 ID도 포함합니다. {loadAll ? '전체 데이터는 표시 설정과 검색 조건을 적용하지 않은 저장 자료입니다.' : '전체 데이터는 이 표에 연결된 조회 범위입니다.'}</p><Button disabled={exportBusy || (scope === 'all' && !exports)} onClick={() => { downloadCsv(exportRows, exportKeys(exportRows, visibleKeys), captions, tableId.replace(/[^a-zA-Z0-9가-힣_-]/g, '_')); setExportOpen(false); setNotice(exportRows.length + '건을 CSV로 저장했습니다.'); }}>CSV 저장 · {exportRows.length}건</Button><Button variant="outline" onClick={() => setExportOpen(false)}>취소</Button></div>}
 {notice && <div className="grid-notice" role="status">{notice}<button aria-label="표 알림 닫기" onClick={() => setNotice('')}>×</button></div>}
 <article className={compact ? 'dense' : ''}><div className="table-wrap"><table style={{ width: fluidColumn && sizing[fluidColumn] == null ? '100%' : 42 + table.getTotalSize() + (actions ? actionsWidth : 0), minWidth: 42 + table.getTotalSize() + (actions ? actionsWidth : 0), tableLayout: 'fixed' }}><colgroup><col style={{ width: 42 }}/>{visibleKeys.map(k => <col key={k} style={{ width: k===fluidColumn && sizing[k]==null ? undefined : table.getColumn(k)?.getSize() }}/>)}{actions && <col style={{ width: actionsWidth }}/>}</colgroup><thead><tr><th className="selection-cell pinned" style={{ left: 0 }}><input aria-label="현재 페이지 전체 선택" type="checkbox" checked={isAll} onChange={e => { const next = new Set(ids); pageRows.forEach(r => e.target.checked ? next.add(r.id) : next.delete(r.id)); changeSelection(filtered.filter(r => next.has(rowKey(r)))); }}/></th>{table.getFlatHeaders().map(h => <th key={h.id} className={(pins.includes(h.id) ? 'pinned ' : '') + (numericKeys.has(h.id) ? 'numeric' : '')} style={pinStyle(h.id)} aria-sort={h.column.getIsSorted() === 'asc' ? 'ascending' : h.column.getIsSorted() === 'desc' ? 'descending' : 'none'}><button className="sort-button" onClick={() => { const direction = h.column.getIsSorted(); setSorting(direction === 'asc' ? [{ id: h.id, desc: true }] : direction === 'desc' ? [] : [{ id: h.id, desc: false }]); }}>{flexRender(h.column.columnDef.header, h.getContext())}{h.column.getIsSorted() === 'asc' ? <ArrowUp size={13}/> : h.column.getIsSorted() === 'desc' ? <ArrowDown size={13}/> : <ArrowUpDown size={12}/>}</button><div className={'resizer ' + (h.column.getIsResizing() ? 'resizing' : '')} role="separator" aria-label={(captions[h.id] || h.id) + ' 열 너비'} aria-orientation="vertical" tabIndex={0} onMouseDown={h.getResizeHandler()} onTouchStart={h.getResizeHandler()} onDoubleClick={() => h.column.resetSize()} onKeyDown={e => { if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
        e.preventDefault();
        setSizing(s => ({ ...s, [h.id]: Math.max(70, Math.min(700, h.column.getSize() + (e.key === 'ArrowLeft' ? -16 : 16))) }));
    } }}><GripVertical size={10}/></div></th>)}{actions && <th className="row-actions">작업</th>}</tr></thead><tbody>{pageRows.map(r => <tr key={r.id} className={(ids.has(r.id) ? 'chosen ' : '') + (r.original.urgent ? 'urgent' : '')} tabIndex={onOpen ? 0 : undefined} onDoubleClick={e => { if (!(e.target as HTMLElement).closest('button,input,a'))
        onOpen?.(r.original); }} onKeyDown={e => { if (e.key === 'Enter' && (e.target === e.currentTarget || (e.target as HTMLElement).tagName === 'TD')) {
        e.preventDefault();
        onOpen?.(r.original);
    } }}><td className="selection-cell pinned" style={{ left: 0 }}><input aria-label={'선택 ' + (r.original.option_id || r.original.option_name || r.original.model || r.id)} type="checkbox" checked={ids.has(r.id)} onChange={() => choose(r.original)}/></td>{r.getVisibleCells().map(c => <td key={c.id} data-column={c.column.id} tabIndex={0} title={show(c.getValue())} className={(pins.includes(c.column.id) ? 'pinned ' : '') + (numericKeys.has(c.column.id) ? 'numeric ' : '') + (['state', 'sale_status'].includes(c.column.id) ? 'center ' : '') + (cell === c.id ? 'active-cell' : '')} style={pinStyle(c.column.id)} onFocus={() => setCell(c.id)} onClick={() => { setCell(c.id); onInspect?.(r.original); }} onKeyDown={e => { if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'c') {
        e.preventDefault();
        e.stopPropagation();
        navigator.clipboard.writeText(empty(c.getValue()) ? '' : String(c.getValue())).then(() => setNotice('셀을 복사했습니다.')).catch(() => setNotice('클립보드 권한을 확인하세요.'));
    } }}>{flexRender(c.column.columnDef.cell, c.getContext())}</td>)}{actions && <td className="row-actions">{actions(r.original)}</td>}</tr>)}</tbody></table>{!filtered.length && <div className="empty">조건에 맞는 자료가 없습니다. 검색과 필터를 확인하세요.</div>}</div><div className="pagination"><span>선택은 페이지 이동 시 유지 · 검색/필터에서 제외된 행은 선택 해제</span><div><select aria-label="페이지당 행 수" value={pagination.pageSize} onChange={e => setPagination({ pageIndex: 0, pageSize: Number(e.target.value) })}>{[25, 50, 100, 250].map(v => <option key={v}>{v}</option>)}</select><Button variant="outline" aria-label="이전 페이지" disabled={!table.getCanPreviousPage()} onClick={() => table.previousPage()}><ChevronLeft size={15}/></Button><span>{pagination.pageIndex + 1} / {Math.max(1, table.getPageCount())}</span><Button variant="outline" aria-label="다음 페이지" disabled={!table.getCanNextPage()} onClick={() => table.nextPage()}><ChevronRight size={15}/></Button></div></div></article></div>;
}
