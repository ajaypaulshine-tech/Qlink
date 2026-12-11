import { Check } from 'lucide-react';
import { useThemeStore } from '@/store/themeStore';
import { ACCENTS } from '@/config/themes';
import { cn } from '@/lib/utils';

/** A row of colour dots for the accent colour (shown in the profile menu). */
export function AccentPicker({ className }: { className?: string }) {
  const { accent, setAccent } = useThemeStore();
  return (
    <div className={cn('flex items-center justify-between gap-1', className)} role="radiogroup" aria-label="Accent colour">
      {ACCENTS.map((a) => (
        <button
          key={a.id}
          type="button"
          role="radio"
          aria-checked={accent === a.id}
          aria-label={a.label}
          title={a.label}
          data-no-ripple
          onClick={(e) => setAccent(a.id, { x: e.clientX, y: e.clientY })}
          className={cn(
            'grid h-7 w-7 place-items-center rounded-full transition-transform duration-200 hover:scale-110',
            accent === a.id && 'ring-2 ring-offset-2 ring-offset-card'
          )}
          style={{ backgroundColor: a.swatch, ['--tw-ring-color' as string]: a.swatch }}
        >
          {accent === a.id && <Check className="h-3.5 w-3.5 text-white animate-pop-in" strokeWidth={3} />}
        </button>
      ))}
    </div>
  );
}
