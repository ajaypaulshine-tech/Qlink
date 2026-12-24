import { useAuthStore } from '@/store/authStore';
import { hasPermission } from '@/config/permissions';
import { useAccountsEmployees, useCustomers, useJobs, useVehicles, useVendors } from './useAccounts';

export function useAccountsAccess() {
  const { user } = useAuthStore();
  return {
    canManage: !!user && hasPermission(user.role, 'accounts:manage'),
    canSeeMargin: !!user && hasPermission(user.role, 'accounts:viewMargin'),
    canSetup: !!user && hasPermission(user.role, 'accounts:setup'),
  };
}

/** id → name lookups for list screens. */
export function useLookups() {
  const { data: customers = [] } = useCustomers();
  const { data: vendors = [] } = useVendors();
  const { data: jobs = [] } = useJobs();
  const customerName = (id?: string) => customers.find((c) => c.party.id === id)?.party.name ?? '';
  const vendorName = (id?: string) => vendors.find((v) => v.party.id === id)?.party.name ?? '';
  const jobCode = (id?: string) => jobs.find((j) => j.id === id)?.code ?? '';
  return { customers, vendors, jobs, customerName, vendorName, jobCode };
}

/** Employees and vehicles that expenses are tagged to, with the names lists and reports show. */
export function useExpenseTagLookups() {
  const { data: employees = [] } = useAccountsEmployees();
  const { data: vehicles = [] } = useVehicles();
  const employeeName = (id?: string) => {
    const e = employees.find((x) => x.id === id);
    return e ? `${e.name} (${e.code})` : '';
  };
  const vehicleName = (id?: string) => {
    const v = vehicles.find((x) => x.id === id);
    return v ? `${v.code} · ${v.name}` : '';
  };
  /** "Employee · Vehicle" for a line, or '' when it has neither tag. */
  const tagText = (line?: { employeeId?: string; vehicleId?: string }) =>
    [employeeName(line?.employeeId), vehicleName(line?.vehicleId)].filter(Boolean).join(' · ');
  return { employees, vehicles, employeeName, vehicleName, tagText };
}
