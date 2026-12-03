import { type Row } from './tableTypes';

// Pure helpers shared by the table and calendar views. Both views derive counts from the
// same shipment list through these functions, so their numbers cannot drift apart.

export const STATUSES = ['입고 예정', '입고 진행', '입고 완료', '입고 취소'];
export const OPEN = ['입고 예정', '입고 진행'];
export const WEEKDAYS = ['일', '월', '화', '수', '목', '금', '토'];

export type Filters = {
    status: string;          // '' = 전체, '진행 중' = 예정+진행, or one status
    center: string;          // '' = 전체, '센터 미확인' = blank center
    attention: boolean;
    from: string;            // expected_date range, inclusive; '' = open
    to: string;
    date: string;            // exact expected_date; '__none__' = 날짜 미지정
};
export const emptyFilters: Filters = { status: '', center: '', attention: false, from: '', to: '', date: '' };

export function pad(n: number) { return String(n).padStart(2, '0'); }
export function isoDay(y: number, m: number, d: number) { return `${y}-${pad(m)}-${pad(d)}`; }
export function monthKey(day: string) { return day.slice(0, 7); }
export function shiftMonth(month: string, delta: number) {
    const [y, m] = month.split('-').map(Number);
    const total = y * 12 + (m - 1) + delta;
    return `${Math.floor(total / 12)}-${pad(total % 12 + 1)}`;
}

/** Sunday-first weeks covering the month. Cells outside the month are marked. */
export function monthGrid(month: string): { date: string; inMonth: boolean }[][] {
    const [y, m] = month.split('-').map(Number);
    const first = new Date(Date.UTC(y, m - 1, 1));
    const start = new Date(first.getTime() - first.getUTCDay() * 86400000);
    const weeks: { date: string; inMonth: boolean }[][] = [];
    for (let cursor = start; ; ) {
        const week = [];
        for (let i = 0; i < 7; i++) {
            const iso = cursor.toISOString().slice(0, 10);
            week.push({ date: iso, inMonth: iso.slice(0, 7) === month });
            cursor = new Date(cursor.getTime() + 86400000);
        }
        weeks.push(week);
        if (cursor.toISOString().slice(0, 7) !== month) break;
    }
    return weeks;
}

export function weekRange(today: string) {
    const d = new Date(today + 'T00:00:00Z');
    const start = new Date(d.getTime() - d.getUTCDay() * 86400000);
    return [start.toISOString().slice(0, 10), new Date(start.getTime() + 6 * 86400000).toISOString().slice(0, 10)];
}

export function matchesFilters(s: Row, f: Filters) {
    if (f.status === '진행 중' ? !OPEN.includes(s.status) : f.status && s.status !== f.status) return false;
    if (f.center && (f.center === '센터 미확인' ? !!s.center : s.center !== f.center)) return false;
    if (f.attention && !s.attention) return false;
    if (f.date) return f.date === '__none__' ? !s.expected_date : s.expected_date === f.date;
    if ((f.from || f.to) && !s.expected_date) return false;
    if (f.from && s.expected_date < f.from) return false;
    if (f.to && s.expected_date > f.to) return false;
    return true;
}

export type DaySummary = { date: string; count: number; quantity: number; quantityComplete: boolean; models: string[]; more: number; attention: number; statuses: Record<string, number>; shipments: Row[] };

/** Calendar cells are placed by expected arrival date only (never by actual arrival). */
export function daySummaries(shipments: Row[], includeCancelled = false): Map<string, DaySummary> {
    const days = new Map<string, DaySummary>();
    for (const s of shipments) {
        if (!s.expected_date || (!includeCancelled && s.status === '입고 취소')) continue;
        const d: DaySummary = days.get(s.expected_date) || { date: s.expected_date, count: 0, quantity: 0, quantityComplete: true, models: [], more: 0, attention: 0, statuses: {}, shipments: [] };
        d.count++;
        d.quantity += s.planned_total || 0;
        d.quantityComplete = d.quantityComplete && !!s.planned_complete;
        d.attention += s.attention ? 1 : 0;
        d.statuses[s.status] = (d.statuses[s.status] || 0) + 1;
        d.shipments.push(s);
        for (const m of s.models || []) if (!d.models.includes(m)) d.models.push(m);
        days.set(s.expected_date, d);
    }
    for (const d of days.values()) { d.more = Math.max(0, d.models.length - 2); }
    return days;
}

/** Month cards use exactly the same rule as the calendar cells (expected date, cancelled excluded). */
export function monthSummary(shipments: Row[], month: string, today: string) {
    const inMonth = shipments.filter(s => s.expected_date && monthKey(s.expected_date) === month && s.status !== '입고 취소');
    const [ws, we] = weekRange(today);
    const scheduled = inMonth.filter(s => OPEN.includes(s.status));
    return {
        scheduledCount: scheduled.length,
        scheduledQuantity: scheduled.reduce((n, s) => n + (s.planned_total || 0), 0),
        quantityComplete: scheduled.every(s => s.planned_complete),
        completedCount: inMonth.filter(s => s.status === '입고 완료').length,
        weekCount: shipments.filter(s => OPEN.includes(s.status) && s.expected_date && s.expected_date >= ws && s.expected_date <= we).length,
        attention: inMonth.filter(s => s.attention).length,
        undated: shipments.filter(s => OPEN.includes(s.status) && !s.expected_date).length,
    };
}

/** Flat values for the shared table. Missing stays visibly missing; zero stays zero. */
export function tableRow(s: Row): Row {
    return {
        ...s,
        shipment_label: s.shipment_no || '미발급',
        inbound_status: s.status,
        center_label: s.center || '센터 미확인',
        expected_date: s.expected_date || '날짜 미지정',
        arrived_date: s.arrived_date || '미입력',
        models_label: s.models?.length ? s.models.join(', ') : '모델 미등록',
        product_label: (s.items || []).map((i: Row) => i.product_name || i.model || i.option_id).filter(Boolean).slice(0, 3).join(' / ') + ((s.items || []).length > 3 ? ` 외 ${(s.items || []).length - 3}개` : ''),
        option_label: (s.option_ids || []).join(', '),
        planned_label: s.planned_total == null ? '품목 없음' : s.planned_complete ? s.planned_total : `${s.planned_total} (일부 미입력)`,
        boxes_label: s.expected_boxes == null ? '미산정' : s.expected_boxes_complete ? s.expected_boxes : `${s.expected_boxes} (일부 미산정)`,
        box_count_label: s.box_count == null ? '미입력' : s.box_count,
        checks_label: s.checks?.length ? s.checks.join(', ') : '정상',
        urgent: !!s.overdue,
    };
}

export function statusTone(status: string) {
    return status === '입고 완료' ? 'done' : status === '입고 진행' ? 'progress' : status === '입고 취소' ? 'cancelled' : 'planned';
}

/** Box estimate used by the editor preview; must match inbound_core.expected_boxes. */
export function expectedBoxes(quantity: number | null | undefined, perBox: number | null | undefined) {
    if (quantity == null || !perBox) return null;
    return Math.ceil(quantity / perBox);
}
