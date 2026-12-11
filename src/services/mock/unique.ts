/**
 * Mock-layer stand-in for the database's unique indexes: rejects a value another record already uses
 * (case-insensitive, ignoring surrounding spaces).
 */
export function assertUniqueFields<T extends { id: string }>(
  records: T[],
  payload: Partial<Record<keyof T, unknown>>,
  fields: Array<[keyof T, string]>,
  exceptId?: string
): void {
  const norm = (v: unknown) => String(v ?? '').trim().toLowerCase();
  for (const [key, label] of fields) {
    const value = norm(payload[key]);
    if (!value) continue;
    if (records.some((r) => r.id !== exceptId && norm(r[key]) === value)) {
      throw new Error(`${label} "${String(payload[key]).trim()}" is already in use`);
    }
  }
}
