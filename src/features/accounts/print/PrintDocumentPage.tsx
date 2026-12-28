import { useEffect } from 'react';
import { useLocation, useNavigate, useParams } from 'react-router-dom';
import { ArrowLeft, Printer } from 'lucide-react';
import { differenceInCalendarDays, parseISO } from 'date-fns';
import { useAuthStore } from '@/store/authStore';
import { formatKwd, formatMoney, formatQty, sumFils } from '@/lib/money';
import type { FxFields } from '@/types/accounts';
import { kwdInWords } from '@/lib/amountInWords';
import { formatDate } from '@/utils/date';
import {
  useAccountsSettings,
  useBill,
  useBills,
  useChart,
  useCreditNote,
  useCustomers,
  useDeliveryNote,
  useInvoice,
  useJobs,
  useMaterialIssue,
  usePrintCompany,
  usePurchaseOrder,
  usePurchaseReturn,
  useQuotation,
  useReceipt,
  useVendorPayment,
  useVendors,
} from '../hooks/useAccounts';
import { QUOTATION_CLOSING } from '../sales/quotationText';
import { printBank } from './bank';
import { ACC } from '../components/shared';
import { isForeign } from '../components/fx';
import { DocumentTemplate, type PrintDoc, type PrintEntry } from './DocumentTemplate';
import type { PrintKind } from './sampleDocs';

/** Browser print layout (A4), the same corporate template for every document, branded from the accounts settings. */
export function PrintDocumentPage() {
  const { kind, id = '' } = useParams<{ kind: PrintKind; id: string }>();
  const navigate = useNavigate();
  const location = useLocation();
  const { user } = useAuthStore();
  const { data: company } = usePrintCompany();
  const { data: settings } = useAccountsSettings();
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
  const mi = useMaterialIssue(kind === 'material-issue' ? id : '');
  const { data: jobs = [] } = useJobs();
  const { data: vendors = [] } = useVendors();
  const { data: bills = [] } = useBills(kind === 'vendor-payment' && vp.data ? { vendorId: vp.data.vendorId } : undefined);

  const customer = (cid: string) => customers.find((c) => c.party.id === cid)?.party;
  const vendor = (vid: string) => vendors.find((v) => v.party.id === vid)?.party;
  const toCustomer = (cid: string) => ({ partyName: customer(cid)?.name ?? '', partyAddress: customer(cid)?.address });
  const toVendor = (vid: string) => ({ partyLabel: 'Vendor', partyName: vendor(vid)?.name ?? '', partyAddress: vendor(vid)?.address });
  const kwd = (fils: number) => formatKwd(fils);
  // A foreign-currency document prints in its own currency (`cur`); KWD documents print exactly as before.
  const curOf = (d: FxFields) => (isForeign(d) ? d.currencyCode : undefined);
  const money = (fils: number, cur?: string) => (cur ? formatMoney(fils, cur) : kwd(fils));
  const plain = (fils: number, cur?: string) => (cur ? formatMoney(fils, '').trim() : formatKwd(fils, { code: false }));
  const words = (fils: number, cur?: string) => (cur ? undefined : kwdInWords(fils));
  const totalOf = (d: FxFields & { total: number }) => (isForeign(d) ? d.fxTotal ?? 0 : d.total);
  const bookedRow = (d: FxFields & { total: number }): Array<[string, string]> =>
    isForeign(d) ? [[`In KWD at ${d.exchangeRate}`, kwd(d.total)]] : [];
  const docLines = (lines: Array<{ itemCode?: string; nameEn: string; nameAr?: string; qty: number; uom: string; rate?: number; amount?: number; fxRate?: number; fxAmount?: number }>, prices: boolean, cur?: string) =>
    lines.map((l) => {
      const rate = cur ? l.fxRate ?? l.rate : l.rate;
      const amount = cur ? l.fxAmount ?? l.amount : l.amount;
      return {
        code: l.itemCode ?? '', nameEn: l.nameEn, nameAr: l.nameAr, qty: formatQty(l.qty), uom: l.uom,
        rate: prices && rate !== undefined ? plain(rate, cur) : undefined,
        amount: prices && amount !== undefined ? plain(amount, cur) : undefined,
      };
    });
  const companyName = company?.name ?? user?.companyName ?? '';
  // On invoices and quotations so the customer knows where to pay.
  const bank = printBank(chart, settings?.printBankAccountId, companyName);
  // A foreign receipt or payment lists what it settled in its own currency (`cur`).
  const entry = (a: { documentNumber: string; narration?: string; amount: number; fxAmount?: number }, particulars = `Against ${a.documentNumber}`, cur?: string): PrintEntry =>
    ({ particulars, narration: a.narration, amount: cur ? money(a.fxAmount ?? 0, cur).replace(` ${cur}`, '') : formatKwd(a.amount, { code: false }) });
  // What a foreign receipt or payment holds as an advance, in its currency.
  const fxAdvance = (d: FxFields & { allocations: Array<{ fxAmount?: number }> }) => (d.fxTotal ?? 0) - sumFils(d.allocations.map((a) => a.fxAmount ?? 0));
  const discountRows = (total: number, discount: number, cur?: string): Array<[string, string]> =>
    [['Total amount', money(total + discount, cur)], ['Discount / round-off', discount ? `-${money(discount, cur)}` : money(0, cur)]];

  let doc: PrintDoc | null = null;
  if (kind === 'quotation' && q.data) {
    const d = q.data;
    const cur = curOf(d);
    const discount = cur ? d.fxDiscount ?? 0 : d.discount;
    const days = differenceInCalendarDays(parseISO(d.validUntil), parseISO(d.date));
    doc = {
      ...toCustomer(d.customerId), title: 'Commercial Quotation', number: d.number, date: d.date, dueLabel: 'Valid until', due: d.validUntil,
      partyLabel: 'To M/s.', partyExtra: [['Attention', d.attention ?? ''], ['Tel / Email', d.contact ?? '']],
      details: [['RFQ reference', d.reference ?? ''], ['RFQ date', d.rfqDate ? formatDate(d.rfqDate) : ''], ['Quote by', d.quoteBy ?? '']],
      subject: d.docTitle, lines: docLines(d.lines, true, cur), minRows: 5, showPrices: true, currency: cur,
      subtotals: discountRows(totalOf(d), discount, cur), totalLabel: 'Net amount', total: money(totalOf(d), cur), amountInWords: words(totalOf(d), cur),
      totals: cur ? bookedRow(d) : undefined,
      terms: [
        ['Delivery lead time', d.deliveryLeadTime ?? ''],
        ['Validity', `${days} day${days === 1 ? '' : 's'} from the quotation date (until ${formatDate(d.validUntil)})`],
        ['Payment terms', d.paymentTerms ?? ''],
      ],
      generalNote: d.generalNote, notes: d.notes, bank,
      closing: `${QUOTATION_CLOSING}${d.quoteBy ? ` ${d.quoteBy}` : ''}${d.quoteBy && company?.phone ? ` on ${company.phone}` : ''}.`, signOff: true,
      signatures: ['Authorised signature', 'Customer acceptance (name, signature, date)'],
    };
  } else if (kind === 'invoice' && inv.data) {
    const d = inv.data;
    const cur = curOf(d);
    const discount = cur ? d.fxDiscount ?? 0 : d.discount;
    const paid = cur ? d.fxPaid ?? 0 : d.paid;
    doc = { ...toCustomer(d.customerId), title: d.proforma ? 'Proforma Invoice' : 'Invoice', number: d.proforma ? d.proformaNumber ?? '' : d.number, date: d.date, dueLabel: 'Due date', due: d.dueDate, reference: d.reference,
      partyExtra: [['Attention', d.attention ?? ''], ['Tel / Email', d.contact ?? '']],
      details: [['RFQ reference', d.rfqReference ?? ''], ['RFQ date', d.rfqDate ? formatDate(d.rfqDate) : ''], ['Quote by', d.quoteBy ?? '']],
      subject: d.docTitle,
      lines: docLines(d.lines, true, cur), showPrices: true, currency: cur, total: money(totalOf(d), cur), amountInWords: words(totalOf(d), cur),
      subtotals: discount ? discountRows(totalOf(d), discount, cur) : undefined, totalLabel: discount ? 'Net amount' : 'Total',
      totals: paid || cur ? [...(paid ? [['Paid / credited', money(paid, cur)], ['Balance due', money(totalOf(d) - paid, cur)]] as Array<[string, string]> : []), ...bookedRow(d)] : undefined,
      notes: d.notes, bank, signatures: ['Authorised signature', 'Customer signature'], cancelled: d.status === 'CANCELLED' };
  } else if (kind === 'credit-note' && cn.data) {
    const d = cn.data;
    const cur = curOf(d);
    doc = { ...toCustomer(d.customerId), title: 'Credit Note', number: d.number, date: d.date, reference: d.reference,
      lines: docLines(d.lines, true, cur), showPrices: true, currency: cur, total: money(totalOf(d), cur), amountInWords: words(totalOf(d), cur),
      totals: cur ? bookedRow(d) : undefined,
      notes: d.notes, signatures: ['Authorised signature', 'Customer signature'], cancelled: d.status === 'CANCELLED' };
  } else if (kind === 'delivery-note' && dn.data) {
    const d = dn.data;
    doc = { title: 'Delivery Note', number: d.number, date: d.date, partyLabel: 'Deliver to', partyName: customer(d.customerId)?.name ?? '',
      partyAddress: d.deliveryAddress ?? customer(d.customerId)?.address, lines: docLines(d.lines, false), showPrices: false, notes: d.notes,
      signatures: ['Delivered by', 'Received by (name, signature, date)'] };
  } else if (kind === 'receipt' && rc.data) {
    const d = rc.data;
    const account = chart.find((a) => a.id === d.accountId);
    const allocated = sumFils(d.allocations.map((a) => a.amount));
    doc = { ...toCustomer(d.customerId), title: d.method === 'CASH' ? 'Cash Receipt' : 'Bank Receipt', number: d.number, date: d.date, reference: d.reference,
      partyLabel: 'Received from', showPrices: true, totalLabel: 'Amount received',
      total: isForeign(d) ? money(d.fxTotal ?? 0, d.currencyCode) : kwd(d.amount), amountInWords: isForeign(d) ? undefined : kwdInWords(d.amount),
      totals: isForeign(d) ? [[`In KWD at ${d.exchangeRate}`, kwd(d.amount + (d.fxGain ?? 0))]] : undefined,
      partyExtra: [['Received into', account?.name ?? '']],
      currency: curOf(d),
      entries: isForeign(d)
        ? [...d.allocations.map((a) => entry(a, undefined, d.currencyCode)),
          ...(fxAdvance(d) > 0 ? [{ particulars: 'On account (advance)', amount: money(fxAdvance(d), d.currencyCode).replace(` ${d.currencyCode}`, '') }] : [])]
        : [...d.allocations.map((a) => entry(a)),
          ...(d.amount > allocated ? [{ particulars: 'On account (advance)', amount: formatKwd(d.amount - allocated, { code: false }) }] : [])],
      notes: d.notes, notesLabel: 'Narration', alwaysNotes: true, signatures: ['Received by', 'Customer signature'], cancelled: d.status === 'CANCELLED' };
  } else if (kind === 'purchase-order' && po.data) {
    const d = po.data;
    doc = { ...toVendor(d.vendorId), title: 'Purchase Order', number: d.number, date: d.date, dueLabel: 'Expected delivery', due: d.expectedDate, reference: d.reference,
      partyExtra: d.deliveryAddress ? [['Deliver to', d.deliveryAddress]] : undefined,
      lines: docLines(d.lines, true, curOf(d)), showPrices: true, currency: curOf(d), totalLabel: 'Order total',
      total: money(totalOf(d), curOf(d)), amountInWords: words(totalOf(d), curOf(d)),
      notes: d.notes, signatures: ['Authorised signature', 'Vendor acknowledgement'], cancelled: d.status === 'CANCELLED' };
  } else if (kind === 'bill' && bill.data) {
    const d = bill.data;
    const cur = curOf(d);
    const paid = cur ? d.fxPaid ?? 0 : d.paid;
    doc = { ...toVendor(d.vendorId), title: 'Purchase Bill', number: d.number || 'Draft', date: d.date, dueLabel: 'Due date', due: d.dueDate,
      reference: d.vendorRef ? `Vendor invoice ${d.vendorRef}` : d.reference,
      lines: [...docLines(d.lines, true, cur), ...(d.expenseLines ?? []).map((e) => ({ code: e.accountCode, nameEn: e.description, qty: '', uom: '', amount: plain(cur ? e.fxAmount ?? e.amount : e.amount, cur) }))],
      showPrices: true, currency: cur, total: money(totalOf(d), cur),
      totals: [
        ...(d.status === 'POSTED' && paid ? [['Paid / returned', money(paid, cur)], ['Balance to pay', money(totalOf(d) - paid, cur)]] as Array<[string, string]> : []),
        ...bookedRow(d),
      ],
      notes: d.notes, signatures: ['Prepared by', 'Approved by'], cancelled: d.status === 'CANCELLED' };
  } else if (kind === 'purchase-return' && pr.data) {
    const d = pr.data;
    doc = { ...toVendor(d.vendorId), title: 'Purchase Return', number: d.number, date: d.date, reference: d.reference,
      lines: docLines(d.lines, true, curOf(d)), showPrices: true, currency: curOf(d), totalLabel: 'Total returned', total: money(totalOf(d), curOf(d)),
      totals: curOf(d) ? bookedRow(d) : undefined,
      signatures: ['Returned by (name, signature, date)', 'Received by vendor (name, signature, date)'], notes: d.notes, cancelled: d.status === 'CANCELLED' };
  } else if (kind === 'vendor-payment' && vp.data) {
    const d = vp.data;
    const account = chart.find((a) => a.id === d.accountId);
    const allocated = sumFils(d.allocations.map((a) => a.amount));
    const vendorRef = (docId: string) => bills.find((b) => b.id === docId)?.vendorRef;
    doc = { ...toVendor(d.vendorId), title: 'Payment Voucher', number: d.number, date: d.date, reference: d.reference, partyLabel: 'Paid to',
      partyExtra: [['Paid by', d.method === 'CASH' ? 'Cash' : 'Bank (cheque / transfer)'], ['Paid from', account?.name ?? '']],
      showPrices: true, totalLabel: 'Amount paid',
      total: isForeign(d) ? money(d.fxTotal ?? 0, d.currencyCode) : kwd(d.amount), amountInWords: isForeign(d) ? undefined : kwdInWords(d.amount),
      totals: isForeign(d) ? [[`In KWD at ${d.exchangeRate}`, kwd(d.amount - (d.fxGain ?? 0))]] : undefined,
      currency: curOf(d),
      entries: [...d.allocations.map((a) => entry(a, `Against ${a.documentNumber}${vendorRef(a.documentId) ? ` (vendor invoice ${vendorRef(a.documentId)})` : ''}`, curOf(d))),
        ...(isForeign(d)
          ? (fxAdvance(d) > 0 ? [{ particulars: 'Advance to vendor', amount: money(fxAdvance(d), d.currencyCode).replace(` ${d.currencyCode}`, '') }] : [])
          : (d.amount > allocated ? [{ particulars: 'Advance to vendor', amount: formatKwd(d.amount - allocated, { code: false }) }] : []))],
      signatures: ['Prepared by', 'Received by (vendor)'], notes: d.notes, notesLabel: 'Narration', alwaysNotes: true, cancelled: d.status === 'CANCELLED' };
  } else if (kind === 'material-issue' && mi.data) {
    const d = mi.data;
    const job = jobs.find((j) => j.id === d.jobId);
    doc = { title: 'Material Issue Note', number: d.number, date: d.date, partyLabel: 'Issued to job',
      partyName: job ? `${job.code} · ${job.name}` : '', partyAddress: job?.customerId ? customer(job.customerId)?.name : undefined,
      partyExtra: d.issuedTo ? [['Taken by', d.issuedTo]] : undefined,
      lines: docLines(d.lines, false), showPrices: false, signatures: ['Issued by (store)', 'Received by (name, signature, date)'],
      notes: d.notes, cancelled: d.status === 'CANCELLED' };
  }

  useEffect(() => {
    if (doc) document.title = `${doc.number} - ${companyName || 'Print'}`;
  }, [doc, companyName]);

  if (!doc) return <p className="p-10 text-sm text-surface-500">Loading…</p>;

  // print:min-h-0: Safari measures the screen height against the window when printing, which spilled a blank second page.
  return (
    <div className="min-h-screen bg-surface-100 py-8 print:min-h-0 print:bg-white print:py-0">
      {/* No page margins: the template cuts its own A4 pages, each with its own margins, bars and footer, so Chrome
          and Safari print the same pages and Chrome adds no page address or date. */}
      <style>{'@page { size: A4; margin: 0; }'}</style>
      <div className="mx-auto mb-4 flex max-w-[210mm] justify-between print:hidden">
        {/* Opened in the same tab (Safari blocks new tabs when pop-ups are blocked); a link straight here has no page to go back to. */}
        <button onClick={() => (location.key === 'default' ? navigate(ACC) : navigate(-1))}
          className="inline-flex items-center gap-2 rounded-lg border border-surface-300 bg-white px-4 py-2 text-sm font-medium text-surface-700 hover:bg-surface-50">
          <ArrowLeft className="h-4 w-4" /> Back
        </button>
        <button onClick={() => window.print()} className="inline-flex items-center gap-2 rounded-lg bg-brand-600 px-4 py-2 text-sm font-medium text-white hover:bg-brand-700">
          <Printer className="h-4 w-4" /> Print / Save as PDF
        </button>
      </div>
      <DocumentTemplate doc={doc} branding={settings}
        company={{ name: companyName, address: [company?.address, company?.city, company?.state, company?.country].filter(Boolean).join(', '),
          phone: company?.phone, email: company?.email, registrationNumber: company?.registrationNumber }} />
    </div>
  );
}
