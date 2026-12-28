/** 概要の一文（DSN-0100）：最後の記録から、今の空気を一言で表す */
import type { ComfortRanges, IndoorReading } from '../api/types';
import { formatRecordTime } from './datetime';
import { formatNumber } from './format';
import { boundsOf, describeRange, METRIC_ORDER, METRICS } from './metrics';
import { isOutOfRange } from './thresholds';

export type AirSummaryKind = 'none' | 'co2' | 'temperature' | 'humidity' | 'partial' | 'good';

export interface AirSummary {
  kind: AirSummaryKind;
  title: string;
  body: string;
  /** 注意の色にするか */
  warn: boolean;
  /** 最後の記録が古い */
  stale: boolean;
}

/** 古い記録のときに一文の頭に付ける「14:02 の記録では、」（今日でなければ日付も付ける） */
function recordPrefix(ts: number, now: number): string {
  return `${formatRecordTime(ts, now)} の記録では、`;
}

/** 温度・湿度の注意に添える CO2 の状態（基準を超えていれば、先に CO2 の注意を出している） */
function co2Note(co2: number | null): string {
  return co2 == null ? 'CO2 の値は記録されていません。' : 'CO2 は基準内です。';
}

export function summarizeAir(
  reading: IndoorReading | null | undefined,
  now: number,
  ranges: ComfortRanges,
  staleAfterMs: number,
): AirSummary {
  if (!reading) {
    return {
      kind: 'none',
      title: 'まだ記録がありません',
      body: '端末の記録を自動で取得すると、ここに今の空気の状態が出ます。',
      warn: false,
      stale: false,
    };
  }
  const stale = now - Date.parse(reading.ts) > staleAfterMs;
  const at = stale ? recordPrefix(Date.parse(reading.ts), now) : '';
  const { co2_ppm: co2, temperature_c: temperature, humidity_pct: humidity } = reading;
  const bounds = {
    co2: boundsOf(METRICS.co2, ranges),
    temperature: boundsOf(METRICS.temperature, ranges),
    humidity: boundsOf(METRICS.humidity, ranges),
  };

  if (isOutOfRange(co2, bounds.co2)) {
    return {
      kind: 'co2',
      title: '換気をおすすめします',
      body: `${at}CO2 が ${formatNumber(co2)}ppm で、基準の ${formatNumber(bounds.co2.max)}ppm を超えています。窓を開けるなどして換気してください。`,
      warn: true,
      stale,
    };
  }
  if (isOutOfRange(temperature, bounds.temperature)) {
    return {
      kind: 'temperature',
      title: '室温が快適な範囲を外れています',
      body: `${at}室温が ${formatNumber(temperature, 1)}℃ で、快適な範囲（${describeRange(METRICS.temperature, bounds.temperature)}）の外です。${co2Note(co2)}`,
      warn: true,
      stale,
    };
  }
  if (isOutOfRange(humidity, bounds.humidity)) {
    return {
      kind: 'humidity',
      title: '湿度が快適な範囲を外れています',
      body: `${at}湿度が ${formatNumber(humidity)}% で、快適な範囲（${describeRange(METRICS.humidity, bounds.humidity)}）の外です。${co2Note(co2)}`,
      warn: true,
      stale,
    };
  }
  const labels = (hasValue: boolean) =>
    METRIC_ORDER.filter((key) => (METRICS[key].indoor(reading) != null) === hasValue)
      .map((key) => METRICS[key].label)
      .join('・');
  const present = labels(true);
  // 値のない項目があるときは「すべて快適」と言わない
  const missing = labels(false);
  if (missing) {
    return {
      kind: 'partial',
      title: '一部の値が記録されていません',
      body: `${at}${missing}の値がありません。${present ? `${present}は快適な範囲です。` : ''}`,
      warn: true,
      stale,
    };
  }
  return {
    kind: 'good',
    title: '良い状態です',
    body: `${at}${present}はすべて快適な範囲です。`,
    warn: false,
    stale,
  };
}
