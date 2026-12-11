import type { ActivityLog, ActivityLogFilters } from '@/types/activity';
import type { PaginatedResponse } from '@/types/common';
import { get } from './http';

export const activityLogService = {
  getLogs: (filters?: ActivityLogFilters) => get<PaginatedResponse<ActivityLog>>('/activity-logs', filters as Record<string, unknown>),
};
