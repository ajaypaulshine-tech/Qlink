import type { AttendanceRequest, CreateRequestPayload, LeaveBalance, RequestActor, RequestFilters } from '@/types/request';
import { get, post } from './http';
import { unwrap } from './accounts/convert';

/** The API pages /requests; the screens filter and page in memory, so ask for the largest page. */
const MAX_PAGE_SIZE = 200;

interface RequestPage {
  data: AttendanceRequest[];
}

export const requestService = {
  async getRequests(filters?: RequestFilters): Promise<AttendanceRequest[]> {
    const page = await get<RequestPage | AttendanceRequest[]>('/requests', { ...filters, pageSize: MAX_PAGE_SIZE });
    return unwrap(page);
  },
  createRequest: (payload: CreateRequestPayload, _actor: RequestActor) => post<AttendanceRequest>('/requests', payload),
  reviewRequest: (id: string, decision: 'APPROVED' | 'REJECTED', comment: string, _reviewer: RequestActor) =>
    post<AttendanceRequest>(`/requests/${id}/review`, { decision, comment }),
  cancelRequest: (id: string, _actor: RequestActor) => post<AttendanceRequest>(`/requests/${id}/cancel`),
  getLeaveBalances: (params: { companyId?: string; subCompanyId?: string; year?: number; search?: string }) =>
    get<LeaveBalance[]>('/leave-balances', params),
};
