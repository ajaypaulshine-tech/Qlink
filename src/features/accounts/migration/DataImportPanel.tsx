import { useState } from 'react';
import { Pagination } from '@/components/ui/Pagination';
import { usePagedRows } from '@/hooks/usePagedRows';
import { AlertTriangle, CheckCircle2, Download, Upload } from 'lucide-react';
import { Card, CardBody, CardHeader } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { Badge } from '@/components/ui/Badge';
import { useToast } from '@/components/feedback/ToastContext';
import { cn } from '@/lib/utils';
import { formatKwd, formatQty, parseKwd, parseQty, type Fils } from '@/lib/money';
import { itemService, type BalanceRow, type ImportCheck, type ImportKind, type ImportRow, type ItemRow, type OpenDocRow, type PartyRow, type QuotationRow } from '@/services/accounts';
import { useCheckImport, useRunImport } from '../hooks/useAccounts';
import { useAccountsAccess } from '../hooks/useAccountsAccess';
import { downloadText, parseCsv, templateCsv } from './csv';

/** Reads one cell of a CSV row by its (lowercase) header name. */
type Getter = (column: string) => string;

interface Column { name: string; required?: boolean; hint: string }

interface StepDef {
  kind: ImportKind;
  title: string;
  short: string;
  description: string;
  warning?: string;
  /** Plural noun for the success toast. */
  noun: string;
  columns: Column[];
  example: string[][];
  toRow: (get: Getter) => ImportRow;
  /** Preview columns: label and the cell text for a parsed row. */
  preview: { label: string; cell: (row: ImportRow) => string; right?: boolean }[];
}

const NUMBER = /^-?(\d+\.?\d*|\.\d+)$/;

/** Money cell → fils; blank gives the fallback, anything that is not a number gives NaN. */
function money(value: string, fallback: Fils = 0): Fils {
  const text = value.replace(/,/g, '').trim();
  if (!text) return fallback;
  return NUMBER.test(text) ? parseKwd(text) : NaN;
}

/** Quantity cell → thousandths; blank is 0, garbage is NaN. */
function qty(value: string): number {
  const text = value.replace(/,/g, '').trim();
  if (!text) return 0;
  return NUMBER.test(text) ? parseQty(text) : NaN;
}

const kwd = (fils: number) => (Number.isFinite(fils) ? formatKwd(fils) : 'Not a number');
const optional = (value: string) => value || undefined;
/** Blank stays blank (the server reads it as "not given"), otherwise as `money`. */
const optionalMoney = (value: string) => (value.trim() ? money(value) : undefined);

const partyColumns = (who: string): Column[] => [
  { name: 'code', required: true, hint: `Unique ${who} code, e.g. from the old system` },
  { name: 'name', required: true, hint: `${who[0]?.toUpperCase()}${who.slice(1)} name` },
  { name: 'contact_person', hint: 'Main contact' },
  { name: 'phone', hint: 'Phone number' },
  { name: 'email', hint: 'Email address' },
  { name: 'payment_terms_days', hint: 'Days to pay, 0 to 365 (blank = 30)' },
  { name: 'registration_no', hint: 'Civil ID / CR number' },
  { name: 'address', hint: 'Address' },
  {
    name: 'opening_balance',
    hint: who === 'customer'
      ? 'KWD they owe you at cut-over, negative for an advance (blank = 0)'
      : 'KWD you owe them at cut-over, negative for an advance (blank = 0)',
  },
];

const toParty = (get: Getter): PartyRow => {
  const terms = get('payment_terms_days');
  return {
    code: get('code'),
    name: get('name'),
    contactPerson: optional(get('contact_person')),
    phone: optional(get('phone')),
    email: optional(get('email')),
    paymentTermsDays: !terms ? 30 : /^\d+$/.test(terms) ? Number(terms) : NaN,
    registrationNo: optional(get('registration_no')),
    address: optional(get('address')),
    openingBalance: money(get('opening_balance')),
  };
};

const partyPreview: StepDef['preview'] = [
  { label: 'Code', cell: (r) => (r as PartyRow).code },
  { label: 'Name', cell: (r) => (r as PartyRow).name },
  { label: 'Terms', cell: (r) => (Number.isFinite((r as PartyRow).paymentTermsDays) ? `${(r as PartyRow).paymentTermsDays} days` : 'Not a number') },
  { label: 'Opening balance', cell: (r) => kwd((r as PartyRow).openingBalance), right: true },
];

/** Shown on the steps that bring in numbered documents; the check refuses the whole file on any clash. */
const UNIQUE_NUMBERS =
  "Each number must be unique: not already in Strata, not used again further down the file, and not one of Strata's own upcoming numbers.";

const OPEN_DOC_WARNING =
  'Importing open documents for a customer or vendor replaces their single opening balance with these documents, so receipts and payments can be matched to them.';

const docPreview = (party: string, number: string): StepDef['preview'] => [
  { label: party, cell: (r) => (r as OpenDocRow).partyCode },
  { label: number, cell: (r) => (r as OpenDocRow).number },
  { label: 'Date', cell: (r) => (r as OpenDocRow).date },
  { label: 'Due', cell: (r) => (r as OpenDocRow).dueDate },
  { label: 'Amount', cell: (r) => ((r as OpenDocRow).amount === undefined ? '' : kwd((r as OpenDocRow).amount!)), right: true },
];

/** Optional item line columns of open invoices and bills: one item per row, rows sharing a number are one document. */
const lineColumns = (verb: string, price: string): Column[] => [
  { name: 'item_code', hint: 'Item from step 3, one per row (optional)' },
  { name: 'qty', hint: `Quantity ${verb}` },
  { name: 'rate', hint: `Price per unit in KWD (blank = item ${price} price)` },
];

const toLine = (get: Getter): Pick<OpenDocRow, 'itemCode' | 'qty' | 'rate'> => ({
  itemCode: optional(get('item_code')),
  qty: get('qty') ? qty(get('qty')) : undefined,
  rate: optionalMoney(get('rate')),
});

const linePreview: StepDef['preview'] = [
  { label: 'Item', cell: (r) => (r as OpenDocRow).itemCode ?? '' },
  { label: 'Qty', cell: (r) => { const q = (r as OpenDocRow).qty; return q === undefined ? '' : Number.isFinite(q) ? formatQty(q) : 'Not a number'; }, right: true },
  { label: 'Rate', cell: (r) => { const v = (r as OpenDocRow).rate; return v === undefined ? '' : kwd(v); }, right: true },
];

const STEPS: StepDef[] = [
  {
    kind: 'customers',
    title: 'Customers',
    short: 'Everyone you sell to, so invoices and receipts can refer to them.',
    description:
      'Creates customer records with every field of the customer form. Give each customer a single opening balance here, ' +
      'or bring in their unpaid invoices in step 4, which then replace that balance.',
    noun: 'customers',
    columns: partyColumns('customer'),
    example: [
      ['C-1001', 'Al Shaya Trading Co', 'Fahad Al Shaya', '+965 2224 5500', 'accounts@alshaya-trading.com.kw', '30', 'CR 123456', 'Shuwaikh Industrial, Block 2, Street 15', ''],
      ['C-1002', 'Gulf Star Contracting WLL', 'Ahmed Hassan', '+965 9988 7766', '', '45', '', 'Farwaniya, Block 4', '1,250.500'],
    ],
    toRow: toParty,
    preview: partyPreview,
  },
  {
    kind: 'vendors',
    title: 'Vendors',
    short: 'Everyone you buy from, so bills and payments can refer to them.',
    description:
      'Creates vendor records with every field of the vendor form. Give each vendor a single opening balance here, ' +
      'or bring in their unpaid bills in step 5, which then replace that balance.',
    noun: 'vendors',
    columns: partyColumns('vendor'),
    example: [
      ['V-2001', 'Boodai Trading Co', 'Yousef Boodai', '+965 2243 1100', 'purchasing@boodai.com.kw', '30', 'CR 778899', 'Al Rai, Block 1', ''],
      ['V-2002', 'Kuwait Security Systems', 'Rajesh Kumar', '+965 6655 4433', '', '60', '', 'Kuwait City, Sharq', '920.000'],
    ],
    toRow: toParty,
    preview: partyPreview,
  },
  {
    kind: 'items',
    title: 'Items (with opening stock)',
    short: 'Products and services, with the quantity on hand at cut-over.',
    description: 'Creates items. For stock items with an opening quantity, the stock is valued at the opening rate and added to inventory.',
    noun: 'items',
    columns: [
      { name: 'code', required: true, hint: 'Unique item code' },
      { name: 'name_en', required: true, hint: 'English name' },
      { name: 'name_ar', hint: 'Arabic name (blank = translated automatically)' },
      { name: 'type', required: true, hint: 'STOCK or SERVICE' },
      { name: 'uom', hint: 'Unit of measure (blank = pcs)' },
      { name: 'purchase_price', hint: 'Cost in KWD, e.g. 12.500' },
      { name: 'selling_price', hint: 'Price in KWD, e.g. 18.750' },
      { name: 'opening_qty', hint: 'Quantity on hand (stock items only)' },
      { name: 'opening_rate', hint: 'Unit cost of opening stock (blank = purchase price)' },
    ],
    example: [
      ['CAM-DOME-4MP', '4MP Dome Camera', 'كاميرا قبة', 'STOCK', 'pcs', '12.500', '18.750', '40', '12.250'],
      ['SRV-INSTALL', 'Camera installation', 'تركيب كاميرا', 'SERVICE', 'job', '0', '15.000', '', ''],
    ],
    toRow: (get): ItemRow => {
      const purchasePrice = money(get('purchase_price'));
      return {
        code: get('code'),
        nameEn: get('name_en'),
        nameAr: get('name_ar'),
        kind: get('type').toUpperCase() as ItemRow['kind'],
        uom: get('uom') || 'pcs',
        purchasePrice,
        sellingPrice: money(get('selling_price')),
        openingQty: qty(get('opening_qty')),
        openingRate: money(get('opening_rate'), purchasePrice),
      };
    },
    preview: [
      { label: 'Code', cell: (r) => (r as ItemRow).code },
      { label: 'Name', cell: (r) => `${(r as ItemRow).nameEn} / ${(r as ItemRow).nameAr}` },
      { label: 'Type', cell: (r) => (r as ItemRow).kind },
      { label: 'Opening qty', cell: (r) => (Number.isFinite((r as ItemRow).openingQty) ? `${formatQty((r as ItemRow).openingQty)} ${(r as ItemRow).uom}` : 'Not a number'), right: true },
      { label: 'Rate', cell: (r) => kwd((r as ItemRow).openingRate), right: true },
    ],
  },
  {
    kind: 'open-invoices',
    title: 'Open invoices',
    short: 'Unpaid customer invoices, so receipts can be matched to them.',
    description:
      'Creates each unpaid (or part paid) customer invoice with the amount still due. They make up receivables at cut-over. ' +
      'To show what was sold, add item lines: one row per item, repeating the invoice number. Lines are for reference only and do not move stock. ' +
      UNIQUE_NUMBERS,
    warning: OPEN_DOC_WARNING,
    noun: 'open invoices',
    columns: [
      { name: 'customer_code', required: true, hint: 'Code from step 1' },
      { name: 'invoice_number', required: true, hint: 'Original invoice number' },
      { name: 'date', required: true, hint: 'Invoice date, YYYY-MM-DD' },
      { name: 'due_date', required: true, hint: 'Due date, YYYY-MM-DD' },
      { name: 'amount', hint: 'Amount still due in KWD (with item lines, blank = the item total)' },
      { name: 'reference', hint: 'PO or other reference' },
      ...lineColumns('sold', 'selling'),
    ],
    example: [
      ['C-1001', 'INV-2025-0412', '2025-11-20', '2025-12-20', '', 'PO 7781', 'CAM-DOME-4MP', '20', '18.750'],
      ['C-1001', 'INV-2025-0412', '', '', '', '', 'SRV-INSTALL', '2', '15.000'],
      ['C-1002', 'INV-2025-0430', '2025-11-28', '2026-01-12', '640.000', '', '', '', ''],
    ],
    toRow: (get): OpenDocRow => ({
      partyCode: get('customer_code'),
      number: get('invoice_number'),
      date: get('date'),
      dueDate: get('due_date'),
      amount: optionalMoney(get('amount')),
      reference: optional(get('reference')),
      ...toLine(get),
    }),
    preview: [...docPreview('Customer', 'Invoice'), ...linePreview],
  },
  {
    kind: 'open-bills',
    title: 'Open bills',
    short: 'Unpaid vendor bills, so payments can be matched to them.',
    description:
      'Creates each unpaid (or part paid) vendor bill with the amount still owed. They make up payables at cut-over. ' +
      'To show what was bought, add item lines: one row per item, repeating the vendor and invoice number. Lines are for reference only and do not move stock.',
    warning: OPEN_DOC_WARNING,
    noun: 'open bills',
    columns: [
      { name: 'vendor_code', required: true, hint: 'Code from step 2' },
      { name: 'vendor_invoice_number', required: true, hint: "The vendor's invoice number" },
      { name: 'date', required: true, hint: 'Bill date, YYYY-MM-DD' },
      { name: 'due_date', required: true, hint: 'Due date, YYYY-MM-DD' },
      { name: 'amount', hint: 'Amount still owed in KWD (with item lines, blank = the item total)' },
      { name: 'reference', hint: 'Your PO or other reference' },
      ...lineColumns('bought', 'purchase'),
    ],
    example: [
      ['V-2001', 'BT/88213', '2025-11-15', '2025-12-15', '', 'PO-0098', 'CAM-DOME-4MP', '100', '12.500'],
      ['V-2001', 'BT/88213', '', '', '', '', 'SRV-INSTALL', '1', '45.000'],
      ['V-2002', 'KSS-5521', '2025-12-01', '2026-01-30', '920.000', '', '', '', ''],
    ],
    toRow: (get): OpenDocRow => ({
      partyCode: get('vendor_code'),
      number: get('vendor_invoice_number'),
      date: get('date'),
      dueDate: get('due_date'),
      amount: optionalMoney(get('amount')),
      reference: optional(get('reference')),
      ...toLine(get),
    }),
    preview: [...docPreview('Vendor', 'Vendor invoice'), ...linePreview],
  },
  {
    kind: 'account-balances',
    title: 'Account opening balances',
    short: 'Cash, bank, fixed assets, loans and capital at cut-over.',
    description: 'Posts the opening balance of each balance sheet account in one journal entry, using account codes from the chart of accounts.',
    warning: 'Receivables, payables and inventory come from steps 1 to 5. Any difference between debits and credits goes to Opening Balance Equity.',
    noun: 'account balances',
    columns: [
      { name: 'account_code', required: true, hint: 'Code from the chart of accounts' },
      { name: 'debit', required: true, hint: 'Debit balance in KWD (blank = 0)' },
      { name: 'credit', required: true, hint: 'Credit balance in KWD (blank = 0)' },
    ],
    example: [
      ['1110', '1,500.000', ''],
      ['1120', '42,750.250', ''],
      ['3100', '', '25,000.000'],
    ],
    toRow: (get): BalanceRow => ({ code: get('account_code'), debit: money(get('debit')), credit: money(get('credit')) }),
    preview: [
      { label: 'Account', cell: (r) => (r as BalanceRow).code },
      { label: 'Debit', cell: (r) => kwd((r as BalanceRow).debit), right: true },
      { label: 'Credit', cell: (r) => kwd((r as BalanceRow).credit), right: true },
    ],
  },
  {
    kind: 'closed-invoices',
    title: 'Closed invoices',
    short: 'Paid customer invoices, kept as sales history.',
    description:
      'Optional history. Creates each fully paid invoice from the old system, so its customer and what was sold stay on record. ' +
      'Nothing is due on them and nothing is posted to the ledger: balances come from steps 1 to 6. ' +
      'To show what was sold, add item lines: one row per item, repeating the invoice number. Lines do not move stock. ' +
      UNIQUE_NUMBERS,
    noun: 'closed invoices',
    columns: [
      { name: 'customer_code', required: true, hint: 'Code from step 1' },
      { name: 'invoice_number', required: true, hint: 'Original invoice number' },
      { name: 'date', required: true, hint: 'Invoice date, YYYY-MM-DD' },
      { name: 'due_date', required: true, hint: 'Due date, YYYY-MM-DD' },
      { name: 'amount', hint: 'Invoice total in KWD (with item lines, blank = the item total)' },
      { name: 'reference', hint: 'PO or other reference' },
      ...lineColumns('sold', 'selling'),
    ],
    example: [
      ['C-1001', 'INV-2025-0198', '2025-06-10', '2025-07-10', '', 'PO 6620', 'CAM-DOME-4MP', '8', '18.750'],
      ['C-1001', 'INV-2025-0198', '', '', '', '', 'SRV-INSTALL', '1', '15.000'],
      ['C-1002', 'INV-2025-0233', '2025-07-02', '2025-08-16', '480.000', '', '', '', ''],
    ],
    toRow: (get): OpenDocRow => ({
      partyCode: get('customer_code'),
      number: get('invoice_number'),
      date: get('date'),
      dueDate: get('due_date'),
      amount: optionalMoney(get('amount')),
      reference: optional(get('reference')),
      ...toLine(get),
    }),
    preview: [...docPreview('Customer', 'Invoice'), ...linePreview],
  },
  {
    kind: 'quotations',
    title: 'Old quotations',
    short: 'Past quotations with their outcome, kept as history.',
    description:
      'Optional history. Creates each quotation from the old system with its final status. One row per item, repeating the quotation number. ' +
      'A CONVERTED quotation names the invoice it became (import that invoice first, in step 4 or 7) and is linked to it. Quotations post nothing. ' +
      UNIQUE_NUMBERS,
    noun: 'quotations',
    columns: [
      { name: 'customer_code', required: true, hint: 'Code from step 1' },
      { name: 'quotation_number', required: true, hint: 'Original quotation number' },
      { name: 'date', required: true, hint: 'Quotation date, YYYY-MM-DD' },
      { name: 'valid_until', required: true, hint: 'Valid until, YYYY-MM-DD' },
      { name: 'status', required: true, hint: 'SENT, ACCEPTED, REJECTED or CONVERTED' },
      { name: 'invoice_number', hint: 'For CONVERTED only: the invoice it became' },
      { name: 'reference', hint: 'RFQ or other reference' },
      { name: 'item_code', required: true, hint: 'Item from step 3, one per row' },
      { name: 'qty', required: true, hint: 'Quantity quoted' },
      { name: 'rate', hint: 'Price per unit in KWD (blank = item selling price)' },
    ],
    example: [
      ['C-1001', 'QT-2025-0077', '2025-05-20', '2025-06-19', 'CONVERTED', 'INV-2025-0198', 'RFQ 3341', 'CAM-DOME-4MP', '8', '18.750'],
      ['C-1001', 'QT-2025-0077', '', '', '', '', '', 'SRV-INSTALL', '1', '15.000'],
      ['C-1002', 'QT-2025-0091', '2025-06-03', '2025-07-03', 'REJECTED', '', '', 'CAM-DOME-4MP', '25', '17.500'],
    ],
    toRow: (get): QuotationRow => ({
      partyCode: get('customer_code'),
      number: get('quotation_number'),
      date: get('date'),
      dueDate: get('valid_until'),
      status: get('status'),
      invoiceNumber: optional(get('invoice_number')),
      reference: optional(get('reference')),
      ...toLine(get),
    }),
    preview: [
      { label: 'Customer', cell: (r) => (r as QuotationRow).partyCode },
      { label: 'Quotation', cell: (r) => (r as QuotationRow).number },
      { label: 'Date', cell: (r) => (r as QuotationRow).date },
      { label: 'Status', cell: (r) => (r as QuotationRow).status },
      { label: 'Invoice', cell: (r) => (r as QuotationRow).invoiceNumber ?? '' },
      ...linePreview,
    ],
  },
];

/** Fills a blank Arabic name from the English one, 100 names per call. Returns how many were filled. */
async function translateBlankNames(rows: ImportRow[]): Promise<number> {
  const blank = (rows as ItemRow[]).filter((r) => !r.nameAr && r.nameEn);
  for (let i = 0; i < blank.length; i += 100) {
    const chunk = blank.slice(i, i + 100);
    const names = await itemService.translate(chunk.map((r) => r.nameEn));
    chunk.forEach((r, at) => { r.nameAr = names[at] ?? ''; });
  }
  return blank.length;
}

/** Turns CSV text into import rows, or lists the problem with the file itself. */
function readRows(step: StepDef, text: string): { rows: ImportRow[] } | { error: string } {
  const table = parseCsv(text);
  const [header, ...data] = table;
  if (!header) return { error: 'The file is empty.' };
  const names = header.map((h) => h.trim().toLowerCase());
  const missing = step.columns.filter((c) => c.required && !names.includes(c.name)).map((c) => c.name);
  if (missing.length) return { error: `Missing required column${missing.length > 1 ? 's' : ''}: ${missing.join(', ')}` };
  if (!data.length) return { error: 'The file has a header line but no rows.' };
  const rows = data.map((cells) => step.toRow((column) => {
    const at = names.indexOf(column);
    return at < 0 ? '' : (cells[at] ?? '').trim();
  }));
  return { rows };
}

/** Legacy data import: walks through the recommended cut-over order, one CSV per step. */
export function DataImportPanel() {
  const { canSetup } = useAccountsAccess();
  const toast = useToast();
  const checkImport = useCheckImport();
  const runImport = useRunImport();

  const [active, setActive] = useState<ImportKind>('customers');
  const [text, setText] = useState('');
  const [fileName, setFileName] = useState('');
  const [fileError, setFileError] = useState('');
  const [rows, setRows] = useState<ImportRow[] | null>(null);
  const [result, setResult] = useState<ImportCheck | null>(null);
  const [fileKey, setFileKey] = useState(0);
  const [translating, setTranslating] = useState(false);
  const preview = usePagedRows(rows ?? []);

  const step = STEPS.find((s) => s.kind === active) ?? STEPS[0]!;
  const stepNo = STEPS.indexOf(step) + 1;

  function reset() {
    setText('');
    setFileName('');
    setFileError('');
    setRows(null);
    setResult(null);
    setFileKey((k) => k + 1);
  }

  function select(kind: ImportKind) {
    if (kind === active) return;
    setActive(kind);
    reset();
  }

  function changeText(value: string) {
    setText(value);
    setRows(null);
    setResult(null);
    setFileError('');
  }

  async function pickFile(file: File | undefined) {
    if (!file) return;
    try {
      setFileName(file.name);
      changeText(await file.text());
    } catch {
      setFileError('Could not read the file.');
    }
  }

  async function check() {
    const read = readRows(step, text);
    if ('error' in read) {
      setRows(null);
      setResult(null);
      setFileError(read.error);
      return;
    }
    setFileError('');
    if (step.kind === 'items') {
      setTranslating(true);
      try {
        const filled = await translateBlankNames(read.rows);
        if (filled) toast.success(`Translated ${filled} Arabic name${filled > 1 ? 's' : ''}`, 'Check them in the preview before importing.');
      } catch (err) {
        toast.error('Could not translate the Arabic names', `${err instanceof Error ? err.message : ''} Fill the name_ar column and check again.`.trim());
      } finally {
        setTranslating(false);
      }
    }
    try {
      const res = await checkImport.mutateAsync({ kind: step.kind, rows: read.rows });
      setRows(read.rows);
      setResult(res);
    } catch (err) {
      toast.error('Could not check the file', err instanceof Error ? err.message : '');
    }
  }

  async function runIt() {
    if (!rows || !result || result.invalid) return;
    try {
      const { imported } = await runImport.mutateAsync({ kind: step.kind, rows });
      toast.success(`Imported ${imported} ${step.noun}`);
      reset();
    } catch (err) {
      toast.error('Could not import', err instanceof Error ? err.message : '');
    }
  }

  function template() {
    downloadText(`import-${step.kind}.csv`, templateCsv(step.columns.map((c) => c.name), step.example));
  }

  const canImport = !!rows && rows.length > 0 && !!result && result.invalid === 0;

  return (
    <div className="grid gap-4 lg:grid-cols-[280px_minmax(0,1fr)]">
      {/* Steps */}
      <Card className="self-start">
        <CardHeader title="Import order" subtitle="Bring data over from the old system in this order." />
        <ol className="flex gap-2 overflow-x-auto p-3 lg:flex-col lg:overflow-visible">
          {STEPS.map((s, i) => (
            <li key={s.kind} className="min-w-[200px] lg:min-w-0">
              <button
                type="button"
                onClick={() => select(s.kind)}
                aria-current={s.kind === active ? 'step' : undefined}
                className={cn(
                  'flex w-full gap-3 rounded-lg border px-3 py-2.5 text-left transition-colors',
                  s.kind === active ? 'border-brand-300 bg-brand-50' : 'border-transparent hover:bg-surface-50'
                )}
              >
                <span
                  className={cn(
                    'flex h-6 w-6 flex-shrink-0 items-center justify-center rounded-full text-xs font-semibold',
                    s.kind === active ? 'bg-brand-600 text-white' : 'bg-surface-100 text-surface-600'
                  )}
                >
                  {i + 1}
                </span>
                <span className="min-w-0">
                  <span className={cn('block text-sm font-medium', s.kind === active ? 'text-brand-700' : 'text-surface-900')}>{s.title}</span>
                  <span className="mt-0.5 block text-xs text-surface-500">{s.short}</span>
                </span>
              </button>
            </li>
          ))}
        </ol>
      </Card>

      <div className="min-w-0 space-y-4">
        {/* What this step does */}
        <Card>
          <CardHeader
            title={`${stepNo}. ${step.title}`}
            subtitle={step.description}
            action={<Button variant="outline" size="sm" leftIcon={<Download className="h-4 w-4" />} onClick={template}>Download template</Button>}
          />
          <CardBody className="space-y-4">
            {step.warning && (
              <div className="flex gap-2 rounded-lg border border-warning-200 bg-warning-50 p-3 text-sm text-warning-800">
                <AlertTriangle className="mt-0.5 h-4 w-4 flex-shrink-0" />
                <p>{step.warning}</p>
              </div>
            )}
            <div>
              <p className="mb-2 text-sm font-medium text-surface-700">CSV columns <span className="font-normal text-surface-500">(* required)</span></p>
              <ul className="grid gap-x-6 gap-y-1.5 text-sm sm:grid-cols-2">
                {step.columns.map((c) => (
                  <li key={c.name} className="min-w-0">
                    <code className="rounded bg-surface-100 px-1.5 py-0.5 text-xs text-surface-800">{c.name}</code>
                    {c.required && <span className="ml-0.5 text-danger-600">*</span>}
                    <span className="ml-2 text-surface-500">{c.hint}</span>
                  </li>
                ))}
              </ul>
              <p className="mt-2 text-xs text-surface-500">Header names are not case sensitive. Commas or semicolons both work. Money uses 3 decimals (fils).</p>
            </div>
          </CardBody>
        </Card>

        {!canSetup ? (
          <Card>
            <CardBody>
              <p className="text-sm text-surface-600">Only users who can set up Accounts may import data. Ask an administrator if you need to bring data over.</p>
            </CardBody>
          </Card>
        ) : (
          <>
            {/* File */}
            <Card>
              <CardHeader title="Your file" subtitle="Choose a CSV file or paste its contents, then check it before importing." />
              <CardBody className="space-y-4">
                <div>
                  <label htmlFor="import-file" className="form-label">CSV file</label>
                  <input
                    key={fileKey}
                    id="import-file"
                    type="file"
                    accept=".csv,text/csv"
                    onChange={(e) => void pickFile(e.target.files?.[0])}
                    className="block w-full text-sm text-surface-600 file:mr-3 file:rounded-lg file:border-0 file:bg-surface-100 file:px-3 file:py-2 file:text-sm file:font-medium file:text-surface-700 hover:file:bg-surface-200"
                  />
                  {fileName && <p className="mt-1 text-xs text-surface-500">Loaded {fileName}</p>}
                </div>
                <div>
                  <label htmlFor="import-text" className="form-label">Or paste CSV</label>
                  <textarea
                    id="import-text"
                    rows={6}
                    value={text}
                    onChange={(e) => changeText(e.target.value)}
                    placeholder={step.columns.map((c) => c.name).join(',')}
                    className="form-input font-mono text-xs"
                    spellCheck={false}
                    dir="auto"
                  />
                </div>
                {fileError && (
                  <div className="flex gap-2 rounded-lg border border-danger-200 bg-danger-50 p-3 text-sm text-danger-700">
                    <AlertTriangle className="mt-0.5 h-4 w-4 flex-shrink-0" />
                    <p>{fileError}</p>
                  </div>
                )}
                <div className="flex flex-wrap justify-end gap-2">
                  {(text || result) && <Button variant="ghost" onClick={reset}>Clear</Button>}
                  <Button variant="outline" leftIcon={<CheckCircle2 className="h-4 w-4" />} onClick={() => void check()} loading={translating || checkImport.isPending} disabled={!text.trim()}>
                    Check file
                  </Button>
                </div>
              </CardBody>
            </Card>

            {/* Preview */}
            {rows && result && (
              <Card>
                <CardHeader
                  title="Check result"
                  subtitle={result.summary}
                  action={
                    <Button leftIcon={<Upload className="h-4 w-4" />} onClick={() => void runIt()} loading={runImport.isPending} disabled={!canImport}>
                      Import {rows.length} rows
                    </Button>
                  }
                />
                <div className="flex flex-wrap items-center gap-2 border-b border-surface-100 px-4 py-3 text-sm">
                  <Badge variant="success" label={`${result.valid} valid`} />
                  <Badge variant={result.invalid ? 'danger' : 'surface'} label={`${result.invalid} with problems`} />
                  {result.invalid > 0 && <span className="text-surface-500">Fix the rows below in your file and check it again.</span>}
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[640px] text-sm">
                    <thead>
                      <tr>
                        <th className="w-14 table-th">Row</th>
                        {step.preview.map((p) => (
                          <th key={p.label} className={cn('table-th', p.right && 'text-right')}>{p.label}</th>
                        ))}
                        <th className="table-th">Status</th>
                      </tr>
                    </thead>
                    <tbody>
                      {preview.pageRows.map((row, n) => {
                        // `i` is the row's place in the whole file, which the check result and row number use.
                        const i = preview.start + n;
                        const rc = result.rows.find((r) => r.index === i);
                        const errors = rc?.errors ?? [];
                        return (
                          <tr key={i} className={cn('align-top', errors.length > 0 && 'bg-danger-50/40')}>
                            {/* Row 1 is the header line, so data starts at 2 to match the spreadsheet. */}
                            <td className="table-td tabular-nums text-surface-500">{i + 2}</td>
                            {step.preview.map((p) => (
                              <td key={p.label} className={cn('table-td text-surface-800', p.right && 'text-right tabular-nums')} dir="auto">
                                {p.cell(row) || <span className="text-surface-400">(blank)</span>}
                              </td>
                            ))}
                            <td className="table-td">
                              {errors.length === 0 ? (
                                <span className="inline-flex items-center gap-1 font-medium text-success-700"><CheckCircle2 className="h-4 w-4" />OK</span>
                              ) : (
                                <ul className="space-y-0.5 text-danger-700">
                                  {errors.map((e) => <li key={e}>{e}</li>)}
                                </ul>
                              )}
                              {rc?.note && <p className="mt-0.5 text-xs text-info-700">{rc.note}</p>}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
                <Pagination {...preview.pagination} />
              </Card>
            )}
          </>
        )}
      </div>
    </div>
  );
}
