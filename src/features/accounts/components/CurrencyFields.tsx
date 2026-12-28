import { useEffect, useRef, useState } from 'react';
import { Select } from '@/components/ui/Select';
import { fxService } from '@/services/api/accounts';
import { useCurrencies, useMultiCurrency } from '../hooks/useFx';

export interface CurrencyValue {
  currencyCode: string;
  /** KWD for one unit; 1 for KWD. */
  exchangeRate: number;
}

/**
 * Currency and exchange rate of a document form (only with the multi-currency add-on). The rate fills in from the
 * rate table for the document date and can be overwritten; `locked` shows them read-only (a credit note or return
 * takes its invoice's / bill's currency and rate).
 */
export function CurrencyFields({ value, onChange, date, partyCurrency, locked }: {
  value: CurrencyValue;
  onChange: (value: CurrencyValue) => void;
  date: string;
  partyCurrency?: string;
  locked?: boolean;
}) {
  const on = useMultiCurrency();
  const { data: currencies = [] } = useCurrencies();
  const [rateText, setRateText] = useState(String(value.exchangeRate));
  const [error, setError] = useState('');
  // The rate the user typed is kept until the currency or date changes.
  const typed = useRef(false);
  const seenParty = useRef(partyCurrency);

  useEffect(() => setRateText(String(value.exchangeRate)), [value.exchangeRate]);

  // A newly picked customer / vendor brings its currency.
  useEffect(() => {
    if (locked || !partyCurrency || partyCurrency === seenParty.current) return;
    seenParty.current = partyCurrency;
    if (partyCurrency !== value.currencyCode) onChange({ currencyCode: partyCurrency, exchangeRate: partyCurrency === 'KWD' ? 1 : value.exchangeRate });
  }, [partyCurrency, locked, value, onChange]);

  useEffect(() => {
    if (locked || !on) return;
    if (value.currencyCode === 'KWD') {
      setError('');
      if (value.exchangeRate !== 1) onChange({ currencyCode: 'KWD', exchangeRate: 1 });
      return;
    }
    if (typed.current || !date) return;
    let alive = true;
    fxService.rateOn(value.currencyCode, date)
      .then((rate) => { if (alive) { setError(''); if (rate !== value.exchangeRate) onChange({ ...value, exchangeRate: rate }); } })
      .catch((err) => { if (alive) setError(err instanceof Error ? err.message : 'No rate'); });
    return () => { alive = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [value.currencyCode, date, locked, on]);

  if (!on) return null;
  const options = [
    { label: 'KWD', value: 'KWD' },
    ...currencies.filter((c) => c.status === 'ACTIVE' || c.code === value.currencyCode).map((c) => ({ label: `${c.code} · ${c.name}`, value: c.code })),
  ];
  return (
    <>
      <Select label="Currency" value={value.currencyCode} disabled={locked} options={options}
        onChange={(e) => { typed.current = false; onChange({ currencyCode: e.target.value, exchangeRate: e.target.value === 'KWD' ? 1 : value.exchangeRate }); }} />
      {value.currencyCode !== 'KWD' && (
        <div>
          <label htmlFor="doc-rate" className="form-label">Rate (KWD per 1 {value.currencyCode})</label>
          <input id="doc-rate" className="form-input text-right tabular-nums" inputMode="decimal" disabled={locked} value={rateText}
            onChange={(e) => setRateText(e.target.value)}
            onBlur={() => {
              const rate = Number(rateText);
              if (rate > 0) { typed.current = true; onChange({ ...value, exchangeRate: rate }); } else setRateText(String(value.exchangeRate));
            }} />
          {error ? <p className="mt-1 text-xs text-danger-600">{error}</p> : <p className="mt-1 text-xs text-surface-400">Prices below are in {value.currencyCode}; the books are in KWD.</p>}
        </div>
      )}
    </>
  );
}
