import { useState } from 'react';
import { Plus, UserCog, ToggleLeft, ToggleRight, Pencil, KeyRound } from 'lucide-react';
import { PageHeader } from '@/components/common/PageHeader';
import { DataTable, type Column } from '@/components/tables/DataTable';
import { Button } from '@/components/ui/Button';
import { Select } from '@/components/ui/Select';
import { StatusBadge, Badge } from '@/components/ui/Badge';
import { Avatar } from '@/components/ui/Avatar';
import { ConfirmDialog } from '@/components/ui/Dialog';
import { useUsers, useToggleUserStatus } from '../hooks/useUsers';
import { UserFormDialog } from '../components/UserFormDialog';
import { UserDetailDialog } from '../components/UserDetailDialog';
import { ResetPasswordDialog } from '../components/ResetPasswordDialog';
import { useToast } from '@/components/feedback/ToastContext';
import { useAuthStore } from '@/store/authStore';
import { canManageUser, canResetPassword, hasPermission, isSuperAdminRole, ROLE_LABELS } from '@/config/permissions';
import { useCompanies } from '@/features/companies/hooks/useCompanies';
import type { AppUser } from '@/types/user';
import { formatDate } from '@/utils/date';
import type { SortDir } from '@/lib/sort';

const ROLE_OPTIONS = [
  { label: 'All Roles', value: '' },
  { label: 'Admin', value: 'ADMIN' },
  { label: 'HR', value: 'HR' },
  { label: 'Accountant', value: 'ACCOUNTANT' },
  // { label: 'Super Admin (Read-only)', value: 'SUPER_ADMIN_VIEWER' },
];

const STATUS_OPTIONS = [
  { label: 'All Status', value: '' },
  { label: 'Active', value: 'ACTIVE' },
  { label: 'Inactive', value: 'INACTIVE' },
];

const roleBadge: Record<string, 'brand' | 'info' | 'success' | 'warning'> = {
  SUPER_ADMIN: 'brand', SUPER_ADMIN_VIEWER: 'warning', ADMIN: 'info', HR: 'success',
};

export function UsersPage() {
  const toast = useToast();
  const { user } = useAuthStore();
  // Both Super Admin roles see the whole platform; only the full one can change anything.
  const isSuperAdmin = isSuperAdminRole(user?.role);
  const canManage = !!user && hasPermission(user.role, 'hr:create');
  const actor = user ? { id: user.id, role: user.role, companyId: user.companyId } : null;
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState('');
  const [role, setRole] = useState('');
  const [status, setStatus] = useState('');
  const [companyFilter, setCompanyFilter] = useState('');
  const [formOpen, setFormOpen] = useState(false);
  const [editUser, setEditUser] = useState<AppUser | null>(null);
  const [toggleTarget, setToggleTarget] = useState<AppUser | null>(null);
  const [viewUser, setViewUser] = useState<AppUser | null>(null);
  const [passwordUser, setPasswordUser] = useState<AppUser | null>(null);

  const [sortKey, setSortKey] = useState<string | null>(null);
  const [sortDir, setSortDir] = useState<SortDir | null>(null);

  const { data, isLoading, error, refetch } = useUsers({
    page, pageSize: 10,
    search: search || undefined,
    role: role || undefined,
    status: (status as 'ACTIVE' | 'INACTIVE') || undefined,
    companyId: isSuperAdmin ? companyFilter || undefined : (user?.companyId ?? ''),
    sortBy: sortKey ?? undefined,
    sortDir: sortDir ?? undefined,
  });
  const { data: companiesData } = useCompanies(isSuperAdmin ? { page: 1, pageSize: 100 } : undefined);
  const toggleStatus = useToggleUserStatus();

  const columns: Column<AppUser>[] = [
    {
      key: 'fullName', header: 'User', sortable: true, sortValue: (r) => r.fullName,
      accessor: (row) => (
        <div className="flex items-center gap-3">
          <Avatar name={row.fullName} size="sm" />
          <div>
            <p className="font-medium text-surface-900">{row.fullName}</p>
            <p className="text-xs text-surface-400">{row.email}</p>
          </div>
        </div>
      ),
    },
    { key: 'role', header: 'Role', sortable: true, sortValue: (r) => r.role, accessor: (r) => <Badge variant={roleBadge[r.role] ?? 'surface'}>{ROLE_LABELS[r.role] ?? r.role}</Badge>, width: '190px' },
    { key: 'companyName', header: 'Company', sortable: true, sortValue: (r) => r.companyName, accessor: (r) => <span className="text-sm">{r.companyName ?? '—'}</span> },
    { key: 'subCompanyName', header: 'Sub Company', sortable: true, sortValue: (r) => r.subCompanyName, accessor: (r) => <span className="text-sm">{r.subCompanyName ?? (r.role === 'ADMIN' || r.role === 'ACCOUNTANT' ? 'All sub companies' : '—')}</span> },
    { key: 'status', header: 'Status', sortable: true, sortValue: (r) => r.status, accessor: (r) => <StatusBadge status={r.status} />, width: '100px' },
    { key: 'lastLogin', header: 'Last Login', sortable: true, sortValue: (r) => r.lastLogin, accessor: (r) => r.lastLogin ? formatDate(r.lastLogin, 'dd MMM yyyy') : '—', width: '130px' },
    { key: 'createdAt', header: 'Created', sortable: true, sortValue: (r) => r.createdAt, accessor: (r) => formatDate(r.createdAt), width: '120px' },
    {
      key: 'actions', align: 'right', header: 'Actions', width: '120px',
      accessor: (row) => !canResetPassword(actor, row) ? null : (
        <div className="flex items-center gap-1 justify-end">
          {canManageUser(actor, row) && (
            <button onClick={(e) => { e.stopPropagation(); setEditUser(row); setFormOpen(true); }} aria-label={`Edit ${row.fullName}`} title="Edit"
              className="p-1.5 rounded-lg text-surface-400 hover:text-brand-600 hover:bg-brand-50 transition-colors"><Pencil className="h-4 w-4" /></button>
          )}
          <button onClick={(e) => { e.stopPropagation(); setPasswordUser(row); }} aria-label={`Reset password for ${row.fullName}`} title="Reset password"
            className="p-1.5 rounded-lg text-surface-400 hover:text-brand-600 hover:bg-brand-50 transition-colors"><KeyRound className="h-4 w-4" /></button>
          {canManageUser(actor, row) && <button onClick={(e) => { e.stopPropagation(); setToggleTarget(row); }}
            className="p-1.5 rounded-lg text-surface-400 hover:text-warning-600 hover:bg-warning-50 transition-colors"
            title={row.status === 'ACTIVE' ? 'Deactivate' : 'Activate'} aria-label={`${row.status === 'ACTIVE' ? 'Deactivate' : 'Activate'} ${row.fullName}`}>
            {row.status === 'ACTIVE' ? <ToggleRight className="h-4 w-4" /> : <ToggleLeft className="h-4 w-4" />}
          </button>}
        </div>
      ),
    },
  ];
  // Read-only accounts get the table without the edit / deactivate column.
  const visibleColumns = canManage ? columns : columns.filter((c) => c.key !== 'actions');

  async function handleToggle() {
    if (!toggleTarget) return;
    try {
      await toggleStatus.mutateAsync(toggleTarget.id);
      toast.success(`User ${toggleTarget.status === 'ACTIVE' ? 'deactivated' : 'activated'}`, toggleTarget.fullName);
    } catch (err) { toast.error('Failed to update', err instanceof Error ? err.message : ''); }
    finally { setToggleTarget(null); }
  }

  return (
    <div className="page-container">
      <PageHeader
        title="Users"
        subtitle={!canManage ? "View users across the platform (read-only)" : isSuperAdmin ? "Manage Admin, HR, Accountant and read-only Super Admin users across the platform" : "Manage HR and Accountant users for your company"}
        breadcrumbs={[{ label: isSuperAdmin ? 'Super Admin' : 'Admin' }, { label: 'Users' }]}
        action={canManage && <Button leftIcon={<Plus className="h-4 w-4" />} onClick={() => { setEditUser(null); setFormOpen(true); }}>Add User</Button>}
      />
      <div className="flex flex-wrap gap-3">
        <div className="w-36">
          <Select options={ROLE_OPTIONS} value={role} onChange={(e) => { setRole(e.target.value); setPage(1); }} />
        </div>
        {isSuperAdmin && (
          <div className="w-56">
            <Select
              options={[{ label: 'All Companies', value: '' }, ...(companiesData?.data ?? []).map((c) => ({ label: c.name, value: c.id }))]}
              value={companyFilter}
              onChange={(e) => { setCompanyFilter(e.target.value); setPage(1); }}
            />
          </div>
        )}
        <div className="w-36">
          <Select options={STATUS_OPTIONS} value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }} />
        </div>
      </div>
      <DataTable
        data={data?.data ?? []} columns={visibleColumns} keyExtractor={(r) => r.id}
        loading={isLoading} error={error ? 'Failed to load users' : null} onRetry={refetch}
        searchable searchValue={search} onSearchChange={(v) => { setSearch(v); setPage(1); }}
        searchPlaceholder="Search users..."
        onRowClick={setViewUser}
        sortKey={sortKey}
        sortDir={sortDir}
        onSortChange={(key, dir) => { setSortKey(key); setSortDir(dir); setPage(1); }}
        pagination={data ? { page, totalPages: data.totalPages, total: data.total, pageSize: data.pageSize, onPageChange: setPage } : undefined}
        emptyState={{ title: 'No users found', icon: <UserCog className="h-8 w-8" />, action: canManage ? { label: 'Add User', onClick: () => setFormOpen(true), icon: <Plus className="h-4 w-4" /> } : undefined }}
      />
      <UserDetailDialog user={viewUser} onClose={() => setViewUser(null)}
        onEdit={canManage && viewUser && canManageUser(actor, viewUser) ? (u) => { setViewUser(null); setEditUser(u); setFormOpen(true); } : undefined}
        onResetPassword={viewUser && canResetPassword(actor, viewUser) ? (u) => { setViewUser(null); setPasswordUser(u); } : undefined} />
      <ResetPasswordDialog user={passwordUser} onClose={() => setPasswordUser(null)} />
      <UserFormDialog open={formOpen} onClose={() => { setFormOpen(false); setEditUser(null); }} editUser={editUser} />
      <ConfirmDialog open={!!toggleTarget} onClose={() => setToggleTarget(null)} onConfirm={handleToggle}
        title={`${toggleTarget?.status === 'ACTIVE' ? 'Deactivate' : 'Activate'} User`}
        description={`Are you sure you want to ${toggleTarget?.status === 'ACTIVE' ? 'deactivate' : 'activate'} "${toggleTarget?.fullName}"?`}
        confirmLabel={toggleTarget?.status === 'ACTIVE' ? 'Deactivate' : 'Activate'}
        variant={toggleTarget?.status === 'ACTIVE' ? 'danger' : 'primary'} loading={toggleStatus.isPending} />
    </div>
  );
}
