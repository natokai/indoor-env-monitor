/** 設定の画面の、数値の入力欄 */
import { formatNumber } from './format';
import type { ValueRange } from './thresholds';

export interface NumberInputRule {
  /** 入力できる範囲 */
  range: ValueRange;
  /** 入力できる刻みの小数の桁数 */
  digits: number;
}

/** 入力した値。範囲の外か、刻みに合わなければ null */
export function parseNumberInput(text: string, { range, digits }: NumberInputRule): number | null {
  const value = text.trim() === '' ? NaN : Number(text);
  const inRange = value >= range.min && value <= range.max;
  return inRange && Number(value.toFixed(digits)) === value ? value : null;
}

export function inputStep({ digits }: NumberInputRule): number {
  return 10 ** -digits;
}

/** マイナスは数学の記号（U+2212）にする */
function formatLimit(value: number): string {
  return value < 0 ? `−${formatNumber(-value)}` : formatNumber(value);
}

/** 例：「−10〜60℃（0.1℃刻み）」 */
export function describeInputRule(rule: NumberInputRule, unit: string): string {
  const { min, max } = rule.range;
  const step = formatNumber(inputStep(rule), rule.digits);
  return `${formatLimit(min)}〜${formatLimit(max)}${unit}（${step}${unit}刻み）`;
}
