import type { PayProfile, PayProfileInput, PayrollLine, PayrollRun, PayrollRunDetail, PayrollSettings } from '@/types/accounts';
import { del, get, post, put } from '../http';
import { fromFils, nullToUndefined, optFils, optString, toFils } from './convert';

/** Payroll over HTTP: settings, employees' pay set-up and monthly runs. Money arrives as "123.500" strings. */

const BASE = '/accounts/payroll';

type Wire<T> = { [K in keyof T]: T[K] extends number ? string | number : T[K] };

const RUN_MONEY = ['totalGross', 'totalDeductions', 'totalNet', 'totalPifssEmployer', 'totalIndemnity'] as const;
const LINE_MONEY = [
  'basicSalary', 'housingAllowance', 'transportAllowance', 'otherAllowance', 'absenceDeduction', 'lateDeduction',
  'overtimePay', 'bonus', 'advanceRecovery', 'otherDeduction', 'grossPay', 'pifssEmployee', 'pifssEmployer', 'netPay',
  'indemnityOpening', 'indemnityBalance', 'indemnityAccrual',
] as const;

function money<T extends object>(row: T, keys: readonly string[]): T {
  const out = { ...nullToUndefined(row) } as Record<string, unknown>;
  for (const key of keys) out[key] = toFils(out[key] as string);
  return out as T;
}

const toRun = (row: Wire<PayrollRun>) => money(row, RUN_MONEY) as PayrollRun;
const toDetail = (body: { run: Wire<PayrollRun>; lines: Wire<PayrollLine>[]; warnings: string[] }): PayrollRunDetail => ({
  run: toRun(body.run),
  lines: body.lines.map((l) => money(l, LINE_MONEY) as PayrollLine),
  warnings: body.warnings,
});

function toProfile(row: Wire<PayProfile> & { pifssSalary?: string | null }): PayProfile {
  const p = money(row, ['basicSalary', 'housingAllowance', 'transportAllowance', 'otherAllowance']) as PayProfile;
  return { ...p, pifssSalary: optFils(row.pifssSalary) };
}

function toSettings(row: Record<string, unknown>): PayrollSettings {
  return {
    absenceDivisor: Number(row.absenceDivisor),
    otDayDivisor: Number(row.otDayDivisor),
    hoursPerDay: Number(row.hoursPerDay),
    otRate: Number(row.otRate),
    restDayRate: Number(row.restDayRate),
    holidayRate: Number(row.holidayRate),
    deductLate: Boolean(row.deductLate),
    pifssEmployeePct: Number(row.pifssEmployeePct),
    pifssEmployerPct: Number(row.pifssEmployerPct),
    pifssCeiling: toFils(row.pifssCeiling as string),
    indemnityOnAllowances: Boolean(row.indemnityOnAllowances),
  };
}

type DetailWire = Parameters<typeof toDetail>[0];

export const payrollService = {
  async settings(): Promise<PayrollSettings> {
    return toSettings(await get<Record<string, unknown>>(`${BASE}/settings`));
  },
  async saveSettings(input: PayrollSettings): Promise<PayrollSettings> {
    return toSettings(await put<Record<string, unknown>>(`${BASE}/settings`, { ...input, pifssCeiling: fromFils(input.pifssCeiling) }));
  },
  async profiles(): Promise<PayProfile[]> {
    return (await get<Parameters<typeof toProfile>[0][]>(`${BASE}/profiles`)).map(toProfile);
  },
  async saveProfile(employeeId: string, input: PayProfileInput): Promise<PayProfile> {
    const body = {
      ...input,
      basicSalary: fromFils(input.basicSalary),
      housingAllowance: fromFils(input.housingAllowance),
      transportAllowance: fromFils(input.transportAllowance),
      otherAllowance: fromFils(input.otherAllowance),
      pifssSalary: optString(input.pifssSalary) ?? null,
      serviceStartDate: input.serviceStartDate || null,
    };
    return toProfile(await put(`${BASE}/profiles/${employeeId}`, body));
  },
  async runs(): Promise<PayrollRun[]> {
    return (await get<Wire<PayrollRun>[]>(`${BASE}/runs`)).map(toRun);
  },
  async run(id: string): Promise<PayrollRunDetail> {
    return toDetail(await get<DetailWire>(`${BASE}/runs/${id}`));
  },
  async create(input: { year: number; month: number; subCompanyId?: string; note?: string }): Promise<PayrollRunDetail> {
    return toDetail(await post<DetailWire>(`${BASE}/runs`, input));
  },
  async recalculate(id: string): Promise<PayrollRunDetail> {
    return toDetail(await post<DetailWire>(`${BASE}/runs/${id}/recalculate`));
  },
  async updateLine(id: string, lineId: string, input: { bonus: number; advanceRecovery: number; otherDeduction: number; note?: string }): Promise<PayrollRunDetail> {
    const body = { ...input, bonus: fromFils(input.bonus), advanceRecovery: fromFils(input.advanceRecovery), otherDeduction: fromFils(input.otherDeduction) };
    return toDetail(await put<DetailWire>(`${BASE}/runs/${id}/lines/${lineId}`, body));
  },
  async post(id: string, postingDate?: string): Promise<PayrollRunDetail> {
    return toDetail(await post<DetailWire>(`${BASE}/runs/${id}/post`, { postingDate: postingDate || null }));
  },
  async pay(id: string, accountId: string, date: string): Promise<PayrollRunDetail> {
    return toDetail(await post<DetailWire>(`${BASE}/runs/${id}/pay`, { accountId, date }));
  },
  async cancel(id: string, reason: string): Promise<PayrollRunDetail> {
    return toDetail(await post<DetailWire>(`${BASE}/runs/${id}/cancel`, { reason }));
  },
  async remove(id: string): Promise<void> {
    await del(`${BASE}/runs/${id}`);
  },
};
