import { useCallback } from 'react';
import { api } from '../api/client';
import type { IndoorSummary } from '../api/types';
import { POLL_INTERVAL_MS } from '../config';
import { getPeriodRange, getPreviousPeriodRange } from '../lib/period';
import { stateForPeriod, type RecentPeriod } from '../lib/recentPeriod';
import { usePolling } from './usePolling';

export interface IndoorStatsData {
  period: RecentPeriod;
  nowMs: number;
  /** 選んだ期間と、その前の同じ長さの期間の数値（バックエンドが生データから計算する） */
  current: IndoorSummary;
  previous: IndoorSummary;
}

async function fetchIndoorStats(period: RecentPeriod, signal: AbortSignal): Promise<IndoorStatsData> {
  const now = new Date();
  const { from, to } = getPeriodRange(period, now);
  const [current, previous] = await Promise.all([
    api.getIndoorSummary({ from, to }, signal),
    api.getIndoorSummary(getPreviousPeriodRange(period, now), signal),
  ]);
  return { period, nowMs: now.getTime(), current, previous };
}

/** 振り返りの「室内環境」：選んだ期間の数値を60秒ごとに取り直す */
export function useIndoorStats(period: RecentPeriod, reloadToken: unknown) {
  const fetcher = useCallback((signal: AbortSignal) => fetchIndoorStats(period, signal), [period]);
  return stateForPeriod(usePolling(fetcher, POLL_INTERVAL_MS, reloadToken), period);
}
