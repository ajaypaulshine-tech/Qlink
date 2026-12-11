import { useEffect, useState } from 'react';
import { cn } from '@/lib/utils';
import type { ModuleLoaderInfo } from '@/config/moduleLoaders';

/** Long enough to read the name and see the bar fill, short enough not to be in the way. */
const MIN_SHOW_MS = 1200;
const EXIT_MS = 320;

interface ModuleLoaderProps {
  module: ModuleLoaderInfo;
  /** True once the module's page has finished loading. */
  ready: boolean;
  onDone: () => void;
}

/**
 * Branded intro for a product module: its icon inside a spinning accent ring, the name rising
 * in letter by letter, and a progress bar with what is being prepared.
 */
export function ModuleLoader({ module, ready, onDone }: ModuleLoaderProps) {
  const [minElapsed, setMinElapsed] = useState(false);
  const [leaving, setLeaving] = useState(false);
  const [step, setStep] = useState(0);
  const Icon = module.icon;

  useEffect(() => {
    const timer = window.setTimeout(() => setMinElapsed(true), MIN_SHOW_MS);
    const ticker = window.setInterval(() => setStep((s) => Math.min(s + 1, module.steps.length - 1)), MIN_SHOW_MS / module.steps.length);
    return () => {
      window.clearTimeout(timer);
      window.clearInterval(ticker);
    };
  }, [module]);

  useEffect(() => {
    if (!ready || !minElapsed) return;
    setLeaving(true);
    const timer = window.setTimeout(onDone, EXIT_MS);
    return () => window.clearTimeout(timer);
  }, [ready, minElapsed, onDone]);

  return (
    <div
      className={cn(
        'absolute inset-0 z-20 grid place-items-center bg-surface-50 transition-[opacity,transform] ease-out',
        leaving ? 'pointer-events-none opacity-0 scale-[1.02]' : 'opacity-100'
      )}
      style={{ transitionDuration: `${EXIT_MS}ms` }}
      role="status"
      aria-live="polite"
      aria-label={`Loading ${module.name}`}
    >
      <div className="flex flex-col items-center text-center">
        <div className="relative h-28 w-28">
          {/* Soft glow, track and a spinning accent arc */}
          <div className="absolute inset-2 rounded-full bg-brand-500/20 blur-2xl animate-pulse" aria-hidden="true" />
          <svg className="absolute inset-0 h-full w-full" viewBox="0 0 112 112" aria-hidden="true">
            <circle cx="56" cy="56" r="52" fill="none" strokeWidth="3" className="stroke-surface-200" />
          </svg>
          <svg className="absolute inset-0 h-full w-full animate-spin [animation-duration:1.4s]" viewBox="0 0 112 112" aria-hidden="true">
            <circle cx="56" cy="56" r="52" fill="none" strokeWidth="3" strokeLinecap="round" strokeDasharray="90 237" className="stroke-brand-500" />
          </svg>
          <div className="absolute inset-[18px] grid place-items-center rounded-[22px] bg-gradient-to-br from-brand-400 via-brand-600 to-brand-800 shadow-xl shadow-brand-600/30 ring-1 ring-inset ring-white/20 animate-scale-in">
            <Icon className="h-9 w-9 text-white" strokeWidth={1.75} />
          </div>
        </div>

        <h2 className="mt-7 flex text-3xl font-bold tracking-tight text-surface-900" aria-hidden="true">
          {module.name.split('').map((ch, i) => (
            <span key={i} className="inline-block animate-fade-up" style={{ animationDelay: `${150 + i * 45}ms` }}>
              {ch}
            </span>
          ))}
        </h2>
        <p className="mt-1.5 text-sm font-medium text-surface-500 animate-fade-up" style={{ animationDelay: '450ms' }}>
          {module.tagline}
        </p>

        <div className="mt-7 h-1 w-48 overflow-hidden rounded-full bg-surface-200 animate-fade-up" style={{ animationDelay: '550ms' }}>
          <div
            className="h-full rounded-full bg-gradient-to-r from-brand-400 to-brand-600"
            style={{ animation: `moduleLoaderFill ${MIN_SHOW_MS}ms cubic-bezier(0.65, 0, 0.35, 1) forwards` }}
          />
        </div>
        <p key={step} className="mt-3 h-4 text-xs text-surface-400 animate-fade-in">
          {module.steps[step]}...
        </p>
      </div>
    </div>
  );
}
