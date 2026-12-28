import { describe, expect, it } from 'vitest';
import type { ConditionLevel, DailyCondition } from '../api/types';
import {
  BODY_TEMP_LIMITS,
  countConditions,
  hasAnyDetail,
  initialConditionDetails,
  isAutoFilled,
  latestDetailsBefore,
  SLEEP_HOURS_LIMITS,
  stepValue,
} from './conditions';

const record = (
  date: string,
  condition: ConditionLevel,
  details: Partial<Pick<DailyCondition, 'body_temp_c' | 'sleep_hours' | 'memo'>> = {},
): DailyCondition => ({
  date,
  condition,
  body_temp_c: null,
  sleep_hours: null,
  memo: null,
  updated_at: `${date}T08:00:00+09:00`,
  ...details,
});

describe('isAutoFilled', () => {
  it('is off unless a start date is set', () => {
    expect(isAutoFilled('2020-01-06', null)).toBe(false);
  });

  it('applies from the start date', () => {
    expect(isAutoFilled('2020-01-05', '2020-01-06')).toBe(false);
    expect(isAutoFilled('2020-01-06', '2020-01-06')).toBe(true);
  });
});

describe('stepValue', () => {
  it('starts from the initial value when empty', () => {
    expect(stepValue(null, 1, BODY_TEMP_LIMITS)).toBe(36.5);
    expect(stepValue(null, -1, SLEEP_HOURS_LIMITS)).toBe(7);
  });

  it('steps without floating point drift', () => {
    expect(stepValue(36.5, 1, BODY_TEMP_LIMITS)).toBe(36.6);
    expect(stepValue(36.6, -1, BODY_TEMP_LIMITS)).toBe(36.5);
    expect(stepValue(7, 1, SLEEP_HOURS_LIMITS)).toBe(7.5);
  });

  it('stays within the limits', () => {
    expect(stepValue(42, 1, BODY_TEMP_LIMITS)).toBe(42);
    expect(stepValue(0, -1, SLEEP_HOURS_LIMITS)).toBe(0);
  });
});

describe('countConditions', () => {
  it('counts days for each condition', () => {
    const records = [
      record('2026-11-01', 'good'),
      record('2026-11-02', 'normal'),
      record('2026-11-03', 'good'),
    ];

    expect(countConditions(records)).toEqual({ good: 2, normal: 1, bad: 0 });
  });
});

describe('latestDetailsBefore', () => {
  const records = [
    record('2020-01-01', 'normal', { body_temp_c: 36.5, sleep_hours: 6.5, memo: '特になし' }),
    record('2020-01-02', 'normal'),
    record('2020-01-03', 'bad', { sleep_hours: 5 }),
    record('2020-01-05', 'good', { memo: '元気' }),
  ];

  it('takes the nearest earlier value of each field, even from a bad day', () => {
    expect(latestDetailsBefore(records, '2020-01-05')).toEqual({ body_temp_c: 36.5, sleep_hours: 5, memo: '特になし' });
  });

  it('ignores the day itself and later days', () => {
    expect(latestDetailsBefore(records, '2020-01-02')).toEqual({ body_temp_c: 36.5, sleep_hours: 6.5, memo: '特になし' });
  });

  it('does not depend on the order of the records', () => {
    expect(latestDetailsBefore([...records].reverse(), '2020-01-06')).toEqual({
      body_temp_c: 36.5,
      sleep_hours: 5,
      memo: '元気',
    });
  });

  it('is empty when there is no earlier value', () => {
    expect(latestDetailsBefore(records, '2020-01-01')).toEqual({ body_temp_c: null, sleep_hours: null, memo: null });
  });
});

describe('hasAnyDetail', () => {
  it('is true when any field has a value', () => {
    expect(hasAnyDetail({ body_temp_c: null, sleep_hours: null, memo: '頭痛' })).toBe(true);
  });

  it('is false when every field is empty', () => {
    expect(hasAnyDetail({ body_temp_c: null, sleep_hours: null, memo: null })).toBe(false);
  });
});

describe('initialConditionDetails', () => {
  const latestBefore = { body_temp_c: 36.5, sleep_hours: 6.5, memo: '特になし' };

  it("uses the day's own record when it exists", () => {
    const own = record('2020-01-02', 'normal', { body_temp_c: 36.8 });

    expect(initialConditionDetails(own, latestBefore)).toEqual({ body_temp_c: 36.8, sleep_hours: null, memo: null });
  });

  it('uses the earlier values when the day has no record', () => {
    expect(initialConditionDetails(null, latestBefore)).toEqual(latestBefore);
  });
});
