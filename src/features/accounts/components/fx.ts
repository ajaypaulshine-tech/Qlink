import type { FxFields, OpenDocument } from '@/types/accounts';

/** A document in a foreign currency (the books are in KWD). */
export const isForeign = (doc?: FxFields) => !!doc?.currencyCode && doc.currencyCode !== 'KWD';

/**
 * What a receipt or payment in `currency` can still settle on an open invoice / bill: its foreign balance when the
 * payment is foreign, otherwise its KWD balance.
 */
export const openBalance = (doc: OpenDocument, currency: string) =>
  currency !== 'KWD' ? (doc.fxTotal ?? 0) - (doc.fxPaid ?? 0) : doc.balance;

/** Open documents a payment in `currency` may settle: a foreign payment only those in its currency. */
export const payableDocs = (docs: OpenDocument[], currency: string) =>
  currency === 'KWD' ? docs : docs.filter((d) => d.currencyCode === currency);
