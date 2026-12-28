/** 点の値の範囲（概要のタイルの最小〜最大・小さな折れ線） */
import type { ChartPoint } from './timeSeries';

/** 値のある点の最小と最大（なければ null） */
export function valueExtent(points: readonly ChartPoint[]): { min: number; max: number } | null {
  let min = Infinity;
  let max = -Infinity;
  for (const { y } of points) {
    if (y == null) continue;
    if (y < min) min = y;
    if (y > max) max = y;
  }
  return min <= max ? { min, max } : null;
}
