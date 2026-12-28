/**
 * After a deploy, a tab opened earlier still runs the old build. Its page chunks (`assets/<Page>-<hash>.js`)
 * no longer exist on the server, so opening a page it has not loaded yet fails with "Failed to fetch
 * dynamically imported module". Vite reports that as `vite:preloadError`; the page then reloads once to pick
 * up the new build. A second failure within RELOAD_GUARD_MS is not retried, so a chunk that is really
 * missing shows the error instead of reloading forever.
 */
const STORAGE_KEY = 'stale-chunk-reload-at';
const RELOAD_GUARD_MS = 10_000;

function lastReloadAt(): number {
  try {
    return Number(sessionStorage.getItem(STORAGE_KEY)) || 0;
  } catch {
    return 0;
  }
}

function onPreloadError(e: Event) {
  if (Date.now() - lastReloadAt() < RELOAD_GUARD_MS) return;
  e.preventDefault();
  try {
    sessionStorage.setItem(STORAGE_KEY, String(Date.now()));
  } catch {
    // Storage blocked: still reload; the guard just cannot stop a second attempt.
  }
  window.location.reload();
}

let installed = false;

export function installStaleChunkReload() {
  if (installed) return;
  installed = true;
  window.addEventListener('vite:preloadError', onPreloadError);
}
