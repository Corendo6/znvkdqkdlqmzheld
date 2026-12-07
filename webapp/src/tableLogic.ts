import type { Row } from './tableTypes';
export const numericKeys = new Set(['shipping','received_shipping','order_quantity','packaging','inout','commission_fee','observed_sale_price','planned_inbound', 'item_count', 'planned_label', 'boxes_label', 'box_count_label', 'units_per_box', 'base_quantity', 'base_revenue', 'sale_price', 'coupon_price', 'effective_price', 'map_price', 'price_diff', 'api_stock_quantity', 'stock', 'pending', 'recommended', 'days', 'yesterday', 'last7', 'sales_30', 'gap7', 'sale', 'cost', 'logistics', 'commission', 'settlement', 'margin', 'margin_rate', 'quantity', 'orders', 'revenue', 'supply_price', 'coupang_price', 'pack_qty', 'min_price', 'max_price', 'shipping_current', 'inout_current', 'shipping_regular', 'inout_regular', 'previous_quantity', 'quantity_delta', 'previous_revenue', 'revenue_delta']);
export const empty = (v: any) => v === null || v === undefined || v === '' || ['—', '미수집', '미확인', '확인 필요', '미입력', '미산정', '미발급', '날짜 미지정', '센터 미확인', '모델 미등록', '품목 없음'].includes(v);
export function compareValues(a: any, b: any, key: string): number {
    if (empty(a) || empty(b))
        return empty(a) ? (empty(b) ? 0 : 1) : -1;
    if (numericKeys.has(key)) {
        const x = Number(String(a).replaceAll(',', '')), y = Number(String(b).replaceAll(',', ''));
        if (Number.isFinite(x) && Number.isFinite(y))
            return x - y;
    }
    if (key === 'date' || key.endsWith('_date') || key.endsWith('_at') || ['first_seen', 'last_seen'].includes(key)) {
        const x = Date.parse(String(a).replace(' ', 'T')), y = Date.parse(String(b).replace(' ', 'T'));
        if (Number.isFinite(x) && Number.isFinite(y))
            return x - y;
    }
    // IDs are never converted into floating point numbers (including leading zeros).
    return String(a).localeCompare(String(b), 'ko', { numeric: !key.endsWith('_id') });
}
export function rowKey(r: Row): string { return r.id != null ? 'id:' + r.id : r.key != null ? 'key:' + r.key : r.option_id ? 'option:' + r.option_id + ':' + (r.fulfillment_type || r.method || '') + ':' + (r.sale_date || '') : JSON.stringify(r); }
export function matches(r: Row, query = '', field = ''): boolean {
    if (!query.trim())
        return true;
    const meta = r._search_fields || r.search_product || r;
    const fields = field ? [field] : ['product_name', 'display_name', 'model', 'option_name', 'option_id', 'registered_product_id', 'exposed_product_id', 'seller_product_item_id', 'external_sku_id', 'external_vendor_sku'];
    const values = field ? [meta[field] ?? r[field]] : [...fields.map(k => meta[k] ?? r[k]), ...Object.values(r).filter(v => typeof v !== 'object')];
    return values.some(v => String(v ?? '').toLocaleLowerCase().includes(query.trim().toLocaleLowerCase()));
}
export const initialFilters = { status: '전체', method: '전체', model: '전체', exposure: '전체', price: '전체', matching: '전체' };
export type ProductFilters = typeof initialFilters;
export function filterProduct(r: Row, f: ProductFilters) { return (f.status === '전체' || (f.status === '미확인' ? (!!r.sale_status_error || !r.sale_status || r.sale_status === '미확인') : !r.sale_status_error && r.sale_status === f.status)) && (f.method === '전체' || r.fulfillment_type === f.method) && (f.model === '전체' || r.model === f.model) && (f.exposure === '전체' || (f.exposure === '미확인') === !r.exposed_product_id) && (f.price === '전체' || (f.price === '미확인' ? r.price_diff == null : r.price_diff != null && Number(r.price_diff) < 0)) && (f.matching === '전체' || (f.matching === '미매칭') === !String(r.model || '').trim()); }
export function groupedProducts(rows: Row[], query = '', field = '') {
    const groups = new Map<string, Row[]>();
    for (const r of rows) {
        const key = r.registered_product_id ? 'registered:' + r.registered_product_id : 'unregistered:' + rowKey(r);
        groups.set(key, [...(groups.get(key) || []), r]);
    }
    return [...groups.entries()].filter(([, items]) => items.some(r => matches(r, query, field)));
}
export function exportKeys(rows: Row[], preferred: string[]) { return [...new Set([...preferred, ...rows.flatMap(r => Object.keys(r))])].filter(k => !k.startsWith('_') && !['gross', 'search_product'].includes(k)); }
export function delimited(rows: Row[], keys: string[], labels: Record<string, string>, separator = '\t') {
    const value = (v: any) => {
        let text = v == null ? '' : typeof v === 'object' ? JSON.stringify(v) : String(v);
        if (/^[\s]*[=+@-]/.test(text) && !/^-[\d.,]+$/.test(text))
            text = "'" + text;
        return separator === ',' ? '"' + text.replaceAll('"', '""') + '"' : text.replace(/[\t\r\n]/g, ' ');
    };
    return [keys.map(k => value(labels[k] || k)).join(separator), ...rows.map(r => keys.map(k => value(r[k])).join(separator))].join('\r\n');
}
export function downloadCsv(rows: Row[], keys: string[], labels: Record<string, string>, name: string) { const blob = new Blob(['\ufeff' + delimited(rows, keys, labels, ',')], { type: 'text/csv;charset=utf-8' }); const url = URL.createObjectURL(blob); const a = document.createElement('a'); a.href = url; a.download = name + '.csv'; a.click(); setTimeout(() => URL.revokeObjectURL(url), 1000); }
