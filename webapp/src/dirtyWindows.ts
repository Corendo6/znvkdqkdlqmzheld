// Floating windows with unsaved edits. The shell asks before closing them.
const dirty = new Set<string>();
export function markDirty(id: string, value: boolean) { if (!id) return; value ? dirty.add(id) : dirty.delete(id); }
export function isDirty(id: string) { return dirty.has(id); }
