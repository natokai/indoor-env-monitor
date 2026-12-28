import { useCallback } from 'react';
import { api } from '../api/client';
import type { DailyCondition } from '../api/types';
import { POLL_INTERVAL_MS } from '../config';
import { allRange, historyRanges, olderDateOf } from '../lib/conditionHistory';
import { todayIsoDate } from '../lib/datetime';
import { usePolling } from './usePolling';

export interface ConditionHistory {
  today: string;
  /** 直近30日に加えて読んだ、それより前の日（なければ null） */
  olderDate: string | null;
  /** 日付ごとの記録 */
  byDate: ReadonlyMap<string, DailyCondition>;
}

async function fetchConditionHistory(date: string | null, signal: AbortSignal): Promise<ConditionHistory> {
  const today = todayIsoDate();
  const pages = await Promise.all(
    historyRanges(today, date).map((range) => api.listConditions(range, signal)),
  );
  return {
    today,
    olderDate: olderDateOf(today, date),
    byDate: new Map(pages.flat().map((row) => [row.date, row])),
  };
}

/** 体調の画面の記録：直近30日と、直す日 date（今日なら null）がそれより前なら、その日の分 */
export function useConditionHistory(date: string | null, reloadToken: unknown) {
  const fetcher = useCallback((signal: AbortSignal) => fetchConditionHistory(date, signal), [date]);
  return usePolling(fetcher, POLL_INTERVAL_MS, reloadToken);
}

export interface AllConditions {
  today: string;
  /** 古い順 */
  records: DailyCondition[];
}

async function fetchAllConditions(signal: AbortSignal): Promise<AllConditions> {
  const today = todayIsoDate();
  return { today, records: await api.listConditions(allRange(today), signal) };
}

/** 体調の記録の画面：すべての記録（1日1件なので、10年分でも約3,700件） */
export function useAllConditions(reloadToken: unknown) {
  return usePolling(fetchAllConditions, POLL_INTERVAL_MS, reloadToken);
}
