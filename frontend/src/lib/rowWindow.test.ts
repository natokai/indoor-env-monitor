import { describe, expect, it } from 'vitest';
import { OVERSCAN_ROWS, rowWindow, visibleRows } from './rowWindow';

const ROW = 40;

describe('visibleRows', () => {
  it('スクロールの位置と枠の高さから、見えている行を求める（端で切れた行も数える）', () => {
    expect(visibleRows(0, 400, ROW)).toEqual({ first: 0, count: 11 });
    expect(visibleRows(100, 400, ROW)).toEqual({ first: 2, count: 11 });
  });

  it('端で跳ね返るスクロール（負の位置）でも、先頭の行から数える', () => {
    expect(visibleRows(-30, 400, ROW).first).toBe(0);
  });
});

describe('rowWindow', () => {
  it('行が多くても、見えている行とその前後だけを描く', () => {
    expect(rowWindow({ first: 1000, count: 11 }, 100_000)).toEqual({
      start: 1000 - OVERSCAN_ROWS,
      end: 1011 + OVERSCAN_ROWS,
    });
  });

  it('先頭と末尾を超えない', () => {
    expect(rowWindow({ first: 0, count: 11 }, 5)).toEqual({ start: 0, end: 5 });
    expect(rowWindow({ first: 90, count: 11 }, 100).end).toBe(100);
    expect(rowWindow({ first: 0, count: 11 }, 0)).toEqual({ start: 0, end: 0 });
  });

  it('行が減って位置が末尾より先になっても、最後の行を描く', () => {
    expect(rowWindow({ first: 500, count: 11 }, 100)).toEqual({ start: 89 - OVERSCAN_ROWS, end: 100 });
  });
});
