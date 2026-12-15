import { useEffect, useRef, useState } from 'react';

/** Waits shorter than this never show the bar, so fast pages don't flash it. */
const SHOW_DELAY_MS = 150;
const TRICKLE_MS = 250;
const FINISH_MS = 400;

/**
 * Slim bar across the top of the window while something is loading. It creeps towards 90% with
 * ever smaller steps (it can't know the real total), then runs to the end and fades once `active`
 * turns false, the way browsers and most web apps show progress.
 */
export function TopProgressBar({ active }: { active: boolean }) {
  const [progress, setProgress] = useState<number | null>(null);
  const shown = useRef(false);

  useEffect(() => {
    if (active) {
      let trickle: number | undefined;
      const start = window.setTimeout(() => {
        shown.current = true;
        setProgress(0.08);
        trickle = window.setInterval(() => {
          // Each step covers part of what's left, so the bar slows down but never stalls or hits 100%.
          setProgress((p) => (p === null ? p : Math.min(p + (0.9 - p) * 0.12 + 0.005, 0.9)));
        }, TRICKLE_MS);
      }, SHOW_DELAY_MS);
      return () => {
        window.clearTimeout(start);
        window.clearInterval(trickle);
      };
    }
    if (!shown.current) return;
    shown.current = false;
    setProgress(1);
    const hide = window.setTimeout(() => setProgress(null), FINISH_MS);
    return () => window.clearTimeout(hide);
  }, [active]);

  if (progress === null) return null;
  const done = progress >= 1;

  return (
    <div
      className="pointer-events-none fixed inset-x-0 top-0 z-[70] h-[3px]"
      role="progressbar"
      aria-label="Loading page"
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={Math.round(progress * 100)}
      style={{ opacity: done ? 0 : 1, transition: `opacity ${FINISH_MS}ms ease ${done ? 150 : 0}ms` }}
    >
      <div
        className="relative h-full bg-brand-500 shadow-[0_0_8px_rgb(var(--c-brand-500)/0.6)]"
        style={{ width: `${progress * 100}%`, transition: `width ${done ? 200 : TRICKLE_MS}ms ease-out` }}
      >
        {/* Bright tip so the bar reads as moving even while it creeps. */}
        <span className="absolute right-0 top-0 h-full w-24 bg-gradient-to-r from-transparent to-brand-300 opacity-70" />
      </div>
    </div>
  );
}
