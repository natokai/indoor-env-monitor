/** 室内環境の平均・最大・最小と、前の期間との差（FR-0058） */
import type { MetricSummary } from '../api/types';
import type { MetricKey } from './metrics';

export type Statistic = 'average' | 'maximum' | 'minimum';

export const STATISTIC_OPTIONS: readonly { value: Statistic; label: string }[] = [
  { value: 'average', label: '平均' },
  { value: 'maximum', label: '最大' },
  { value: 'minimum', label: '最小' },
];

export interface StatisticValue {
  value: number;
  /** 最大・最小を記録した時刻（平均なら null） */
  ts: string | null;
}

export function statisticOf(summary: MetricSummary | null, statistic: Statistic): StatisticValue | null {
  if (!summary) return null;
  return statistic === 'average' ? { value: summary.average, ts: null } : summary[statistic];
}

/**
 * 前の期間との差の出し方。CO2 は割合（％）で、下がれば良い。
 * 温度・湿度は差（℃・％）で出す。上下のどちらが良いとは言えないので、良し悪しは付けない
 */
export type MetricChange = { kind: 'percent'; lowerIsBetter: boolean } | { kind: 'difference' };

export const METRIC_CHANGES: Readonly<Record<MetricKey, MetricChange>> = {
  temperature: { kind: 'difference' },
  humidity: { kind: 'difference' },
  co2: { kind: 'percent', lowerIsBetter: true },
};

/** 前の期間との差。割合は整数の％、差は digits 桁に丸める。どちらかの値がなければ null */
export function metricChange(
  current: number | null,
  previous: number | null,
  change: MetricChange,
  digits: number,
): number | null {
  if (current == null || previous == null) return null;
  if (change.kind === 'percent') {
    return previous > 0 ? Math.round(((current - previous) / previous) * 100) : null;
  }
  const scale = 10 ** digits;
  return Math.round((current - previous) * scale) / scale;
}
