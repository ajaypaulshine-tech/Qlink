import type { DocType } from '@/types/accounts';
import { ACC } from './shared';

/** Screen that shows the document behind a ledger line (undefined when there is none, e.g. opening balances).
 * The id prefixes are the backend's (IDS in default.py): vch- voucher, rct- receipt, pay- vendor payment, bil- bill. */
export function sourcePath(docType: DocType, sourceId: string): string | undefined {
  switch (docType) {
    case 'SALES_INVOICE':
      return `${ACC}/sales/invoices/${sourceId}`;
    case 'OPENING':
      // Imported open documents post as opening entries; other opening lines have no document.
      if (sourceId.startsWith('inv-')) return `${ACC}/sales/invoices/${sourceId}`;
      if (sourceId.startsWith('bil-')) return `${ACC}/purchases/bills/${sourceId}`;
      return undefined;
    case 'JOURNAL':
      return `${ACC}/accounting/vouchers/${sourceId}`;
    case 'CONTRA':
      return `${ACC}/banking/vouchers/${sourceId}`;
    case 'STOCK_ADJUSTMENT':
      return `${ACC}/inventory/adjustments/${sourceId}`;
    case 'MATERIAL_ISSUE':
      return `${ACC}/inventory/issues/${sourceId}`;
    case 'SALES_RETURN':
      return `${ACC}/sales/credit-notes/${sourceId}`;
    case 'CASH_RECEIPT':
    case 'BANK_RECEIPT':
      if (sourceId.startsWith('vch-')) return `${ACC}/banking/vouchers/${sourceId}`;
      return sourceId.startsWith('rct-') ? `${ACC}/sales/receipts/${sourceId}` : undefined;
    case 'PURCHASE_BILL':
      return `${ACC}/purchases/bills/${sourceId}`;
    case 'PURCHASE_RETURN':
      return `${ACC}/purchases/returns/${sourceId}`;
    case 'CASH_PAYMENT':
    case 'BANK_PAYMENT':
      if (sourceId.startsWith('vch-')) return `${ACC}/banking/vouchers/${sourceId}`;
      return sourceId.startsWith('pay-') ? `${ACC}/purchases/payments/${sourceId}` : undefined;
    default:
      return undefined;
  }
}
