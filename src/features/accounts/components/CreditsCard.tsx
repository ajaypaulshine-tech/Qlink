import { useState } from 'react';
import { Card, CardBody, CardHeader } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { Dialog } from '@/components/ui/Dialog';
import { Select } from '@/components/ui/Select';
import { useToast } from '@/components/feedback/ToastContext';
import { formatDate } from '@/utils/date';
import { formatKwd, type Fils } from '@/lib/money';
import type { AvailableCredit } from '@/services/mock/accounts';
import { useApplyCredit, useAvailableCredits, useOpenBills, useOpenInvoices } from '../hooks/useAccounts';
import { useAccountsAccess } from '../hooks/useAccountsAccess';
import { DecimalInput, Kwd } from './Money';

const SOURCE_LABEL: Record<AvailableCredit['source'], string> = {
  RECEIPT: 'Receipt on account',
  CREDIT_NOTE: 'Credit note',
  PAYMENT: 'Advance payment',
  PURCHASE_RETURN: 'Purchase return',
};

/**
 * Money or credit a customer / vendor has with us that is not yet matched to an invoice or bill,
 * with an "Apply" action to settle an open document with it.
 */
export function CreditsCard({ side, partyId }: { side: 'customer' | 'vendor'; partyId: string }) {
  const { canManage } = useAccountsAccess();
  const { data: credits = [] } = useAvailableCredits(side, partyId);
  const [applying, setApplying] = useState<AvailableCredit | null>(null);
  if (!credits.length) return null;

  return (
    <Card>
      <CardHeader title="Unapplied credits" subtitle={side === 'customer' ? 'Receipts on account and credit notes not yet matched to an invoice' : 'Advances and purchase returns not yet matched to a bill'} />
      <CardBody className="divide-y divide-surface-100 py-0">
        {credits.map((c) => (
          <div key={c.id} className="flex flex-wrap items-center justify-between gap-2 py-2.5 text-sm">
            <span><span className="font-medium">{c.number}</span> <span className="text-xs text-surface-400">{SOURCE_LABEL[c.source]} · {formatDate(c.date)}</span></span>
            <span className="flex items-center gap-3">
              <Kwd value={c.available} />
              {canManage && <Button size="xs" variant="outline" onClick={() => setApplying(c)}>Apply</Button>}
            </span>
          </div>
        ))}
      </CardBody>
      {applying && <ApplyDialog side={side} partyId={partyId} credit={applying} onClose={() => setApplying(null)} />}
    </Card>
  );
}

function ApplyDialog({ side, partyId, credit, onClose }: { side: 'customer' | 'vendor'; partyId: string; credit: AvailableCredit; onClose: () => void }) {
  const toast = useToast();
  const apply = useApplyCredit();
  const invoices = useOpenInvoices(side === 'customer' ? partyId : '');
  const bills = useOpenBills(side === 'vendor' ? partyId : '');
  const open = (side === 'customer' ? invoices.data : bills.data) ?? [];
  const [documentId, setDocumentId] = useState('');
  const [amount, setAmount] = useState<Fils>(0);
  const doc = open.find((d) => d.id === documentId);
  const max = doc ? Math.min(doc.balance, credit.available) : credit.available;

  function pick(id: string) {
    setDocumentId(id);
    const d = open.find((x) => x.id === id);
    setAmount(d ? Math.min(d.balance, credit.available) : 0);
  }

  async function submit() {
    try {
      await apply.mutateAsync({ source: credit.source, sourceId: credit.id, documentId, amount });
      toast.success(`${formatKwd(amount)} applied to ${doc?.number}`);
      onClose();
    } catch (err) {
      toast.error('Could not apply credit', err instanceof Error ? err.message : '');
    }
  }

  return (
    <Dialog open onClose={onClose} size="sm" title={`Apply ${credit.number}`} description={`${formatKwd(credit.available)} available`} dismissible={!apply.isPending}
      footer={<><Button variant="outline" onClick={onClose} disabled={apply.isPending}>Cancel</Button>
        <Button onClick={submit} loading={apply.isPending} disabled={!documentId || !(amount > 0) || amount > max}>Apply</Button></>}>
      <div className="space-y-4">
        <Select label={side === 'customer' ? 'Invoice' : 'Bill'} value={documentId} onChange={(e) => pick(e.target.value)}
          options={[{ label: open.length ? 'Choose…' : 'Nothing open to apply to', value: '' }, ...open.map((d) => ({ label: `${d.number} · due ${formatDate(d.dueDate)} · balance ${formatKwd(d.balance)}`, value: d.id }))]} />
        <div>
          <label htmlFor="apply-amount" className="form-label">Amount (KWD)</label>
          <DecimalInput id="apply-amount" value={amount} onValueChange={setAmount} invalid={amount > max} />
          {documentId && <p className="mt-1 text-xs text-surface-400">Up to {formatKwd(max)}</p>}
        </div>
      </div>
    </Dialog>
  );
}
