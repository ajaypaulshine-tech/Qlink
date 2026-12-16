/**
 * Entrance animations (a page rising in, the sidebar name fading in) play once, when the element first appears.
 *
 * Chrome lays the whole page out again for the print preview and, when it comes back, replays every
 * entrance animation on screen, so the logo and page header flicker. Once an entrance has finished it is
 * switched off on that element (`data-entered`), which leaves nothing for Chrome to replay. Exit and
 * looping animations are left alone.
 */
const ENTRANCES = new Set(['fadeIn', 'slideUp', 'slideDown', 'slideInLeft', 'fadeUp', 'popIn', 'scaleIn', 'pageIn', 'rowIn']);

function onAnimationEnd(e: AnimationEvent) {
  if (ENTRANCES.has(e.animationName) && e.target instanceof HTMLElement) e.target.dataset.entered = '';
}

let installed = false;

export function installEntranceOnce() {
  if (installed) return;
  installed = true;
  document.addEventListener('animationend', onAnimationEnd, { passive: true });
}
