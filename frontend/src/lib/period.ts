/** 推移のグラフの期間と粒度（DSN-0087 / DSN-0104） */
import type { Bucket } from '../api/types';
import { DAY_MS, HOUR_MS, MINUTE_MS, shiftIsoMonths, toIsoDate, zonedDateToEpochMs } from './datetime';

export type Period = '24h' | '7d' | '30d' | '6mo' | '1y' | '5y' | '10y';

/** 室内（1分ごと）と外（10分ごと）は記録の時刻がそろわないので、差は区切りの平均で比べる */
export type DifferenceBucket = Exclude<Bucket, 'raw'>;

/**
 * 期間の長さ。短い期間は今から一定の時間だけさかのぼる。
 * 長い期間は月の数で数え、横軸の始まりをその日の0時（表示用のタイムゾーン）にそろえる
 * （1日平均の区切りと合わせるため）
 */
export type PeriodSpan = { kind: 'duration'; ms: number } | { kind: 'months'; months: number };

export interface PeriodConfig {
  label: string;
  /** よく使う期間はボタン（primary）、使う頻度の低い期間は「長期間」のプルダウン（long）で選ぶ */
  group: 'primary' | 'long';
  span: PeriodSpan;
  /** 室内値の粒度 */
  bucket: Bucket;
  /** 外の天気の粒度 */
  weatherBucket: Bucket;
  /** 「外との差」を比べる区切り（DSN-0033。グラフの点と同じ平均どうしで比べる） */
  differenceBucket: DifferenceBucket;
  /** 横軸の目盛りの単位と間隔 */
  timeUnit: 'hour' | 'day' | 'month' | 'year';
  tickStep: number;
  /** 体調の印を重ねるか（DSN-0106：7日・30日表示のとき） */
  showConditions: boolean;
  /** 室内値の点の間隔がこれより開いたら線を切る（記録がない時間＝空白） */
  indoorGapMs: number;
  /**
   * 外の値の点の間隔がこれより開いたら線を切る。取得間隔は既定で10分（FR-0027）。
   * 観測そのもの（raw）のときは、.env で30分まで延ばしても途切れないよう30分の2.5倍にする
   */
  weatherGapMs: number;
}

const RAW_WEATHER_GAP_MS = 75 * MINUTE_MS;
const HOURLY_GAP_MS = 1.5 * HOUR_MS;
const DAILY_GAP_MS = 1.5 * DAY_MS;

/** 長い期間の共通の設定（1日平均） */
function longPeriod(label: string, months: number, timeUnit: 'month' | 'year'): PeriodConfig {
  return {
    label,
    group: 'long',
    span: { kind: 'months', months },
    bucket: '1d',
    weatherBucket: '1d',
    differenceBucket: '1d',
    timeUnit,
    tickStep: 1,
    showConditions: false,
    indoorGapMs: DAILY_GAP_MS,
    weatherGapMs: DAILY_GAP_MS,
  };
}

export const PERIODS: Readonly<Record<Period, PeriodConfig>> = {
  '24h': {
    label: '24時間',
    group: 'primary',
    span: { kind: 'duration', ms: DAY_MS },
    bucket: 'raw',
    weatherBucket: 'raw',
    differenceBucket: '1h',
    timeUnit: 'hour',
    tickStep: 3,
    showConditions: false,
    indoorGapMs: 5 * MINUTE_MS,
    weatherGapMs: RAW_WEATHER_GAP_MS,
  },
  '7d': {
    label: '7日',
    group: 'primary',
    span: { kind: 'duration', ms: 7 * DAY_MS },
    bucket: '1h',
    weatherBucket: 'raw',
    differenceBucket: '1h',
    timeUnit: 'day',
    tickStep: 1,
    showConditions: true,
    indoorGapMs: HOURLY_GAP_MS,
    weatherGapMs: RAW_WEATHER_GAP_MS,
  },
  '30d': {
    label: '30日',
    group: 'primary',
    span: { kind: 'duration', ms: 30 * DAY_MS },
    bucket: '1h',
    weatherBucket: 'raw',
    differenceBucket: '1h',
    timeUnit: 'day',
    tickStep: 1,
    showConditions: true,
    indoorGapMs: HOURLY_GAP_MS,
    weatherGapMs: RAW_WEATHER_GAP_MS,
  },
  '6mo': longPeriod('6か月', 6, 'month'),
  '1y': longPeriod('1年', 12, 'month'),
  '5y': longPeriod('5年', 5 * 12, 'year'),
  '10y': longPeriod('10年', 10 * 12, 'year'),
};

export const PERIOD_ORDER: readonly Period[] = ['24h', '7d', '30d', '6mo', '1y', '5y', '10y'];

export interface PeriodRange {
  /** 開始・終了（UNIX ミリ秒）。グラフの横軸の範囲 */
  startMs: number;
  endMs: number;
  /** API に渡す日時（ISO 8601、UTC） */
  from: string;
  to: string;
  /** 体調記録を取る日付の範囲（YYYY-MM-DD、両端を含む） */
  fromDate: string;
  toDate: string;
}

/** now から、期間の count 個分だけさかのぼった時刻 */
function periodStartMs(span: PeriodSpan, now: Date, count = 1): number {
  switch (span.kind) {
    case 'duration':
      return now.getTime() - count * span.ms;
    case 'months':
      return zonedDateToEpochMs(shiftIsoMonths(toIsoDate(now), -count * span.months), 0);
  }
}

export function getPeriodRange(period: Period, now: Date): PeriodRange {
  const endMs = now.getTime();
  const startMs = periodStartMs(PERIODS[period].span, now);
  const start = new Date(startMs);
  return {
    startMs,
    endMs,
    from: start.toISOString(),
    to: now.toISOString(),
    fromDate: toIsoDate(start),
    toDate: toIsoDate(now),
  };
}

/** 比べる相手にする、すぐ前の同じ長さの期間（API に渡す日時） */
export function getPreviousPeriodRange(period: Period, now: Date): Pick<PeriodRange, 'from' | 'to'> {
  const { span } = PERIODS[period];
  return {
    from: new Date(periodStartMs(span, now, 2)).toISOString(),
    to: new Date(periodStartMs(span, now)).toISOString(),
  };
}
