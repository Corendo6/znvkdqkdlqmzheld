import { useState, useEffect } from 'react';
export function readPreference<T>(key: string, initial: T): T { try {
    const v = JSON.parse(localStorage.getItem('cm:v062:' + key) || 'null');
    return v ?? initial;
}
catch {
    return initial;
} }
export function usePreference<T>(key: string, initial: T) { const [value, setValue] = useState<T>(() => readPreference(key, initial)); useEffect(() => { try {
    localStorage.setItem('cm:v062:' + key, JSON.stringify(value));
}
catch { } }, [key, value]); return [value, setValue] as const; }
