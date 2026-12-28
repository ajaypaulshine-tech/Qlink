import { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useMutation, useQuery } from '@tanstack/react-query';
import { ShoppingCart } from 'lucide-react';
import { Button } from '@/components/ui/Button';
import { Select } from '@/components/ui/Select';
import { useToast } from '@/components/feedback/ToastContext';
import { DataTable, type Column } from '@/components/tables/DataTable';
import { reorderService } from '@/services/api/accounts';
import { lineAmount, sumFils } from '@/lib/money';
import type { LowStockItem } from '@/types/accounts';
import { useVendors } from '../hooks/useAccounts';
import { useAccountsAccess } from '../hooks/useAccountsAccess';
import { useFeatureAccess } from '@/features/modules/hooks/useModules';
import { DecimalInput, Kwd, QtyText } from '../components/Money';
import { ACC } from '../components/shared';

interface Pick { on: boolean; qty: number; vendorId: string }

/** Stock items at their reorder level; picked lines become draft purchase orders, one per vendor. */
export function LowStockList() {
  const toast = useToast();
  const navigate = useNavigate();
  const { canManage } = useAccountsAccess();
  const purchasesOn = useFeatureAccess().isFeatureEnabled('accounts.purchases');
  const { data = [], isLoading, error, refetch } = useQuery({ queryKey: ['accounts', 'reorder'], queryFn: () => reorderService.list(), staleTime: 0, refetchOnWindowFocus: true });
  const { data: vendors = [] } = useVendors({ status: 'ACTIVE' });
  const create = useMutation({ mutationFn: reorderService.createOrders });
  const [picks, setPicks] = useState<Record<string, Pick>>({});

  useEffect(() => {
    setPicks(Object.fromEntries(data.map((r) => [r.itemId, { on: !!r.vendorId, qty: r.suggestedQty, vendorId: r.vendorId ?? '' }])));
  }, [data]);

  const set = (id: string, change: Partial<Pick>) => setPicks((p) => ({ ...p, [id]: { ...p[id], ...change } }));
  const chosen = data.filter((r) => picks[r.itemId]?.on);
  const missingVendor = chosen.some((r) => !picks[r.itemId].vendorId);
  const total = sumFils(chosen.map((r) => lineAmount(picks[r.itemId].qty, r.rate)));
  const vendorOptions = useMemo(() => [{ label: 'Choose vendor', value: '' }, ...vendors.map(({ party: v }) => ({ label: v.name, value: v.id }))], [vendors]);

  async function order() {
    try {
      const made = await create.mutateAsync(chosen.map((r) => ({ itemId: r.itemId, vendorId: picks[r.itemId].vendorId, qty: picks[r.itemId].qty, rate: r.rate })));
      toast.success(`${made.length} draft purchase order(s) created`, made.map((o) => o.number).join(', '));
      if (made.length === 1) navigate(`${ACC}/purchases/orders/${made[0].id}`);
      else navigate(`${ACC}/purchases/orders`);
    } catch (err) {
      toast.error('Could not create purchase orders', err instanceof Error ? err.message : '');
    }
  }

  const columns: Column<LowStockItem>[] = [
    ...(canManage ? [{ key: 'pick', header: '', width: '40px', accessor: (r: LowStockItem) => (
      <input type="checkbox" aria-label={`Order ${r.code}`} className="h-4 w-4 rounded border-surface-300" checked={!!picks[r.itemId]?.on} onChange={(e) => set(r.itemId, { on: e.target.checked })} />
    ) }] : []),
    { key: 'item', header: 'Item', sortable: true, sortValue: (r) => r.code, accessor: (r) => <div><p className="font-medium text-surface-900">{r.code}</p><p className="text-xs text-surface-500">{r.nameEn}</p></div> },
    { key: 'stock', header: 'In stock', align: 'right', accessor: (r) => <QtyText value={r.stockQty} uom={r.uom} /> },
    { key: 'onorder', header: 'On order', align: 'right', accessor: (r) => (r.onOrderQty ? <QtyText value={r.onOrderQty} uom={r.uom} /> : '-') },
    { key: 'level', header: 'Reorder level', align: 'right', accessor: (r) => <QtyText value={r.reorderLevel} uom={r.uom} /> },
    { key: 'qty', header: 'Order qty', align: 'right', accessor: (r) => (canManage
      ? <DecimalInput kind="qty" className="form-input w-24 text-right" value={picks[r.itemId]?.qty ?? r.suggestedQty} onValueChange={(v) => set(r.itemId, { qty: v })} />
      : <QtyText value={r.suggestedQty} uom={r.uom} />) },
    { key: 'vendor', header: 'Vendor', accessor: (r) => (canManage
      ? <div className="w-48"><Select aria-label={`Vendor for ${r.code}`} value={picks[r.itemId]?.vendorId ?? ''} onChange={(e) => set(r.itemId, { vendorId: e.target.value })} options={vendorOptions} /></div>
      : r.vendorName ?? '-') },
    { key: 'amount', header: 'Est. cost', align: 'right', accessor: (r) => <Kwd value={lineAmount(picks[r.itemId]?.qty ?? r.suggestedQty, r.rate)} muted /> },
  ];

  return (
    <div className="space-y-4">
      <DataTable data={data} columns={columns} keyExtractor={(r) => r.itemId} loading={isLoading} error={error ? (error as Error).message : null} onRetry={refetch}
        emptyState={{ title: 'Nothing is running low', description: 'Set a reorder level on stock items (Edit item > Alert me when stock runs low) to be told here before they run out.' }} />
      {canManage && purchasesOn && data.length > 0 && (
        <div className="flex flex-wrap items-center justify-end gap-3">
          {missingVendor && <p className="text-sm text-warning-700">Choose a vendor for every ticked item.</p>}
          <p className="text-sm text-surface-600">{chosen.length} item(s), about <Kwd value={total} /></p>
          <Button leftIcon={<ShoppingCart className="h-4 w-4" />} disabled={!chosen.length || missingVendor} loading={create.isPending} onClick={order}>
            Create draft purchase orders
          </Button>
        </div>
      )}
    </div>
  );
}
