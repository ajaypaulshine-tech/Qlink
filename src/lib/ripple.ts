/**
 * A ripple on every click of a button, link, tab or menu item, installed once for the whole app.
 *
 * The ripple is drawn in a fixed overlay laid over the clicked element (same box, same corner
 * radius) instead of inside it, so no element needs `position` or `overflow` changed.
 * Mark an element `data-no-ripple` to opt out.
 */
const TARGETS = [
  'button:not(:disabled)',
  'a[href]',
  '[role="button"]',
  '[role="tab"]',
  '[role="menuitem"]',
  '[role="option"]',
  '.table-tr[class*="cursor-pointer"]',
].join(',');

const reducedMotion = () => window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false;

function onPointerDown(e: PointerEvent) {
  if (e.button !== 0 || reducedMotion()) return;
  const el = (e.target as Element | null)?.closest<HTMLElement>(TARGETS);
  if (!el || el.closest('[data-no-ripple]')) return;
  const rect = el.getBoundingClientRect();
  if (rect.width === 0 || rect.height === 0) return;

  const style = getComputedStyle(el);
  const overlay = document.createElement('span');
  overlay.dataset.ripple = '';
  Object.assign(overlay.style, {
    position: 'fixed',
    left: `${rect.left}px`,
    top: `${rect.top}px`,
    width: `${rect.width}px`,
    height: `${rect.height}px`,
    borderRadius: style.borderRadius,
    overflow: 'hidden',
    pointerEvents: 'none',
    zIndex: '2147483000',
  });

  const x = e.clientX - rect.left;
  const y = e.clientY - rect.top;
  const size = 2 * Math.hypot(Math.max(x, rect.width - x), Math.max(y, rect.height - y));
  const wave = document.createElement('span');
  Object.assign(wave.style, {
    position: 'absolute',
    left: `${x - size / 2}px`,
    top: `${y - size / 2}px`,
    width: `${size}px`,
    height: `${size}px`,
    borderRadius: '9999px',
    background: style.color,
  });
  overlay.appendChild(wave);
  document.body.appendChild(overlay);

  const animation = wave.animate(
    [
      { transform: 'scale(0)', opacity: 0.22 },
      { transform: 'scale(1)', opacity: 0 },
    ],
    { duration: 600, easing: 'cubic-bezier(0.22, 1, 0.36, 1)' }
  );
  animation.onfinish = () => overlay.remove();
  animation.oncancel = () => overlay.remove();
}

/**
 * The print dialog freezes the page, so a ripple still running would stay stuck over the button (and could
 * reach the paper). Drop every ripple the moment printing starts.
 */
function clearRipples() {
  document.querySelectorAll('[data-ripple]').forEach((overlay) => overlay.remove());
}

let installed = false;

export function installClickRipple() {
  if (installed) return;
  installed = true;
  document.addEventListener('pointerdown', onPointerDown, { passive: true });
  window.addEventListener('beforeprint', clearRipples);
}
