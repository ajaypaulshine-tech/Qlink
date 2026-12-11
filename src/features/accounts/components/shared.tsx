import { useState } from 'react';
import { Dialog } from '@/components/ui/Dialog';
import { Button } from '@/components/ui/Button';

/** Where the Accounts screens live (Admin portal). */
export const ACC = '/admin/accounts';

/** Asks for a reason before cancelling a posted document (the reason goes on the audit trail). */
export function CancelDialog({
  open,
  onClose,
  onConfirm,
  title,
  description,
  loading,
}: {
  open: boolean;
  onClose: () => void;
  onConfirm: (reason: string) => void;
  title: string;
  description: string;
  loading?: boolean;
}) {
  const [reason, setReason] = useState('');
  const short = reason.trim().length < 3;
  return (
    <Dialog
      open={open}
      onClose={onClose}
      title={title}
      description={description}
      size="sm"
      dismissible={!loading}
      footer={
        <>
          <Button variant="outline" onClick={onClose} disabled={loading}>Keep it</Button>
          <Button variant="danger" disabled={short} loading={loading} onClick={() => onConfirm(reason.trim())}>Cancel document</Button>
        </>
      }
    >
      <form noValidate onSubmit={(e) => { e.preventDefault(); if (!short) onConfirm(reason.trim()); }}>
        <label htmlFor="cancel-reason" className="form-label">Reason <span className="text-danger-500">*</span></label>
        <textarea id="cancel-reason" rows={3} maxLength={300} className="form-input" value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Why is this being cancelled?" />
      </form>
    </Dialog>
  );
}

/** Label / value pair for document headers. */
export function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <p className="text-2xs font-semibold uppercase tracking-wider text-surface-400">{label}</p>
      <div className="mt-0.5 text-sm text-surface-900">{children || <span className="text-surface-400">-</span>}</div>
    </div>
  );
}
