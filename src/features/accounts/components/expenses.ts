import type { Fils } from '@/lib/money';
import { newLineKey } from './lines';

/** An expense line on a bill form (see ExpenseLinesEditor). */
export interface EditableExpense {
  key: string;
  accountId: string;
  description: string;
  amount: Fils;
}

export const blankExpense = (): EditableExpense => ({ key: newLineKey(), accountId: '', description: '', amount: 0 });

/** Per-line problems a form can show before sending (the service re-checks everything). */
export function expenseErrors(lines: EditableExpense[]): Record<string, string> {
  const errors: Record<string, string> = {};
  for (const l of lines) {
    if (!l.accountId) errors[l.key] = 'Pick an account';
    else if (!l.description.trim()) errors[l.key] = 'Add a description';
    else if (!(l.amount > 0)) errors[l.key] = 'Amount must be more than zero';
  }
  return errors;
}

/** Accounts a bill's expense line may post to: active, non-group expense or asset accounts that no document posts to by itself. */
export function isExpenseTarget(a: { isGroup: boolean; status: string; type: string; systemKey?: string; isBank?: boolean; isCash?: boolean }): boolean {
  const reserved = ['RECEIVABLES', 'PAYABLES', 'INVENTORY', 'OPENING_EQUITY', 'RETAINED_EARNINGS'];
  return !a.isGroup && a.status === 'ACTIVE' && (a.type === 'EXPENSE' || a.type === 'ASSET') &&
    !reserved.includes(a.systemKey ?? '') && !a.isBank && !a.isCash;
}
