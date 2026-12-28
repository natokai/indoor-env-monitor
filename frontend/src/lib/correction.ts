/** 測定値の補正（FR-0063）の入力と、補正した値の計算 */
import type { IndoorCorrection } from '../api/types';
import { METRIC_ORDER, METRICS, type MetricKey } from './metrics';
import { describeInputRule, parseNumberInput, type NumberInputRule } from './numberInput';

interface CorrectionRule extends NumberInputRule {
  field: keyof IndoorCorrection;
}

/** 入力できる範囲は、バックエンドの models.py の CORRECTION_RANGES と同じ値にする */
export const CORRECTION_RULES: Readonly<Record<MetricKey, CorrectionRule>> = {
  co2: { field: 'co2_ppm', range: { min: -1000, max: 1000 }, digits: 0 },
  temperature: { field: 'temperature_c', range: { min: -10, max: 10 }, digits: 1 },
  humidity: { field: 'humidity_pct', range: { min: -30, max: 30 }, digits: 0 },
};

/** 入力欄の文字 */
export type CorrectionDraft = Readonly<Record<MetricKey, string>>;

export interface CorrectionError {
  metric: MetricKey;
  message: string;
}

export function toDraft(correction: IndoorCorrection): CorrectionDraft {
  return {
    co2: String(correction.co2_ppm),
    temperature: String(correction.temperature_c),
    humidity: String(correction.humidity_pct),
  };
}

/** 入力した補正の値。保存できない入力なら null */
function parseAmount(metric: MetricKey, text: string): number | null {
  return parseNumberInput(text, CORRECTION_RULES[metric]);
}

/** 保存する形にする。1つでも保存できない入力があれば null */
export function toCorrection(draft: CorrectionDraft): IndoorCorrection | null {
  const co2 = parseAmount('co2', draft.co2);
  const temperature = parseAmount('temperature', draft.temperature);
  const humidity = parseAmount('humidity', draft.humidity);
  if (co2 == null || temperature == null || humidity == null) return null;
  return { co2_ppm: co2, temperature_c: temperature, humidity_pct: humidity };
}

export function isSameCorrection(a: IndoorCorrection, b: IndoorCorrection): boolean {
  return METRIC_ORDER.every((metric) => {
    const { field } = CORRECTION_RULES[metric];
    return a[field] === b[field];
  });
}

/** 保存できない入力と、入力できる範囲 */
export function correctionErrors(draft: CorrectionDraft): CorrectionError[] {
  return METRIC_ORDER.filter((metric) => parseAmount(metric, draft[metric]) == null).map((metric) => {
    const { label, unit } = METRICS[metric];
    const rule = describeInputRule(CORRECTION_RULES[metric], unit);
    return { metric, message: `${label}の補正は、${rule}で入力してください` };
  });
}

/** 端末の値に、入力中の補正を足した値（保存したあとに画面に出る値） */
export function correctedValue(metric: MetricKey, measured: number | null, text: string): number | null {
  const amount = parseAmount(metric, text);
  if (measured == null || amount == null) return null;
  const { valid } = METRICS[metric];
  return Math.min(Math.max(measured + amount, valid.min), valid.max);
}
