import { describe, expect, it } from 'vitest';
import { insertGaps, toPoints } from './timeSeries';

const MINUTE = 60_000;

describe('insertGaps', () => {
  it('keeps evenly spaced points as they are', () => {
    const points = [0, 1, 2].map((i) => ({ x: i * MINUTE, y: i }));
    expect(insertGaps(points, 5 * MINUTE)).toEqual(points);
  });

  it('inserts a null point where the gap is longer than the limit', () => {
    const points = [
      { x: 0, y: 1 },
      { x: 60 * MINUTE, y: 2 },
    ];
    expect(insertGaps(points, 5 * MINUTE)).toEqual([
      { x: 0, y: 1 },
      { x: 30 * MINUTE, y: null },
      { x: 60 * MINUTE, y: 2 },
    ]);
  });

  it('does not break a line for a gap exactly at the limit', () => {
    const points = [
      { x: 0, y: 1 },
      { x: 5 * MINUTE, y: 2 },
    ];
    expect(insertGaps(points, 5 * MINUTE)).toHaveLength(2);
  });

  it('handles empty input', () => {
    expect(insertGaps([], MINUTE)).toEqual([]);
  });
});

describe('toPoints', () => {
  it('converts ISO timestamps to epoch milliseconds and keeps nulls', () => {
    const rows = [
      { ts: '2026-11-03T12:00:00Z', value: 800 },
      { ts: '2026-11-03T21:01:00+09:00', value: null },
    ];
    expect(toPoints(rows, (r) => r.value)).toEqual([
      { x: Date.UTC(2026, 10, 3, 12, 0), y: 800 },
      { x: Date.UTC(2026, 10, 3, 12, 1), y: null },
    ]);
  });
});
