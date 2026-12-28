/** グラフ用の時系列データの加工 */

/** Chart.js にそのまま渡せる点（parsing: false で使う） */
export interface ChartPoint {
  x: number;
  y: number | null;
}

export function toPoints<T extends { ts: string }>(
  rows: readonly T[],
  value: (row: T) => number | null,
): ChartPoint[] {
  return rows.map((row) => ({ x: Date.parse(row.ts), y: value(row) }));
}

/**
 * 点の間隔が maxGapMs より開いているところに y=null の点を挟む。
 * spanGaps: false と組み合わせると、記録がない時間が空白になる（DSN-0105 / FR-0055）。
 */
export function insertGaps(points: readonly ChartPoint[], maxGapMs: number): ChartPoint[] {
  const result: ChartPoint[] = [];
  let previous: ChartPoint | undefined;
  for (const point of points) {
    if (previous && point.x - previous.x > maxGapMs) {
      result.push({ x: previous.x + (point.x - previous.x) / 2, y: null });
    }
    result.push(point);
    previous = point;
  }
  return result;
}
