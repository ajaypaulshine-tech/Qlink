/**
 * A small copy of the sidebar logo kept in the browser, so a page reload shows it at once.
 * The original can be 5 MB, more than localStorage holds, so only a reduced copy is stored.
 */
const STORAGE_KEY = 'tenant_logo';
/** The sidebar shows it at 48px; this stays sharp on high-density screens. */
const MAX_SIDE = 192;

export function readSavedLogo(userId?: string): string | undefined {
  if (!userId) return undefined;
  try {
    const saved = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? 'null') as { userId: string; src: string } | null;
    return saved?.userId === userId ? saved.src : undefined;
  } catch {
    return undefined;
  }
}

export function clearSavedLogo(): void {
  try {
    localStorage.removeItem(STORAGE_KEY);
  } catch {
    // Storage is blocked: nothing was saved.
  }
}

/** Failing to save is harmless: the logo is then loaded from the server as usual. */
export async function saveLogo(userId: string, src: string, isCancelled: () => boolean): Promise<void> {
  try {
    const img = new Image();
    img.src = src;
    await img.decode();
    const scale = Math.min(1, MAX_SIDE / Math.max(img.naturalWidth, img.naturalHeight));
    const canvas = document.createElement('canvas');
    canvas.width = Math.max(1, Math.round(img.naturalWidth * scale));
    canvas.height = Math.max(1, Math.round(img.naturalHeight * scale));
    canvas.getContext('2d')?.drawImage(img, 0, 0, canvas.width, canvas.height);
    if (isCancelled()) return;
    localStorage.setItem(STORAGE_KEY, JSON.stringify({ userId, src: canvas.toDataURL('image/png') })); // PNG keeps transparency
  } catch {
    // Unreadable image or full storage.
  }
}
