/** 概要の「気づき」：期間の記録が、基準値に収まっていたかどうか（FR-0049） */
import type { ComfortRanges, IndoorReading } from '../api/types';
import { boundsOf, METRICS, type MetricKey } from './metrics';
import { isOutOfRange } from './thresholds';

/** within：すべての記録が基準値の中 / outside：外れた記録がある / none：値のある記録がない */
export type PeriodVerdict = 'within' | 'outside' | 'none';

function judgeMetric(
  metric: MetricKey,
  readings: readonly IndoorReading[],
  ranges: ComfortRanges,
): PeriodVerdict {
  const definition = METRICS[metric];
  const bounds = boundsOf(definition, ranges);
  if (readings.some((row) => isOutOfRange(definition.indoor(row), bounds))) return 'outside';
  return readings.some((row) => definition.indoor(row) != null) ? 'within' : 'none';
}

export function judgePeriod(
  readings: readonly IndoorReading[],
  ranges: ComfortRanges,
): Readonly<Record<MetricKey, PeriodVerdict>> {
  return {
    co2: judgeMetric('co2', readings, ranges),
    temperature: judgeMetric('temperature', readings, ranges),
    humidity: judgeMetric('humidity', readings, ranges),
  };
}
