import { describe, expect, it } from 'vitest';
import type { MetricSummary } from '../api/types';
import { METRIC_CHANGES, metricChange, STATISTIC_OPTIONS, statisticOf } from './indoorStats';

const SUMMARY: MetricSummary = {
  average: 700,
  minimum: { value: 420, ts: '2026-11-04T03:00:00Z' },
  maximum: { value: 1300, ts: '2026-11-03T12:00:00Z' },
  out_of_range_minutes: 10,
};

describe('STATISTIC_OPTIONS', () => {
  it('平均・最大・最小を選べる', () => {
    expect(STATISTIC_OPTIONS.map((option) => option.label)).toEqual(['平均', '最大', '最小']);
  });
});

describe('statisticOf', () => {
  it('選んだ種類の値を取り出す。最大と最小は、記録した時刻も返す', () => {
    expect(statisticOf(SUMMARY, 'average')).toEqual({ value: 700, ts: null });
    expect(statisticOf(SUMMARY, 'maximum')).toEqual({ value: 1300, ts: '2026-11-03T12:00:00Z' });
    expect(statisticOf(SUMMARY, 'minimum')).toEqual({ value: 420, ts: '2026-11-04T03:00:00Z' });
  });

  it('期間に記録がなければ null', () => {
    expect(statisticOf(null, 'average')).toBeNull();
    expect(statisticOf(null, 'maximum')).toBeNull();
  });
});

describe('metricChange', () => {
  it('gives CO2 as a percentage of the previous period', () => {
    expect(metricChange(900, 1000, METRIC_CHANGES.co2, 0)).toBe(-10);
    expect(metricChange(900, 0, METRIC_CHANGES.co2, 0)).toBeNull();
  });

  it('gives temperature and humidity as a difference rounded to the shown digits', () => {
    expect(metricChange(22.46, 21.2, METRIC_CHANGES.temperature, 1)).toBe(1.3);
    expect(metricChange(48.4, 52, METRIC_CHANGES.humidity, 0)).toBe(-4);
  });

  it('is null without both values', () => {
    expect(metricChange(null, 20, METRIC_CHANGES.temperature, 1)).toBeNull();
    expect(metricChange(20, null, METRIC_CHANGES.temperature, 1)).toBeNull();
  });
});
