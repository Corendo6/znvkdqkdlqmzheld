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

// Legacy date strings cannot distinguish automatic defaults from user choices.
// Keep them untouched; only explicit choices in this new key pin the date.
export function datePreference(key: string, initial: string) {
    const stored = readPreference<{manual?: boolean; value?: string}>('date:v071:' + key, {});
    return stored.manual && /^\d{4}-\d{2}-\d{2}$/.test(stored.value || '') ? stored.value! : initial;
}
export function useDatePreference(key: string, initial: string) {
    const [value, update] = useState(() => datePreference(key, initial));
    const setValue = (next: string) => {
        update(next);
        try { localStorage.setItem('cm:v062:date:v071:' + key, JSON.stringify({manual: true, value: next})); } catch {}
    };
    return [value, setValue] as const;
}
