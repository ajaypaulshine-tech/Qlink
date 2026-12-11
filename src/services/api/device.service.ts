import type {
  AllocateDevicePayload,
  CreateDevicePayload,
  DeallocateDevicePayload,
  Device,
  DeviceAllocation,
  DevicePunchLog,
  DevicePunchLogFilters,
  DeviceStats,
} from '@/types/device';
import type { PaginatedResponse, PaginationParams, FilterParams } from '@/types/common';
import { get, patch, post } from './http';

export const deviceService = {
  getDevices: (params?: PaginationParams & FilterParams & { companyId?: string; subCompanyId?: string; status?: string }) =>
    get<PaginatedResponse<Device>>('/devices', params),
  getDeviceById: (id: string) => get<Device>(`/devices/${id}`),
  /** The response also carries the device's one-time `secret` (shown once, never stored in clear). */
  createDevice: (payload: CreateDevicePayload) => post<Device & { secret?: string }>('/devices', payload),
  updateDevice: (id: string, payload: Partial<CreateDevicePayload>) => patch<Device>(`/devices/${id}`, payload),
  allocateDevice: ({ deviceId, ...body }: AllocateDevicePayload) =>
    post<DeviceAllocation>(`/devices/${deviceId}/allocate`, body),
  getAllocations: (deviceId?: string) =>
    deviceId ? get<DeviceAllocation[]>(`/devices/${deviceId}/allocations`) : get<DeviceAllocation[]>('/devices/allocations'),
  getUnallocatedDevices: () => get<Device[]>('/devices/unallocated'),
  deallocateDevice: ({ deviceId, ...body }: DeallocateDevicePayload) => post<Device>(`/devices/${deviceId}/deallocate`, body),
  getDeviceStats: (deviceId: string) => get<DeviceStats>(`/devices/${deviceId}/stats`),
  getDevicePunchLogs: (deviceId: string, filters?: DevicePunchLogFilters) =>
    get<PaginatedResponse<DevicePunchLog>>(`/devices/${deviceId}/punch-logs`, filters as Record<string, unknown>),
};
