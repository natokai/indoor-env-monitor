/** 数値の表示 */

const PLACEHOLDER = '—';

/** null なら「—」。digits は小数の桁数 */
export function formatNumber(value: number | null | undefined, digits = 0): string {
  if (value == null) return PLACEHOLDER;
  return value.toLocaleString('ja-JP', {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}

/**
 * 符号付きの差（例：「+3.1」「−2.0」）。表示の桁で 0 になるときは「±0.0」。null なら「—」。
 * マイナスは数学の記号（U+2212）にする
 */
export function formatSignedNumber(value: number | null | undefined, digits = 0): string {
  if (value == null) return PLACEHOLDER;
  const factor = 10 ** digits;
  const magnitude = Math.round(Math.abs(value) * factor) / factor;
  const sign = magnitude === 0 ? '±' : value > 0 ? '+' : '−';
  return `${sign}${formatNumber(magnitude, digits)}`;
}
