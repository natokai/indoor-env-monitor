import { useCallback } from 'react';
import { api } from '../api/client';
import { POLL_INTERVAL_MS } from '../config';
import { countConditions, type ConditionCounts } from '../lib/conditions';
import { todayIsoDate } from '../lib/datetime';
import { recentDateRange, stateForPeriod, type DateRange, type RecentPeriod } from '../lib/recentPeriod';
import { usePolling } from './usePolling';

export interface ConditionCountData {
  period: RecentPeriod;
  range: DateRange;
  counts: ConditionCounts;
}

async function fetchConditionCounts(period: RecentPeriod, signal: AbortSignal): Promise<ConditionCountData> {
  const range = recentDateRange(period, todayIsoDate());
  const rows = await api.listConditions({ from: range.fromDate, to: range.toDate }, signal);
  return { period, range, counts: countConditions(rows) };
}

/** 体調ごとの日数（振り返りの「体調の日数」・体調の割合）：選んだ期間の体調を60秒ごとに数え直す */
export function useConditionCounts(period: RecentPeriod, reloadToken: unknown) {
  const fetcher = useCallback((signal: AbortSignal) => fetchConditionCounts(period, signal), [period]);
  return stateForPeriod(usePolling(fetcher, POLL_INTERVAL_MS, reloadToken), period);
}
