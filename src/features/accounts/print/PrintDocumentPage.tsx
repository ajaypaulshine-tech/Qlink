import { useEffect } from 'react';
import { useLocation, useNavigate, useParams } from 'react-router-dom';
import { ArrowLeft, Printer } from 'lucide-react';
import { differenceInCalendarDays, parseISO } from 'date-fns';
import { useAuthStore } from '@/store/authStore';
import { formatKwd, formatQty, sumFils } from '@/lib/money';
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
import { printsLikeWebKit } from '@/lib/browser';
import { ACC } from '../components/shared';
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
  const docLines = (lines: Array<{ itemCode?: string; nameEn: string; nameAr?: string; qty: number; uom: string; rate?: number; amount?: number }>, prices: boolean) =>
    lines.map((l) => ({
      code: l.itemCode ?? '', nameEn: l.nameEn, nameAr: l.nameAr, qty: formatQty(l.qty), uom: l.uom,
      rate: prices && l.rate !== undefined ? formatKwd(l.rate, { code: false }) : undefined,
      amount: prices && l.amount !== undefined ? formatKwd(l.amount, { code: false }) : undefined,
    }));
  const companyName = company?.name ?? user?.companyName ?? '';
  // On invoices and quotations so the customer knows where to pay.
  const bank = printBank(chart, settings?.printBankAccountId, companyName);
  const entry = (a: { documentNumber: string; narration?: string; amount: number }, particulars = `Against ${a.documentNumber}`): PrintEntry =>
    ({ particulars, narration: a.narration, amount: formatKwd(a.amount, { code: false }) });
  const discountRows = (total: number, discount: number): Array<[string, string]> =>
    [['Total amount', kwd(total + discount)], ['Discount / round-off', discount ? `-${kwd(discount)}` : kwd(0)]];

  let doc: PrintDoc | null = null;
  if (kind === 'quotation' && q.data) {
    const d = q.data;
    const days = differenceInCalendarDays(parseISO(d.validUntil), parseISO(d.date));
    doc = {
      ...toCustomer(d.customerId), title: 'Commercial Quotation', number: d.number, date: d.date, dueLabel: 'Valid until', due: d.validUntil,
      partyLabel: 'To M/s.', partyExtra: [['Attention', d.attention ?? ''], ['Tel / Email', d.contact ?? '']],
      details: [['RFQ reference', d.reference ?? ''], ['RFQ date', d.rfqDate ? formatDate(d.rfqDate) : ''], ['Quote by', d.quoteBy ?? '']],
      subject: d.docTitle, lines: docLines(d.lines, true), minRows: 5, showPrices: true,
      subtotals: discountRows(d.total, d.discount), totalLabel: 'Net amount', total: kwd(d.total), amountInWords: kwdInWords(d.total),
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
    doc = { ...toCustomer(d.customerId), title: d.proforma ? 'Proforma Invoice' : 'Invoice', number: d.proforma ? d.proformaNumber ?? '' : d.number, date: d.date, dueLabel: 'Due date', due: d.dueDate, reference: d.reference,
      partyExtra: [['Attention', d.attention ?? ''], ['Tel / Email', d.contact ?? '']],
      details: [['RFQ reference', d.rfqReference ?? ''], ['RFQ date', d.rfqDate ? formatDate(d.rfqDate) : ''], ['Quote by', d.quoteBy ?? '']],
      subject: d.docTitle,
      lines: docLines(d.lines, true), showPrices: true, total: kwd(d.total), amountInWords: kwdInWords(d.total),
      subtotals: d.discount ? discountRows(d.total, d.discount) : undefined, totalLabel: d.discount ? 'Net amount' : 'Total',
      totals: d.paid ? [['Paid / credited', kwd(d.paid)], ['Balance due', kwd(d.total - d.paid)]] : undefined,
      notes: d.notes, bank, signatures: ['Authorised signature', 'Customer signature'], cancelled: d.status === 'CANCELLED' };
  } else if (kind === 'credit-note' && cn.data) {
    const d = cn.data;
    doc = { ...toCustomer(d.customerId), title: 'Credit Note', number: d.number, date: d.date, reference: d.reference,
      lines: docLines(d.lines, true), showPrices: true, total: kwd(d.total), amountInWords: kwdInWords(d.total),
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
      partyLabel: 'Received from', showPrices: true, totalLabel: 'Amount received', total: kwd(d.amount), amountInWords: kwdInWords(d.amount),
      partyExtra: [['Received into', account?.name ?? '']],
      entries: [...d.allocations.map((a) => entry(a)),
        ...(d.amount > allocated ? [{ particulars: 'On account (advance)', amount: formatKwd(d.amount - allocated, { code: false }) }] : [])],
      notes: d.notes, notesLabel: 'Narration', alwaysNotes: true, signatures: ['Received by', 'Customer signature'], cancelled: d.status === 'CANCELLED' };
  } else if (kind === 'purchase-order' && po.data) {
    const d = po.data;
    doc = { ...toVendor(d.vendorId), title: 'Purchase Order', number: d.number, date: d.date, dueLabel: 'Expected delivery', due: d.expectedDate, reference: d.reference,
      partyExtra: d.deliveryAddress ? [['Deliver to', d.deliveryAddress]] : undefined,
      lines: docLines(d.lines, true), showPrices: true, totalLabel: 'Order total', total: kwd(d.total), amountInWords: kwdInWords(d.total),
      notes: d.notes, signatures: ['Authorised signature', 'Vendor acknowledgement'], cancelled: d.status === 'CANCELLED' };
  } else if (kind === 'bill' && bill.data) {
    const d = bill.data;
    doc = { ...toVendor(d.vendorId), title: 'Purchase Bill', number: d.number || 'Draft', date: d.date, dueLabel: 'Due date', due: d.dueDate,
      reference: d.vendorRef ? `Vendor invoice ${d.vendorRef}` : d.reference,
      lines: [...docLines(d.lines, true), ...(d.expenseLines ?? []).map((e) => ({ code: e.accountCode, nameEn: e.description, qty: '', uom: '', amount: formatKwd(e.amount, { code: false }) }))],
      showPrices: true, total: kwd(d.total),
      totals: d.status === 'POSTED' && d.paid ? [['Paid / returned', kwd(d.paid)], ['Balance to pay', kwd(d.balance)]] : undefined,
      notes: d.notes, signatures: ['Prepared by', 'Approved by'], cancelled: d.status === 'CANCELLED' };
  } else if (kind === 'purchase-return' && pr.data) {
    const d = pr.data;
    doc = { ...toVendor(d.vendorId), title: 'Purchase Return', number: d.number, date: d.date, reference: d.reference,
      lines: docLines(d.lines, true), showPrices: true, totalLabel: 'Total returned', total: kwd(d.total),
      signatures: ['Returned by (name, signature, date)', 'Received by vendor (name, signature, date)'], notes: d.notes, cancelled: d.status === 'CANCELLED' };
  } else if (kind === 'vendor-payment' && vp.data) {
    const d = vp.data;
    const account = chart.find((a) => a.id === d.accountId);
    const allocated = sumFils(d.allocations.map((a) => a.amount));
    const vendorRef = (docId: string) => bills.find((b) => b.id === docId)?.vendorRef;
    doc = { ...toVendor(d.vendorId), title: 'Payment Voucher', number: d.number, date: d.date, reference: d.reference, partyLabel: 'Paid to',
      partyExtra: [['Paid by', d.method === 'CASH' ? 'Cash' : 'Bank (cheque / transfer)'], ['Paid from', account?.name ?? '']],
      showPrices: true, totalLabel: 'Amount paid', total: kwd(d.amount), amountInWords: kwdInWords(d.amount),
      entries: [...d.allocations.map((a) => entry(a, `Against ${a.documentNumber}${vendorRef(a.documentId) ? ` (vendor invoice ${vendorRef(a.documentId)})` : ''}`)),
        ...(d.amount > allocated ? [{ particulars: 'Advance to vendor', amount: formatKwd(d.amount - allocated, { code: false }) }] : [])],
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
      {/* No page margins: the template draws its own, and Chrome then prints no page address or date. Safari adds
          those only when asked, and needs real margins for the top of later pages (it does not repeat the template's). */}
      <style>{printsLikeWebKit() ? '@page { size: A4; margin: 10mm 0; } @page :first { margin-top: 0; }' : '@page { size: A4; margin: 0; }'}</style>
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
      {/* Paper stays white with dark text in both themes. */}
      <DocumentTemplate doc={doc} branding={settings}
        company={{ name: companyName, address: [company?.address, company?.city, company?.state, company?.country].filter(Boolean).join(', '),
          phone: company?.phone, email: company?.email, registrationNumber: company?.registrationNumber }} />
    </div>
  );
}
