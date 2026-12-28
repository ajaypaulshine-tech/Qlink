import { toKwdString } from '@/lib/money';
import { formatDate } from '@/utils/date';
import type { DueCustomer } from '@/types/accounts';

/** The reminder text for one customer: the company's template with {customer} {amount} {invoices} {company} filled. */
export function reminderText(template: string, customer: DueCustomer, company: string): string {
  const invoices = customer.invoices
    .map((i) => `- ${i.number} dated ${formatDate(i.docDate)}, due ${formatDate(i.dueDate)}: ${toKwdString(i.balance)} KWD`)
    .join('\n');
  return template
    .split('{customer}').join(customer.contactPerson || customer.name)
    .split('{amount}').join(toKwdString(customer.totalDue))
    .split('{invoices}').join(invoices)
    .split('{company}').join(company);
}

/**
 * A wa.me link that opens WhatsApp with the text ready to send. Kuwait numbers of 8 digits get the 965 country code;
 * without a phone number WhatsApp asks who to send it to.
 */
export function whatsappLink(phone: string | undefined, text: string): string {
  let digits = (phone ?? '').replace(/\D/g, '').replace(/^00/, '');
  if (digits.length === 8) digits = `965${digits}`;
  return `https://wa.me/${digits}?text=${encodeURIComponent(text)}`;
}
