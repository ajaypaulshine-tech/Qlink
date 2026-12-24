import { kwdInWords } from '@/lib/amountInWords';
import { todayISO } from '@/utils/date';
import { DEFAULT_GENERAL_NOTE, QUOTATION_CLOSING } from '../sales/quotationText';
import type { PrintBank, PrintDoc, PrintLine } from './DocumentTemplate';

/** Every document the template prints, in the order the settings preview lists them. */
export const PRINT_KINDS = [
  { id: 'quotation', label: 'Commercial quotation' },
  { id: 'invoice', label: 'Sales invoice' },
  { id: 'credit-note', label: 'Credit note' },
  { id: 'delivery-note', label: 'Delivery note' },
  { id: 'receipt', label: 'Receipt' },
  { id: 'purchase-order', label: 'Purchase order' },
  { id: 'bill', label: 'Purchase bill' },
  { id: 'purchase-return', label: 'Purchase return' },
  { id: 'vendor-payment', label: 'Payment voucher' },
  { id: 'material-issue', label: 'Material issue note' },
] as const;

export type PrintKind = (typeof PRINT_KINDS)[number]['id'];

const priced: PrintLine[] = [
  { code: 'CBL-4C16', nameEn: 'Armoured cable 4 core x 16 sq.mm', nameAr: 'كابل مدرع ٤ × ١٦ مم', qty: '120', uom: 'M', rate: '7.250', amount: '870.000' },
  { code: 'DB-12W', nameEn: 'Distribution board 12 way, IP65', nameAr: 'لوحة توزيع ١٢ خط', qty: '2', uom: 'Nos', rate: '145.000', amount: '290.000' },
  { code: 'SRV-INST', nameEn: 'Installation, testing and commissioning', qty: '1', uom: 'Lot', rate: '640.000', amount: '640.000' },
];
const unpriced = priced.map(({ rate: _r, amount: _a, ...l }) => l);

const customer = { partyName: 'Gulf Horizon Contracting Co. W.L.L.', partyAddress: 'Block 4, Street 12, Shuwaikh Industrial\nKuwait City, Kuwait' };
const vendor = { partyLabel: 'Vendor', partyName: 'Al Bahar Electrical Supplies', partyAddress: 'Al Rai, Block 1, Kuwait' };
const signedBy: [string, string] = ['Prepared by', 'Approved by'];

/** A realistic document of each kind, so the preview shows the real layout and not an empty page. */
/** `bank` is the account chosen in Document design, shown on the sample invoice and quotation. */
export function sampleDoc(kind: PrintKind, bank?: PrintBank): PrintDoc {
  const date = todayISO();
  switch (kind) {
    case 'quotation':
      return {
        ...customer, title: 'Commercial Quotation', number: 'QT-00012', date, dueLabel: 'Valid until', due: date, partyLabel: 'To M/s.',
        partyExtra: [['Attention', 'Eng. Fahad Al Mutairi'], ['Tel / Email', '+965 2222 3333  |  projects@gulfhorizon.example']],
        details: [['RFQ reference', 'RFQ-2291'], ['RFQ date', '01 Dec 2026'], ['Quote by', 'Sales Team']],
        subject: 'Supply and installation of LV distribution works, Warehouse B',
        lines: priced, minRows: 5, showPrices: true,
        subtotals: [['Total amount', 'KWD 1,800.000'], ['Discount / round-off', 'KWD -50.000']],
        totalLabel: 'Net amount', total: 'KWD 1,750.000', amountInWords: kwdInWords(1_750_000),
        terms: [['Delivery lead time', '2 to 3 weeks from the purchase order'], ['Validity', '30 days from the quotation date'], ['Payment terms', '50% advance, balance on completion']],
        generalNote: DEFAULT_GENERAL_NOTE, bank, closing: `${QUOTATION_CLOSING} Sales Team.`, signOff: true,
        signatures: ['Authorised signature', 'Customer acceptance (name, signature, date)'],
      };
    case 'invoice':
      return {
        ...customer, title: 'Invoice', number: 'INV-00031', date, dueLabel: 'Due date', due: date, reference: 'PO 7781',
        lines: priced, showPrices: true, subtotals: [['Total amount', 'KWD 1,800.000'], ['Discount / round-off', 'KWD -50.000']],
        totalLabel: 'Net amount', total: 'KWD 1,750.000', amountInWords: kwdInWords(1_750_000),
        totals: [['Paid / credited', 'KWD 500.000'], ['Balance due', 'KWD 1,250.000']],
        notes: 'Please quote the invoice number with your payment.', bank, signatures: ['Authorised signature', 'Customer signature'],
      };
    case 'credit-note':
      return {
        ...customer, title: 'Credit Note', number: 'CN-00004', date, reference: 'Against INV-00031', lines: priced.slice(0, 1), showPrices: true,
        total: 'KWD 870.000', amountInWords: kwdInWords(870_000), notes: 'Cable returned unused.', signatures: ['Authorised signature', 'Customer signature'],
      };
    case 'delivery-note':
      return { ...customer, title: 'Delivery Note', number: 'DN-00018', date, partyLabel: 'Deliver to', lines: unpriced, showPrices: false, signatures: ['Delivered by', 'Received by (name, signature, date)'] };
    case 'receipt':
      return {
        ...customer, title: 'Receipt Voucher', number: 'RC-00027', date, reference: 'Cheque 004512', partyLabel: 'Received from', showPrices: true,
        partyExtra: [['Received into', 'National Bank of Kuwait']],
        totalLabel: 'Amount received', total: 'KWD 1,250.000', amountInWords: kwdInWords(1_250_000),
        entries: [{ particulars: 'Against INV-00031', narration: 'Balance of the LV works invoice', amount: '1,250.000' }],
        notes: 'Cheque 004512 drawn on Gulf Bank.', notesLabel: 'Narration', alwaysNotes: true, signatures: ['Received by', 'Customer signature'],
      };
    case 'purchase-order':
      return {
        ...vendor, title: 'Purchase Order', number: 'PO-00009', date, dueLabel: 'Expected delivery', due: date,
        partyExtra: [['Deliver to', 'Main store, Shuwaikh']], lines: priced.slice(0, 2), showPrices: true, totalLabel: 'Order total', total: 'KWD 1,160.000',
        amountInWords: kwdInWords(1_160_000), signatures: ['Authorised signature', 'Vendor acknowledgement'],
      };
    case 'bill':
      return {
        ...vendor, title: 'Purchase Bill', number: 'BL-00015', date, dueLabel: 'Due date', due: date, reference: 'Vendor invoice 88123',
        lines: priced.slice(0, 2), showPrices: true, total: 'KWD 1,160.000', totals: [['Paid / returned', 'KWD 0.000'], ['Balance to pay', 'KWD 1,160.000']], signatures: signedBy,
      };
    case 'purchase-return':
      return {
        ...vendor, title: 'Purchase Return', number: 'PR-00002', date, lines: priced.slice(1, 2), showPrices: true, totalLabel: 'Total returned', total: 'KWD 145.000',
        signatures: ['Returned by (name, signature, date)', 'Received by vendor (name, signature, date)'],
      };
    case 'vendor-payment':
      return {
        ...vendor, title: 'Payment Voucher', number: 'PV-00011', date, partyLabel: 'Paid to',
        partyExtra: [['Paid by', 'Bank (cheque / transfer)'], ['Paid from', 'National Bank of Kuwait']], showPrices: true,
        totalLabel: 'Amount paid', total: 'KWD 1,160.000', amountInWords: kwdInWords(1_160_000),
        entries: [{ particulars: 'Against BL-00015 (vendor invoice 88123)', narration: 'Cable and distribution boards for Warehouse B', amount: '1,160.000' }],
        notesLabel: 'Narration', alwaysNotes: true, signatures: ['Prepared by', 'Received by (vendor)'],
      };
    case 'material-issue':
      return {
        title: 'Material Issue Note', number: 'MI-00003', date, partyLabel: 'Issued to job', partyName: 'J-014 · Warehouse B LV works',
        partyAddress: customer.partyName, partyExtra: [['Taken by', 'Site supervisor']],
        lines: [{ code: 'CLAMP-20', nameEn: 'Cable clamp 20 mm', qty: '40', uom: 'Nos' }, { code: 'SCR-PLUG', nameEn: 'Screw and wall plug set', qty: '60', uom: 'Nos' }],
        showPrices: false, signatures: ['Issued by (store)', 'Received by (name, signature, date)'],
      };
  }
}
