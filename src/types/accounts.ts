import type { Fils, Qty } from '@/lib/money';

/**
 * Accounts package domain. Amounts are integer fils and quantities integer thousandths
 * (see lib/money.ts). Every record belongs to one company (the legal entity keeping the books).
 */

// ── Setup ────────────────────────────────────────────────────────────────────

export type AccountType = 'ASSET' | 'LIABILITY' | 'EQUITY' | 'INCOME' | 'EXPENSE';

/** Accounts the posting engine needs. They exist in every chart and cannot be deleted. */
export type SystemAccount =
  | 'CASH'
  | 'RECEIVABLES'
  | 'INVENTORY'
  | 'PAYABLES'
  | 'OPENING_EQUITY'
  | 'RETAINED_EARNINGS'
  | 'SALES'
  | 'SALES_RETURNS'
  | 'SERVICE_INCOME'
  | 'COGS'
  | 'PURCHASES_EXPENSE'
  | 'STOCK_ADJUSTMENT';

export interface Account {
  id: string;
  code: string;
  name: string;
  type: AccountType;
  /** Parent group; root groups have none. */
  parentId?: string;
  /** Groups only hold sub-accounts; postings go to non-group accounts. */
  isGroup: boolean;
  systemKey?: SystemAccount;
  /** Set on the ledger account behind each bank account. */
  isBank?: boolean;
  isCash?: boolean;
  bankDetails?: { bankName: string; accountNumber: string; iban?: string };
  /** Trading section of the P&L (sales, returns, cost of goods sold, purchases). */
  isTrading?: boolean;
  status: 'ACTIVE' | 'INACTIVE';
}

export type DocType =
  | 'QUOTATION'
  | 'SALES_INVOICE'
  | 'PROFORMA_INVOICE'
  | 'DELIVERY_NOTE'
  | 'SALES_RETURN'
  | 'PURCHASE_BILL'
  | 'PURCHASE_RETURN'
  | 'CASH_RECEIPT'
  | 'CASH_PAYMENT'
  | 'BANK_RECEIPT'
  | 'BANK_PAYMENT'
  | 'JOURNAL'
  | 'CONTRA'
  | 'STOCK_ADJUSTMENT'
  | 'MATERIAL_ISSUE'
  | 'OPENING';

export interface NumberSeries {
  docType: DocType;
  label: string;
  prefix: string;
  nextNumber: number;
  padding: number;
}

export interface AccountsSettings {
  /** Block stock items going below zero (default) or allow it. */
  allowNegativeStock: boolean;
  /** Days for ageing buckets, e.g. [30, 60, 90] → 0-30, 31-60, 61-90, 90+. */
  ageingBuckets: number[];
  /** Postings dated on or before this date are rejected. */
  lockDate?: string;
  fiscalYearStartMonth: number;
  /** Print branding, all optional. The logo is an image data URL. */
  printLogo?: string;
  /** Line under the company name in the document header, e.g. a tagline. */
  printHeader?: string;
  /** Text at the foot of every document, e.g. bank details. */
  printFooter?: string;
  /** Brand colour of the document template, #RRGGBB. */
  printAccent?: string;
  /** Company bank account whose details print on invoices and quotations. */
  printBankAccountId?: string;
}

/** The print branding part of the settings. */
/** The company's name and contact details as printed on documents. */
export interface PrintCompany {
  name: string;
  registrationNumber?: string;
  email?: string;
  phone?: string;
  address?: string;
  city?: string;
  state?: string;
  country?: string;
}

export type PrintBranding = Pick<AccountsSettings, 'printLogo' | 'printHeader' | 'printFooter' | 'printAccent' | 'printBankAccountId'>;

// ── Parties & masters ───────────────────────────────────────────────────────

export interface Party {
  id: string;
  code: string;
  name: string;
  contactPerson?: string;
  phone?: string;
  email?: string;
  address?: string;
  /** Civil ID or commercial registration number. */
  registrationNo?: string;
  paymentTermsDays: number;
  /** Positive = they owe us (customer) / we owe them (vendor), as of the cut-over date. */
  openingBalance: Fils;
  status: 'ACTIVE' | 'INACTIVE';
  /** Default currency of its documents (KWD unless set). */
  currencyCode?: string;
  createdAt: string;
}

export type Customer = Party & { kind: 'CUSTOMER' };
export type Vendor = Party & { kind: 'VENDOR' };

export interface PartyWithBalance<P extends Party = Party> {
  party: P;
  balance: Fils;
}

export type ItemKind = 'STOCK' | 'SERVICE';

export interface Item {
  id: string;
  code: string;
  nameEn: string;
  nameAr: string;
  kind: ItemKind;
  uom: string;
  purchasePrice: Fils;
  sellingPrice: Fils;
  openingQty: Qty;
  /** Cost per unit for the opening stock. */
  openingRate: Fils;
  /** Live stock and weighted average cost per unit (maintained by postings). */
  stockQty: Qty;
  avgCost: Fils;
  /** Reorder alert: listed under Low stock when stock + on order is at or below this. */
  reorderLevel?: Qty;
  reorderQty?: Qty;
  preferredVendorId?: string;
  status: 'ACTIVE' | 'INACTIVE';
  createdAt: string;
}

export interface Job {
  id: string;
  code: string;
  name: string;
  customerId?: string;
  status: 'OPEN' | 'CLOSED';
  createdAt: string;
}

/** A company vehicle that fuel, travel and maintenance expenses are tagged to. `code` is the plate number. */
export interface Vehicle {
  id: string;
  code: string;
  name: string;
  /** Usual driver: filled in when the vehicle is picked on an expense. */
  employeeId?: string;
  status: 'ACTIVE' | 'INACTIVE';
  createdAt: string;
}

export interface VehicleInput {
  id?: string;
  code: string;
  name: string;
  employeeId?: string;
  status: Vehicle['status'];
}

/** An employee as the Accounts expense pickers show them. */
export interface AccountsEmployee {
  id: string;
  code: string;
  name: string;
  designation?: string;
  status: 'ACTIVE' | 'INACTIVE';
}

// ── Ledger ───────────────────────────────────────────────────────────────────

export interface JournalLine {
  accountId: string;
  debit: Fils;
  credit: Fils;
  customerId?: string;
  vendorId?: string;
  jobId?: string;
  employeeId?: string;
  vehicleId?: string;
  memo?: string;
}

export interface JournalEntry {
  id: string;
  date: string;
  docType: DocType;
  /** Id and number of the document that created this entry. */
  sourceId: string;
  number: string;
  narration: string;
  lines: JournalLine[];
  /** Reversal entries point at the entry they cancel. */
  reversalOf?: string;
  /** Cleared on a bank statement (bank lines only), keyed by account id. */
  clearedOn?: Record<string, string>;
  createdAt: string;
  createdBy: string;
}

export interface StockMovement {
  id: string;
  itemId: string;
  date: string;
  docType: DocType;
  sourceId: string;
  number: string;
  /** Positive in, negative out. */
  qty: Qty;
  /** Cost per unit of this movement. */
  unitCost: Fils;
  /** Running stock after the movement (in posting order). */
  balanceQty: Qty;
  partyName?: string;
  createdAt: string;
}

// ── Documents ────────────────────────────────────────────────────────────────

export type DocStatus = 'DRAFT' | 'POSTED' | 'CANCELLED';
export type PaymentStatus = 'UNPAID' | 'PARTIAL' | 'PAID' | 'OVERDUE';
export type QuotationStatus = 'DRAFT' | 'SENT' | 'ACCEPTED' | 'REJECTED' | 'CONVERTED';

/** A line on a quotation, invoice, credit note, bill or return. */
export interface DocLine extends FxLineFields {
  id: string;
  itemId: string;
  /** Snapshots taken when the line is saved, so later item edits don't change old documents. */
  itemCode: string;
  nameEn: string;
  nameAr: string;
  uom: string;
  qty: Qty;
  rate: Fils;
  amount: Fils;
  /** Cost per unit at posting (sales) or the cost used (returns). Internal only. */
  unitCost?: Fils;
  /** Quotations: estimated cost per unit, for job costing. Internal only. */
  estUnitCost?: Fils;
}

interface DocBase extends FxFields {
  id: string;
  number: string;
  date: string;
  jobId?: string;
  reference?: string;
  notes?: string;
  lines: DocLine[];
  total: Fils;
  createdAt: string;
  createdBy: string;
  postedAt?: string;
  cancelledAt?: string;
  cancelReason?: string;
}

/** The commercial quotation layout's header and offer terms. `reference` is the customer's RFQ number. */
export interface QuotationTerms {
  /** Attn: the person at the customer. */
  attention?: string;
  /** Their Tel / Email. */
  contact?: string;
  docTitle?: string;
  rfqDate?: string;
  quoteBy?: string;
  deliveryLeadTime?: string;
  paymentTerms?: string;
  /** Standard scope / exclusions note. */
  generalNote?: string;
}

export interface Quotation extends DocBase, QuotationTerms {
  customerId: string;
  validUntil: string;
  status: QuotationStatus;
  invoiceId?: string;
  /** Discount / round-off; `total` is the net after it. */
  discount: Fils;
}

/** The quotation's commercial header, on invoices too: printed under the customer and in the details box. */
export interface InvoiceCommercial {
  /** Attn: the person at the customer. */
  attention?: string;
  /** Their Tel / Email. */
  contact?: string;
  docTitle?: string;
  /** The customer's RFQ number (on a quotation this is its `reference`). */
  rfqReference?: string;
  rfqDate?: string;
  quoteBy?: string;
}

export interface SalesInvoice extends DocBase, InvoiceCommercial {
  customerId: string;
  dueDate: string;
  status: DocStatus;
  /** Posted Dr Sales Discounts; `total` is the net the customer owes. */
  discount: Fils;
  quotationId?: string;
  /** Payments and credit notes matched against this invoice. */
  paid: Fils;
  /** Imported from the old system at cut-over: no lines, posted against Opening Balance Equity. */
  opening?: boolean;
  /** A proforma not yet converted: numbered and printable, nothing posted. Its status stays DRAFT. */
  proforma?: boolean;
  /** The PI- number; kept after conversion, when `number` is the INV- number. */
  proformaNumber?: string;
}

export interface CreditNote extends DocBase {
  customerId: string;
  invoiceId?: string;
  /** Put returned stock items back into inventory. */
  restock: boolean;
  status: DocStatus;
  /** Amount matched to invoices (to the linked invoice first). The rest is customer credit. */
  allocated: Fils;
  /** Credit later applied to other invoices (included in `allocated`). */
  applications?: Allocation[];
}

export interface DeliveryNote {
  id: string;
  number: string;
  date: string;
  invoiceId: string;
  customerId: string;
  deliveryAddress?: string;
  notes?: string;
  lines: Array<Pick<DocLine, 'id' | 'itemId' | 'itemCode' | 'nameEn' | 'nameAr' | 'uom' | 'qty'>>;
  createdAt: string;
  createdBy: string;
}

/** A bill line for a cost that is not an item (rent, transport, a subcontractor), posted to an account. */
export interface ExpenseLine extends FxLineFields {
  id: string;
  accountId: string;
  /** Snapshots, like item lines. */
  accountCode: string;
  accountName: string;
  description: string;
  amount: Fils;
}

export interface PurchaseBill extends DocBase {
  vendorId: string;
  /** The vendor's own invoice number. */
  vendorRef?: string;
  dueDate: string;
  status: DocStatus;
  /** Payments and returns matched against this bill. */
  paid: Fils;
  /** Missing on bills saved before expense lines existed. */
  expenseLines?: ExpenseLine[];
  /** Imported from the old system at cut-over: no lines, posted against Opening Balance Equity. */
  opening?: boolean;
}

export interface PurchaseReturn extends DocBase {
  vendorId: string;
  billId?: string;
  status: DocStatus;
  /** Amount matched to the linked bill. The rest is credit with the vendor. */
  allocated: Fils;
  /** Credit later applied to other bills (included in `allocated`). */
  applications?: Allocation[];
}

export type PayMethod = 'CASH' | 'BANK';

export interface Allocation {
  documentId: string;
  documentNumber: string;
  amount: Fils;
  /** What this part of the receipt or payment is for; printed on the voucher. */
  narration?: string;
  /** In the document's currency (foreign-currency documents only). */
  fxAmount?: Fils;
}

export interface Receipt extends FxFields {
  id: string;
  number: string;
  date: string;
  customerId: string;
  method: PayMethod;
  /** Ledger account the money went into (a cash or bank account). */
  accountId: string;
  amount: Fils;
  reference?: string;
  notes?: string;
  allocations: Allocation[];
  status: DocStatus;
  createdAt: string;
  createdBy: string;
  cancelledAt?: string;
}

export type VendorPayment = Omit<Receipt, 'customerId'> & { vendorId: string };

/**
 * Vouchers: journal vouchers, contra (cash and bank transfers) and money in / out of a bank or
 * cash account that is not a customer receipt or vendor payment (bank charges, owner funds, rent).
 */
export type VoucherKind = 'JOURNAL' | 'CONTRA' | 'MONEY_IN' | 'MONEY_OUT';

export interface Voucher {
  id: string;
  number: string;
  kind: VoucherKind;
  date: string;
  narration: string;
  reference?: string;
  lines: JournalLine[];
  /** Total debits. */
  total: Fils;
  /** Money in / out and contra: the cash or bank account; contra: the account money left. */
  accountId?: string;
  /** Money in / out: the other side; contra: the account money went to. */
  counterAccountId?: string;
  jobId?: string;
  status: DocStatus;
  createdAt: string;
  createdBy: string;
  cancelledAt?: string;
  cancelReason?: string;
}

export interface StockAdjustmentLine {
  id: string;
  itemId: string;
  itemCode: string;
  nameEn: string;
  nameAr: string;
  uom: string;
  /** Change in stock: positive adds, negative removes. */
  qty: Qty;
  unitCost: Fils;
  /** qty × unitCost, signed like qty. */
  value: Fils;
}

export interface StockAdjustment {
  id: string;
  number: string;
  date: string;
  reason: string;
  notes?: string;
  lines: StockAdjustmentLine[];
  /** Net change in stock value. */
  total: Fils;
  status: DocStatus;
  createdAt: string;
  createdBy: string;
  cancelledAt?: string;
  cancelReason?: string;
}

/** Stock sent from the store to a job without being billed (clamps, screws and other accessories). */
/** A stock item (left the store at average cost) or a custom item typed on the issue (no item id or code). */
export interface MaterialIssueLine extends Omit<StockAdjustmentLine, 'itemId' | 'itemCode' | 'nameAr'> {
  itemId?: string;
  itemCode?: string;
  nameAr?: string;
  custom: boolean;
}

export interface MaterialIssue {
  id: string;
  number: string;
  date: string;
  jobId: string;
  /** Technician / team who took the material. */
  issuedTo?: string;
  notes?: string;
  /** Account credited for custom lines (absent when every line is a stock item). */
  costAccountId?: string;
  lines: MaterialIssueLine[];
  /** Cost charged to the job. */
  total: Fils;
  status: DocStatus;
  createdAt: string;
  createdBy: string;
  cancelledAt?: string;
  cancelReason?: string;
}

// ── Line inputs (what the forms send) ───────────────────────────────────────

export interface JournalVoucherInput {
  date: string;
  narration: string;
  reference?: string;
  lines: Array<{ accountId: string; debit: Fils; credit: Fils; jobId?: string; employeeId?: string; vehicleId?: string; memo?: string }>;
}

export interface ContraInput {
  date: string;
  fromAccountId: string;
  toAccountId: string;
  amount: Fils;
  reference?: string;
  narration?: string;
}

export interface MoneyInOutInput {
  kind: 'MONEY_IN' | 'MONEY_OUT';
  date: string;
  /** Cash or bank account. */
  accountId: string;
  /** Income, expense, liability or equity account on the other side. */
  counterAccountId: string;
  amount: Fils;
  narration: string;
  reference?: string;
  jobId?: string;
  /** Who and which vehicle the money was for (travel, fuel, maintenance). */
  employeeId?: string;
  vehicleId?: string;
}

export interface StockAdjustmentInput {
  date: string;
  reason: string;
  notes?: string;
  /** `qty` is the change (negative to remove). `unitCost` applies to additions; default is the average cost. */
  lines: Array<{ itemId: string; qty: Qty; unitCost?: Fils }>;
}

export interface MaterialIssueInput {
  date: string;
  jobId: string;
  issuedTo?: string;
  notes?: string;
  /** Account to charge custom lines from; the server defaults to Direct Job Expenses. */
  costAccountId?: string;
  /** A stock item (itemId) or a custom item (description, uom and unitCost or value). */
  lines: Array<{ itemId?: string; description?: string; uom?: string; qty: Qty; unitCost?: Fils; value?: Fils }>;
}

export type PurchaseOrderStatus = 'DRAFT' | 'SENT' | 'CONVERTED' | 'CANCELLED';

/** An order sent to a vendor. No posting and no stock movement; converted into a draft bill later. */
export interface PurchaseOrder extends FxFields {
  id: string;
  number: string;
  vendorId: string;
  date: string;
  /** When the goods are expected. */
  expectedDate: string;
  jobId?: string;
  reference?: string;
  deliveryAddress?: string;
  notes?: string;
  lines: DocLine[];
  total: Fils;
  status: PurchaseOrderStatus;
  /** The draft bill it was converted into. */
  billId?: string;
  createdAt: string;
  createdBy: string;
}

export interface PurchaseOrderInput extends FxInput {
  vendorId: string;
  date: string;
  expectedDate: string;
  jobId?: string;
  reference?: string;
  deliveryAddress?: string;
  notes?: string;
  lines: DocLineInput[];
}

export interface DocLineInput {
  itemId: string;
  qty: Qty;
  rate: Fils;
}

export interface SalesDocInput extends InvoiceCommercial, FxInput {
  customerId: string;
  date: string;
  /** Invoice due date / quotation valid-until. */
  dueDate: string;
  jobId?: string;
  reference?: string;
  notes?: string;
  /** Quotations and invoices only. */
  discount?: Fils;
  lines: DocLineInput[];
  /** New invoices only: save as a proforma (PI- number, no postings). */
  proforma?: boolean;
}

export type QuotationInput = SalesDocInput & QuotationTerms;

export interface CreditNoteInput {
  customerId: string;
  date: string;
  invoiceId?: string;
  restock: boolean;
  jobId?: string;
  reference?: string;
  notes?: string;
  lines: DocLineInput[];
}

export interface ReceiptInput extends FxInput {
  customerId: string;
  date: string;
  method: PayMethod;
  accountId: string;
  amount: Fils;
  reference?: string;
  notes?: string;
  allocations: Array<{ documentId: string; amount: Fils; narration?: string }>;
}

export interface PurchaseBillInput extends FxInput {
  vendorId: string;
  vendorRef?: string;
  date: string;
  dueDate: string;
  jobId?: string;
  reference?: string;
  notes?: string;
  lines: DocLineInput[];
  expenseLines: Array<{ accountId: string; description: string; amount: Fils }>;
}

export interface PurchaseReturnInput {
  vendorId: string;
  date: string;
  billId?: string;
  jobId?: string;
  reference?: string;
  notes?: string;
  lines: DocLineInput[];
}

export type VendorPaymentInput = Omit<ReceiptInput, 'customerId'> & { vendorId: string };

export interface DeliveryNoteInput {
  invoiceId: string;
  date: string;
  deliveryAddress?: string;
  notes?: string;
  lines: Array<{ itemId: string; qty: Qty }>;
}

// ── Reports ──────────────────────────────────────────────────────────────────

export interface TrialBalanceRow {
  account: Account;
  debit: Fils;
  credit: Fils;
}

export interface LedgerRow {
  date: string;
  number: string;
  docType: DocType;
  sourceId: string;
  narration: string;
  debit: Fils;
  credit: Fils;
  balance: Fils;
}

export interface OpenDocument extends FxFields {
  id: string;
  number: string;
  date: string;
  dueDate: string;
  total: Fils;
  paid: Fils;
  balance: Fils;
  daysOverdue: number;
}

// ── Service inputs and read models ────────────────────────────────────────────

export interface AccountInput {
  code: string;
  name: string;
  type: AccountType;
  parentId?: string;
  isGroup: boolean;
  isBank?: boolean;
  bankDetails?: Account['bankDetails'];
  status?: Account['status'];
}

export interface PartyInput {
  code: string;
  name: string;
  contactPerson?: string;
  phone?: string;
  email?: string;
  address?: string;
  registrationNo?: string;
  paymentTermsDays: number;
  openingBalance: Fils;
  status?: 'ACTIVE' | 'INACTIVE';
  /** Sent only with the multi-currency add-on. */
  currencyCode?: string;
}

export interface ItemInput {
  code: string;
  nameEn: string;
  nameAr: string;
  kind: ItemKind;
  uom: string;
  purchasePrice: Fils;
  sellingPrice: Fils;
  /** Opening stock can only be set when the item is created. */
  openingQty?: Qty;
  openingRate?: Fils;
  status?: Item['status'];
  /** Sent only when the key is present (the reorder add-on is on); undefined then clears it. */
  reorderLevel?: Qty;
  reorderQty?: Qty;
  preferredVendorId?: string;
}

export interface InvoiceView extends SalesInvoice {
  paymentStatus: PaymentStatus | 'DRAFT' | 'PROFORMA' | 'CANCELLED';
  balance: Fils;
  /** Selling amount minus cost, per the costs captured at posting (estimated for drafts). */
  margin: Fils;
  cost: Fils;
}

export interface BillView extends PurchaseBill {
  paymentStatus: PaymentStatus | 'DRAFT' | 'CANCELLED';
  balance: Fils;
}

export interface MoneyAccountView {
  account: Account;
  balance: Fils;
  /** Lines not yet ticked on a statement (banks only). */
  uncleared: number;
  lastReconciledOn?: string;
}

export interface BankAccountInput {
  code: string;
  name: string;
  bankName: string;
  accountNumber: string;
  iban?: string;
  openingBalance: Fils;
}

export interface BankLine {
  entryId: string;
  date: string;
  number: string;
  docType: DocType;
  sourceId: string;
  narration: string;
  /** Money in (debit to the bank) and out (credit). */
  debit: Fils;
  credit: Fils;
  clearedOn?: string;
}

export interface ReconciliationView {
  account: Account;
  statementDate: string;
  bookBalance: Fils;
  /** Sum of every line cleared on or before the statement date. */
  clearedBalance: Fils;
  /** Uncleared lines up to the statement date, plus lines cleared on this statement (so they can be unticked). */
  lines: BankLine[];
}

export type CreditSource = 'RECEIPT' | 'CREDIT_NOTE' | 'PAYMENT' | 'PURCHASE_RETURN';

export interface AvailableCredit {
  source: CreditSource;
  id: string;
  number: string;
  date: string;
  /** Not yet matched to any document (KWD). */
  available: Fils;
  /** The credit's currency; it applies only to documents in the same currency. */
  currencyCode?: string;
  exchangeRate?: number;
  /** Unused, in the credit's currency (foreign credits only). */
  fxAvailable?: Fils;
}

export interface ApplyCreditInput {
  source: CreditSource;
  sourceId: string;
  /** Invoice (customer credits) or bill (vendor credits). */
  documentId: string;
  amount: Fils;
}

export interface ReportRow { account: Account; group?: string; amount: Fils }

export interface ReportSection { key: string; label: string; rows: ReportRow[]; total: Fils }

export interface ProfitAndLoss {
  from: string;
  to: string;
  revenue: ReportSection;
  costOfSales: ReportSection;
  grossProfit: Fils;
  otherIncome: ReportSection;
  expenses: ReportSection;
  netProfit: Fils;
}

export interface BalanceSheet {
  asOf: string;
  assets: ReportSection;
  liabilities: ReportSection;
  equity: ReportSection;
  /** Income minus expenses to date, not yet closed into retained earnings. */
  profitToDate: Fils;
  totalLiabilitiesAndEquity: Fils;
}

export interface AgeingRow {
  partyId: string;
  code: string;
  name: string;
  phone?: string;
  /** Not yet due, then one amount per ageing bucket (past due). */
  current: Fils;
  buckets: Fils[];
  /** Balance not tied to an open document: opening balances, receipts or credits not yet applied. */
  unapplied: Fils;
  total: Fils;
  lastPaymentDate?: string;
}

export interface AgeingReport {
  side: 'customers' | 'vendors';
  asOf: string;
  bucketLabels: string[];
  rows: AgeingRow[];
  totals: { current: Fils; buckets: Fils[]; unapplied: Fils; total: Fils };
}

export interface JobCostingRow {
  jobId: string;
  code: string;
  name: string;
  customerName: string;
  status: string;
  /** Quotations that were not rejected. */
  quoted: Fils;
  revenue: Fils;
  /** Average cost of the goods on the job's invoices. */
  materials: Fils;
  /** Accessories and consumables issued from the store to the job (material issues). */
  issued: Fils;
  /** Bills, expenses and journals tagged to the job. */
  otherCosts: Fils;
  profit: Fils;
}

/** One expense line tagged to an employee and / or a vehicle. A refund back to the expense is negative. */
export interface ExpenseTagLine {
  date: string;
  number: string;
  docType: string;
  sourceId: string;
  accountId: string;
  accountCode: string;
  accountName: string;
  employeeId?: string;
  employeeCode?: string;
  employeeName?: string;
  vehicleId?: string;
  vehicleCode?: string;
  vehicleName?: string;
  detail?: string;
  amount: Fils;
}

export type JobLineCategory = 'REVENUE' | 'MATERIALS' | 'ISSUED' | 'OTHER';

export interface JobCostingLine {
  date: string;
  number: string;
  docType: string;
  sourceId: string;
  accountCode: string;
  accountName: string;
  memo?: string;
  category: JobLineCategory;
  amount: Fils;
  /** Materials sold, item by item. */
  itemCode?: string;
  itemName?: string;
  uom?: string;
  qty?: Qty;
  /** Cost per unit the goods left stock at (average cost at the time). */
  unitCost?: Fils;
  /** BILL: the latest purchase bill for the item on or before the sale; OPENING: opening / imported stock. */
  stockSource?: 'BILL' | 'OPENING';
  billId?: string;
  billNumber?: string;
  billDate?: string;
  billRate?: Fils;
  vendorName?: string;
}

export interface JobCostingDetail {
  job: JobCostingRow;
  lines: JobCostingLine[];
}

/** One bill, purchase return, invoice or credit note line of an item. Returns are negative. */
export interface ItemActivityRow {
  date: string;
  docType: DocType;
  documentId: string;
  number: string;
  partyId: string;
  partyCode: string;
  partyName: string;
  qty: Qty;
  rate: Fils;
  amount: Fils;
  /** Sales only, for users who may see margins. */
  cost?: Fils;
}

/** Who supplied an item and who bought it in a period (report drill-down). */
export interface ItemActivity {
  itemId: string;
  code: string;
  nameEn: string;
  nameAr: string;
  uom: string;
  from: string;
  to: string;
  purchases: ItemActivityRow[];
  sales: ItemActivityRow[];
  purchasedQty: Qty;
  purchasedAmount: Fils;
  avgCost?: Fils;
  soldQty: Qty;
  soldAmount: Fils;
  avgPrice?: Fils;
  cost?: Fils;
  margin?: Fils;
}

export interface StockReportRow {
  itemId: string;
  code: string;
  nameEn: string;
  nameAr: string;
  uom: string;
  opening: Qty;
  received: Qty;
  issued: Qty;
  closing: Qty;
  avgCost: Fils;
  /** Closing quantity at the current average cost. */
  value: Fils;
}

export interface AnalysisRow { key: string; label: string; sub?: string; qty?: Qty; amount: Fils; cost?: Fils; margin?: Fils; count: number }

export interface AccountsDashboard {
  cashAndBank: Fils;
  receivables: Fils;
  receivablesOverdue: Fils;
  payables: Fils;
  payablesDueSoon: Fils;
  stockValue: Fils;
  monthSales: Fils;
  monthPurchases: Fils;
  monthGrossProfit: Fils;
  monthNetProfit: Fils;
  trend: Array<{ month: string; sales: number; purchases: number; profit: number }>;
  overdueInvoices: Array<OpenDocument & { party: string }>;
  billsDueSoon: Array<OpenDocument & { party: string }>;
  topDebtors: Array<{ id: string; name: string; balance: Fils }>;
}

export type ImportKind =
  | 'customers' | 'vendors' | 'items' | 'open-invoices' | 'open-bills' | 'account-balances' | 'closed-invoices' | 'quotations';

export interface PartyRow {
  code: string; name: string; contactPerson?: string; phone?: string; email?: string; paymentTermsDays: number;
  address?: string; registrationNo?: string; openingBalance: Fils;
}

export interface ItemRow { code: string; nameEn: string; nameAr: string; kind: ItemKind; uom: string; purchasePrice: Fils; sellingPrice: Fils; openingQty: Qty; openingRate: Fils }

/** An open invoice or bill. Invoices may also carry one item line per row; rows sharing a number are one invoice. */
export interface OpenDocRow {
  partyCode: string; number: string; date: string; dueDate: string; amount?: Fils; reference?: string;
  itemCode?: string; qty?: Qty; rate?: Fils;
}

/** An old quotation: one item line per row, rows sharing a number are one quotation; `dueDate` is valid until. */
export interface QuotationRow extends OpenDocRow { status: string; invoiceNumber?: string }

export interface BalanceRow { code: string; debit: Fils; credit: Fils }

export type ImportRow = PartyRow | ItemRow | OpenDocRow | QuotationRow | BalanceRow;

export interface RowCheck { index: number; errors: string[]; note?: string }

export interface ImportCheck { rows: RowCheck[]; valid: number; invalid: number; summary: string }

// ── Renumbering (Admin only) ────────────────────────────────────────────────

export type RenumberSeries = 'JOURNAL' | 'BANK_PAYMENT' | 'CASH_PAYMENT' | 'BANK_RECEIPT' | 'CASH_RECEIPT';

export interface RenumberInput {
  docType: RenumberSeries;
  /** Documents dated on or after this are renumbered in date order. */
  dateFrom: string;
  /** First new number; empty = one more than the highest number used before `dateFrom`. */
  startNumber?: number;
}

export interface RenumberRow {
  id: string;
  /** RECEIPT, VENDOR_PAYMENT, or a voucher kind (MONEY_IN, MONEY_OUT, JOURNAL). */
  source: string;
  description?: string;
  docDate: string;
  status: DocStatus;
  amount: Fils;
  oldNumber: string;
  newNumber: string;
}

export interface RenumberPlan {
  docType: RenumberSeries;
  label: string;
  prefix: string;
  dateFrom: string;
  startNumber: number;
  nextNumber: number;
  changed: number;
  rows: RenumberRow[];
}

export interface RenumberHistoryRow {
  runId: string;
  docType: RenumberSeries;
  sourceId: string;
  docDate: string;
  oldNumber: string;
  newNumber: string;
  createdBy?: string;
  creationDate?: string;
}

/** Documents files can be attached to, as in the attachment URLs. */
export type AttachKind = 'invoices' | 'bills' | 'vouchers';

/** A file kept with an invoice, bill or voucher (a fuel receipt, the supplier's invoice, a photo). */
export interface Attachment {
  id: string;
  fileName: string;
  mimeType: string;
  sizeBytes: number;
  createdBy?: string;
  createdAt?: string;
}

// ── Payroll ──────────────────────────────────────────────────────────────────

export interface PayrollSettings {
  absenceDivisor: number;
  otDayDivisor: number;
  hoursPerDay: number;
  otRate: number;
  restDayRate: number;
  holidayRate: number;
  deductLate: boolean;
  pifssEmployeePct: number;
  pifssEmployerPct: number;
  pifssCeiling: Fils;
  indemnityOnAllowances: boolean;
}

export interface PayProfileInput {
  basicSalary: Fils;
  housingAllowance: Fils;
  transportAllowance: Fils;
  otherAllowance: Fils;
  pifssCovered: boolean;
  pifssSalary?: Fils;
  indemnityEligible: boolean;
  serviceStartDate?: string;
  civilId?: string;
  paymentMethod: PayMethod;
  bankName?: string;
  iban?: string;
}

/** An active employee and their pay set-up (`configured` false = nothing saved yet). */
export interface PayProfile extends PayProfileInput {
  employeeId: string;
  employeeCode: string;
  employeeName: string;
  department: string;
  designation?: string;
  subCompanyId: string;
  subCompanyName: string;
  joiningDate: string;
  configured: boolean;
}

export type PayrollStatus = 'DRAFT' | 'POSTED' | 'PAID' | 'CANCELLED';

export interface PayrollRun {
  id: string;
  subCompanyId?: string;
  subCompanyName?: string;
  periodStart: string;
  number?: string;
  status: PayrollStatus;
  postingDate: string;
  paidDate?: string;
  payAccountId?: string;
  note?: string;
  employeeCount: number;
  totalGross: Fils;
  totalDeductions: Fils;
  totalNet: Fils;
  totalPifssEmployer: Fils;
  totalIndemnity: Fils;
  createdAt?: string;
}

export interface PayrollLine {
  id: string;
  employeeId: string;
  employeeCode: string;
  employeeName: string;
  department: string;
  designation?: string;
  basicSalary: Fils;
  housingAllowance: Fils;
  transportAllowance: Fils;
  otherAllowance: Fils;
  pifssCovered: boolean;
  indemnityEligible: boolean;
  serviceStartDate: string;
  civilId?: string;
  paymentMethod: PayMethod;
  bankName?: string;
  iban?: string;
  daysInMonth: number;
  unpaidDays: number;
  otMinutes: number;
  restDayMinutes: number;
  holidayMinutes: number;
  lateMinutes: number;
  absenceDeduction: Fils;
  lateDeduction: Fils;
  overtimePay: Fils;
  bonus: Fils;
  advanceRecovery: Fils;
  otherDeduction: Fils;
  grossPay: Fils;
  pifssEmployee: Fils;
  pifssEmployer: Fils;
  netPay: Fils;
  indemnityOpening: Fils;
  indemnityBalance: Fils;
  indemnityAccrual: Fils;
  note?: string;
}

export interface PayrollRunDetail {
  run: PayrollRun;
  lines: PayrollLine[];
  warnings: string[];
}

// ── Payment reminders ────────────────────────────────────────────────────────

export interface ReminderSettings {
  daysBefore: number;
  repeatDays: number;
  message: string;
  defaultMessage: string;
}

export interface DueInvoice {
  id: string;
  number: string;
  docDate: string;
  dueDate: string;
  balance: Fils;
  /** Negative while not yet due. */
  daysOverdue: number;
}

export interface DueCustomer {
  customerId: string;
  code: string;
  name: string;
  contactPerson?: string;
  phone?: string;
  totalDue: Fils;
  overdueAmount: Fils;
  maxDaysOverdue: number;
  invoices: DueInvoice[];
  lastRemindedOn?: string;
  lastChannel?: ReminderChannel;
  reminderCount: number;
  dueNow: boolean;
}

export type ReminderChannel = 'WHATSAPP' | 'PRINT' | 'OTHER';

// ── Reorder alerts ───────────────────────────────────────────────────────────

export interface LowStockItem {
  itemId: string;
  code: string;
  nameEn: string;
  uom: string;
  stockQty: Qty;
  onOrderQty: Qty;
  reorderLevel: Qty;
  reorderQty?: Qty;
  suggestedQty: Qty;
  rate: Fils;
  vendorId?: string;
  vendorName?: string;
}

// ── Multi-currency ───────────────────────────────────────────────────────────

/** A foreign currency (KWD, the book currency, is not listed). `rate` is KWD for one unit. */
export interface Currency {
  code: string;
  name: string;
  decimals: number;
  status: 'ACTIVE' | 'INACTIVE';
  rate?: number;
  rateDate?: string;
}

export interface ExchangeRate {
  currencyCode: string;
  date: string;
  rate: number;
  createdBy?: string;
}

export interface RevaluationLine {
  docType: 'SALES_INVOICE' | 'PURCHASE_BILL';
  docId: string;
  docNumber: string;
  partyName: string;
  currencyCode: string;
  fxBalance: Fils;
  bookBalance: Fils;
  closingRate: number;
  revaluedBalance: Fils;
  difference: Fils;
}

export interface Revaluation {
  id?: string;
  periodEnd: string;
  number?: string;
  status?: 'POSTED' | 'CANCELLED';
  totalDifference: Fils;
  documentCount: number;
  createdAt?: string;
  lines: RevaluationLine[];
}

/** Currency of a priced document. KWD documents: 'KWD', rate 1, no foreign amounts. Foreign amounts are thousandths. */
export interface FxFields {
  currencyCode?: string;
  /** KWD for one unit of the document currency, as booked. */
  exchangeRate?: number;
  fxTotal?: Fils;
  fxDiscount?: Fils;
  fxPaid?: Fils;
  /** Receipts / payments: realised exchange gain (+) or loss (-) in KWD. */
  fxGain?: Fils;
}

export interface FxLineFields {
  fxRate?: Fils;
  fxAmount?: Fils;
}

/** Currency chosen on a document form; left out = the party's currency. */
export interface FxInput {
  currencyCode?: string;
  exchangeRate?: number;
}
