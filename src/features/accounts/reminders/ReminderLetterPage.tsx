import { useEffect } from 'react';
import { useLocation, useNavigate, useParams } from 'react-router-dom';
import { ArrowLeft, Printer } from 'lucide-react';
import { useAuthStore } from '@/store/authStore';
import { useToast } from '@/components/feedback/ToastContext';
import { formatKwd } from '@/lib/money';
import { formatDate, todayISO } from '@/utils/date';
import { useAccountsSettings, usePrintCompany } from '../hooks/useAccounts';
import { useDueReminders, useRecordReminder } from '../hooks/useReminders';
import { ACC } from '../components/shared';
import { DEFAULT_ACCENT } from '../print/DocumentTemplate';

/** A payment reminder letter to one customer listing what is due, printed or saved as PDF. Printing records it. */
export function ReminderLetterPage() {
  const { customerId = '' } = useParams<{ customerId: string }>();
  const navigate = useNavigate();
  const location = useLocation();
  const toast = useToast();
  const user = useAuthStore((s) => s.user);
  const { data } = useDueReminders();
  const { data: company } = usePrintCompany();
  const { data: settings } = useAccountsSettings();
  const record = useRecordReminder();
  const customer = data?.customers.find((c) => c.customerId === customerId);
  const companyName = company?.name ?? user?.companyName ?? '';

  useEffect(() => {
    if (customer) document.title = `Payment reminder ${customer.name} - ${companyName || 'Print'}`;
  }, [customer, companyName]);

  if (!data) return <p className="p-10 text-sm text-surface-500">Loading…</p>;
  if (!customer) return <p className="p-10 text-sm text-surface-500">This customer has nothing due.</p>;
  const accent = settings?.printAccent || DEFAULT_ACCENT;
  const address = [company?.address, company?.city, company?.country].filter(Boolean).join(', ');

  async function print() {
    window.print();
    try {
      await record.mutateAsync({ customerId, channel: 'PRINT' });
    } catch (err) {
      toast.error('Printed, but the reminder was not recorded', err instanceof Error ? err.message : '');
    }
  }

  return (
    <div className="min-h-screen bg-surface-100 py-8 print:min-h-0 print:bg-white print:py-0">
      <style>{'@page { size: A4; margin: 18mm; }'}</style>
      <div className="mx-auto mb-4 flex max-w-[210mm] justify-between print:hidden">
        <button onClick={() => (location.key === 'default' ? navigate(`${ACC}/reminders`) : navigate(-1))}
          className="inline-flex items-center gap-2 rounded-lg border border-surface-300 bg-white px-4 py-2 text-sm font-medium text-surface-700 hover:bg-surface-50">
          <ArrowLeft className="h-4 w-4" /> Back
        </button>
        <button onClick={print} className="inline-flex items-center gap-2 rounded-lg bg-brand-600 px-4 py-2 text-sm font-medium text-white hover:bg-brand-700">
          <Printer className="h-4 w-4" /> Print / Save as PDF
        </button>
      </div>
      <article className="mx-auto max-w-[210mm] bg-white p-12 text-sm leading-relaxed text-surface-900 shadow-sm print:max-w-none print:p-0 print:shadow-none">
        <header className="flex items-start justify-between border-b-2 pb-4" style={{ borderColor: accent }}>
          <div className="flex items-center gap-4">
            {settings?.printLogo && <img src={settings.printLogo} alt="" className="h-14 w-auto object-contain" />}
            <div>
              <h1 className="text-lg font-bold" style={{ color: accent }}>{companyName}</h1>
              {address && <p className="text-xs text-surface-500">{address}</p>}
              {(company?.phone || company?.email) && <p className="text-xs text-surface-500">{[company?.phone, company?.email].filter(Boolean).join(' · ')}</p>}
            </div>
          </div>
          <p className="text-xs text-surface-500">{formatDate(todayISO())}</p>
        </header>

        <p className="mt-8 font-semibold">{customer.name}</p>
        {customer.contactPerson && <p>Attn: {customer.contactPerson}</p>}

        <h2 className="mt-6 text-base font-semibold" style={{ color: accent }}>Payment reminder</h2>
        <p className="mt-3">Dear {customer.contactPerson || 'Sir / Madam'},</p>
        <p className="mt-3">
          According to our records, the following invoice(s) remain unpaid. We would be grateful if you could arrange
          payment of <strong>{formatKwd(customer.totalDue, { code: true })}</strong> at your earliest convenience.
        </p>

        <table className="mt-5 w-full border-collapse text-xs">
          <thead>
            <tr className="text-left text-white" style={{ backgroundColor: accent }}>
              <th className="px-3 py-2">Invoice</th><th className="px-3 py-2">Date</th><th className="px-3 py-2">Due date</th>
              <th className="px-3 py-2 text-right">Days overdue</th><th className="px-3 py-2 text-right">Amount due (KWD)</th>
            </tr>
          </thead>
          <tbody>
            {customer.invoices.map((i) => (
              <tr key={i.id} className="border-b border-surface-100">
                <td className="px-3 py-1.5">{i.number}</td>
                <td className="px-3 py-1.5">{formatDate(i.docDate)}</td>
                <td className="px-3 py-1.5">{formatDate(i.dueDate)}</td>
                <td className="px-3 py-1.5 text-right">{i.daysOverdue > 0 ? i.daysOverdue : '-'}</td>
                <td className="px-3 py-1.5 text-right tabular-nums">{formatKwd(i.balance)}</td>
              </tr>
            ))}
            <tr className="font-semibold">
              <td className="px-3 py-2" colSpan={4}>Total due</td>
              <td className="px-3 py-2 text-right tabular-nums">{formatKwd(customer.totalDue)}</td>
            </tr>
          </tbody>
        </table>

        <p className="mt-5">If you have already made this payment, please accept our thanks and disregard this letter.</p>
        {settings?.printFooter && <p className="mt-3 whitespace-pre-line text-xs text-surface-600">{settings.printFooter}</p>}
        <p className="mt-8">Yours faithfully,</p>
        <p className="mt-12 w-56 border-t border-surface-300 pt-2 text-xs text-surface-500">For {companyName}</p>
      </article>
    </div>
  );
}
