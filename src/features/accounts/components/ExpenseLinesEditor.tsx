import { Plus, Trash2 } from 'lucide-react';
import type { Account } from '@/types/accounts';
import { sumFils } from '@/lib/money';
import { Button } from '@/components/ui/Button';
import { DecimalInput, Kwd } from './Money';
import { blankExpense, type EditableExpense } from './expenses';

interface Props {
  lines: EditableExpense[];
  onChange: (lines: EditableExpense[]) => void;
  /** Accounts an expense may post to. */
  accounts: Account[];
  errors?: Record<string, string>;
}

/** Bill lines for costs that are not items (rent, transport, subcontractors), each posted to an account. */
export function ExpenseLinesEditor({ lines, onChange, accounts, errors = {} }: Props) {
  const update = (key: string, patch: Partial<EditableExpense>) => onChange(lines.map((l) => (l.key === key ? { ...l, ...patch } : l)));
  const total = sumFils(lines.map((l) => l.amount));

  return (
    <div className="space-y-3">
      {lines.length > 0 && (
        <div className="overflow-x-auto scrollbar-thin rounded-xl border border-surface-100">
          <table className="w-full text-sm min-w-[720px]">
            <thead className="bg-surface-50">
              <tr className="text-left text-xs font-semibold uppercase tracking-wider text-surface-500">
                <th className="px-3 py-2.5 w-8">#</th>
                <th className="px-3 py-2.5 min-w-[240px]">Account</th>
                <th className="px-3 py-2.5 min-w-[240px]">Description</th>
                <th className="px-3 py-2.5 w-36 text-right">Amount (KWD)</th>
                <th className="px-3 py-2.5 w-10 text-right" aria-label="Remove" />
              </tr>
            </thead>
            <tbody className="divide-y divide-surface-100">
              {lines.map((l, idx) => {
                const error = errors[l.key];
                return (
                  <tr key={l.key} className="align-top">
                    <td className="px-3 py-2.5 text-surface-400 tabular-nums">{idx + 1}</td>
                    <td className="px-3 py-2">
                      <select
                        className={`form-input text-sm ${error && !l.accountId ? 'form-input-error' : ''}`}
                        value={l.accountId}
                        onChange={(e) => update(l.key, { accountId: e.target.value })}
                        aria-label={`Expense ${idx + 1} account`}
                      >
                        <option value="">Select account…</option>
                        {accounts.map((a) => (
                          <option key={a.id} value={a.id}>{a.code} · {a.name}</option>
                        ))}
                      </select>
                      {error && <p className="form-error">{error}</p>}
                    </td>
                    <td className="px-3 py-2">
                      <input
                        className="form-input text-sm"
                        value={l.description}
                        maxLength={120}
                        placeholder="e.g. Warehouse rent, December"
                        onChange={(e) => update(l.key, { description: e.target.value })}
                        aria-label={`Expense ${idx + 1} description`}
                      />
                    </td>
                    <td className="px-3 py-2 text-right">
                      <DecimalInput value={l.amount} onValueChange={(amount) => update(l.key, { amount })} aria-label={`Expense ${idx + 1} amount`} className="text-sm" />
                    </td>
                    <td className="px-2 py-2 text-right">
                      <button
                        type="button"
                        onClick={() => onChange(lines.filter((x) => x.key !== l.key))}
                        className="p-1.5 rounded-lg text-surface-400 hover:text-danger-600 hover:bg-danger-50"
                        aria-label={`Remove expense ${idx + 1}`}
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
            <tfoot className="bg-surface-50 font-semibold">
              <tr>
                <td colSpan={3} className="px-3 py-2.5 text-right text-surface-600">Expenses total</td>
                <td className="px-3 py-2.5 text-right text-surface-900"><Kwd value={total} /></td>
                <td />
              </tr>
            </tfoot>
          </table>
        </div>
      )}
      <Button type="button" variant="outline" size="sm" leftIcon={<Plus className="h-4 w-4" />} onClick={() => onChange([...lines, blankExpense()])}>
        Add expense line
      </Button>
    </div>
  );
}
