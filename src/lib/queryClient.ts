import { MutationCache, QueryClient } from '@tanstack/react-query';

export const queryClient: QueryClient = new QueryClient({
  // Records carry derived data from other entities (counts, shift and branch names, attendance
  // computed from shifts and settings), so any successful change marks every query stale.
  // Only queries currently on screen refetch; the rest refresh when next used.
  mutationCache: new MutationCache({
    onSuccess: () => {
      void queryClient.invalidateQueries({ predicate: (q) => q.meta?.keepOnMutation !== true });
    },
  }),
  defaultOptions: {
    queries: {
      staleTime: 1000 * 60 * 5, // 5 minutes
      gcTime: 1000 * 60 * 10, // 10 minutes
      // Retry only what can succeed next time (no answer, or a server error): a 404 or a 400 would just
      // keep the screen loading for several seconds before saying the same thing.
      retry: (failureCount, error) => {
        const status = (error as { status?: number })?.status;
        if (status && status >= 400 && status < 500) return false;
        return failureCount < 2;
      },
      refetchOnWindowFocus: false,
    },
    mutations: {
      retry: false,
    },
  },
});
