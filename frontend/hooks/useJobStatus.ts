'use client';

import { useState, useEffect, useCallback, useRef } from 'react';
import { statusService } from '@/services/status.service';
import type { Job } from '@/types/job';

interface UseJobStatusOptions {
  jobId: string | null;
  pollInterval?: number; // milliseconds
  enabled?: boolean;
  onStatusChange?: (job: Job) => void;
}

export function useJobStatus({
  jobId,
  pollInterval = 2000,
  enabled = true,
  onStatusChange,
}: UseJobStatusOptions) {
  const [job, setJob] = useState<Job | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<Error | null>(null);

  // A fresh callback from the page must not restart the polling loop.
  const listener = useRef(onStatusChange);
  useEffect(() => {
    listener.current = onStatusChange;
  }, [onStatusChange]);

  const fetchStatus = useCallback(async (signal?: AbortSignal) => {
    if (!jobId || !enabled) return;

    setIsLoading(true);
    setError(null);

    try {
      const result = await statusService.getJobStatus(jobId);
      if (signal?.aborted) return;
      setJob(result);
      listener.current?.(result);
      return result;
    } catch (err) {
      if (signal?.aborted) return;
      const error = err instanceof Error ? err : new Error('Failed to fetch job status');
      setError(error);
    } finally {
      if (!signal?.aborted) setIsLoading(false);
    }
  }, [jobId, enabled]);

  useEffect(() => {
    if (!jobId || !enabled) return;

    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    async function poll() {
      const current = await fetchStatus(controller.signal);
      if (controller.signal.aborted) return;
      if (current && ['completed', 'failed', 'cancelled'].includes(current.status)) return;
      timer = setTimeout(poll, pollInterval);
    }
    void poll();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [jobId, enabled, pollInterval, fetchStatus]);

  return {
    job,
    isLoading,
    error,
    refetch: () => fetchStatus(),
  };
}

