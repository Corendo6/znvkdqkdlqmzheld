import type { Row } from './tableTypes';

const norm = (v: unknown) => String(v ?? '').trim().replace(/\s+/g, ' ').toLowerCase();
export const optionTitle = (o: Row) => [o.product_name, o.option_name].filter(Boolean).join(' ');
const exact = (o: Row, q: string) => [o.option_id, o.product_name, optionTitle(o), ...(o.model_ambiguous ? [] : [o.model])].some(v => norm(v) === q);

// Never choose from a truncated list or by fuzzy name similarity.
export function findInboundOptions(options: Row[], query: string) {
    const q = norm(query);
    const matches = q ? options.filter(o => [o.option_id, o.product_name, o.option_name, o.model, optionTitle(o)].some(v => norm(v).includes(q))) : options;
    const exactMatches = q ? matches.filter(o => exact(o, q)) : [];
    return { candidates: [...exactMatches, ...matches.filter(o => !exactMatches.includes(o))], automatic: exactMatches.length === 1 ? exactMatches[0] : null };
}

export function applyInboundOption(item: Row, option: Row, rules: Record<string, number>, previousAutoUnits?: unknown): Row {
    const sameOption = String(item.option_id) === String(option.option_id);
    const model = option.model_ambiguous || !option.model ? (sameOption ? item.model || '' : '') : option.model;
    const keepUnits = item.units_per_box !== '' && item.units_per_box != null && item.units_per_box !== previousAutoUnits;
    return { ...item, option_id: String(option.option_id), product_name: optionTitle(option), model,
        units_per_box: keepUnits ? item.units_per_box : rules[model] ?? '' };
}

// Existing records are not rewritten just by opening an editor. Only missing
// identities can be completed from a unique, non-conflicting saved identifier.
export function completeInboundItem(item: Row, options: Row[], rules: Record<string, number>): Row {
    if (item.product_name && item.option_id && item.model) return item;
    const matches = item.option_id ? options.filter(o => String(o.option_id) === String(item.option_id).trim())
        : item.model ? options.filter(o => !o.model_ambiguous && norm(o.model) === norm(item.model))
        : item.product_name ? options.filter(o => norm(optionTitle(o)) === norm(item.product_name) || norm(o.product_name) === norm(item.product_name)) : [];
    if (matches.length !== 1) return item;
    const o = matches[0];
    if (item.model && (o.model_ambiguous || (o.model && norm(o.model) !== norm(item.model)))) return item;
    const filled = applyInboundOption(item, o, rules);
    return { ...item, product_name: filled.product_name, model: item.model || filled.model,
        option_id: item.option_id || filled.option_id, units_per_box: item.units_per_box === '' || item.units_per_box == null ? filled.units_per_box : item.units_per_box };
}

export function unresolvedInboundRows(items: Row[], initial: Row[], options: Row[]) {
    return items.flatMap((item, index) => {
        const old = initial.find(o => o._key === item._key);
        const changed = !old?.id || ['product_name','model','option_id'].some(k => item[k] !== old[k]);
        const known = options.find(o => String(o.option_id) === String(item.option_id));
        return changed && (!known || !item.product_name || norm(item.product_name) !== norm(optionTitle(known)) || (!known.model_ambiguous && known.model && norm(item.model) !== norm(known.model))) ? [index + 1] : [];
    });
}
