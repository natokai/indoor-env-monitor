import { describe, expect, it } from 'vitest';
import type { IndoorReading } from '../api/types';
import { COMFORT_RANGES } from '../test/renderView';
import { judgePeriod } from './insight';

function row(co2: number | null, temperature: number | null, humidity: number | null): IndoorReading {
  return { ts: '2026-11-05T02:00:00+09:00', co2_ppm: co2, temperature_c: temperature, humidity_pct: humidity };
}

describe('judgePeriod', () => {
  it('すべての記録が基準値に収まっていれば、基準値内とする', () => {
    expect(judgePeriod([row(1000, 18, 40), row(400, 28, 70)], COMFORT_RANGES)).toEqual({
      co2: 'within',
      temperature: 'within',
      humidity: 'within',
    });
  });

  it('1件でも外れた項目だけを、基準値外とする', () => {
    expect(judgePeriod([row(600, 22, 50), row(1001, 22, 39.9), row(600, 22, 50)], COMFORT_RANGES)).toEqual({
      co2: 'outside',
      temperature: 'within',
      humidity: 'outside',
    });
  });

  it('値のない項目は、収まっていたとは言わない', () => {
    expect(judgePeriod([row(null, 22, null), row(null, null, 80)], COMFORT_RANGES)).toEqual({
      co2: 'none',
      temperature: 'within',
      humidity: 'outside',
    });
    expect(judgePeriod([], COMFORT_RANGES)).toEqual({ co2: 'none', temperature: 'none', humidity: 'none' });
  });

  it('設定した基準値で判定する', () => {
    const strict = { ...COMFORT_RANGES, temperature_max_c: 21.5 };
    expect(judgePeriod([row(600, 22, 50)], strict).temperature).toBe('outside');
  });
});
