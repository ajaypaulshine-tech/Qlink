import { useEffect, useLayoutEffect, useRef, useState, type CSSProperties, type ReactNode } from 'react';
import type { PrintBranding } from '@/types/accounts';
import { formatDate } from '@/utils/date';
import { useBranding } from '@/hooks/useBranding';
import { cn } from '@/lib/utils';

/** Navy, used until the company picks its own colour. */
export const DEFAULT_ACCENT = '#1e3a5f';

const MM = 96 / 25.4;
// Chrome and Firefox print on A4 as `@page` asks. Safari (and every iPhone or iPad browser) ignores `@page { size }`
// and prints on the Mac's paper size, often US Letter (279.4mm), where a full A4 sheet spilled its footer onto an
// extra page, so there the content is cut to fit Letter as well. Both leave 1mm spare for rounding. The sheet itself
// prints full A4 height only when the paper is A4 (SHEET_CSS).
const PAPER_FROM_OS = /AppleWebKit/.test(navigator.userAgent) && !/(Chrome|Chromium|Edg)\//.test(navigator.userAgent);
const PAGE_PX = (PAPER_FROM_OS ? 278 : 296) * MM;
const SHEET_CSS = '@media print { .doc-sheet { height: 278mm; } } @media print and (min-height: 290mm) { .doc-sheet { height: 296mm; } }';
const BARS_PX = 12; // the top (h-2) and bottom (h-1) colour bars
const FIRST_PAD_PX = 7 * MM; // above the letterhead
const NEXT_PAD_PX = 3 * MM; // above a continued table, which brings its own 4mm gap
const FOOT_GAP_PX = 3 * MM + 2; // free space above the footer, plus a little for rounding
const TABLE_GAP_PX = 16; // a table's mt-4
/** Shaded parts keep their colour when printed. */
const keepColour: CSSProperties = { WebkitPrintColorAdjust: 'exact', printColorAdjust: 'exact' };

/** What one printed page holds: the letterhead (first page only), some table rows, and the closing part (last page). */
interface Sheet {
  top: boolean;
  lines: number[];
  entries: number[];
  tail: boolean;
}

/**
 * Cuts the document into pages from the measured heights of its parts. Table rows flow from page to page with the
 * table header repeated; everything from the totals to the signatures stays together on the last page. Filler
 * rows are left out when they would add a page.
 */
function paginate(m: Measures): Sheet[] {
  const all = cut(m);
  const lean = cut({ ...m, lines: m.lines.slice(0, m.blankFrom) });
  return lean.length < all.length ? lean : all;
}

interface Measures { top: number; foot: number; tail: number; linesHead: number; lines: number[]; blankFrom: number; entriesHead: number; entries: number[] }

function cut(m: Measures): Sheet[] {
  const sheets: Sheet[] = [];
  let sheet: Sheet = { top: true, lines: [], entries: [], tail: false };
  let used = m.top;
  const room = () => PAGE_PX - BARS_PX - m.foot - FOOT_GAP_PX - (sheet.top ? FIRST_PAD_PX : NEXT_PAD_PX);
  const newSheet = () => {
    sheets.push(sheet);
    sheet = { top: false, lines: [], entries: [], tail: false };
    used = 0;
  };
  const place = (key: 'lines' | 'entries', heights: number[], head: number, blankFrom = Infinity) => {
    heights.forEach((h, i) => {
      if (used + h + (sheet[key].length ? 0 : head) > room() && used > 0) {
        if (i >= blankFrom) return;
        newSheet();
      }
      used += h + (sheet[key].length ? 0 : head);
      sheet[key].push(i);
    });
  };
  place('lines', m.lines, m.linesHead, m.blankFrom);
  place('entries', m.entries, m.entriesHead);
  if (used + m.tail > room() && used > 0) newSheet();
  sheet.tail = true;
  sheets.push(sheet);
  return sheets;
}

/** The company block of the letterhead. */
export interface PrintCompany {
  name: string;
  address?: string;
  phone?: string;
  email?: string;
  registrationNumber?: string;
}

/** Company bank account printed on invoices and quotations, so the customer knows where to pay. */
export interface PrintBank {
  bankName: string;
  accountName: string;
  accountNumber: string;
  iban?: string;
}

/** One row of a voucher's breakdown: what part of the money is for (an invoice or bill, or on account). */
export interface PrintEntry {
  particulars: string;
  narration?: string;
  amount: string;
}

export interface PrintLine {
  code: string;
  nameEn: string;
  nameAr?: string;
  qty: string;
  uom: string;
  rate?: string;
  amount?: string;
}

/**
 * Exactly what the reader of the document may see. Built field by field so no cost or margin can reach a
 * printout (BR-SAL-05).
 */
export interface PrintDoc {
  title: string;
  number: string;
  date: string;
  dueLabel?: string;
  due?: string;
  reference?: string;
  /** More label/value rows in the document details box, e.g. RFQ date or quote by. */
  details?: Array<[string, string]>;
  /** Heading over the party block; defaults to "Bill to". */
  partyLabel?: string;
  partyName: string;
  partyAddress?: string;
  /** More label/value rows under the party, e.g. attention, contact, where to deliver. */
  partyExtra?: Array<[string, string]>;
  /** One-line subject of the document (the quotation's document title). */
  subject?: string;
  lines?: PrintLine[];
  /** Voucher breakdown (receipts, payments): particulars, narration and amount per row. */
  entries?: PrintEntry[];
  /** Blank rows added so a short document keeps its shape. */
  minRows?: number;
  showPrices: boolean;
  /** Rows above the total, e.g. the lines total and a discount. */
  subtotals?: Array<[string, string]>;
  totalLabel?: string;
  total?: string;
  /** Rows under the total, e.g. paid and balance due. */
  totals?: Array<[string, string]>;
  amountInWords?: string;
  /** Currency the amounts are printed in (default KWD). */
  currency?: string;
  /** Commercial terms (delivery, validity, payment). */
  terms?: Array<[string, string]>;
  generalNote?: string;
  notes?: string;
  /** Heading over `notes`; defaults to "Notes". */
  notesLabel?: string;
  /** Print the notes heading with a blank line to write on even when there are no notes (vouchers). */
  alwaysNotes?: boolean;
  bank?: PrintBank;
  /** Closing paragraph and sign-off. */
  closing?: string;
  signOff?: boolean;
  signatures: [string, string];
  cancelled?: boolean;
}

/** Black or white, whichever reads better on the accent colour. */
function inkOn(hex: string): string {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255);
  const lum = 0.2126 * r! + 0.7152 * g! + 0.0722 * b!;
  return lum > 0.6 ? '#0f172a' : '#ffffff';
}

function Label({ children }: { children: ReactNode }) {
  return <p className="text-[7.5pt] font-semibold uppercase tracking-[0.12em] text-slate-500">{children}</p>;
}

/**
 * The one A4 layout every accounts document prints with: letterhead, party and details, line table, totals,
 * terms, signatures and footer. The company's logo, header line, footer text and brand colour come from the
 * accounts settings; all of them are optional.
 */
export function DocumentTemplate({ doc, company, branding }: { doc: PrintDoc; company: PrintCompany; branding?: PrintBranding }) {
  const accent = branding?.printAccent || DEFAULT_ACCENT;
  // Without a print logo of its own, a document carries the company logo from Configuration > Branding.
  const companyLogo = useBranding().data?.companyLogoUrl;
  const logo = branding?.printLogo || companyLogo;
  const ink = inkOn(accent);
  const tint = `${accent}12`;
  const soft = `${accent}33`;
  const lines = doc.lines ?? [];
  const blanks = Math.max((doc.minRows ?? 0) - lines.length, 0);
  const contact = [company.phone, company.email].filter(Boolean).join('  |  ');
  const details: Array<[string, string]> = [
    ['Date', formatDate(doc.date)],
    ...(doc.due ? [[doc.dueLabel ?? 'Due date', formatDate(doc.due)] as [string, string]] : []),
    ...(doc.reference ? [['Reference', doc.reference] as [string, string]] : []),
    ...(doc.details ?? []).filter(([, v]) => v),
  ];
  const cols = doc.showPrices ? 6 : 4;
  const entries = doc.entries ?? [];
  // The document is cut into A4 pages here rather than by the browser, so Chrome and Safari print the same pages,
  // each with its own colour bars and footer. A hidden copy of every part is measured to decide the cuts.
  const measureRef = useRef<HTMLDivElement>(null);
  const [sheets, setSheets] = useState<Sheet[] | null>(null);
  const [remeasure, setRemeasure] = useState(0);
  useEffect(() => {
    let live = true;
    void document.fonts?.ready.then(() => live && setRemeasure((n) => n + 1));
    return () => { live = false; };
  }, []);
  useLayoutEffect(() => {
    const box = measureRef.current;
    if (!box) return;
    // offsetHeight, not the on-screen size: the settings preview shows the page scaled down.
    const height = (key: string) => box.querySelector<HTMLElement>(`[data-m="${key}"]`)?.offsetHeight ?? 0;
    const rows = (key: string) => Array.from(box.querySelectorAll<HTMLElement>(`[data-m="${key}"] > tbody > tr`), (tr) => tr.offsetHeight);
    const next = paginate({
      top: height('top'), foot: height('foot'), tail: height('tail'),
      linesHead: height('lines-head') + TABLE_GAP_PX, lines: rows('lines'), blankFrom: lines.length,
      entriesHead: height('entries-head') + TABLE_GAP_PX, entries: rows('entries'),
    });
    setSheets((prev) => (JSON.stringify(prev) === JSON.stringify(next) ? prev : next));
  }, [doc, company, branding, logo, lines.length, remeasure]);
  const notesBlock = (doc.notes || doc.alwaysNotes) && (
    <div>
      <Label>{doc.notesLabel ?? 'Notes'}</Label>
      {doc.notes
        ? <p className="mt-0.5 whitespace-pre-line text-slate-600">{doc.notes}</p>
        : <div className="mt-5 border-b border-dotted border-slate-400" />}
    </div>
  );

  const letterhead = (
    <>
      <header className="flex items-start justify-between gap-8">
        <div className="flex min-w-0 flex-1 items-start gap-4">
          {logo && <img src={logo} alt="" onLoad={() => setRemeasure((n) => n + 1)} className="max-h-[18mm] max-w-[38mm] shrink-0 object-contain" />}
          <div className="min-w-0">
            <h1 className="text-[14pt] font-bold leading-tight text-slate-900">{company.name}</h1>
            {branding?.printHeader && <p className="mt-0.5 text-[8.5pt] font-medium" style={{ color: accent }}>{branding.printHeader}</p>}
            <div className="mt-1.5 space-y-0.5 text-[8pt] text-slate-500">
              {company.address && <p>{company.address}</p>}
              {contact && <p>{contact}</p>}
              {company.registrationNumber && <p>CR No. {company.registrationNumber}</p>}
            </div>
          </div>
        </div>
        <div className="max-w-[36%] text-right">
          <p className="text-[17pt] font-light uppercase leading-tight tracking-[0.08em]" style={{ color: accent }}>{doc.title}</p>
          <p className="mt-2 font-mono text-[10pt] font-semibold text-slate-900">{doc.number}</p>
        </div>
      </header>

      <div className="mt-4 h-px" style={{ backgroundColor: soft }} />

      {/* Party and document details */}
      <section className="mt-4 grid grid-cols-[1.25fr_1fr] gap-6">
        <div className="rounded-md border-l-[3px] py-1 pl-4" style={{ borderColor: accent }}>
          <Label>{doc.partyLabel ?? 'Bill to'}</Label>
          <p className="mt-1 text-[11pt] font-semibold text-slate-900">{doc.partyName}</p>
          {doc.partyAddress && <p className="mt-0.5 whitespace-pre-line text-slate-600">{doc.partyAddress}</p>}
          {doc.partyExtra && doc.partyExtra.some(([, v]) => v) && (
            <dl className="mt-2 grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5">
              {doc.partyExtra.filter(([, v]) => v).map(([k, v]) => (
                <div key={k} className="contents"><dt className="text-slate-500">{k}</dt><dd className="font-medium text-slate-800">{v}</dd></div>
              ))}
            </dl>
          )}
        </div>
        <dl className="self-start overflow-hidden rounded-md border border-slate-200">
          {details.map(([k, v], i) => (
            <div key={k} className={`grid grid-cols-[42%_1fr] ${i ? 'border-t border-slate-200' : ''}`}>
              <dt className="px-3 py-1.5 text-[8pt] font-medium text-slate-500" style={{ backgroundColor: tint }}>{k}</dt>
              <dd className="px-3 py-1.5 text-right font-medium text-slate-900">{v}</dd>
            </div>
          ))}
        </dl>
      </section>

      {doc.subject && (
        <p className="mt-4 rounded-md px-4 py-2" style={{ backgroundColor: tint }}>
          <span className="mr-2 text-[7.5pt] font-semibold uppercase tracking-[0.12em] text-slate-500">Subject</span>
          <span className="font-semibold text-slate-900">{doc.subject}</span>
        </p>
      )}
    </>
  );

  const linesHead = (
    <thead data-m="lines-head">
      <tr style={{ backgroundColor: accent, color: ink }}>
        <th className="w-9 py-2 pl-3 text-left text-[7.5pt] font-semibold uppercase tracking-wider">No.</th>
        <th className="py-2 pr-2 text-left text-[7.5pt] font-semibold uppercase tracking-wider">Description</th>
        <th className="w-16 py-2 pr-2 text-right text-[7.5pt] font-semibold uppercase tracking-wider">Qty</th>
        <th className="w-14 py-2 pr-3 text-left text-[7.5pt] font-semibold uppercase tracking-wider">Unit</th>
        {doc.showPrices && <th className="w-24 py-2 pr-3 text-right text-[7.5pt] font-semibold uppercase tracking-wider">Unit price</th>}
        {doc.showPrices && <th className="w-28 py-2 pr-3 text-right text-[7.5pt] font-semibold uppercase tracking-wider">Amount ({doc.currency ?? 'KWD'})</th>}
      </tr>
    </thead>
  );
  // Index past the last line is a blank filler row.
  const lineRow = (i: number) => {
    const l = lines[i];
    if (!l) return <tr key={`blank-${i}`} className="border-b border-slate-100"><td colSpan={cols} className="h-6" /></tr>;
    return (
      <tr key={i} className="break-inside-avoid border-b border-slate-200 align-top" style={i % 2 ? { backgroundColor: tint } : undefined}>
        <td className="py-2 pl-3 tabular-nums text-slate-500">{i + 1}</td>
        <td className="py-2 pr-2">
          <p className="font-medium text-slate-900">{l.nameEn}</p>
          {l.nameAr && <p className="font-arabic text-left text-[8.5pt] text-slate-600" dir="rtl" lang="ar">{l.nameAr}</p>}
          {l.code && <p className="font-mono text-[7pt] text-slate-400">{l.code}</p>}
        </td>
        <td className="py-2 pr-2 text-right tabular-nums">{l.qty}</td>
        <td className="py-2 pr-3 text-slate-600">{l.uom}</td>
        {doc.showPrices && <td className="py-2 pr-3 text-right tabular-nums">{l.rate}</td>}
        {doc.showPrices && <td className="py-2 pr-3 text-right font-medium tabular-nums text-slate-900">{l.amount}</td>}
      </tr>
    );
  };

  // Voucher breakdown
  const entriesHead = (
    <thead data-m="entries-head">
      <tr style={{ backgroundColor: accent, color: ink }}>
        <th className="w-9 py-2 pl-3 text-left text-[7.5pt] font-semibold uppercase tracking-wider">No.</th>
        <th className="w-[38%] py-2 pr-2 text-left text-[7.5pt] font-semibold uppercase tracking-wider">Particulars</th>
        <th className="py-2 pr-2 text-left text-[7.5pt] font-semibold uppercase tracking-wider">Narration</th>
        <th className="w-28 py-2 pr-3 text-right text-[7.5pt] font-semibold uppercase tracking-wider">Amount ({doc.currency ?? 'KWD'})</th>
      </tr>
    </thead>
  );
  const entryRow = (i: number) => {
    const e = entries[i];
    if (!e) return null;
    return (
      <tr key={i} className="break-inside-avoid border-b border-slate-200 align-top" style={i % 2 ? { backgroundColor: tint } : undefined}>
        <td className="py-2 pl-3 tabular-nums text-slate-500">{i + 1}</td>
        <td className="py-2 pr-2 font-medium text-slate-900">{e.particulars}</td>
        <td className="whitespace-pre-line py-2 pr-2 text-slate-600">{e.narration}</td>
        <td className="py-2 pr-3 text-right font-medium tabular-nums text-slate-900">{e.amount}</td>
      </tr>
    );
  };

  // Everything from the totals to the signatures stays together on the last page, so the signatures never stand
  // alone on a page.
  const tail = (
    <>
      {/* Totals, with the amount in words and notes beside them */}
      {doc.showPrices && doc.total !== undefined && (
        <section className="mt-3 grid grid-cols-[1fr_78mm] items-start gap-6">
          <div className="space-y-3 pt-1">
            {doc.amountInWords && (
              <div><Label>Amount in words</Label><p className="mt-0.5 font-medium italic text-slate-700">{doc.amountInWords}</p></div>
            )}
            {notesBlock}
            {doc.bank && (
              <div className="rounded-md border border-slate-200 px-3 py-2">
                <Label>Bank details</Label>
                <dl className="mt-1 grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5 text-[8.5pt]">
                  <dt className="text-slate-500">Bank</dt><dd className="font-medium text-slate-800">{doc.bank.bankName}</dd>
                  <dt className="text-slate-500">Account name</dt><dd className="font-medium text-slate-800">{doc.bank.accountName}</dd>
                  <dt className="text-slate-500">Account no.</dt><dd className="font-mono font-medium text-slate-800">{doc.bank.accountNumber}</dd>
                  {doc.bank.iban && <><dt className="text-slate-500">IBAN</dt><dd className="font-mono font-medium text-slate-800">{doc.bank.iban}</dd></>}
                </dl>
              </div>
            )}
          </div>
          <div className="overflow-hidden rounded-md border border-slate-200">
            {doc.subtotals?.map(([k, v]) => (
              <div key={k} className="flex justify-between gap-4 border-b border-slate-200 px-3 py-1.5 text-slate-600"><span>{k}</span><span className="whitespace-nowrap tabular-nums">{v}</span></div>
            ))}
            <div className="flex items-baseline justify-between gap-4 px-3 py-2.5" style={{ backgroundColor: accent, color: ink }}>
              <span className="text-[8pt] font-semibold uppercase tracking-wider">{doc.totalLabel ?? 'Total'}</span>
              <span className="whitespace-nowrap text-[12pt] font-bold tabular-nums">{doc.total}</span>
            </div>
            {doc.totals?.map(([k, v]) => (
              <div key={k} className="flex justify-between gap-4 border-t border-slate-200 px-3 py-1.5 text-slate-600"><span>{k}</span><span className="whitespace-nowrap text-right tabular-nums">{v}</span></div>
            ))}
          </div>
        </section>
      )}
      {!(doc.showPrices && doc.total !== undefined) && notesBlock && <section className="mt-5">{notesBlock}</section>}

      {/* Terms */}
      {(doc.generalNote || doc.terms?.some(([, v]) => v)) && (
        <section className="mt-5">
          <p className="border-b pb-1 text-[8pt] font-semibold uppercase tracking-[0.12em]" style={{ color: accent, borderColor: soft }}>Terms and conditions</p>
          <dl className="mt-2 grid grid-cols-[38mm_1fr] gap-x-4 gap-y-1">
            {doc.terms?.filter(([, v]) => v).map(([k, v]) => (
              <div key={k} className="contents"><dt className="font-semibold text-slate-700">{k}</dt><dd className="whitespace-pre-line text-slate-600">{v}</dd></div>
            ))}
            {doc.generalNote && (
              <div className="contents"><dt className="font-semibold text-slate-700">General notes</dt><dd className="whitespace-pre-line text-[8.5pt] text-slate-600">{doc.generalNote}</dd></div>
            )}
          </dl>
        </section>
      )}

      {doc.closing && <p className="mt-4 text-slate-700">{doc.closing}</p>}
      {doc.signOff && (
        <div className="mt-2 text-slate-700"><p>Yours sincerely,</p><p className="mt-1 font-semibold text-slate-900">{company.name}</p></div>
      )}

      {/* Signatures sit above the footer */}
      <section className="mt-auto grid grid-cols-2 gap-16 pt-8">
        {doc.signatures.map((s) => (
          <div key={s} className="border-t border-slate-400 pt-1.5 text-[8pt] text-slate-500">{s}</div>
        ))}
      </section>
    </>
  );

  const footer = (
    <footer data-m="foot" className="bg-white px-[14mm] pb-[2mm] pt-[4mm] text-center text-[7.5pt] text-slate-500">
      <div className="border-t pt-2" style={{ borderColor: soft }}>
        {branding?.printFooter && <p className="whitespace-pre-line text-[8pt] text-slate-600">{branding.printFooter}</p>}
        <p className={branding?.printFooter ? 'mt-1' : undefined}>
          {[company.name, company.address, contact].filter(Boolean).join('  |  ')}
        </p>
      </div>
    </footer>
  );

  const allLines = Array.from({ length: lines.length + blanks }, (_, i) => i);
  const allEntries = entries.map((_, i) => i);
  // Until the parts are measured (the first layout pass), everything sits on one page. Cuts measured for an earlier
  // version of the document (more voucher rows than it has now) are not used; it is measured again straight after.
  const current = sheets?.every((p) => p.entries.every((i) => i < entries.length) && p.lines.every((i) => i < allLines.length));
  const pages = sheets && current ? sheets : [{ top: true, lines: allLines, entries: allEntries, tail: true }];

  return (
    <div className="relative mx-auto max-w-[210mm] text-[9.5pt] leading-snug text-slate-800" style={keepColour}>
      <style>{SHEET_CSS}</style>
      {pages.map((p, n) => (
        // Paper stays white with dark text in both themes; @page has no margins, so each page is the whole sheet.
        <section key={n} className="doc-sheet relative mb-6 flex h-[297mm] flex-col overflow-hidden bg-white shadow-lg last:mb-0 print:mb-0 print:break-after-page print:shadow-none print:last:break-after-auto">
          <div className="h-2 shrink-0" style={{ backgroundColor: accent }} />
          {doc.cancelled && (
            <div className="pointer-events-none absolute inset-0 flex items-center justify-center text-[64pt] font-black uppercase tracking-widest text-red-500/15 -rotate-12">Cancelled</div>
          )}
          <div className={cn('flex flex-1 flex-col px-[14mm] pb-[3mm]', p.top ? 'pt-[7mm]' : 'pt-[3mm]')}>
            {p.top && letterhead}
            {p.lines.length > 0 && (
              <table className="mt-4 w-full border-collapse">{linesHead}<tbody>{p.lines.map(lineRow)}</tbody></table>
            )}
            {p.entries.length > 0 && (
              <table className="mt-4 w-full border-collapse">{entriesHead}<tbody>{p.entries.map(entryRow)}</tbody></table>
            )}
            {p.tail && <div className="flex flex-1 flex-col">{tail}</div>}
          </div>
          {footer}
          <div className="h-1 shrink-0" style={{ backgroundColor: accent }} />
        </section>
      ))}

      {/* Measured copy of every part, laid out at the page's width, that decides where the pages are cut. */}
      <div ref={measureRef} aria-hidden className="pointer-events-none invisible absolute left-0 top-0 w-[210mm] print:hidden">
        <div className="px-[14mm]">
          <div data-m="top" className="flow-root">{letterhead}</div>
          <table data-m="lines" className="mt-4 w-full border-collapse">{linesHead}<tbody>{allLines.map(lineRow)}</tbody></table>
          <table data-m="entries" className="mt-4 w-full border-collapse">{entriesHead}<tbody>{allEntries.map(entryRow)}</tbody></table>
          <div data-m="tail" className="flow-root">{tail}</div>
        </div>
        {footer}
      </div>
    </div>
  );
}
