import { useCallback } from 'react';
import { api } from '../api/client';
import type {
  DailyCondition,
  IndoorReading,
  IndoorSummary,
  OutdoorDifference,
  OutdoorReading,
} from '../api/types';
import { POLL_INTERVAL_MS } from '../config';
import { getPeriodRange, PERIODS, type Period, type PeriodRange } from '../lib/period';
import { usePolling } from './usePolling';

/** グラフ欄の元データ（どの期間で取ったかも持つ） */
export interface ChartSourceData {
  period: Period;
  range: PeriodRange;
  indoor: IndoorReading[];
  /** 期間の平均・最高・最低・基準を外れた時間（DSN-0032。バックエンドで計算する） */
  summary: IndoorSummary;
  /** 期間の室内と外の差（DSN-0033。バックエンドで、区切りの平均どうしで計算する） */
  difference: OutdoorDifference;
  weather: OutdoorReading[];
  conditions: DailyCondition[];
}

async function fetchChartSourceData(period: Period, signal: AbortSignal): Promise<ChartSourceData> {
  const config = PERIODS[period];
  const range = getPeriodRange(period, new Date());
  const [indoor, summary, difference, weather, conditions] = await Promise.all([
    api.listIndoorReadings({ from: range.from, to: range.to, bucket: config.bucket }, signal),
    api.getIndoorSummary({ from: range.from, to: range.to }, signal),
    api.getOutdoorDifference(
      { from: range.from, to: range.to, bucket: config.differenceBucket },
      signal,
    ),
    api.listWeather({ from: range.from, to: range.to, bucket: config.weatherBucket }, signal),
    config.showConditions
      ? api.listConditions({ from: range.fromDate, to: range.toDate }, signal)
      : Promise.resolve([]),
  ]);
  return { period, range, indoor, summary, difference, weather, conditions };
}

/** 期間に応じたグラフのデータを60秒ごとに取り直す */
export function useChartData(period: Period, reloadToken: unknown) {
  const fetcher = useCallback(
    (signal: AbortSignal) => fetchChartSourceData(period, signal),
    [period],
  );
  return usePolling(fetcher, POLL_INTERVAL_MS, reloadToken);
}
