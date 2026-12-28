import { describe, expect, it } from 'vitest';
import {
  formatBucketTime,
  formatDateTime,
  formatDuration,
  formatFullDate,
  formatHm,
  formatIsoDate,
  formatIsoDateNear,
  formatIsoDateShort,
  formatPaddedDate,
  formatRecordTime,
  formatRelative,
  shiftIsoDate,
  shiftIsoMonths,
  toIsoDate,
  zonedDateToEpochMs,
  zonedParts,
} from './datetime';

// 2026-11-05（木）17:12 JST
const NOW = Date.UTC(2026, 10, 5, 8, 12);

describe('zonedParts', () => {
  it('uses Japan time', () => {
    expect(zonedParts(Date.UTC(2026, 10, 4, 15, 30))).toEqual({
      year: 2026,
      month: 11,
      day: 5,
      hour: 0,
      minute: 30,
      weekday: 4,
    });
  });
});

describe('formatting', () => {
  it('formats times and dates', () => {
    expect(formatHm(NOW)).toBe('17:12');
    expect(formatHm(Date.UTC(2026, 10, 5, 0, 5))).toBe('9:05');
    expect(formatDateTime(NOW)).toBe('2026/11/05 17:12');
    expect(formatDateTime(Date.UTC(2025, 11, 31, 15, 5))).toBe('2026/01/01 00:05');
    expect(formatPaddedDate(NOW)).toBe('2026/11/05');
    expect(formatPaddedDate(Date.UTC(2025, 11, 31, 15, 5))).toBe('2026/01/01');
    expect(formatIsoDate('2026-01-05')).toBe('2026/01/05');
    expect(formatIsoDateShort('2026-11-01')).toBe('11/1（日）');
    expect(toIsoDate(Date.UTC(2026, 10, 4, 15, 0))).toBe('2026-11-05');
  });

  it('formats relative times', () => {
    expect(formatRelative(NOW - 20_000, NOW)).toBe('たった今');
    expect(formatRelative(NOW - 5 * 60_000, NOW)).toBe('5分前');
    expect(formatRelative(NOW - 190 * 60_000, NOW)).toBe('3時間前');
    expect(formatRelative(NOW - 50 * 3_600_000, NOW)).toBe('2日前');
  });

  it('formats durations', () => {
    expect(formatDuration(45)).toBe('45分');
    expect(formatDuration(120)).toBe('2時間');
    expect(formatDuration(90)).toBe('1時間30分');
  });
});

describe('dates', () => {
  it('shifts dates across months', () => {
    expect(shiftIsoDate('2026-11-01', -1)).toBe('2026-10-31');
    expect(shiftIsoDate('2026-12-31', 1)).toBe('2027-01-01');
  });

  it('converts a local hour to epoch milliseconds', () => {
    expect(zonedDateToEpochMs('2026-11-05', 8)).toBe(Date.UTC(2026, 10, 4, 23, 0));
  });
});

describe('shiftIsoMonths', () => {
  it('moves by months and years', () => {
    expect(shiftIsoMonths('2026-11-17', -6)).toBe('2026-05-17');
    expect(shiftIsoMonths('2026-11-17', -120)).toBe('2016-11-17');
    expect(shiftIsoMonths('2026-01-15', 1)).toBe('2026-02-15');
  });

  it('clamps to the end of a shorter month', () => {
    expect(shiftIsoMonths('2026-08-31', -6)).toBe('2026-02-28');
    expect(shiftIsoMonths('2028-02-29', -12)).toBe('2027-02-28');
  });
});

describe('formatRecordTime', () => {
  it('omits the date today and the year this year', () => {
    expect(formatRecordTime(Date.UTC(2026, 10, 5, 0, 5), NOW)).toBe('9:05');
    expect(formatRecordTime(Date.UTC(2026, 10, 3, 5, 0), NOW)).toBe('11/3 14:00');
    expect(formatRecordTime(Date.UTC(2025, 11, 31, 14, 59), NOW)).toBe('2025/12/31 23:59');
  });
});

describe('formatBucketTime', () => {
  it('shows the hour of an hourly bucket, with the date unless today', () => {
    expect(formatBucketTime(Date.UTC(2026, 10, 5, 4, 0), '1h', NOW)).toBe('13時台');
    expect(formatBucketTime(Date.UTC(2026, 10, 3, 15, 0), '1h', NOW)).toBe('11/4 0時台');
    expect(formatBucketTime(Date.UTC(2025, 11, 31, 14, 0), '1h', NOW)).toBe('2025/12/31 23時台');
  });

  it('shows the date of a daily bucket, with the year unless this year', () => {
    expect(formatBucketTime(Date.UTC(2026, 10, 4, 15, 0), '1d', NOW)).toBe('11/5');
    expect(formatBucketTime(Date.UTC(2025, 10, 21, 15, 0), '1d', NOW)).toBe('2025/11/22');
  });
});

describe('formatFullDate', () => {
  it('includes the year', () => {
    expect(formatFullDate(NOW)).toBe('2026年11月5日');
  });
});

describe('formatIsoDateNear', () => {
  it('今年の日付は月日だけ、ほかの年なら年も付ける', () => {
    expect(formatIsoDateNear('2026-11-05', '2026-12-28')).toBe('11/5（木）');
    expect(formatIsoDateNear('2025-11-05', '2026-12-28')).toBe('2025/11/5（水）');
  });
});
