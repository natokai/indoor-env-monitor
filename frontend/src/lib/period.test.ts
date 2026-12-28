import { describe, expect, it } from 'vitest';
import { getPeriodRange, getPreviousPeriodRange, PERIOD_ORDER, PERIODS } from './period';

describe('PERIODS', () => {
  it('matches the granularity table in the spec (DSN-0104)', () => {
    expect(PERIOD_ORDER.map((p) => [p, PERIODS[p].bucket, PERIODS[p].weatherBucket])).toEqual([
      ['24h', 'raw', 'raw'],
      ['7d', '1h', 'raw'],
      ['30d', '1h', 'raw'],
      ['6mo', '1d', '1d'],
      ['1y', '1d', '1d'],
      ['5y', '1d', '1d'],
      ['10y', '1d', '1d'],
    ]);
  });

  it('compares with outdoor by hourly or daily averages (DSN-0033)', () => {
    expect(PERIOD_ORDER.map((p) => [p, PERIODS[p].differenceBucket])).toEqual([
      ['24h', '1h'],
      ['7d', '1h'],
      ['30d', '1h'],
      ['6mo', '1d'],
      ['1y', '1d'],
      ['5y', '1d'],
      ['10y', '1d'],
    ]);
  });

  it('puts the long periods in the drop-down (DSN-0087)', () => {
    expect(PERIOD_ORDER.filter((p) => PERIODS[p].group === 'long')).toEqual(['6mo', '1y', '5y', '10y']);
  });

  it('shows condition markers only for 7d and 30d (DSN-0106)', () => {
    expect(PERIOD_ORDER.filter((p) => PERIODS[p].showConditions)).toEqual(['7d', '30d']);
  });
});

describe('getPeriodRange', () => {
  it('ends now and uses dates in Asia/Tokyo', () => {
    // 2026-11-03 00:30 JST = 2026-11-02 15:30 UTC
    const now = new Date(Date.UTC(2026, 10, 2, 15, 30));
    const range = getPeriodRange('7d', now);

    expect(range.to).toBe('2026-11-02T15:30:00.000Z');
    expect(range.from).toBe('2026-10-26T15:30:00.000Z');
    expect(range.toDate).toBe('2026-11-03');
    expect(range.fromDate).toBe('2026-10-27');
    expect(range.endMs - range.startMs).toBe(7 * 24 * 60 * 60 * 1000);
  });

  it.each([
    ['6mo', '2026-05-03', Date.UTC(2026, 4, 2, 15)],
    ['1y', '2025-11-03', Date.UTC(2025, 10, 2, 15)],
    ['5y', '2021-11-03', Date.UTC(2021, 10, 2, 15)],
    ['10y', '2016-11-03', Date.UTC(2016, 10, 2, 15)],
  ] as const)('starts %s at midnight (JST) on the same date', (period, fromDate, startMs) => {
    // 2026-11-03 00:30 JST
    const now = new Date(Date.UTC(2026, 10, 2, 15, 30));
    const range = getPeriodRange(period, now);

    expect(range.fromDate).toBe(fromDate);
    expect(range.startMs).toBe(startMs);
    expect(range.from).toBe(new Date(startMs).toISOString());
    expect(range.endMs).toBe(now.getTime());
  });
});

describe('getPreviousPeriodRange', () => {
  // 2026-11-03 00:30 JST
  const now = new Date(Date.UTC(2026, 10, 2, 15, 30));

  it.each(['7d', '30d', '6mo', '1y', '10y'] as const)('ends where %s starts', (period) => {
    expect(getPreviousPeriodRange(period, now).to).toBe(getPeriodRange(period, now).from);
  });

  it('has the same length for days, and starts on the same date for months', () => {
    expect(getPreviousPeriodRange('7d', now).from).toBe('2026-10-19T15:30:00.000Z');
    expect(getPreviousPeriodRange('6mo', now).from).toBe('2025-11-02T15:00:00.000Z');
    expect(getPreviousPeriodRange('1y', now).from).toBe('2024-11-02T15:00:00.000Z');
  });
});
