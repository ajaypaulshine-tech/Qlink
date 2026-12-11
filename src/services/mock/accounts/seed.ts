import type { Account, AccountType, Customer, Item, Job, NumberSeries, SystemAccount, Vendor } from '@/types/accounts';
import { parseKwd, parseQty, valueOf } from '@/lib/money';
import { addDaysToDate, todayISO } from '@/utils/date';
import { newId, nextNumber, post, stockIn, systemAccount } from './engine';
import type { AccountsState } from './store';

/** Default number series (BRD 5.3: prefixes to be confirmed by the client). */
export const DEFAULT_SERIES: NumberSeries[] = [
  { docType: 'QUOTATION', label: 'Quotations', prefix: 'QT-', nextNumber: 1, padding: 5 },
  { docType: 'SALES_INVOICE', label: 'Sales Invoices', prefix: 'INV-', nextNumber: 1, padding: 5 },
  { docType: 'DELIVERY_NOTE', label: 'Delivery Notes', prefix: 'DN-', nextNumber: 1, padding: 5 },
  { docType: 'SALES_RETURN', label: 'Sales Returns / Credit Notes', prefix: 'SR-', nextNumber: 1, padding: 5 },
  { docType: 'PURCHASE_BILL', label: 'Purchase Bills', prefix: 'PB-', nextNumber: 1, padding: 5 },
  { docType: 'PURCHASE_RETURN', label: 'Purchase Returns / Vendor Credits', prefix: 'PR-', nextNumber: 1, padding: 5 },
  { docType: 'CASH_RECEIPT', label: 'Cash Receipts', prefix: 'CR-', nextNumber: 1, padding: 5 },
  { docType: 'CASH_PAYMENT', label: 'Cash Payments', prefix: 'CP-', nextNumber: 1, padding: 5 },
  { docType: 'BANK_RECEIPT', label: 'Bank Receipts', prefix: 'BR-', nextNumber: 1, padding: 5 },
  { docType: 'BANK_PAYMENT', label: 'Bank Payments', prefix: 'BP-', nextNumber: 1, padding: 5 },
  { docType: 'JOURNAL', label: 'Journal Vouchers', prefix: 'JV-', nextNumber: 1, padding: 5 },
  { docType: 'CONTRA', label: 'Contra Vouchers', prefix: 'CV-', nextNumber: 1, padding: 5 },
  { docType: 'STOCK_ADJUSTMENT', label: 'Stock Adjustments', prefix: 'SA-', nextNumber: 1, padding: 5 },
  { docType: 'OPENING', label: 'Opening Balances', prefix: 'OB-', nextNumber: 1, padding: 5 },
];

type AccountSeed = [code: string, name: string, type: AccountType, parent: string | null, extra?: Partial<Account> & { systemKey?: SystemAccount }];

/** Standard chart for a Kuwaiti trading & installation company. Codes ending in 00 are groups. */
const CHART: AccountSeed[] = [
  ['1000', 'Assets', 'ASSET', null, { isGroup: true }],
  ['1100', 'Current Assets', 'ASSET', '1000', { isGroup: true }],
  ['1110', 'Cash in Hand', 'ASSET', '1100', { systemKey: 'CASH', isCash: true }],
  ['1120', 'Bank Accounts', 'ASSET', '1100', { isGroup: true }],
  ['1121', 'NBK Current Account', 'ASSET', '1120', { isBank: true, bankDetails: { bankName: 'National Bank of Kuwait', accountNumber: '2004581234', iban: 'KW81NBOK0000000000002004581234' } }],
  ['1122', 'KFH Current Account', 'ASSET', '1120', { isBank: true, bankDetails: { bankName: 'Kuwait Finance House', accountNumber: '0110457788', iban: 'KW25KFHO0000000000000110457788' } }],
  ['1130', 'Accounts Receivable', 'ASSET', '1100', { systemKey: 'RECEIVABLES' }],
  ['1140', 'Inventory', 'ASSET', '1100', { systemKey: 'INVENTORY' }],
  ['1150', 'Prepaid Expenses', 'ASSET', '1100'],
  ['1200', 'Fixed Assets', 'ASSET', '1000', { isGroup: true }],
  ['1210', 'Furniture & Fixtures', 'ASSET', '1200'],
  ['1220', 'Vehicles', 'ASSET', '1200'],
  ['1230', 'Tools & Equipment', 'ASSET', '1200'],
  ['2000', 'Liabilities', 'LIABILITY', null, { isGroup: true }],
  ['2100', 'Current Liabilities', 'LIABILITY', '2000', { isGroup: true }],
  ['2110', 'Accounts Payable', 'LIABILITY', '2100', { systemKey: 'PAYABLES' }],
  ['2120', 'Accrued Expenses', 'LIABILITY', '2100'],
  ['2130', 'Salaries Payable', 'LIABILITY', '2100'],
  ['3000', 'Equity', 'EQUITY', null, { isGroup: true }],
  ['3100', "Owner's Capital", 'EQUITY', '3000'],
  ['3200', 'Retained Earnings', 'EQUITY', '3000', { systemKey: 'RETAINED_EARNINGS' }],
  ['3300', 'Opening Balance Equity', 'EQUITY', '3000', { systemKey: 'OPENING_EQUITY' }],
  ['4000', 'Income', 'INCOME', null, { isGroup: true }],
  ['4100', 'Sales', 'INCOME', '4000', { systemKey: 'SALES', isTrading: true }],
  ['4110', 'Sales Returns', 'INCOME', '4000', { systemKey: 'SALES_RETURNS', isTrading: true }],
  ['4200', 'Installation & Service Income', 'INCOME', '4000', { systemKey: 'SERVICE_INCOME' }],
  ['4300', 'Other Income', 'INCOME', '4000'],
  ['5000', 'Expenses', 'EXPENSE', null, { isGroup: true }],
  ['5100', 'Cost of Goods Sold', 'EXPENSE', '5000', { systemKey: 'COGS', isTrading: true }],
  ['5110', 'Direct Job Expenses', 'EXPENSE', '5000', { systemKey: 'PURCHASES_EXPENSE', isTrading: true }],
  ['5120', 'Stock Adjustments', 'EXPENSE', '5000', { systemKey: 'STOCK_ADJUSTMENT', isTrading: true }],
  ['5200', 'Operating Expenses', 'EXPENSE', '5000', { isGroup: true }],
  ['5210', 'Salaries & Wages', 'EXPENSE', '5200'],
  ['5220', 'Rent', 'EXPENSE', '5200'],
  ['5230', 'Utilities', 'EXPENSE', '5200'],
  ['5240', 'Transport & Fuel', 'EXPENSE', '5200'],
  ['5250', 'Bank Charges', 'EXPENSE', '5200'],
  ['5260', 'Office Expenses', 'EXPENSE', '5200'],
];

type ItemSeed = [code: string, nameEn: string, nameAr: string, kind: Item['kind'], uom: string, purchase: string, selling: string, openingQty: string];

const ITEMS: ItemSeed[] = [
  ['QL-CAM-4MP', 'Hikvision 4MP Dome Camera', 'كاميرا قبة هيكفيجن 4 ميجابكسل', 'STOCK', 'pcs', '18.500', '27.000', '40'],
  ['QL-CAM-8MP', 'Hikvision 8MP Bullet Camera', 'كاميرا بولت هيكفيجن 8 ميجابكسل', 'STOCK', 'pcs', '32.000', '48.000', '25'],
  ['QL-NVR-16', '16-Channel Network Video Recorder', 'مسجل فيديو شبكي 16 قناة', 'STOCK', 'pcs', '75.000', '110.000', '10'],
  ['QL-HDD-4T', '4TB Surveillance Hard Disk', 'قرص صلب للمراقبة 4 تيرابايت', 'STOCK', 'pcs', '28.000', '39.000', '20'],
  ['QL-CBL-CAT6', 'CAT6 Network Cable', 'كابل شبكة CAT6', 'STOCK', 'm', '0.120', '0.250', '3000'],
  ['QL-ACC-RDR', 'Access Control Card Reader', 'قارئ بطاقات للتحكم في الدخول', 'STOCK', 'pcs', '22.000', '35.000', '15'],
  ['QL-ALM-PNL', 'Intruder Alarm Panel', 'لوحة إنذار ضد التسلل', 'STOCK', 'pcs', '45.000', '68.000', '8'],
  ['QL-SRV-INST', 'Installation & Commissioning', 'التركيب والتشغيل', 'SERVICE', 'job', '0.000', '50.000', '0'],
  ['QL-SRV-AMC', 'Annual Maintenance Contract', 'عقد صيانة سنوي', 'SERVICE', 'year', '0.000', '120.000', '0'],
];

type PartySeed = [code: string, name: string, contact: string, phone: string, regNo: string, terms: number, opening: string];

const CUSTOMERS: PartySeed[] = [
  ['C-0001', 'Al Shaya Trading Co', 'Fahad Al Shaya', '+965 2224 1100', 'CR-104882', 30, '1250.000'],
  ['C-0002', 'Kuwait Towers Facility Management', 'Nasser Al Ajmi', '+965 2244 5566', 'CR-220191', 45, '0.000'],
  ['C-0003', 'Gulf Bank - Salmiya Branch', 'Reem Al Sabah', '+965 2571 9000', 'CR-009812', 30, '480.500'],
  ['C-0004', 'Al Mulla Real Estate', 'Yousef Al Mulla', '+965 2240 7788', 'CR-331045', 60, '0.000'],
];

const VENDORS: PartySeed[] = [
  ['V-0001', 'Hikvision Middle East FZE', 'Ahmed Saleh', '+971 4 881 2200', 'TRN-55210', 60, '2100.000'],
  ['V-0002', 'Gulf Security Distributors', 'Bader Al Enezi', '+965 2481 3344', 'CR-118870', 30, '0.000'],
  ['V-0003', 'Al Rai Cables Co', 'Khalid Al Rashidi', '+965 2475 1020', 'CR-077345', 30, '320.750'],
];

/** Fresh demo books: chart, series, masters and opening balances as of the cut-over date. */
export function seedAccountsState(companyId: string): AccountsState {
  const now = new Date().toISOString();
  const cutOver = addDaysToDate(todayISO(), -45);
  const state: AccountsState = {
    version: 1,
    companyId,
    settings: { allowNegativeStock: false, ageingBuckets: [30, 60, 90], fiscalYearStartMonth: 1 },
    series: structuredClone(DEFAULT_SERIES),
    accounts: [],
    customers: [],
    vendors: [],
    items: [],
    jobs: [],
    entries: [],
    movements: [],
    quotations: [],
    invoices: [],
    creditNotes: [],
    deliveryNotes: [],
    receipts: [],
    bills: [],
    purchaseReturns: [],
    payments: [],
    vouchers: [],
    adjustments: [],
    counters: {},
  };

  const idByCode = new Map<string, string>();
  for (const [code, name, type, parent, extra] of CHART) {
    const id = newId(state, 'acc');
    idByCode.set(code, id);
    state.accounts.push({
      id, code, name, type,
      parentId: parent ? idByCode.get(parent) : undefined,
      isGroup: false,
      status: 'ACTIVE',
      ...extra,
    });
  }

  for (const [code, nameEn, nameAr, kind, uom, purchase, selling, openingQty] of ITEMS) {
    state.items.push({
      id: newId(state, 'item'),
      code, nameEn, nameAr, kind, uom,
      purchasePrice: parseKwd(purchase),
      sellingPrice: parseKwd(selling),
      openingQty: parseQty(openingQty),
      openingRate: parseKwd(purchase),
      stockQty: 0,
      avgCost: 0,
      status: 'ACTIVE',
      createdAt: now,
    });
  }

  const party = <K extends 'CUSTOMER' | 'VENDOR'>(kind: K, s: PartySeed) => ({
    id: newId(state, kind === 'CUSTOMER' ? 'cus' : 'ven'),
    kind,
    code: s[0], name: s[1], contactPerson: s[2], phone: s[3], registrationNo: s[4],
    paymentTermsDays: s[5], openingBalance: parseKwd(s[6]),
    status: 'ACTIVE' as const, createdAt: now,
  });
  state.customers = CUSTOMERS.map((s) => party('CUSTOMER', s) as Customer);
  state.vendors = VENDORS.map((s) => party('VENDOR', s) as Vendor);

  const jobs: Array<[string, string, number]> = [
    ['JOB-2026-001', 'Al Shaya Warehouse CCTV Upgrade', 0],
    ['JOB-2026-002', 'Gulf Bank Salmiya Access Control', 2],
  ];
  state.jobs = jobs.map(([code, name, c]): Job => ({
    id: newId(state, 'job'), code, name, customerId: state.customers[c]!.id, status: 'OPEN', createdAt: now,
  }));

  postOpeningBalances(state, cutOver, {
    [idByCode.get('1110')!]: parseKwd('850.000'),
    [idByCode.get('1121')!]: parseKwd('18450.250'),
    [idByCode.get('1122')!]: parseKwd('6200.000'),
  });
  return state;
}

/** One opening entry: stock, cash/bank, customer and vendor balances against Opening Balance Equity. */
export function postOpeningBalances(state: AccountsState, date: string, cashAndBank: Record<string, number>): void {
  const number = nextNumber(state, 'OPENING');
  const sourceId = 'opening';
  const meta = { date, docType: 'OPENING' as const, sourceId, number, partyName: 'Opening stock' };
  const lines = [];

  let stockValue = 0;
  for (const item of state.items) {
    if (item.kind !== 'STOCK' || item.openingQty <= 0) continue;
    stockIn(state, item, item.openingQty, item.openingRate, meta);
    stockValue += valueOf(item.openingQty, item.openingRate);
  }
  if (stockValue) lines.push({ accountId: systemAccount(state, 'INVENTORY').id, debit: stockValue, credit: 0, memo: 'Opening stock' });

  for (const [accountId, amount] of Object.entries(cashAndBank)) {
    if (amount) lines.push({ accountId, debit: amount, credit: 0, memo: 'Opening balance' });
  }
  const ar = systemAccount(state, 'RECEIVABLES').id;
  for (const c of state.customers) {
    if (c.openingBalance) lines.push({ accountId: ar, debit: c.openingBalance, credit: 0, customerId: c.id, memo: `Opening: ${c.name}` });
  }
  const ap = systemAccount(state, 'PAYABLES').id;
  for (const v of state.vendors) {
    if (v.openingBalance) lines.push({ accountId: ap, debit: 0, credit: v.openingBalance, vendorId: v.id, memo: `Opening: ${v.name}` });
  }

  const net = lines.reduce((s, l) => s + l.debit - l.credit, 0);
  const equity = systemAccount(state, 'OPENING_EQUITY').id;
  lines.push({ accountId: equity, debit: net < 0 ? -net : 0, credit: net > 0 ? net : 0, memo: 'Opening balance equity' });

  post(state, {
    date, docType: 'OPENING', sourceId, number,
    narration: 'Opening balances at cut-over',
    createdBy: 'Data migration',
    lines,
  });
}
