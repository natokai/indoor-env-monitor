import { useCallback } from 'react';
import { api } from '../api/client';
import type { DailyCondition, IndoorReading } from '../api/types';
import { POLL_INTERVAL_MS } from '../config';
import { calendarRange, isoMonthOf } from '../lib/calendar';
import { shiftIsoDate, todayIsoDate, zonedDateToEpochMs } from '../lib/datetime';
import { usePolling } from './usePolling';

export interface CalendarData {
  /** どの月のデータか（YYYY-MM。切り替えた直後は前の月の値が残るため） */
  month: string;
  today: string;
  /** カレンダーに並べる日の体調 */
  conditions: DailyCondition[];
  /** カレンダーに並べる日の室内の1日平均（日の詳細に使う） */
  daily: IndoorReading[];
}

async function fetchCalendarMonth(requested: string | null, signal: AbortSignal): Promise<CalendarData> {
  const today = todayIsoDate();
  const month = requested ?? isoMonthOf(today);
  const { firstDate, lastDate } = calendarRange(month);
  const to = lastDate < today ? lastDate : today;
  const midnight = (date: string) => new Date(zonedDateToEpochMs(date, 0)).toISOString();
  const [conditions, daily] = await Promise.all([
    api.listConditions({ from: firstDate, to }, signal),
    api.listIndoorReadings(
      { from: midnight(firstDate), to: midnight(shiftIsoDate(to, 1)), bucket: '1d' },
      signal,
    ),
  ]);
  return { month, today, conditions, daily };
}

/** 日ごとの体調のカレンダー1か月分（month が null なら今月）を60秒ごとに取り直す */
export function useCalendarMonth(month: string | null, reloadToken: unknown) {
  const fetcher = useCallback((signal: AbortSignal) => fetchCalendarMonth(month, signal), [month]);
  return usePolling(fetcher, POLL_INTERVAL_MS, reloadToken);
}
