/** 概要のタイルの「外より +3.1℃」（DSN-0102）：最後の室内の記録と、最新の外の観測の差 */
import type { IndoorReading, OutdoorReading } from '../api/types';
import { HOUR_MS } from './datetime';
import type { MetricDefinition } from './metrics';

/** 室内の記録と外の観測の時刻がこれより離れていたら、同じ時の値とはいえないので比べない */
export const MAX_TIME_APART_MS = HOUR_MS;

/** 室内 − 外。外の値がない項目・どちらかの値がない・時刻が離れているときは null */
export function currentDifference(
  metric: MetricDefinition,
  indoor: IndoorReading | null | undefined,
  outdoor: OutdoorReading | null | undefined,
): number | null {
  if (!metric.outdoor || !indoor || !outdoor) return null;
  if (Math.abs(Date.parse(indoor.ts) - Date.parse(outdoor.ts)) > MAX_TIME_APART_MS) return null;
  const inside = metric.indoor(indoor);
  const outside = metric.outdoor(outdoor);
  return inside == null || outside == null ? null : inside - outside;
}
