import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { MessageCircle, PhoneCall, Printer, Settings2 } from 'lucide-react';
import { PageHeader } from '@/components/common/PageHeader';
import { Button } from '@/components/ui/Button';
import { buttonClass } from '@/components/ui/buttonStyles';
import { Input } from '@/components/ui/Input';
import { Dialog } from '@/components/ui/Dialog';
import { Tabs } from '@/components/ui/Tabs';
import { useToast } from '@/components/feedback/ToastContext';
import { DataTable, type Column } from '@/components/tables/DataTable';
import { useAuthStore } from '@/store/authStore';
import { formatDate } from '@/utils/date';
import type { DueCustomer } from '@/types/accounts';
import { usePrintCompany } from '../hooks/useAccounts';
import { useAccountsAccess } from '../hooks/useAccountsAccess';
import { useDueReminders, useRecordReminder, useReminderSettings, useSaveReminderSettings } from '../hooks/useReminders';
import { Kwd } from '../components/Money';
import { ACC } from '../components/shared';
import { reminderText, whatsappLink } from './message';

const CHANNEL: Record<string, string> = { WHATSAPP: 'WhatsApp', PRINT: 'Letter', OTHER: 'Call / visit' };

/** Payment reminders: customers with invoices due soon or overdue, reminded by WhatsApp, letter or a call. */
export function RemindersPage() {
  const toast = useToast();
  const { canManage, canSetup } = useAccountsAccess();
  const user = useAuthStore((s) => s.user);
  const { data: company } = usePrintCompany();
  const { data: settings } = useReminderSettings();
  const { data, isLoading, error, refetch } = useDueReminders();
  const record = useRecordReminder();
  const [view, setView] = useState('due');
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [calling, setCalling] = useState<DueCustomer>();

  const companyName = company?.name ?? user?.companyName ?? '';
  const all = data?.customers ?? [];
  const rows = view === 'due' ? all.filter((c) => c.dueNow) : all;

  async function remember(customer: DueCustomer, channel: 'WHATSAPP' | 'OTHER', note?: string) {
    try {
      await record.mutateAsync({ customerId: customer.customerId, channel, note });
      toast.success('Reminder recorded', customer.name);
    } catch (err) {
      toast.error('Could not record the reminder', err instanceof Error ? err.message : '');
    }
  }

  const columns: Column<DueCustomer>[] = [
    { key: 'name', header: 'Customer', sortable: true, sortValue: (r) => r.name, accessor: (r) => <div><p className="font-medium text-surface-900">{r.name}</p><p className="text-xs text-surface-500">{[r.code, r.contactPerson, r.phone].filter(Boolean).join(' · ')}</p></div> },
    { key: 'inv', header: 'Invoices', align: 'right', accessor: (r) => r.invoices.length },
    { key: 'due', header: 'Total due', align: 'right', sortable: true, sortValue: (r) => r.totalDue, accessor: (r) => <Kwd value={r.totalDue} className="font-semibold" /> },
    { key: 'over', header: 'Overdue', align: 'right', accessor: (r) => <Kwd value={r.overdueAmount} muted /> },
    { key: 'days', header: 'Oldest', align: 'right', sortable: true, sortValue: (r) => r.maxDaysOverdue,
      accessor: (r) => (r.maxDaysOverdue > 0 ? <span className="text-danger-600">{r.maxDaysOverdue} days late</span> : <span className="text-surface-500">due in {-r.maxDaysOverdue} days</span>) },
    { key: 'last', header: 'Last reminded', accessor: (r) => (r.lastRemindedOn ? `${formatDate(r.lastRemindedOn)} (${CHANNEL[r.lastChannel ?? ''] ?? r.lastChannel})` : 'Never') },
    { key: 'act', header: '', align: 'right', accessor: (r) => (
      <div className="flex justify-end gap-1.5" onClick={(e) => e.stopPropagation()}>
        {/* A plain link the user clicks, so no pop-up blocker stops it; the reminder is recorded at the same time. */}
        <a href={whatsappLink(r.phone, reminderText(settings?.message ?? '', r, companyName))} target="_blank" rel="noopener noreferrer"
          onClick={() => canManage && remember(r, 'WHATSAPP')} className={buttonClass('outline', 'sm')} title={r.phone ? `WhatsApp ${r.phone}` : 'No phone saved: WhatsApp asks who to send to'}>
          <MessageCircle className="h-4 w-4 text-success-600" />WhatsApp
        </a>
        <Link to={`/print/reminder/${r.customerId}`} className={buttonClass('outline', 'sm')} title="Reminder letter"><Printer className="h-4 w-4" /></Link>
        {canManage && <Button size="sm" variant="outline" title="Record a call or visit" onClick={() => setCalling(r)}><PhoneCall className="h-4 w-4" /></Button>}
      </div>
    ) },
  ];

  return (
    <div className="page-container">
      <PageHeader title="Payment reminders" subtitle={`Customers with invoices due within ${settings?.daysBefore ?? 3} days or overdue. WhatsApp opens with the message ready to send.`}
        breadcrumbs={[{ label: 'Accounts' }, { label: 'Payment reminders' }]}
        action={canSetup ? <Button variant="outline" leftIcon={<Settings2 className="h-4 w-4" />} onClick={() => setSettingsOpen(true)}>Reminder settings</Button> : null} />
      <Tabs activeTab={view} onChange={setView} tabs={[
        { id: 'due', label: `To remind today (${all.filter((c) => c.dueNow).length})` },
        { id: 'all', label: `All with dues (${all.length})` },
      ]} />
      <DataTable data={rows} columns={columns} keyExtractor={(r) => r.customerId} loading={isLoading} error={error ? (error as Error).message : null} onRetry={refetch}
        emptyState={view === 'due'
          ? { title: 'Nobody to remind today', description: `Customers reminded in the last ${settings?.repeatDays ?? 7} days are under "All with dues".` }
          : { title: 'No unpaid invoices due', description: 'Every posted invoice is paid or not yet close to its due date.' }} />
      <SettingsDialog open={settingsOpen} onClose={() => setSettingsOpen(false)} />
      <CallDialog customer={calling} onClose={() => setCalling(undefined)} onSave={async (note) => { if (calling) await remember(calling, 'OTHER', note); setCalling(undefined); }} />
      <p className="text-xs text-surface-500">Statements: open the customer under Sales &gt; Customers. <Link className="text-brand-600 hover:underline" to={`${ACC}/sales/customers`}>Go to customers</Link></p>
    </div>
  );
}

function CallDialog({ customer, onClose, onSave }: { customer?: DueCustomer; onClose: () => void; onSave: (note: string) => Promise<void> }) {
  const [note, setNote] = useState('');
  const [saving, setSaving] = useState(false);
  useEffect(() => setNote(''), [customer]);
  return (
    <Dialog open={!!customer} onClose={onClose} size="sm" title={`Reminded ${customer?.name ?? ''}`} description="Record a phone call or visit so the customer waits for the next reminder."
      footer={<><Button variant="outline" onClick={onClose} disabled={saving}>Cancel</Button>
        <Button loading={saving} onClick={async () => { setSaving(true); await onSave(note.trim()); setSaving(false); }}>Record</Button></>}>
      <Input label="Note" placeholder="e.g. Promised to pay on Sunday" maxLength={300} value={note} onChange={(e) => setNote(e.target.value)} />
    </Dialog>
  );
}

function SettingsDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const toast = useToast();
  const { data } = useReminderSettings();
  const save = useSaveReminderSettings();
  const [daysBefore, setDaysBefore] = useState(3);
  const [repeatDays, setRepeatDays] = useState(7);
  const [message, setMessage] = useState('');
  useEffect(() => {
    if (open && data) {
      setDaysBefore(data.daysBefore);
      setRepeatDays(data.repeatDays);
      setMessage(data.message);
    }
  }, [open, data]);

  async function submit() {
    try {
      await save.mutateAsync({ daysBefore, repeatDays, message });
      toast.success('Reminder settings saved');
      onClose();
    } catch (err) {
      toast.error('Could not save', err instanceof Error ? err.message : '');
    }
  }

  return (
    <Dialog open={open} onClose={onClose} size="lg" title="Reminder settings" dismissible={!save.isPending}
      footer={<><Button variant="outline" onClick={onClose} disabled={save.isPending}>Cancel</Button><Button onClick={submit} loading={save.isPending}>Save</Button></>}>
      <div className="space-y-4">
        <div className="grid grid-cols-2 gap-4">
          <Input label="Remind this many days before the due date" type="number" min="0" max="365" value={String(daysBefore)} onChange={(e) => setDaysBefore(Number(e.target.value))} />
          <Input label="Remind again after (days)" type="number" min="1" max="365" value={String(repeatDays)} onChange={(e) => setRepeatDays(Number(e.target.value))} />
        </div>
        <div>
          <label htmlFor="reminder-message" className="form-label">Message</label>
          <textarea id="reminder-message" rows={10} maxLength={1000} className="form-input font-mono text-xs" value={message} onChange={(e) => setMessage(e.target.value)} />
          <p className="mt-1 text-xs text-surface-500">
            Filled in for each customer: {'{customer}'} contact or customer name, {'{amount}'} total due, {'{invoices}'} the list of invoices, {'{company}'} your company name.{' '}
            {data && message !== data.defaultMessage && <button type="button" className="text-brand-600 hover:underline" onClick={() => setMessage(data.defaultMessage)}>Restore the standard text</button>}
          </p>
        </div>
      </div>
    </Dialog>
  );
}
