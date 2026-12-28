/** 室内の3項目（温度・湿度・CO2）の表示のしかた（DSN-0099 / DSN-0103） */
import type {
  ComfortRanges,
  DifferenceSummary,
  IndoorReading,
  IndoorSummary,
  MetricSummary,
  OutdoorDifference,
  OutdoorReading,
} from '../api/types';
import { formatNumber } from './format';
import { levelOf, type ComfortBounds, type RangeLevel, type ValueRange } from './thresholds';

export type MetricKey = 'temperature' | 'humidity' | 'co2';

/** どの画面でも、この順に並べる（NFR-0003） */
export const METRIC_ORDER: readonly MetricKey[] = ['temperature', 'humidity', 'co2'];

export interface MetricDefinition {
  key: MetricKey;
  label: string;
  unit: string;
  /** 表示する小数の桁数 */
  digits: number;
  /** 線の色（CSS の変数名） */
  colorVar: string;
  /** 項目の名前など、文字の色（CSS の変数名） */
  textColorVar: string;
  /** 保存してよい値の範囲。バックエンドの models.py の VALID_RANGES と同じ値にする */
  valid: ValueRange;
  indoor: (row: IndoorReading) => number | null;
  /** 外の値（ない項目は null） */
  outdoor: ((row: OutdoorReading) => number | null) | null;
  /** 推移の数値（期間の平均・最高・最低など） */
  summary: (summary: IndoorSummary) => MetricSummary | null;
  /** 推移の「外との差」（外の値がない項目は null） */
  difference: ((difference: OutdoorDifference) => DifferenceSummary | null) | null;
  /** 基準値の設定（FR-0065）の、下限と上限の項目。CO2 は上限だけ */
  comfort: { min: keyof ComfortRanges | null; max: keyof ComfortRanges };
  /** タイルの状態の一言 */
  status: (level: RangeLevel) => string;
}

export const METRICS: Readonly<Record<MetricKey, MetricDefinition>> = {
  co2: {
    key: 'co2',
    label: 'CO2',
    unit: 'ppm',
    digits: 0,
    colorVar: '--co2',
    textColorVar: '--co2-text',
    valid: { min: 0, max: 40_000 },
    indoor: (r) => r.co2_ppm,
    outdoor: null,
    summary: (s) => s.co2_ppm,
    difference: null,
    comfort: { min: null, max: 'co2_max_ppm' },
    status: (level) => (level === 'high' ? '基準超え・換気をおすすめします' : '良好'),
  },
  temperature: {
    key: 'temperature',
    label: '温度',
    unit: '℃',
    digits: 1,
    colorVar: '--temp',
    textColorVar: '--temp-text',
    valid: { min: -10, max: 60 },
    indoor: (r) => r.temperature_c,
    outdoor: (r) => r.temperature_c,
    summary: (s) => s.temperature_c,
    difference: (d) => d.temperature_c,
    comfort: { min: 'temperature_min_c', max: 'temperature_max_c' },
    status: (level) => ({ low: '寒い・基準外', within: '快適', high: '暑い・基準外' })[level],
  },
  humidity: {
    key: 'humidity',
    label: '湿度',
    unit: '%',
    // センサーの誤差が ±6% なので、小数は出さない
    digits: 0,
    colorVar: '--hum',
    textColorVar: '--hum-text',
    valid: { min: 0, max: 100 },
    indoor: (r) => r.humidity_pct,
    outdoor: (r) => r.humidity_pct,
    summary: (s) => s.humidity_pct,
    difference: (d) => d.humidity_pct,
    comfort: { min: 'humidity_min_pct', max: 'humidity_max_pct' },
    status: (level) => ({ low: '乾燥・基準外', within: '快適', high: '多湿・基準外' })[level],
  },
};

/** 設定してある基準値のうち、この項目の範囲 */
export function boundsOf({ comfort }: MetricDefinition, ranges: ComfortRanges): ComfortBounds {
  return { min: comfort.min && ranges[comfort.min], max: ranges[comfort.max] };
}

/** 基準値は、設定した桁のまま出す（18 は「18」、20.5 は「20.5」） */
function formatBound(value: number, { digits }: MetricDefinition): string {
  return formatNumber(value, Number.isInteger(value) ? 0 : digits);
}

/** 例：「1,000ppm 以下」「18〜28℃」 */
export function describeRange(metric: MetricDefinition, { min, max }: ComfortBounds): string {
  const upper = `${formatBound(max, metric)}${metric.unit}`;
  return min == null ? `${upper} 以下` : `${formatBound(min, metric)}〜${upper}`;
}

/** 「基準を外れた時間」の説明。例：「1,000ppm 超え」「18〜28℃ の外」 */
export function describeOutOfRange(metric: MetricDefinition, bounds: ComfortBounds): string {
  return bounds.min == null
    ? `${formatBound(bounds.max, metric)}${metric.unit} 超え`
    : `${describeRange(metric, bounds)} の外`;
}

/** タイルの状態の一言。値がなければ「—」 */
export function statusText(
  metric: MetricDefinition,
  value: number | null | undefined,
  bounds: ComfortBounds,
): string {
  return value == null ? '—' : metric.status(levelOf(value, bounds));
}
