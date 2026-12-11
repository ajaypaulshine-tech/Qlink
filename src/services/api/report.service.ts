import type { ExportFormat, ReportFilters, ReportGenerationResult } from '@/types/report';
import { apiClient } from '@/lib/axios';
import { clean } from './http';

/** Pulls the file name out of `Content-Disposition: attachment; filename="..."`. */
function fileNameOf(disposition: string | undefined, fallback: string): string {
  const match = /filename="?([^";]+)"?/i.exec(disposition ?? '');
  return match?.[1] ?? fallback;
}

/** Saves the returned bytes through a temporary link, which is how a browser downloads an authenticated response. */
function saveFile(blob: Blob, fileName: string): void {
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = fileName;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

async function download(filters: ReportFilters): Promise<ReportGenerationResult> {
  // Only the fields the API knows are sent; an empty employee list means "everyone", so it is left out.
  const ids = filters.employeeIds && filters.employeeIds.length > 0 ? filters.employeeIds : undefined;
  const body = clean({
    type: filters.type,
    date: filters.date,
    startDate: filters.startDate,
    endDate: filters.endDate,
    month: filters.month,
    year: filters.year,
    department: filters.department,
    subCompanyId: filters.subCompanyId,
    employeeIds: ids,
    format: filters.format ?? 'EXCEL',
  });
  const response = await apiClient.post<Blob>('/reports/attendance', body, { responseType: 'blob' });
  const fileName = fileNameOf(response.headers['content-disposition'] as string | undefined, 'attendance_report');
  saveFile(response.data, fileName);
  return { success: true, fileName, message: `Report downloaded: ${fileName}` };
}

export const reportService = {
  generateReport: (filters: ReportFilters) => download(filters),
  exportDailyReport: (date: string, filters: Partial<ReportFilters>, format: ExportFormat) =>
    download({ ...filters, type: 'DAILY', date, format }),
  exportMonthlyReport: (month: number, year: number, filters: Partial<ReportFilters>, format: ExportFormat) =>
    download({ ...filters, type: 'MONTHLY', month, year, format }),
};
