import type { Row } from './tableTypes';

export const inventoryPrimary = ['product_identity','stock','last7','recommended','days','pending','planned_inbound','state'];
export const inventorySecondary = ['gap7','yesterday','sales_30','model','option_id','product_name','option_name','registered_product_id','external_sku_id','checked_at','sales_30_source','yesterday_status','last7_status','sales_30_status','sales_missing_dates','sales_unverified_dates','pending_note','planned_inbound_state','planned_inbound_date'];
export const inventoryCaptions = {product_identity:'상품 · 옵션',stock:'판매가능 재고',last7:'7일 판매량',recommended:'권장입고량'};
export const inventoryWidths = {product_identity:300,stock:80,last7:80,recommended:90,days:82,pending:66,planned_inbound:96,state:110};
export const inventoryLayoutId = 'inventory:compact:v086';
export function inventoryDisplayRows(rows: Row[]) {
    return rows.map(row => ({...row,product_identity:[row.product_name,row.option_name].filter(Boolean).join('\n')}));
}
