import { useEffect } from 'react';
import { useLocation, useNavigate, useParams } from 'react-router-dom';
import { ArrowLeft, Printer } from 'lucide-react';
import { useAuthStore } from '@/store/authStore';
import { formatKwd } from '@/lib/money';
import { kwdInWords } from '@/lib/amountInWords';
import { formatDate } from '@/utils/date';
import type { PayrollLine, PayrollRun } from '@/types/accounts';
import { useAccountsSettings, usePrintCompany } from '../hooks/useAccounts';
import { usePayrollRun } from '../hooks/usePayroll';
import { ACC } from '../components/shared';
import { DEFAULT_ACCENT } from '../print/DocumentTemplate';
import { periodLabel } from './period';

const hours = (minutes: number) => `${(minutes / 60).toFixed(1)} h`;

/** Every employee's payslip for a run, one A4 page each, printed or saved as PDF from the browser. */
export function PayslipsPage() {
  const { id = '' } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const location = useLocation();
  const user = useAuthStore((s) => s.user);
  const { data } = usePayrollRun(id);
  const { data: company } = usePrintCompany();
  const { data: settings } = useAccountsSettings();
  const companyName = company?.name ?? user?.companyName ?? '';

  useEffect(() => {
    if (data) document.title = `Payslips ${periodLabel(data.run.periodStart)} - ${companyName || 'Print'}`;
  }, [data, companyName]);

  if (!data) return <p className="p-10 text-sm text-surface-500">Loading…</p>;
  const address = [company?.address, company?.city, company?.country].filter(Boolean).join(', ');
  const accent = settings?.printAccent || DEFAULT_ACCENT;

  return (
    <div className="min-h-screen bg-surface-100 py-8 print:min-h-0 print:bg-white print:py-0">
      <style>{'@page { size: A4; margin: 12mm; }'}</style>
      <div className="mx-auto mb-4 flex max-w-[210mm] justify-between print:hidden">
        <button onClick={() => (location.key === 'default' ? navigate(`${ACC}/payroll/runs/${id}`) : navigate(-1))}
          className="inline-flex items-center gap-2 rounded-lg border border-surface-300 bg-white px-4 py-2 text-sm font-medium text-surface-700 hover:bg-surface-50">
          <ArrowLeft className="h-4 w-4" /> Back
        </button>
        <button onClick={() => window.print()} className="inline-flex items-center gap-2 rounded-lg bg-brand-600 px-4 py-2 text-sm font-medium text-white hover:bg-brand-700">
          <Printer className="h-4 w-4" /> Print / Save as PDF
        </button>
      </div>
      {data.lines.map((line) => (
        <Payslip key={line.id} run={data.run} line={line} companyName={companyName} address={address} logo={settings?.printLogo} accent={accent} />
      ))}
    </div>
  );
}

function Payslip({ run, line, companyName, address, logo, accent }: { run: PayrollRun; line: PayrollLine; companyName: string; address: string; logo?: string; accent: string }) {
  const fixed = line.basicSalary + line.housingAllowance + line.transportAllowance + line.otherAllowance;
  const earnings: [string, number][] = [
    ['Basic salary', line.basicSalary],
    ['Housing allowance', line.housingAllowance],
    ['Transport allowance', line.transportAllowance],
    ['Other allowances', line.otherAllowance],
    [`Overtime (${hours(line.otMinutes + line.restDayMinutes + line.holidayMinutes)})`, line.overtimePay],
    ['Bonus', line.bonus],
  ];
  const deductions: [string, number][] = [
    [`Unpaid days (${line.unpaidDays})`, line.absenceDeduction],
    [`Late / early leaving (${hours(line.lateMinutes)})`, line.lateDeduction],
    ['PIFSS (employee share)', line.pifssEmployee],
    ['Advance recovered', line.advanceRecovery],
    ['Other deductions', line.otherDeduction],
  ];
  const shownEarnings = earnings.filter(([, v]) => v !== 0);
  const shownDeductions = deductions.filter(([, v]) => v !== 0);
  const totalEarnings = fixed + line.overtimePay + line.bonus;
  const totalDeductions = shownDeductions.reduce((s, [, v]) => s + v, 0);
  const rows = Math.max(shownEarnings.length, shownDeductions.length);

  return (
    <article className="mx-auto mb-8 max-w-[210mm] bg-white p-10 text-sm text-surface-900 shadow-sm print:mb-0 print:max-w-none print:p-0 print:shadow-none [break-after:page] last:[break-after:auto]">
      <header className="flex items-start justify-between border-b-2 pb-4" style={{ borderColor: accent }}>
        <div className="flex items-center gap-4">
          {logo && <img src={logo} alt="" className="h-14 w-auto object-contain" />}
          <div>
            <h1 className="text-lg font-bold" style={{ color: accent }}>{companyName}</h1>
            {address && <p className="text-xs text-surface-500">{address}</p>}
          </div>
        </div>
        <div className="text-right">
          <p className="text-base font-semibold uppercase tracking-wide" style={{ color: accent }}>Payslip</p>
          <p className="text-xs text-surface-500">{periodLabel(run.periodStart)}{run.number ? ` · ${run.number}` : ''}</p>
        </div>
      </header>

      <section className="mt-5 grid grid-cols-2 gap-x-8 gap-y-1.5 text-xs">
        <Info label="Employee" value={line.employeeName} />
        <Info label="Employee code" value={line.employeeCode} />
        <Info label="Designation" value={line.designation} />
        <Info label="Department" value={line.department} />
        <Info label="Civil ID" value={line.civilId} />
        <Info label="Service start" value={formatDate(line.serviceStartDate)} />
        <Info label="Paid by" value={line.paymentMethod === 'BANK' ? [line.bankName, line.iban].filter(Boolean).join(' · ') || 'Bank' : 'Cash'} />
        <Info label="Days in month" value={`${line.daysInMonth} (${line.unpaidDays} unpaid)`} />
      </section>

      <table className="mt-6 w-full border-collapse text-xs">
        <thead>
          <tr className="text-left text-white" style={{ backgroundColor: accent }}>
            <th className="px-3 py-2">Earnings</th><th className="px-3 py-2 text-right">KWD</th>
            <th className="px-3 py-2">Deductions</th><th className="px-3 py-2 text-right">KWD</th>
          </tr>
        </thead>
        <tbody>
          {Array.from({ length: rows }, (_, i) => (
            <tr key={i} className="border-b border-surface-100">
              <td className="px-3 py-1.5">{shownEarnings[i]?.[0]}</td>
              <td className="px-3 py-1.5 text-right tabular-nums">{shownEarnings[i] ? formatKwd(shownEarnings[i][1]) : ''}</td>
              <td className="px-3 py-1.5">{shownDeductions[i]?.[0]}</td>
              <td className="px-3 py-1.5 text-right tabular-nums">{shownDeductions[i] ? formatKwd(shownDeductions[i][1]) : ''}</td>
            </tr>
          ))}
          <tr className="font-semibold">
            <td className="px-3 py-2">Total earnings</td><td className="px-3 py-2 text-right tabular-nums">{formatKwd(totalEarnings)}</td>
            <td className="px-3 py-2">Total deductions</td><td className="px-3 py-2 text-right tabular-nums">{formatKwd(totalDeductions)}</td>
          </tr>
        </tbody>
      </table>

      <div className="mt-5 flex items-center justify-between rounded-md border-2 px-4 py-3" style={{ borderColor: accent }}>
        <div>
          <p className="text-xs uppercase tracking-wide text-surface-500">Net pay</p>
          <p className="text-xs text-surface-600">{kwdInWords(line.netPay)}</p>
        </div>
        <p className="text-xl font-bold tabular-nums" style={{ color: accent }}>{formatKwd(line.netPay, { code: true })}</p>
      </div>

      {(line.pifssEmployer > 0 || line.indemnityEligible) && (
        <p className="mt-4 text-[11px] text-surface-500">
          {line.pifssEmployer > 0 && <>Employer PIFSS paid on your behalf: {formatKwd(line.pifssEmployer, { code: true })}. </>}
          {line.indemnityEligible && <>End-of-service indemnity earned to {formatDate(run.postingDate)}: {formatKwd(line.indemnityBalance, { code: true })}.</>}
        </p>
      )}
      {line.note && <p className="mt-2 text-xs"><span className="font-medium">Note:</span> {line.note}</p>}

      <footer className="mt-16 grid grid-cols-2 gap-16 text-xs text-surface-500">
        <p className="border-t border-surface-300 pt-2">Authorised signature</p>
        <p className="border-t border-surface-300 pt-2">Employee signature</p>
      </footer>
    </article>
  );
}

function Info({ label, value }: { label: string; value?: string }) {
  return (
    <p className="flex gap-2"><span className="w-28 flex-shrink-0 text-surface-500">{label}</span><span className="font-medium">{value || '-'}</span></p>
  );
}
