import { useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { ArrowLeft, Languages, Plus } from 'lucide-react';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { PageHeader } from '@/components/common/PageHeader';
import { Card, CardBody } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { Input } from '@/components/ui/Input';
import { Select } from '@/components/ui/Select';
import { Dialog } from '@/components/ui/Dialog';
import { PageLoader } from '@/components/feedback/PageLoader';
import { StatCard } from '@/components/ui/StatCard';
import { Tabs } from '@/components/ui/Tabs';
import { DataTable, type Column } from '@/components/tables/DataTable';
import { useToast } from '@/components/feedback/ToastContext';
import { codeField, requiredText } from '@/lib/validation';
import { formatDate } from '@/utils/date';
import { formatKwd, sumFils, valueOf, type Fils, type Qty } from '@/lib/money';
import type { Item, StockMovement, Vehicle } from '@/types/accounts';
import { itemService } from '@/services/accounts';
import { useItemLedger, useItems, useSaveItem, useVendors } from '../hooks/useAccounts';
import { useAccountsAccess } from '../hooks/useAccountsAccess';
import { ArabicText, DecimalInput, DocStatus, Kwd, QtyText } from '../components/Money';
import { ACC, Field } from '../components/shared';
import { sourcePath } from '../components/paths';
import { useFeatureAccess } from '@/features/modules/hooks/useModules';
import { AdjustmentList } from './AdjustmentPages';
import { LowStockList } from './LowStockList';
import { MaterialIssueList } from './MaterialIssuePages';
import { VehicleFormDialog, VehicleList } from './VehiclesTab';

const ARABIC = /[؀-ۿ]/;

const TABS = [
  { id: 'items', label: 'Items' },
  { id: 'adjustments', label: 'Stock Adjustments' },
  { id: 'issues', label: 'Material Issues' },
  { id: 'vehicles', label: 'Vehicles' },
];

/** Item master with live stock and valuation (BR-INV-01), and stock adjustments (BR-INV-02). */
export function InventoryPage() {
  const reorderOn = useFeatureAccess().isFeatureEnabled('accounts.reorder');
  const { tab = 'items' } = useParams<{ tab?: string }>();
  const navigate = useNavigate();
  const { canManage } = useAccountsAccess();
  const [search, setSearch] = useState('');
  const [kind, setKind] = useState('');
  const [level, setLevel] = useState<'' | 'in' | 'out'>('');
  const [dialog, setDialog] = useState<{ open: boolean; item?: Item }>({ open: false });
  const [vehicleDialog, setVehicleDialog] = useState<{ open: boolean; vehicle?: Vehicle }>({ open: false });
  const { data = [], isLoading, error, refetch } = useItems({ search: search || undefined, kind: (kind || undefined) as Item['kind'] | undefined });
  const stock = data.filter((i) => i.kind === 'STOCK');
  const totalValue = sumFils(stock.map((i) => valueOf(i.stockQty, i.avgCost)));
  const outOfStock = stock.filter((i) => i.stockQty <= 0);
  // The stock level filter narrows the table only (stock items; services hold no stock), so the cards keep the totals.
  const rows = level === 'out' ? outOfStock : level === 'in' ? stock.filter((i) => i.stockQty > 0) : data;

  // Services hold no stock (shown as "-"): no sort value, so they go after every stock item in both directions
  // instead of mixing in with the items at zero.
  const stockSort = (r: Item, v: number) => (r.kind === 'STOCK' ? v : null);
  const columns: Column<Item>[] = [
    { key: 'code', header: 'Code', sortable: true, sortValue: (r) => r.code, accessor: (r) => <span className="font-mono text-xs font-medium text-surface-900">{r.code}</span> },
    { key: 'nameEn', header: 'Name (English)', sortable: true, sortValue: (r) => r.nameEn, accessor: (r) => r.nameEn },
    { key: 'nameAr', header: 'Name (Arabic)', headerClassName: 'text-right', accessor: (r) => <ArabicText>{r.nameAr}</ArabicText> },
    { key: 'kind', header: 'Type', accessor: (r) => (r.kind === 'STOCK' ? 'Stock' : 'Service') },
    { key: 'selling', header: 'Selling', className: 'text-right', headerClassName: 'text-right', sortable: true, sortValue: (r) => r.sellingPrice, accessor: (r) => <Kwd value={r.sellingPrice} /> },
    { key: 'stock', header: 'In stock', className: 'text-right', headerClassName: 'text-right', sortable: true, sortValue: (r) => stockSort(r, r.stockQty), accessor: (r) => (r.kind === 'STOCK' ? <QtyText value={r.stockQty} uom={r.uom} /> : '-') },
    { key: 'avg', header: 'Avg cost', className: 'text-right', headerClassName: 'text-right', accessor: (r) => (r.kind === 'STOCK' ? <Kwd value={r.avgCost} /> : '-') },
    { key: 'value', header: 'Stock value', className: 'text-right', headerClassName: 'text-right', sortable: true, sortValue: (r) => stockSort(r, valueOf(r.stockQty, r.avgCost)), accessor: (r) => (r.kind === 'STOCK' ? <Kwd value={valueOf(r.stockQty, r.avgCost)} /> : '-') },
    { key: 'status', header: 'Status', accessor: (r) => <DocStatus status={r.status} /> },
    ...(canManage ? [{ key: 'edit', header: '', accessor: (r: Item) => <Button size="xs" variant="ghost" onClick={(e) => { e.stopPropagation(); setDialog({ open: true, item: r }); }}>Edit</Button> }] : []),
  ];

  return (
    <div className="page-container">
      <PageHeader title="Inventory" subtitle="Items with English and Arabic names, live stock and KWD valuation, and company vehicles"
        breadcrumbs={[{ label: 'Accounts' }, { label: 'Inventory' }]}
        action={canManage && (tab === 'adjustments'
          ? <Button leftIcon={<Plus className="h-4 w-4" />} onClick={() => navigate(`${ACC}/inventory/adjustments/new`)}>New adjustment</Button>
          : tab === 'issues'
            ? <Button leftIcon={<Plus className="h-4 w-4" />} onClick={() => navigate(`${ACC}/inventory/issues/new`)}>Issue to job</Button>
            : tab === 'vehicles'
              ? <Button leftIcon={<Plus className="h-4 w-4" />} onClick={() => setVehicleDialog({ open: true })}>Add vehicle</Button>
              : <Button leftIcon={<Plus className="h-4 w-4" />} onClick={() => setDialog({ open: true })}>New item</Button>)} />
      <Tabs tabs={reorderOn ? [...TABS, { id: 'low-stock', label: 'Low stock' }] : TABS} activeTab={tab} onChange={(t) => navigate(`${ACC}/inventory/${t}`, { replace: true })} />
      {tab === 'adjustments' ? <AdjustmentList /> : tab === 'issues' ? <MaterialIssueList /> : tab === 'vehicles' ? <VehicleList onEdit={(vehicle) => setVehicleDialog({ open: true, vehicle })} /> : tab === 'low-stock' && reorderOn ? <LowStockList /> : <>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <StatCard title="Stock items" value={stock.length} />
        <StatCard title="Items out of stock" value={outOfStock.length} subtitle={level === 'out' ? 'Showing these below' : 'Select to list them'}
          onClick={() => setLevel(level === 'out' ? '' : 'out')} />
        <StatCard title="Stock value" value={formatKwd(totalValue)} subtitle="At weighted average cost" />
      </div>
      <div className="flex flex-wrap gap-3">
        <div className="w-64"><Input placeholder="Search code or name (EN / AR)" value={search} maxLength={50} onChange={(e) => setSearch(e.target.value)} aria-label="Search items" /></div>
        <div className="w-40"><Select value={kind} onChange={(e) => setKind(e.target.value)} options={[{ label: 'All types', value: '' }, { label: 'Stock', value: 'STOCK' }, { label: 'Service', value: 'SERVICE' }]} aria-label="Type" /></div>
        <div className="w-44"><Select value={level} onChange={(e) => setLevel(e.target.value as '' | 'in' | 'out')} aria-label="Stock level"
          options={[{ label: 'All stock levels', value: '' }, { label: 'In stock', value: 'in' }, { label: 'Out of stock', value: 'out' }]} /></div>
      </div>
      <DataTable data={rows} columns={columns} keyExtractor={(r) => r.id} loading={isLoading} error={error ? (error as Error).message : null} onRetry={refetch}
        onRowClick={(r) => navigate(`${ACC}/inventory/items/${r.id}`)}
        emptyState={level === 'out' ? { title: 'Nothing out of stock', description: 'Every stock item has quantity on hand.' } : level === 'in' ? { title: 'No stock items in stock' } : { title: 'No items yet' }} />
      </>}
      <ItemFormDialog open={dialog.open} item={dialog.item} onClose={() => setDialog({ open: false })} />
      <VehicleFormDialog open={vehicleDialog.open} vehicle={vehicleDialog.vehicle} onClose={() => setVehicleDialog({ open: false })} />
    </div>
  );
}

const schema = z.object({
  code: codeField('Item code', 2, 30),
  nameEn: requiredText('English name', { min: 2, max: 120 }),
  nameAr: requiredText('Arabic name', { min: 2, max: 120 }).refine((v) => ARABIC.test(v), 'Enter the name in Arabic script'),
  kind: z.enum(['STOCK', 'SERVICE']),
  uom: requiredText('Unit', { max: 10 }),
  status: z.enum(['ACTIVE', 'INACTIVE']),
});
type FormData = z.infer<typeof schema>;

function ItemFormDialog({ open, onClose, item }: { open: boolean; onClose: () => void; item?: Item }) {
  const toast = useToast();
  const save = useSaveItem();
  const reorderOn = useFeatureAccess().isFeatureEnabled('accounts.reorder');
  const { data: vendors = [] } = useVendors({ status: 'ACTIVE' });
  const [alert, setAlert] = useState(false);
  const [reorderLevel, setReorderLevel] = useState<Qty>(0);
  const [reorderQty, setReorderQty] = useState<Qty>(0);
  const [vendorId, setVendorId] = useState('');
  const [purchase, setPurchase] = useState<Fils>(0);
  const [selling, setSelling] = useState<Fils>(0);
  const [openingQty, setOpeningQty] = useState<Qty>(0);
  const [openingRate, setOpeningRate] = useState<Fils>(0);
  const { register, handleSubmit, reset, watch, getValues, setValue, formState: { errors, isSubmitting } } = useForm<FormData>({ resolver: zodResolver(schema), mode: 'onTouched' });
  const kind = watch('kind');
  // The Arabic name is filled from the English one; `auto` is the last suggestion, so a name the user typed is never replaced.
  const [auto, setAuto] = useState({ en: '', ar: '' });
  const [translating, setTranslating] = useState(false);
  const [translateError, setTranslateError] = useState('');
  const nameAr = watch('nameAr');

  useEffect(() => {
    if (!open) return;
    reset(item ? { code: item.code, nameEn: item.nameEn, nameAr: item.nameAr, kind: item.kind, uom: item.uom, status: item.status } : { code: '', nameEn: '', nameAr: '', kind: 'STOCK', uom: 'pcs', status: 'ACTIVE' });
    setPurchase(item?.purchasePrice ?? 0);
    setSelling(item?.sellingPrice ?? 0);
    setOpeningQty(0);
    setOpeningRate(0);
    setAlert(item?.reorderLevel !== undefined);
    setReorderLevel(item?.reorderLevel ?? 0);
    setReorderQty(item?.reorderQty ?? 0);
    setVendorId(item?.preferredVendorId ?? '');
    setAuto({ en: '', ar: '' });
    setTranslateError('');
  }, [open, item, reset]);

  async function suggestArabic(force: boolean) {
    const en = getValues('nameEn').trim();
    const ar = getValues('nameAr').trim();
    if (en.length < 2) return;
    if (!force && (en === auto.en || (ar && ar !== auto.ar))) return;
    setTranslating(true);
    setTranslateError('');
    try {
      const [suggestion = ''] = await itemService.translate([en]);
      setValue('nameAr', suggestion, { shouldValidate: true, shouldDirty: true });
      setAuto({ en, ar: suggestion });
    } catch (err) {
      setTranslateError(`${err instanceof Error ? err.message : 'Translation is not available.'} Type the Arabic name instead.`);
    } finally {
      setTranslating(false);
    }
  }

  async function onSubmit(data: FormData) {
    try {
      const reorder = reorderOn
        ? { reorderLevel: alert && data.kind === 'STOCK' ? reorderLevel : undefined, reorderQty: alert ? reorderQty || undefined : undefined, preferredVendorId: vendorId || undefined }
        : {};
      await save.mutateAsync({ id: item?.id, input: { ...data, purchasePrice: purchase, sellingPrice: selling, openingQty, openingRate: openingRate || purchase, ...reorder } });
      toast.success(item ? 'Item updated' : 'Item created', data.code);
      onClose();
    } catch (err) {
      toast.error('Could not save item', err instanceof Error ? err.message : '');
    }
  }

  return (
    <Dialog open={open} onClose={onClose} title={item ? 'Edit item' : 'New item'} size="lg" dismissible={!isSubmitting}
      footer={<><Button variant="outline" onClick={onClose} disabled={isSubmitting}>Cancel</Button><Button form="item-form" type="submit" loading={isSubmitting}>Save</Button></>}>
      <form id="item-form" noValidate onSubmit={handleSubmit(onSubmit)} className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Input label="Item code" required error={errors.code?.message} {...register('code')} />
        <Select label="Type" options={[{ label: 'Stock item', value: 'STOCK' }, { label: 'Service (no stock)', value: 'SERVICE' }]} {...register('kind')} />
        <Input label="Name (English)" required error={errors.nameEn?.message} {...register('nameEn', { onBlur: () => void suggestArabic(false) })} />
        <div>
          <div className="flex items-center justify-between gap-2">
            <label htmlFor="item-ar" className="form-label">Name (Arabic) <span className="text-danger-500">*</span></label>
            <button type="button" className="mb-1.5 inline-flex items-center gap-1 text-xs font-medium text-brand-600 hover:text-brand-700 disabled:text-surface-400"
              onClick={() => void suggestArabic(true)} disabled={translating}>
              <Languages className="h-3.5 w-3.5" />{translating ? 'Translating...' : 'Translate'}
            </button>
          </div>
          <input id="item-ar" dir="rtl" lang="ar" placeholder={translating ? 'Translating...' : undefined}
            className={`form-input font-arabic text-right ${errors.nameAr ? 'form-input-error' : ''}`} {...register('nameAr')} />
          {errors.nameAr ? <p className="form-error">{errors.nameAr.message}</p>
            : translateError ? <p className="mt-1 text-xs text-warning-700">{translateError}</p>
            : auto.ar && nameAr === auto.ar && <p className="mt-1 text-xs text-surface-400">Translated automatically. Check it before saving.</p>}
        </div>
        <Input label="Unit of measure" required error={errors.uom?.message} {...register('uom')} placeholder="pcs, m, box, job" />
        {item && <Select label="Status" options={[{ label: 'Active', value: 'ACTIVE' }, { label: 'Inactive', value: 'INACTIVE' }]} {...register('status')} />}
        <div>
          <label htmlFor="item-pp" className="form-label">Purchase price (KWD)</label>
          <DecimalInput id="item-pp" value={purchase} onValueChange={setPurchase} />
        </div>
        <div>
          <label htmlFor="item-sp" className="form-label">Selling price (KWD)</label>
          <DecimalInput id="item-sp" value={selling} onValueChange={setSelling} />
        </div>
        {!item && kind === 'STOCK' && (
          <>
            <div>
              <label htmlFor="item-oq" className="form-label">Opening stock</label>
              <DecimalInput id="item-oq" kind="qty" value={openingQty} onValueChange={setOpeningQty} />
            </div>
            <div>
              <label htmlFor="item-or" className="form-label">Opening cost per unit (KWD)</label>
              <DecimalInput id="item-or" value={openingRate || purchase} onValueChange={setOpeningRate} />
              <p className="mt-1 text-xs text-surface-400">Posted against Opening Balance Equity at the cut-over date.</p>
            </div>
          </>
        )}
        {reorderOn && kind === 'STOCK' && (
          <div className="sm:col-span-2 space-y-3 rounded-lg border border-surface-200 p-4">
            <label className="flex items-center gap-2 text-sm font-medium text-surface-800">
              <input type="checkbox" className="h-4 w-4 rounded border-surface-300" checked={alert} onChange={(e) => setAlert(e.target.checked)} />
              Alert me when stock runs low
            </label>
            {alert && (
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
                <div>
                  <label htmlFor="item-rl" className="form-label">Reorder level</label>
                  <DecimalInput id="item-rl" kind="qty" value={reorderLevel} onValueChange={setReorderLevel} />
                  <p className="mt-1 text-xs text-surface-400">Listed when stock + on order is this or less</p>
                </div>
                <div>
                  <label htmlFor="item-rq" className="form-label">Order quantity</label>
                  <DecimalInput id="item-rq" kind="qty" value={reorderQty} onValueChange={setReorderQty} />
                  <p className="mt-1 text-xs text-surface-400">0 = enough to reach twice the level</p>
                </div>
                <Select label="Usual vendor" value={vendorId} onChange={(e) => setVendorId(e.target.value)}
                  options={[{ label: 'None', value: '' }, ...vendors.map(({ party: v }) => ({ label: `${v.name} (${v.code})`, value: v.id }))]} />
              </div>
            )}
          </div>
        )}
        {item && <p className="sm:col-span-2 text-xs text-surface-400">Stock changes only through documents (bills, invoices, returns, adjustments), so it cannot be edited here.</p>}
      </form>
    </Dialog>
  );
}

/** Every movement of one item with a running balance (BR-INV-03). */
export function ItemLedgerPage() {
  const { id = '' } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { data: items = [] } = useItems();
  const item = items.find((i) => i.id === id);
  const { data: rows = [], isLoading } = useItemLedger(id);
  if (!item) return <PageLoader />;

  const columns: Column<StockMovement>[] = [
    { key: 'date', header: 'Date', accessor: (r) => formatDate(r.date) },
    { key: 'number', header: 'Document', accessor: (r) => <span className="font-medium">{r.number}</span> },
    { key: 'type', header: 'Type', accessor: (r) => r.docType.replace(/_/g, ' ').toLowerCase().replace(/^./, (c) => c.toUpperCase()) },
    { key: 'party', header: 'Party', accessor: (r) => r.partyName ?? '-' },
    { key: 'in', header: 'In', className: 'text-right', headerClassName: 'text-right', accessor: (r) => (r.qty > 0 ? <QtyText value={r.qty} /> : '') },
    { key: 'out', header: 'Out', className: 'text-right', headerClassName: 'text-right', accessor: (r) => (r.qty < 0 ? <QtyText value={-r.qty} /> : '') },
    { key: 'cost', header: 'Unit cost', className: 'text-right', headerClassName: 'text-right', accessor: (r) => <Kwd value={r.unitCost} /> },
    { key: 'balance', header: 'Balance', className: 'text-right font-medium', headerClassName: 'text-right', accessor: (r) => <QtyText value={r.balanceQty} uom={item.uom} /> },
  ];

  return (
    <div className="page-container">
      <div><Button variant="ghost" size="sm" leftIcon={<ArrowLeft className="h-4 w-4" />} onClick={() => navigate(`${ACC}/inventory`)}>Back</Button></div>
      <Card>
        <CardBody className="space-y-4">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <p className="font-mono text-xs text-surface-400">{item.code}</p>
              <h1 className="text-2xl font-bold text-surface-900">{item.nameEn}</h1>
              <ArabicText className="mt-1 text-lg text-surface-600 text-left">{item.nameAr}</ArabicText>
            </div>
            <DocStatus status={item.status} />
          </div>
          <div className="grid grid-cols-2 gap-4 md:grid-cols-5">
            <Field label="In stock">{item.kind === 'STOCK' ? <QtyText value={item.stockQty} uom={item.uom} /> : 'Service'}</Field>
            <Field label="Average cost"><Kwd value={item.avgCost} /></Field>
            <Field label="Stock value"><Kwd value={valueOf(item.stockQty, item.avgCost)} code /></Field>
            <Field label="Purchase price"><Kwd value={item.purchasePrice} /></Field>
            <Field label="Selling price"><Kwd value={item.sellingPrice} /></Field>
          </div>
        </CardBody>
      </Card>
      <DataTable data={rows} columns={columns} keyExtractor={(r) => r.id} loading={isLoading}
        onRowClick={(r) => { const p = sourcePath(r.docType, r.sourceId); if (p) navigate(p); }}
        emptyState={{ title: 'No movements yet' }} />
    </div>
  );
}
