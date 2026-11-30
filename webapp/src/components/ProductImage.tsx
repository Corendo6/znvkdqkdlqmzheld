import React from 'react';
import type { Row } from '../tableTypes';
export function ProductImage({ row }: {
    row: Row;
}) {
    let url = '';
    try {
        const u = new URL(row.image_url || row.search_product?.image_url || '');
        if (u.protocol === 'https:' && u.hostname.endsWith('.coupangcdn.com'))
            url = u.href;
    }
    catch { }
    return url ? <img className="product-photo" src={url} loading="lazy" referrerPolicy="no-referrer" alt="" onError={e => { e.currentTarget.style.display = 'none'; }}/> : null;
}
