/**
 * Safari and every browser on iPhone and iPad (they all run WebKit). WebKit prints differently from Chrome:
 * `position: fixed` is drawn once instead of on every page, and `vh` is the window's height, not the paper's.
 */
export function printsLikeWebKit(): boolean {
  if (typeof navigator === 'undefined') return false;
  const ua = navigator.userAgent;
  return /AppleWebKit/.test(ua) && !/Chrome|Chromium|Edg\/|OPR\//.test(ua);
}
