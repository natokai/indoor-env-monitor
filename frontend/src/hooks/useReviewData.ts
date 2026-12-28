import { api } from '../api/client';
import type { IndoorReading } from '../api/types';
import { POLL_INTERVAL_MS } from '../config';
import { DAY_MS, todayIsoDate, zonedDateToEpochMs } from '../lib/datetime';
import { usePolling } from './usePolling';

/** 曜日と時刻ごとの表に使う週の数（今日を除く直近4週間） */
export const HEATMAP_WEEKS = 4;

export interface ReviewData {
  /** 曜日と時刻ごとの表の範囲 [heatmapFromMs, heatmapToMs)（今日の0時まで） */
  heatmapFromMs: number;
  heatmapToMs: number;
  /** 1時間平均（曜日と時刻ごとの表の範囲） */
  hourly: IndoorReading[];
}

async function fetchReviewData(signal: AbortSignal): Promise<ReviewData> {
  const heatmapToMs = zonedDateToEpochMs(todayIsoDate(), 0);
  const heatmapFromMs = heatmapToMs - HEATMAP_WEEKS * 7 * DAY_MS;
  const hourly = await api.listIndoorReadings(
    { from: new Date(heatmapFromMs).toISOString(), to: new Date(heatmapToMs).toISOString(), bucket: '1h' },
    signal,
  );
  return { heatmapFromMs, heatmapToMs, hourly };
}

/** 振り返りの、曜日と時刻ごとの表のデータを60秒ごとに取り直す */
export function useReviewData(reloadToken: unknown) {
  return usePolling(fetchReviewData, POLL_INTERVAL_MS, reloadToken);
}
