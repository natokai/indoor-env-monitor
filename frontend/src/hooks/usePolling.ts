import { useEffect, useState } from 'react';

export interface PollingState<T> {
  data: T | undefined;
  error: Error | undefined;
}

function toError(value: unknown): Error {
  return value instanceof Error ? value : new Error(String(value));
}

/**
 * fetcher をすぐに1回、その後 intervalMs ごとに呼ぶ。
 * fetcher・intervalMs・reloadToken が変わったら取り直す（fetcher は useCallback で固定すること）。
 * 失敗しても直前のデータは残し、error に理由を入れる。
 */
export function usePolling<T>(
  fetcher: (signal: AbortSignal) => Promise<T>,
  intervalMs: number,
  reloadToken: unknown = undefined,
): PollingState<T> {
  const [state, setState] = useState<PollingState<T>>({
    data: undefined,
    error: undefined,
  });

  useEffect(() => {
    let controller: AbortController | undefined;

    const run = async () => {
      controller?.abort();
      const current = new AbortController();
      controller = current;
      try {
        const data = await fetcher(current.signal);
        if (!current.signal.aborted) {
          setState({ data, error: undefined });
        }
      } catch (error) {
        if (!current.signal.aborted) {
          setState((previous) => ({ ...previous, error: toError(error) }));
        }
      }
    };

    void run();
    const timer = window.setInterval(() => void run(), intervalMs);
    return () => {
      window.clearInterval(timer);
      controller?.abort();
    };
  }, [fetcher, intervalMs, reloadToken]);

  return state;
}
