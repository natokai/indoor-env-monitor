import { describe, expect, it } from 'vitest';
import {
  previousPeriodLabel,
  RECENT_PERIOD_OPTIONS,
  recentDateRange,
  recentPeriodLabel,
  stateForPeriod,
} from './recentPeriod';

describe('RECENT_PERIOD_OPTIONS', () => {
  it('直近7日から直近10年までを選べる', () => {
    expect(RECENT_PERIOD_OPTIONS).toEqual([
      { value: '7d', label: '直近7日' },
      { value: '30d', label: '直近30日' },
      { value: '6mo', label: '直近6か月' },
      { value: '1y', label: '直近1年' },
      { value: '5y', label: '直近5年' },
      { value: '10y', label: '直近10年' },
    ]);
    expect(recentPeriodLabel('6mo')).toBe('直近6か月');
  });

  it('比べる相手は、7日なら先週、ほかは同じ長さの前の期間と呼ぶ', () => {
    expect(previousPeriodLabel('7d')).toBe('先週');
    expect(previousPeriodLabel('30d')).toBe('前の30日');
    expect(previousPeriodLabel('1y')).toBe('前の1年');
  });
});

describe('recentDateRange', () => {
  it('counts days including today, and months from the same date', () => {
    expect(recentDateRange('7d', '2026-11-29')).toEqual({
      fromDate: '2026-11-23',
      toDate: '2026-11-29',
      days: 7,
    });
    expect(recentDateRange('30d', '2026-11-29').fromDate).toBe('2026-10-31');
    expect(recentDateRange('6mo', '2026-11-29')).toMatchObject({ fromDate: '2026-05-29', days: 185 });
    expect(recentDateRange('1y', '2026-11-29')).toMatchObject({ fromDate: '2025-11-29', days: 366 });
    expect(recentDateRange('10y', '2026-11-29').fromDate).toBe('2016-11-29');
  });
});

describe('stateForPeriod', () => {
  const error = new Error('取得できない');

  it('選んだ期間のデータは、そのまま使う', () => {
    const state = { data: { period: '7d' as const, count: 3 }, error: undefined };
    expect(stateForPeriod(state, '7d')).toEqual(state);
  });

  it('期間を切り替えた直後に、前の期間の値を新しい期間の値として出さない', () => {
    const data = { period: '7d' as const, count: 3 };
    expect(stateForPeriod({ data, error: undefined }, '30d')).toEqual({ data: undefined, error: undefined });
    expect(stateForPeriod({ data, error }, '30d')).toEqual({ data: undefined, error });
  });
});
