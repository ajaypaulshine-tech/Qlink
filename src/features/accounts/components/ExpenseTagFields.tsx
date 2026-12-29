import { Select } from '@/components/ui/Select';
import { useExpenseTagLookups } from '../hooks/useAccountsAccess';

export interface ExpenseTags {
  employeeId: string;
  vehicleId: string;
}

/**
 * Employee and vehicle pickers for an expense line (travel, fuel, maintenance). Picking a vehicle fills in its usual
 * driver when no employee is chosen yet. Only active employees and vehicles are offered, plus whatever is already set.
 */
export function ExpenseTagFields({ value, onChange, compact, label = 'Line' }: {
  value: ExpenseTags;
  onChange: (next: ExpenseTags) => void;
  /** Bare selects for a line table; otherwise labelled fields for a form grid. */
  compact?: boolean;
  /** Prefix of the accessible names in compact mode, e.g. "Line 2". */
  label?: string;
}) {
  const { employees, vehicles } = useExpenseTagLookups();
  const employeeOptions = employees
    .filter((e) => e.status === 'ACTIVE' || e.id === value.employeeId)
    .map((e) => ({ label: compact ? e.name : `${e.name} (${e.code})${e.designation ? ` · ${e.designation}` : ''}`, value: e.id }));
  const vehicleOptions = vehicles
    .filter((v) => v.status === 'ACTIVE' || v.id === value.vehicleId)
    .map((v) => ({ label: compact ? v.code : `${v.code} · ${v.name}`, value: v.id }));

  const setVehicle = (vehicleId: string) => {
    const driver = vehicles.find((v) => v.id === vehicleId)?.employeeId;
    onChange({ vehicleId, employeeId: value.employeeId || driver || '' });
  };

  if (compact) {
    return (
      <div className="flex gap-2">
        <select className="form-input min-w-0 flex-1 text-sm" value={value.employeeId} onChange={(e) => onChange({ ...value, employeeId: e.target.value })} aria-label={`${label} employee`}>
          <option value="">No employee</option>
          {employeeOptions.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
        </select>
        <select className="form-input min-w-0 flex-1 text-sm" value={value.vehicleId} onChange={(e) => setVehicle(e.target.value)} aria-label={`${label} vehicle`}>
          <option value="">No vehicle</option>
          {vehicleOptions.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
        </select>
      </div>
    );
  }
  return (
    <>
      <Select id="tag-employee" label="Employee" value={value.employeeId} onChange={(e) => onChange({ ...value, employeeId: e.target.value })}
        hint="Who the money was spent for, e.g. travel or fuel claims"
        options={[{ label: 'No employee', value: '' }, ...employeeOptions]} />
      <Select id="tag-vehicle" label="Vehicle" value={value.vehicleId} onChange={(e) => setVehicle(e.target.value)}
        hint={vehicles.length ? 'Fuel, maintenance and other running costs of a car' : 'Add your vehicles under Inventory > Vehicles'}
        options={[{ label: 'No vehicle', value: '' }, ...vehicleOptions]} />
    </>
  );
}
