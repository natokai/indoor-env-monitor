/** 値が、基準値（DSN-0103。設定は FR-0065）の中か外かの判定 */

export interface ValueRange {
  min: number;
  max: number;
}

/** 1つの項目の快適な範囲。CO2 は上限だけなので、min は null */
export interface ComfortBounds {
  min: number | null;
  max: number;
}

export type RangeLevel = 'low' | 'within' | 'high';

/** ちょうど上限・下限の値は、範囲の中とする（バックエンドの集計と同じ） */
export function levelOf(value: number, { min, max }: ComfortBounds): RangeLevel {
  if (value > max) return 'high';
  return min != null && value < min ? 'low' : 'within';
}

export function isOutOfRange(value: number | null | undefined, bounds: ComfortBounds): boolean {
  return value != null && levelOf(value, bounds) !== 'within';
}
