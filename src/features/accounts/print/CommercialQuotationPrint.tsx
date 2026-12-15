import type { ReactNode } from 'react';
import { differenceInCalendarDays, parseISO } from 'date-fns';
import type { Company } from '@/types/company';
import type { Quotation } from '@/types/accounts';
import { formatKwd, formatQty } from '@/lib/money';
import { kwdInWords } from '@/lib/amountInWords';
import { formatDate } from '@/utils/date';
import { QUOTATION_CLOSING } from '../sales/quotationText';

/** Minimum item rows, so a short quotation keeps the sheet's shape. */
const MIN_ROWS = 5;

/** Shaded rows keep their colour when printed. */
const keepColour = { WebkitPrintColorAdjust: 'exact', printColorAdjust: 'exact' } as const;

const cell = 'border border-slate-500 px-1.5 py-1 align-middle';
const label = `${cell} text-[8pt] font-semibold whitespace-nowrap`;
const band = 'bg-[#c6e6f5]';
const strongBand = 'bg-[#8fd0ee]';

function Row({ shaded, children }: { shaded?: 'band' | 'strong'; children: ReactNode }) {
  return <tr className={shaded === 'strong' ? strongBand : shaded === 'band' ? band : undefined} style={shaded ? keepColour : undefined}>{children}</tr>;
}

interface Props {
  quotation: Quotation;
  company?: Company;
  companyName?: string;
  customerName: string;
  customerAddress?: string;
}

/**
 * The client's commercial quotation sheet (A4): bordered grid, blue bands, KWD columns and the net amount in words.
 * Built only from customer-safe fields; no cost or margin can reach it (BR-SAL-05).
 */
export function CommercialQuotationPrint({ quotation: q, company, companyName, customerName, customerAddress }: Props) {
  const subtotal = q.total + q.discount;
  const validDays = differenceInCalendarDays(parseISO(q.validUntil), parseISO(q.date));
  const validity = `${validDays} day${validDays === 1 ? '' : 's'} from the quotation date (until ${formatDate(q.validUntil)})`;
  const blanks = Math.max(MIN_ROWS - q.lines.length, 0);
  const kwd = (fils: number) => (
    <span className="flex justify-between gap-2 tabular-nums"><span>KWD</span><span>{fils ? formatKwd(fils, { code: false }) : '-'}</span></span>
  );
  const terms: Array<[string, string | undefined]> = [
    ['Delivery lead time:', q.deliveryLeadTime],
    ['Validity', validity],
    ['Payment Terms:', q.paymentTerms],
    ['General Notes :', q.notes],
  ];

  return (
    <article className="relative mx-auto min-h-[297mm] max-w-[210mm] bg-white p-[10mm] text-[9.5pt] text-slate-900 shadow-lg print:shadow-none">
      <header className="mb-3 flex items-end justify-between gap-6">
        <div>
          <h1 className="text-lg font-bold">{company?.name ?? companyName}</h1>
          <p className="text-[8.5pt] text-slate-600">{[company?.address, company?.city, company?.country].filter(Boolean).join(', ')}</p>
          <p className="text-[8.5pt] text-slate-600">{company?.phone}{company?.email ? ` · ${company.email}` : ''}{company?.registrationNumber ? ` · CR: ${company.registrationNumber}` : ''}</p>
        </div>
      </header>

      <table className="w-full table-fixed border-collapse">
        <colgroup>
          <col className="w-[15%]" /><col className="w-[31%]" /><col className="w-[11%]" /><col className="w-[12%]" /><col className="w-[13%]" /><col className="w-[18%]" />
        </colgroup>
        <tbody>
          <Row>
            <td className={label}>Doc. No.</td>
            <td className={`${cell} text-center font-mono`}>{q.number}</td>
            <td className={`${cell} text-center text-[8.5pt] font-semibold`} colSpan={2}>Date</td>
            <td className={`${cell} text-center`} colSpan={2}>{formatDate(q.date)}</td>
          </Row>
          <Row shaded="band">
            <td className={label}>To: M/s.</td>
            <td className={`${cell} text-[10.5pt] font-bold`} colSpan={5}>{customerName}</td>
          </Row>
          <Row>
            <td className={label}>Address:</td>
            <td className={cell} colSpan={5}>{customerAddress}</td>
          </Row>
          <Row shaded="band">
            <td className={label}>Attn:</td>
            <td className={`${cell} font-bold`}>{q.attention}</td>
            <td className={`${cell} text-[8.5pt]`} colSpan={2}>Tel / Email:</td>
            <td className={cell} colSpan={2}>{q.contact}</td>
          </Row>
          <Row>
            <td className={`${label} py-3 text-center`}>Doc.Title</td>
            <td className={`${cell} py-3`} colSpan={5}>{q.docTitle}</td>
          </Row>
          <Row>
            <td className={label}>RFQRef.</td>
            <td className={cell}>{q.reference}</td>
            <td className={`${cell} text-[8.5pt]`}>RFQ Date</td>
            <td className={`${cell} whitespace-nowrap`}>{q.rfqDate ? formatDate(q.rfqDate) : ''}</td>
            <td className={`${label} text-right`}>Quote by</td>
            <td className={cell}>{q.quoteBy}</td>
          </Row>
          <Row shaded="band">
            <td className={`${cell} text-center text-[13pt] font-bold tracking-wide`} colSpan={5}>COMMERCIAL QUOTATION</td>
            <td className={`${cell} text-center font-bold`}>{q.number}</td>
          </Row>
          <Row>
            {['Sl. No.', 'Description', 'Quantity', 'Unit', 'Unit Price', 'Ext. Price (KWD)'].map((h) => (
              <th key={h} className={`${cell} text-center text-[8.5pt] font-semibold`}>{h}</th>
            ))}
          </Row>
          {q.lines.map((l, i) => (
            <Row key={l.id}>
              <td className={`${cell} text-center`}>{i + 1}</td>
              <td className={cell}>{l.nameEn}</td>
              <td className={`${cell} text-center tabular-nums`}>{formatQty(l.qty)}</td>
              <td className={`${cell} text-center`}>{l.uom}</td>
              <td className={`${cell} text-right tabular-nums`}>{formatKwd(l.rate, { code: false })}</td>
              <td className={cell}>{kwd(l.amount)}</td>
            </Row>
          ))}
          {Array.from({ length: blanks }, (_, i) => (
            <Row key={`blank-${i}`}>
              <td className={`${cell} h-6 text-center text-slate-400`}>{q.lines.length + i + 1}</td>
              <td className={cell} /><td className={cell} /><td className={cell} /><td className={cell} />
              <td className={cell}>{kwd(0)}</td>
            </Row>
          ))}
          <Row shaded="strong">
            <td className={label} colSpan={2}>Total Amount (KWD)</td>
            <td className={`${cell} text-right font-bold tabular-nums`} colSpan={4}>KWD {formatKwd(subtotal, { code: false })}</td>
          </Row>
          <Row>
            <td className={label} colSpan={2}>Discount / RoundOff</td>
            <td className={`${cell} text-right tabular-nums`} colSpan={4}>{q.discount ? `KWD -${formatKwd(q.discount, { code: false })}` : ''}</td>
          </Row>
          <Row shaded="strong">
            <td className={label}>Net Amount (KWD)</td>
            <td className={`${cell} text-center text-[8.5pt] font-bold`} colSpan={4}>{kwdInWords(q.total)}</td>
            <td className={`${cell} text-right font-bold tabular-nums`}>KWD {formatKwd(q.total, { code: false })}</td>
          </Row>
          <Row>
            <td className={`${label} text-center`}>General Note :</td>
            <td className={`${cell} whitespace-pre-line text-[8.5pt] leading-snug`} colSpan={5}>{q.generalNote}</td>
          </Row>
          {terms.map(([k, v]) => (
            <Row key={k} shaded="band">
              <td className={label} colSpan={2}>{k}</td>
              <td className={`${cell} whitespace-pre-line`} colSpan={4}>{v}</td>
            </Row>
          ))}
          <Row>
            <td className={`${cell} py-2 text-[9pt] leading-snug`} colSpan={6}>
              {QUOTATION_CLOSING}{q.quoteBy ? ` ${q.quoteBy}` : ''}{q.quoteBy && company?.phone ? ` on ${company.phone}` : ''}.
            </td>
          </Row>
          <Row>
            <td className={`${cell} pb-14 pt-2 align-top`} colSpan={6}>
              Yours Sincerely,
              <p className="mt-1 font-semibold">{company?.name ?? companyName}</p>
            </td>
          </Row>
        </tbody>
      </table>
    </article>
  );
}
