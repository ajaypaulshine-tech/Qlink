import { useEffect, useRef, useState, type ChangeEvent } from 'react';
import { ImagePlus, Trash2 } from 'lucide-react';
import { useAuthStore } from '@/store/authStore';
import { Card, CardBody, CardHeader } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { Input } from '@/components/ui/Input';
import { Select } from '@/components/ui/Select';
import { useToast } from '@/components/feedback/ToastContext';
import type { AccountsSettings, PrintBranding } from '@/types/accounts';
import { useChart, usePrintCompany } from '../hooks/useAccounts';
import { printBank, printableBanks } from './bank';
import { DEFAULT_ACCENT, DocumentTemplate } from './DocumentTemplate';
import { PRINT_KINDS, sampleDoc, type PrintKind } from './sampleDocs';

/** The backend keeps a logo up to about 300 KB (stored as a data URL). */
const LOGO_MAX_BYTES = 300 * 1024;
const LOGO_TYPES = ['image/png', 'image/jpeg', 'image/svg+xml', 'image/webp'];
const HEADER_MAX = 500;
const FOOTER_MAX = 1000;
/** Corporate colours offered as one-click choices; any colour can still be picked. */
const SWATCHES = [DEFAULT_ACCENT, '#0f4c81', '#0e7490', '#166534', '#7f1d1d', '#5b21b6', '#334155', '#b45309'];
/** The A4 page (210 mm ≈ 794 px) shown at this scale in the preview. */
const PREVIEW_SCALE = 0.62;

function readAsDataUrl(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(file);
  });
}

/**
 * Logo, header line, footer text and brand colour printed on every accounts document, with a live preview of
 * each document type. Everything is optional; an empty field simply leaves that part off the page.
 */
export function PrintBrandingCard({ settings, canEdit, onSave }: {
  settings: AccountsSettings;
  canEdit: boolean;
  onSave: (patch: PrintBranding) => Promise<void>;
}) {
  const toast = useToast();
  const { user } = useAuthStore();
  const { data: company } = usePrintCompany();
  const { data: chart = [] } = useChart();
  const bankAccounts = printableBanks(chart);
  const fileRef = useRef<HTMLInputElement>(null);
  const [form, setForm] = useState<PrintBranding>({});
  const [kind, setKind] = useState<PrintKind>('invoice');
  const [saving, setSaving] = useState(false);

  const saved: PrintBranding = {
    printLogo: settings.printLogo, printHeader: settings.printHeader, printFooter: settings.printFooter, printAccent: settings.printAccent,
    printBankAccountId: settings.printBankAccountId,
  };
  useEffect(() => setForm(saved), [settings.printLogo, settings.printHeader, settings.printFooter, settings.printAccent, settings.printBankAccountId]); // eslint-disable-line react-hooks/exhaustive-deps
  const dirty = (Object.keys(saved) as Array<keyof PrintBranding>).some((k) => (form[k] || undefined) !== (saved[k] || undefined));
  const set = (patch: PrintBranding) => setForm((f) => ({ ...f, ...patch }));

  async function pickLogo(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;
    if (!LOGO_TYPES.includes(file.type)) return toast.error('Unsupported image', 'Use a PNG, JPEG, SVG or WebP file.');
    if (file.size > LOGO_MAX_BYTES) return toast.error('Logo too large', 'Keep the logo under 300 KB.');
    set({ printLogo: await readAsDataUrl(file) });
  }

  async function save() {
    setSaving(true);
    try {
      await onSave({
        printLogo: form.printLogo || undefined,
        printHeader: form.printHeader?.trim() || undefined,
        printFooter: form.printFooter?.trim() || undefined,
        printAccent: form.printAccent && form.printAccent !== DEFAULT_ACCENT ? form.printAccent : undefined,
        printBankAccountId: form.printBankAccountId || undefined,
      });
    } finally {
      setSaving(false);
    }
  }

  const accent = form.printAccent || DEFAULT_ACCENT;
  const printCompany = {
    name: company?.name ?? user?.companyName ?? 'Your company',
    address: [company?.address, company?.city, company?.state, company?.country].filter(Boolean).join(', '),
    phone: company?.phone, email: company?.email, registrationNumber: company?.registrationNumber,
  };
  const previewBank = printBank(chart, form.printBankAccountId, printCompany.name);

  return (
    <Card className="lg:col-span-2">
      <CardHeader title="Document design"
        subtitle="Logo, header, footer and colour printed on quotations, invoices, bills, vouchers and notes. All optional." />
      <CardBody className="grid grid-cols-1 gap-6 xl:grid-cols-[340px_1fr]">
        <div className="space-y-5">
          <div>
            <p className="form-label">Logo</p>
            <div className="flex items-center gap-3">
              <div className="grid h-20 w-32 shrink-0 place-items-center overflow-hidden rounded-lg border border-dashed border-surface-300 bg-white p-2 dark:border-surface-600">
                {form.printLogo
                  ? <img src={form.printLogo} alt="Logo" className="max-h-full max-w-full object-contain" />
                  : <span className="text-xs text-surface-400">No logo</span>}
              </div>
              {canEdit && (
                <div className="flex flex-col gap-2">
                  <Button variant="outline" size="sm" onClick={() => fileRef.current?.click()}><ImagePlus className="h-4 w-4" /> {form.printLogo ? 'Replace' : 'Upload'}</Button>
                  {form.printLogo && <Button variant="ghost" size="sm" onClick={() => set({ printLogo: undefined })}><Trash2 className="h-4 w-4" /> Remove</Button>}
                </div>
              )}
              <input ref={fileRef} type="file" accept={LOGO_TYPES.join(',')} className="hidden" onChange={pickLogo} />
            </div>
            <p className="mt-1.5 text-xs text-surface-500">PNG, JPEG, SVG or WebP, up to 300 KB. A wide logo on a transparent background prints best. Without one, documents use the company logo from Configuration, Branding.</p>
          </div>

          <Input label="Header line" value={form.printHeader ?? ''} maxLength={HEADER_MAX} disabled={!canEdit}
            placeholder="e.g. Electrical and MEP contractors since 1998" hint="Shown under the company name."
            onChange={(e) => set({ printHeader: e.target.value })} />

          <div>
            <label htmlFor="print-footer" className="form-label">Footer</label>
            <textarea id="print-footer" rows={3} maxLength={FOOTER_MAX} className="form-input" disabled={!canEdit} value={form.printFooter ?? ''}
              placeholder="e.g. Bank: National Bank of Kuwait, IBAN KW00 NBOK 0000 0000 0000 0000 0000. Thank you for your business."
              onChange={(e) => set({ printFooter: e.target.value })} />
            <p className="mt-1.5 text-xs text-surface-500">Printed at the bottom of every document, above the company contact line.</p>
          </div>

          <Select label="Bank details on invoices" value={form.printBankAccountId ?? ''} disabled={!canEdit}
            onChange={(e) => set({ printBankAccountId: e.target.value || undefined })}
            options={[{ label: bankAccounts.length ? `Automatic (${bankAccounts[0]!.name})` : 'No bank account yet', value: '' }, ...bankAccounts.map((a) => ({
              label: `${a.name} · ${a.bankDetails!.bankName}${a.bankDetails!.iban ? ` · ${a.bankDetails!.iban}` : ''}`, value: a.id,
            }))]}
            hint={bankAccounts.length ? 'Bank, account number and IBAN print on invoices and quotations, so customers know where to pay. Automatic uses your first bank account.'
              : 'Add a bank account under Banking first; its details can then print on invoices.'} />

          <div>
            <p className="form-label">Brand colour</p>
            <div className="flex flex-wrap items-center gap-2">
              {SWATCHES.map((c) => (
                <button key={c} type="button" disabled={!canEdit} aria-label={`Use colour ${c}`} onClick={() => set({ printAccent: c })}
                  className={`h-7 w-7 rounded-full ring-offset-2 ring-offset-white transition dark:ring-offset-surface-900 ${accent.toLowerCase() === c ? 'ring-2 ring-brand-500' : 'hover:scale-110'}`}
                  style={{ backgroundColor: c }} />
              ))}
              <label className="relative h-7 w-7 cursor-pointer overflow-hidden rounded-full border border-surface-300 dark:border-surface-600" title="Custom colour">
                <input type="color" value={accent} disabled={!canEdit} onChange={(e) => set({ printAccent: e.target.value })} className="absolute -inset-2 h-12 w-12 cursor-pointer" />
              </label>
              <span className="font-mono text-xs text-surface-500">{accent}</span>
            </div>
          </div>

          {canEdit && (
            <div className="flex gap-2 border-t border-surface-200 pt-4 dark:border-surface-700">
              <Button onClick={() => void save().then(() => toast.success('Document design saved')).catch((err) => toast.error('Could not save', err instanceof Error ? err.message : ''))}
                loading={saving} disabled={!dirty}>Save design</Button>
              <Button variant="ghost" disabled={!dirty} onClick={() => setForm(saved)}>Discard changes</Button>
            </div>
          )}
        </div>

        <div className="min-w-0">
          <div className="mb-3 flex items-end justify-between gap-3">
            <div className="w-64">
              <Select label="Preview" value={kind} onChange={(e) => setKind(e.target.value as PrintKind)}
                options={PRINT_KINDS.map((k) => ({ value: k.id, label: k.label }))} />
            </div>
            <p className="pb-2 text-xs text-surface-500">Sample data. {dirty ? 'Showing unsaved changes.' : 'Matches what prints today.'}</p>
          </div>
          <div className="overflow-auto rounded-xl bg-surface-100 p-4 dark:bg-surface-800" style={{ maxHeight: 720 }}>
            {/* The page is laid out at full A4 size, then scaled; the wrapper reserves the scaled height. */}
            <div className="mx-auto" style={{ width: `${210 * PREVIEW_SCALE}mm`, height: `${297 * PREVIEW_SCALE}mm` }}>
              <div className="origin-top-left" style={{ width: '210mm', transform: `scale(${PREVIEW_SCALE})` }}>
                <DocumentTemplate doc={sampleDoc(kind, previewBank)} company={printCompany} branding={form} />
              </div>
            </div>
          </div>
        </div>
      </CardBody>
    </Card>
  );
}
