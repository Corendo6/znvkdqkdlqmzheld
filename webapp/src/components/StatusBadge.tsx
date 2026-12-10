import React from 'react';
import { CheckCircle2, AlertTriangle, PauseCircle, HelpCircle, XCircle } from 'lucide-react';
export function StatusBadge({ value, urgent = false }: {
    value: any;
    urgent?: boolean;
}) { const text = String(value ?? '미수집'); const risk = urgent || /긴급|미달|적자|부족/.test(text), error = /오류|실패/.test(text), good = text === '판매중' || text === '수집 완료', warning = /품절|확인 필요|미수집|미매칭|미입력/.test(text); const Icon = error ? XCircle : risk || warning ? AlertTriangle : good ? CheckCircle2 : text === '판매중지' ? PauseCircle : HelpCircle; return <span className={'badge ' + (error || risk ? 'red' : good ? 'green' : warning ? 'warning' : 'neutral')}><Icon size={12}/>{text}</span>; }
