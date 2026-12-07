import React, { useState } from 'react';
import { DataTable, ProductImage, Details, show, type Row } from '../shared';
import { Button } from '../button';
import { StatusBadge } from './StatusBadge';
export function ProductDetails({ data, onEdit }: {
    data: Row;
    onEdit: (r: Row) => void;
}) { const row = data.product; return <><div className="detail-hero"><ProductImage row={row}/><div><h2>{row.product_name}</h2><p>{row.option_name}</p><StatusBadge value={row.sale_status}/></div></div><div className="actionbar"><Button onClick={() => onEdit(row)}>상품 수정</Button>{data.link ? <a className="external-link" href={data.link} target="_blank" rel="noreferrer">쿠팡 상품 열기 ↗</a> : <StatusBadge value="링크 확인 필요"/>}</div><p className="hint">아래 정보는 읽기 전용입니다. 변경하려면 상품 수정을 사용하세요.</p><Details value={Object.fromEntries(['model', 'fulfillment_type', 'sale_price', 'coupon_price', 'effective_price', 'map_price', 'price_diff', 'gift', 'note', 'registered_product_id', 'option_id', 'exposed_product_id'].map(k => [k, row[k]]))}/><h2>노출상품 ID 이력</h2><DataTable tableId="history:exposure" rows={data.exposure} keys={['exposed_product_id', 'source', 'first_seen', 'last_seen']}/><h2>판매가 · 판매상태 · 노출 ID 변경 이력</h2><DataTable tableId="history:events" rows={data.events} keys={['created_at', 'event_type', 'old_value', 'new_value', 'source']}/><p className="hint">실제로 기록된 변경만 표시합니다. 기록되지 않은 과거 변경은 생성하지 않습니다.</p></>; }
