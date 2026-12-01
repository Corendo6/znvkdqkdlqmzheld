import { useState, useEffect } from 'react';
export function readPreference<T>(key: string, initial: T): T {
    try {
        let stored = localStorage.getItem('cm:v062:' + key);
        if (!stored && key.endsWith(':sales-comparison')) {
            const old = 'page-5:product_name|option_name|previous_quantity|quantity|quantity_delta|previous_revenue|revenue|revenue_delta|option_id';
            stored = localStorage.getItem('cm:v062:' + key.replace('sales-comparison', old));
            if (stored)
                stored = stored.replaceAll('"quantity"', '"base_quantity"').replaceAll('"revenue"', '"base_revenue"');
        }
        const v = JSON.parse(stored || 'null');
        return v ?? initial;
    }
    catch {
        return initial;
    }
}
export function usePreference<T>(key: string, initial: T) {
    const [value, setValue] = useState<T>(() => readPreference(key, initial));
    useEffect(() => {
        try {
            localStorage.setItem('cm:v062:' + key, JSON.stringify(value));
        }
        catch { }
    }, [key, value]);
    return [value, setValue] as const;
}
