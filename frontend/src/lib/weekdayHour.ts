/** 曜日と時刻ごとの表の集計と色（DSN-0108）。純粋な関数だけを置く */
import type { ComfortRanges, IndoorReading } from '../api/types';
import { zonedParts } from './datetime';
import { boundsOf, type MetricDefinition } from './metrics';

function average(values: readonly number[]): number | null {
  return values.length ? values.reduce((sum, v) => sum + v, 0) / values.length : null;
}

// --- 曜日と時刻 -------------------------------------------------------------------

/** 1時間平均の行を、日本時間の時・曜日と一緒に持つ */
export interface HourlySlot {
  ms: number;
  hour: number;
  /** 0＝月曜 … 6＝日曜 */
  weekdayMon: number;
  reading: IndoorReading;
}

export function toHourlySlots(hourly: readonly IndoorReading[]): HourlySlot[] {
  return hourly.map((reading) => {
    const ms = Date.parse(reading.ts);
    const p = zonedParts(ms);
    return { ms, hour: p.hour, weekdayMon: (p.weekday + 6) % 7, reading };
  });
}

export interface WeekdayHourGrid {
  /** [曜日（月〜日）][時（0〜23）] の平均 */
  cells: (number | null)[][];
  /** 全曜日の平均が最も高い時・最も低い時（記録がなければ null） */
  peakHour: number | null;
  lowHour: number | null;
}

/** [fromMs, toMs) の1時間平均から、value で取り出した項目の表を作る */
export function buildWeekdayHourGrid(
  slots: readonly HourlySlot[],
  value: (reading: IndoorReading) => number | null,
  fromMs: number,
  toMs: number,
): WeekdayHourGrid {
  const buckets = Array.from({ length: 7 }, () => Array.from({ length: 24 }, (): number[] => []));
  const hours = Array.from({ length: 24 }, (): number[] => []);
  for (const slot of slots) {
    if (slot.ms < fromMs || slot.ms >= toMs) continue;
    const v = value(slot.reading);
    if (v == null) continue;
    buckets[slot.weekdayMon]?.[slot.hour]?.push(v);
    hours[slot.hour]?.push(v);
  }
  const byHour = hours.map(average);
  let peakHour: number | null = null;
  let lowHour: number | null = null;
  byHour.forEach((v, hour) => {
    if (v == null) return;
    const peak = peakHour == null ? null : byHour[peakHour];
    const low = lowHour == null ? null : byHour[lowHour];
    if (peak == null || v > peak) peakHour = hour;
    if (low == null || v < low) lowHour = hour;
  });
  return { cells: buckets.map((row) => row.map(average)), peakHour, lowHour };
}

// --- 色の段階（低い側は青、高い側は赤） ---------------------------------------------

/** 色を塗り分ける目安。low〜high を等しく分け、真ん中より下を青、上を赤にする */
export interface HeatScale {
  low: number;
  high: number;
}

/** 段階の数（青3・赤3）。CSS の --heat-0〜5 と合わせる */
export const HEAT_STEPS = 6;

/** 基準値が上限だけの項目（CO2）の目安[ppm] */
const CO2_HEAT_SCALE: HeatScale = { low: 500, high: 1200 };

/** 温度・湿度は基準値（FR-0065）の両端、CO2 は固定の目安 */
export function heatScaleOf(metric: MetricDefinition, ranges: ComfortRanges): HeatScale {
  const { min, max } = boundsOf(metric, ranges);
  return min == null ? CO2_HEAT_SCALE : { low: min, high: max };
}

/** 値の段階（0＝最も低い青 … HEAT_STEPS−1＝最も高い赤）。範囲の外は両端の段階にする */
export function heatStep(value: number, scale: HeatScale): number {
  const position = (value - scale.low) / (scale.high - scale.low);
  return Math.min(HEAT_STEPS - 1, Math.max(0, Math.floor(position * HEAT_STEPS)));
}

/** 目安の真ん中（青と赤の境目） */
export function heatMidpoint(scale: HeatScale): number {
  return (scale.low + scale.high) / 2;
}
