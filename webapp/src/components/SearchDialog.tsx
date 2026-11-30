import React from 'react';
import { Button } from '../button';
import { labels } from '../tableTypes';
export function SearchDialog({ query, field, onQuery, onField, onClose }: {
    query: string;
    field: string;
    onQuery: (v: string) => void;
    onField: (v: string) => void;
    onClose: () => void;
}) { return <div className="overlay" style={{ zIndex: 2147483647 }} onClick={onClose}><section role="dialog" aria-modal="true" aria-label="F5 검색" onClick={e => e.stopPropagation()}><h2>현재 화면 검색</h2><p>옵션별 식별자와 상품명 검색 · Esc는 검색어만 해제합니다.</p><select aria-label="검색 범위" value={field} onChange={e => onField(e.target.value)}>{['', 'product_name', 'display_name', 'model', 'option_name', 'option_id', 'registered_product_id', 'exposed_product_id', 'seller_product_item_id', 'external_sku_id'].map(k => <option key={k} value={k}>{k ? labels[k] || k : '전체'}</option>)}</select><input autoFocus aria-label="검색어" value={query} onChange={e => onQuery(e.target.value)} onKeyDown={e => { if (e.key === 'Enter')
    onClose(); }}/><Button onClick={onClose}>검색</Button><Button variant="outline" onClick={() => { onQuery(''); onClose(); }}>검색 해제</Button></section></div>; }
