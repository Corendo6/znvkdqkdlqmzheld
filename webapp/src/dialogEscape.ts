/** Route Escape through the existing close button, preserving dirty checks. */
export function closeFrontDialog(root: Document = document): boolean {
    const dialogs = Array.from(root.querySelectorAll<HTMLElement>('[role="dialog"]'))
        .filter(node => node.getClientRects().length > 0);
    if (!dialogs.length) return false;
    // Other modal overlays own Escape; never let it clear the background search.
    if (dialogs.some(node => node.getAttribute('aria-modal') === 'true')) return true;
    const front = dialogs.sort((a,b) => Number(b.style.zIndex || 0) - Number(a.style.zIndex || 0))[0];
    front.querySelector<HTMLButtonElement>('.window-title button[aria-label="창 닫기"]')?.click();
    return true;
}
