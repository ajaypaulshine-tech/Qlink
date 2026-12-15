import { useEffect } from 'react';
import { useParams } from 'react-router-dom';
import { Printer } from 'lucide-react';
import { useAuthStore } from '@/store/authStore';
import { useCompany } from '@/features/companies/hooks/useCompanies';
import { formatKwd, formatQty, sumFils } from '@/lib/money';
import { formatDate } from '@/utils/date';
import {
  useBill,
  useBills,
  useChart,
  useCreditNote,
  useCustomers,
  useDeliveryNote,
  useInvoice,
  usePurchaseOrder,
  usePurchaseReturn,
  useQuotation,
  useReceipt,
  useVendorPayment,
  useVendors,
} from '../hooks/useAccounts';
import { CommercialQuotationPrint } from './CommercialQuotationPrint';

type Kind =
  | 'quotation' | 'invoice' | 'credit-note' | 'delivery-note' | 'receipt'
  | 'purchase-order' | 'bill' | 'purchase-return' | 'vendor-payment';


/** Exactly what a customer may see. Built field by field so no cost or margin can reach a printout (BR-SAL-05). */
interface PrintDoc {
  title: string;
  number: string;
  date: string;
  dueLabel?: string;
  due?: string;
  reference?: string;
  customerName: string;
  customerAddress?: string;
  /** Heading over the party block; defaults to "Bill to". */
  partyLabel?: string;
  /** Extra label/value rows under the party, e.g. where to deliver. */
  partyExtra?: Array<[string, string]>;
  /** Label of the total line; defaults to "Total". */
  totalLabel?: string;
  /** The two signature lines at the foot of the page. */
  signatures?: [string, string];
  lines?: Array<{ code: string; nameEn: string; nameAr: string; qty: string; uom: string; rate?: string; amount?: string }>;
  showPrices: boolean;
  total?: number;
  /** Rows above the total line, e.g. the lines total and a discount. */
  subtotals?: Array<[string, string]>;
  totals?: Array<[string, string]>;
  notes?: string;
  cancelled?: boolean;
}

/**
 * Browser print layout (A4) until the backend's PDF templates exist. English labels throughout;
 * only the Arabic item name cell is right-to-left (BRD §4).
 */
export function PrintDocumentPage() {
  const { kind, id = '' } = useParams<{ kind: Kind; id: string }>();
  const { user } = useAuthStore();
  const { data: company } = useCompany(user?.companyId ?? '');
  const { data: customers = [] } = useCustomers();
  const { data: chart = [] } = useChart();
  const q = useQuotation(kind === 'quotation' ? id : '');
  const inv = useInvoice(kind === 'invoice' ? id : '');
  const cn = useCreditNote(kind === 'credit-note' ? id : '');
  const dn = useDeliveryNote(kind === 'delivery-note' ? id : '');
  const rc = useReceipt(kind === 'receipt' ? id : '');
  const po = usePurchaseOrder(kind === 'purchase-order' ? id : '');
  const bill = useBill(kind === 'bill' ? id : '');
  const pr = usePurchaseReturn(kind === 'purchase-return' ? id : '');
  const vp = useVendorPayment(kind === 'vendor-payment' ? id : '');
  const { data: vendors = [] } = useVendors();
  const { data: bills = [] } = useBills(kind === 'vendor-payment' && vp.data ? { vendorId: vp.data.vendorId } : undefined);

  const customer = (cid: string) => customers.find((c) => c.party.id === cid)?.party;
  const vendor = (vid: string) => vendors.find((v) => v.party.id === vid)?.party;
  const vendorDoc = { partyLabel: 'Vendor', signatures: ['Authorised signature', 'Vendor acknowledgement'] as [string, string] };
  const docLines = (lines: Array<{ itemCode: string; nameEn: string; nameAr: string; qty: number; uom: string; rate?: number; amount?: number }>, prices: boolean) =>
    lines.map((l) => ({
      code: l.itemCode, nameEn: l.nameEn, nameAr: l.nameAr, qty: formatQty(l.qty), uom: l.uom,
      rate: prices && l.rate !== undefined ? formatKwd(l.rate, { code: false }) : undefined,
      amount: prices && l.amount !== undefined ? formatKwd(l.amount, { code: false }) : undefined,
    }));

  let doc: PrintDoc | null = null;
  if (kind === 'quotation' && q.data) {
    const d = q.data;
    doc = { title: 'Quotation', number: d.number, date: d.date, dueLabel: 'Valid until', due: d.validUntil, reference: d.reference, customerName: customer(d.customerId)?.name ?? '', customerAddress: customer(d.customerId)?.address, lines: docLines(d.lines, true), showPrices: true, total: d.total, notes: d.notes };
  } else if (kind === 'invoice' && inv.data) {
    const d = inv.data;
    doc = { title: 'Sales Invoice', number: d.number, date: d.date, dueLabel: 'Due date', due: d.dueDate, reference: d.reference, customerName: customer(d.customerId)?.name ?? '', customerAddress: customer(d.customerId)?.address, lines: docLines(d.lines, true), showPrices: true, total: d.total,
      subtotals: d.discount ? [['Total amount', formatKwd(d.total + d.discount)], ['Discount / round-off', `-${formatKwd(d.discount)}`]] : undefined,
      totalLabel: d.discount ? 'Net amount' : undefined,
      totals: d.paid ? [['Paid / credited', formatKwd(d.paid)], ['Balance due', formatKwd(d.total - d.paid)]] : undefined, notes: d.notes, cancelled: d.status === 'CANCELLED' };
  } else if (kind === 'credit-note' && cn.data) {
    const d = cn.data;
    doc = { title: 'Credit Note', number: d.number, date: d.date, reference: d.reference, customerName: customer(d.customerId)?.name ?? '', customerAddress: customer(d.customerId)?.address, lines: docLines(d.lines, true), showPrices: true, total: d.total, notes: d.notes, cancelled: d.status === 'CANCELLED' };
  } else if (kind === 'delivery-note' && dn.data) {
    const d = dn.data;
    doc = { title: 'Delivery Note', number: d.number, date: d.date, customerName: customer(d.customerId)?.name ?? '', customerAddress: d.deliveryAddress ?? customer(d.customerId)?.address, lines: docLines(d.lines, false), showPrices: false, notes: d.notes };
  } else if (kind === 'receipt' && rc.data) {
    const d = rc.data;
    const account = chart.find((a) => a.id === d.accountId);
    doc = { title: d.method === 'CASH' ? 'Cash Receipt' : 'Bank Receipt', number: d.number, date: d.date, reference: d.reference, customerName: customer(d.customerId)?.name ?? '', showPrices: true, total: d.amount,
      totals: [['Received into', account?.name ?? ''], ...d.allocations.map((a): [string, string] => [`Against ${a.documentNumber}`, formatKwd(a.amount)]),
        ...(d.amount > sumFils(d.allocations.map((a) => a.amount)) ? [['On account', formatKwd(d.amount - sumFils(d.allocations.map((a) => a.amount)))] as [string, string]] : [])],
      notes: d.notes, cancelled: d.status === 'CANCELLED' };
  }

  if (kind === 'purchase-order' && po.data) {
    const d = po.data;
    doc = { ...vendorDoc, title: 'Purchase Order', number: d.number, date: d.date, dueLabel: 'Expected delivery', due: d.expectedDate, reference: d.reference,
      customerName: vendor(d.vendorId)?.name ?? '', customerAddress: vendor(d.vendorId)?.address,
      partyExtra: d.deliveryAddress ? [['Deliver to', d.deliveryAddress]] : undefined,
      lines: docLines(d.lines, true), showPrices: true, total: d.total, totalLabel: 'Order total', notes: d.notes, cancelled: d.status === 'CANCELLED' };
  } else if (kind === 'bill' && bill.data) {
    const d = bill.data;
    doc = { ...vendorDoc, title: 'Purchase Bill', number: d.number || 'Draft', date: d.date, dueLabel: 'Due date', due: d.dueDate, reference: d.vendorRef ? `Vendor invoice ${d.vendorRef}` : d.reference,
      customerName: vendor(d.vendorId)?.name ?? '', customerAddress: vendor(d.vendorId)?.address,
      lines: [...docLines(d.lines, true), ...(d.expenseLines ?? []).map((e) => ({ code: e.accountCode, nameEn: e.description, nameAr: '', qty: '', uom: '', rate: undefined, amount: formatKwd(e.amount, { code: false }) }))],
      showPrices: true, total: d.total, signatures: ['Prepared by', 'Approved by'],
      totals: d.status === 'POSTED' && d.paid ? [['Paid / returned', formatKwd(d.paid)], ['Balance to pay', formatKwd(d.balance)]] : undefined,
      notes: d.notes, cancelled: d.status === 'CANCELLED' };
  } else if (kind === 'purchase-return' && pr.data) {
    const d = pr.data;
    doc = { ...vendorDoc, title: 'Purchase Return', number: d.number, date: d.date, reference: d.reference,
      customerName: vendor(d.vendorId)?.name ?? '', customerAddress: vendor(d.vendorId)?.address,
      lines: docLines(d.lines, true), showPrices: true, total: d.total, totalLabel: 'Total returned',
      signatures: ['Returned by (name, signature, date)', 'Received by vendor (name, signature, date)'],
      notes: d.notes, cancelled: d.status === 'CANCELLED' };
  } else if (kind === 'vendor-payment' && vp.data) {
    const d = vp.data;
    const account = chart.find((a) => a.id === d.accountId);
    const allocated = sumFils(d.allocations.map((a) => a.amount));
    const vendorRef = (docId: string) => bills.find((b) => b.id === docId)?.vendorRef;
    doc = { ...vendorDoc, title: 'Payment Voucher', number: d.number, date: d.date, reference: d.reference, partyLabel: 'Paid to',
      customerName: vendor(d.vendorId)?.name ?? '', customerAddress: vendor(d.vendorId)?.address,
      partyExtra: [['Paid by', d.method === 'CASH' ? 'Cash' : 'Bank (cheque / transfer)'], ['Paid from', account?.name ?? '']],
      showPrices: true, total: d.amount, totalLabel: 'Amount paid',
      totals: [...d.allocations.map((a): [string, string] => [`Against ${a.documentNumber}${vendorRef(a.documentId) ? ` (${vendorRef(a.documentId)})` : ''}`, formatKwd(a.amount)]),
        ...(d.amount > allocated ? [['Advance to vendor', formatKwd(d.amount - allocated)] as [string, string]] : [])],
      signatures: ['Prepared by', 'Received by (vendor)'], notes: d.notes, cancelled: d.status === 'CANCELLED' };
  }

  useEffect(() => {
    if (doc) document.title = `${doc.number} - ${company?.name ?? 'Print'}`;
  }, [doc, company]);

  if (!doc) return <p className="p-10 text-sm text-surface-500">Loading…</p>;

  const printBar = (
    <div className="mx-auto mb-4 flex max-w-[210mm] justify-end print:hidden">
      <button onClick={() => window.print()} className="inline-flex items-center gap-2 rounded-lg bg-brand-600 px-4 py-2 text-sm font-medium text-white hover:bg-brand-700">
        <Printer className="h-4 w-4" /> Print / Save as PDF
      </button>
    </div>
  );

  if (kind === 'quotation' && q.data) {
    const party = customer(q.data.customerId);
    return (
      <div className="min-h-screen bg-surface-100 py-8 print:bg-white print:py-0">
        {printBar}
        <CommercialQuotationPrint quotation={q.data} company={company} companyName={user?.companyName}
          customerName={party?.name ?? ''} customerAddress={party?.address} />
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-surface-100 py-8 print:bg-white print:py-0">
      {printBar}
      {/* Paper stays white with dark text in both themes. */}
      <article className="relative mx-auto min-h-[297mm] max-w-[210mm] bg-white p-[14mm] text-[11pt] text-slate-900 shadow-lg print:shadow-none">
        {doc.cancelled && <div className="pointer-events-none absolute inset-0 flex items-center justify-center text-[64pt] font-black uppercase text-red-500/15 -rotate-12">Cancelled</div>}
        <header className="flex items-start justify-between border-b-2 border-slate-800 pb-4">
          <div>
            <h1 className="text-xl font-bold">{company?.name ?? user?.companyName}</h1>
            <p className="text-xs text-slate-600">{[company?.address, company?.city, company?.country].filter(Boolean).join(', ')}</p>
            <p className="text-xs text-slate-600">{company?.phone}{company?.email ? ` · ${company.email}` : ''}</p>
            {company?.registrationNumber && <p className="text-xs text-slate-600">CR: {company.registrationNumber}</p>}
          </div>
          <div className="text-right">
            <p className="text-lg font-bold uppercase tracking-wide">{doc.title}</p>
            <p className="font-mono text-sm">{doc.number}</p>
          </div>
        </header>

        <section className="mt-4 grid grid-cols-2 gap-6 text-sm">
          <div>
            <p className="text-[9pt] font-semibold uppercase text-slate-500">{doc.partyLabel ?? (kind === 'delivery-note' ? 'Deliver to' : 'Bill to')}</p>
            <p className="font-semibold">{doc.customerName}</p>
            {doc.customerAddress && <p className="text-slate-600">{doc.customerAddress}</p>}
            {doc.partyExtra?.map(([k, v]) => (
              <p key={k} className="mt-1.5 text-slate-600"><span className="text-[9pt] font-semibold uppercase text-slate-500">{k}: </span>{v}</p>
            ))}
          </div>
          <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 justify-self-end text-right">
            <dt className="text-slate-500">Date</dt><dd>{formatDate(doc.date)}</dd>
            {doc.due && <><dt className="text-slate-500">{doc.dueLabel}</dt><dd>{formatDate(doc.due)}</dd></>}
            {doc.reference && <><dt className="text-slate-500">Reference</dt><dd>{doc.reference}</dd></>}
          </dl>
        </section>

        {doc.lines && (
          <table className="mt-6 w-full border-collapse text-sm">
            <thead>
              <tr className="border-y border-slate-800 text-left text-[9pt] uppercase">
                <th className="py-2 pr-2">#</th>
                <th className="py-2 pr-2">Code</th>
                <th className="py-2 pr-2">Description</th>
                <th className="py-2 pr-2 text-right" dir="rtl" lang="ar">الوصف</th>
                <th className="py-2 pr-2 text-right">Qty</th>
                {doc.showPrices && <th className="py-2 pr-2 text-right">Rate (KWD)</th>}
                {doc.showPrices && <th className="py-2 text-right">Amount (KWD)</th>}
              </tr>
            </thead>
            <tbody>
              {doc.lines.map((l, i) => (
                <tr key={i} className="border-b border-slate-200 align-top">
                  <td className="py-2 pr-2 text-slate-500">{i + 1}</td>
                  <td className="py-2 pr-2 font-mono text-[9pt] whitespace-nowrap">{l.code}</td>
                  <td className="py-2 pr-2">{l.nameEn}</td>
                  <td className="py-2 pr-2 text-right font-arabic" dir="rtl" lang="ar">{l.nameAr}</td>
                  <td className="py-2 pr-2 text-right tabular-nums whitespace-nowrap">{l.qty} {l.uom}</td>
                  {doc!.showPrices && <td className="py-2 pr-2 text-right tabular-nums">{l.rate}</td>}
                  {doc!.showPrices && <td className="py-2 text-right tabular-nums">{l.amount}</td>}
                </tr>
              ))}
            </tbody>
          </table>
        )}

        {doc.showPrices && doc.total !== undefined && (
          <section className="mt-4 ml-auto w-80 text-sm">
            {doc.subtotals?.map(([k, v]) => <div key={k} className="flex justify-between gap-4 py-0.5 text-slate-600"><span>{k}</span><span className="whitespace-nowrap tabular-nums">{v}</span></div>)}
            <div className="flex justify-between border-t-2 border-slate-800 py-2 font-bold"><span>{doc.totalLabel ?? (kind === 'receipt' ? 'Amount received' : 'Total')}</span><span className="tabular-nums">{formatKwd(doc.total)}</span></div>
            {doc.totals?.map(([k, v]) => <div key={k} className="flex justify-between gap-4 py-0.5 text-slate-600"><span>{k}</span><span className="whitespace-nowrap tabular-nums">{v}</span></div>)}
          </section>
        )}

        {doc.notes && <section className="mt-6 text-sm"><p className="text-[9pt] font-semibold uppercase text-slate-500">Notes</p><p className="whitespace-pre-line">{doc.notes}</p></section>}

        <footer className="absolute bottom-[14mm] left-[14mm] right-[14mm] grid grid-cols-2 gap-10 text-xs text-slate-500">
          <div className="border-t border-slate-400 pt-1">{doc.signatures?.[0] ?? (kind === 'delivery-note' ? 'Received by (name, signature, date)' : 'Authorised signature')}</div>
          <div className="border-t border-slate-400 pt-1 text-right">{doc.signatures?.[1] ?? (kind === 'delivery-note' ? 'Delivered by' : 'Customer signature')}</div>
        </footer>
      </article>
    </div>
  );
}
